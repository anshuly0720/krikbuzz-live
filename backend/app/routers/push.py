"""Wicket alerts: a browser signs up for them here. The worker sends them (push/sender.py)."""

import re
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import urlsplit

from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.deps import OptionalUserId, RedisClient, Session, client_ip
from app.errors import too_many_requests
from app.models import PushSubscription
from app.push.keys import from_base64url, public_key
from app.push.sender import ALERTS_LAST
from app.services import ratelimit
from app.services.matches import get_match

router = APIRouter(prefix="/api/push", tags=["push"])

# Our server sends a request to the address a browser gives us. So we only accept addresses of
# the real push services. Otherwise anybody could make our server call any address they like.
PUSH_SERVICES = re.compile(
    r"(fcm\.googleapis\.com|android\.googleapis\.com|jmt17\.google\.com"
    r"|([a-z0-9-]+\.)*push\.services\.mozilla\.com"
    r"|([a-z0-9-]+\.)*push\.apple\.com|([a-z0-9-]+\.)*notify\.windows\.com)"
)


def _check_endpoint(url: str) -> str:
    parts = urlsplit(url)  # raises ValueError for a broken address
    if parts.scheme != "https" or parts.port not in (None, 443) or "@" in parts.netloc:
        raise ValueError("not a push service")
    if not PUSH_SERVICES.fullmatch(parts.hostname or ""):
        raise ValueError("not a push service")
    return url


def _check_key(text: str) -> str:
    ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), from_base64url(text))
    return text


def _check_auth(text: str) -> str:
    if len(from_base64url(text)) != 16:
        raise ValueError("must be 16 bytes")
    return text


Base64Url = StringConstraints(max_length=200, pattern=r"^[A-Za-z0-9_-]+=*$")
Endpoint = Annotated[
    str, StringConstraints(max_length=1000, pattern=r"^[!-~]+$"), AfterValidator(_check_endpoint)
]


class Keys(BaseModel):
    p256dh: Annotated[str, Base64Url, AfterValidator(_check_key)]
    auth: Annotated[str, Base64Url, AfterValidator(_check_auth)]


class SubscribeIn(BaseModel):
    """What `PushSubscription.toJSON()` returns in the browser, plus the match."""

    endpoint: Endpoint
    keys: Keys
    matchId: str = "demo"  # noqa: N815  (named as in the JSON)


class UnsubscribeIn(BaseModel):
    endpoint: Annotated[str, StringConstraints(max_length=1000, pattern=r"^[!-~]+$")]


@router.get("/key")
async def key() -> dict[str, str]:
    return {"publicKey": public_key(get_settings().jwt_secret)}


@router.post("/subscribe", status_code=201)
async def subscribe(
    body: SubscribeIn,
    request: Request,
    session: Session,
    redis: RedisClient,
    user_id: OptionalUserId,
) -> dict[str, Any]:
    """Works without a login. Alerts stop by themselves after an hour; asking again renews it."""
    if wait := await ratelimit.hit(redis, f"push:{client_ip(request)}", 10, 60):
        raise too_many_requests(wait)
    await get_match(session, body.matchId)
    now = datetime.now(UTC)
    values = {
        "match_id": body.matchId,
        "user_id": user_id,
        "p256dh": body.keys.p256dh,
        "auth": body.keys.auth,
        "created_at": now,
        "last_sent_at": None,
    }
    await session.execute(
        insert(PushSubscription)
        .values(endpoint=body.endpoint, **values)
        .on_conflict_do_update(index_elements=[PushSubscription.endpoint], set_=values)
    )
    await session.commit()
    return {"until": int((now + ALERTS_LAST).timestamp() * 1000)}


@router.delete("/subscribe", status_code=204)
async def unsubscribe(body: UnsubscribeIn, session: Session) -> None:
    """Knowing the address is enough: it is long, random and only known to that browser."""
    await session.execute(
        delete(PushSubscription).where(PushSubscription.endpoint == body.endpoint)
    )
    await session.commit()
