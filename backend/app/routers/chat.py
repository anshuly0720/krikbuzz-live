"""Fan chat: 5 messages per 10 seconds, checked for abuse before anyone sees them."""

from typing import Annotated, Any

from fastapi import APIRouter, Query, Request
from pydantic import AfterValidator, BaseModel, StringConstraints
from sqlalchemy import select

from app.deps import CurrentUser, RedisClient, Session
from app.errors import api_error, too_many_requests
from app.models import ChatMessage, ModerationLog, User
from app.moderation.moderator import Moderator
from app.realtime.messages import publish
from app.schemas import NO_NUL
from app.services import ratelimit
from app.services.matches import get_match

router = APIRouter(prefix="/api/matches/{match_id}/chat", tags=["chat"])

LIMIT, WINDOW_SECONDS = 5, 10


def _something_to_read(text: str) -> str:
    if not any(c.isprintable() and not c.isspace() for c in text):
        raise ValueError("the message has nothing to read")
    return text


class ChatIn(BaseModel):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=280, pattern=NO_NUL),
        AfterValidator(_something_to_read),
    ]


def _message_out(message: ChatMessage, name: str) -> dict[str, Any]:
    return {
        "id": message.id,
        "userId": message.user_id,
        "name": name,
        "text": message.text,
        "ts": int(message.created_at.timestamp() * 1000),
    }


@router.post("", status_code=201)
async def send_message(
    match_id: str,
    body: ChatIn,
    user: CurrentUser,
    session: Session,
    redis: RedisClient,
    request: Request,
) -> dict[str, Any]:
    await get_match(session, match_id)

    # The limit comes before moderation: a slow AI check must not stretch the 10 seconds.
    # Blocked messages count too, so nobody can probe the filter without limit.
    if wait := await ratelimit.hit(redis, f"chat:{match_id}:{user.id}", LIMIT, WINDOW_SECONDS):
        raise too_many_requests(wait)

    user_id, name = user.id, user.name
    # Give the database connection back before waiting for the AI: there are only a few
    await session.close()
    moderator: Moderator = request.app.state.moderator
    if blocked := await moderator.check(body.text):
        session.add(
            ModerationLog(
                match_id=match_id,
                user_id=user_id,
                text=body.text,
                reason=blocked.reason,
                source=blocked.source,
            )
        )
        await session.commit()
        raise api_error(
            422,
            "moderated",
            "This message breaks the chat rules, so nobody else can see it.",
            reason=blocked.reason,
        )

    message = ChatMessage(match_id=match_id, user_id=user_id, text=body.text)
    session.add(message)
    await session.commit()
    out = _message_out(message, name)
    # Saved first, then published, like the balls: whoever misses it finds it in the history
    await publish(redis, match_id, {"type": "chat", "message": out})
    return {"message": out}


@router.get("")
async def history(
    match_id: str, session: Session, limit: Annotated[int, Query(ge=1, le=100)] = 50
) -> dict[str, Any]:
    """The latest messages, oldest first. Anyone may read along."""
    await get_match(session, match_id)
    rows = await session.execute(
        select(ChatMessage, User.name)
        .join(User, User.id == ChatMessage.user_id)
        .where(ChatMessage.match_id == match_id)
        .order_by(ChatMessage.id.desc())
        .limit(limit)
    )
    return {"messages": [_message_out(message, name) for message, name in reversed(rows.all())]}
