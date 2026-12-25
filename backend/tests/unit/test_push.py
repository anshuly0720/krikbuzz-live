"""Wicket alerts: the keys, the text, and which addresses our server agrees to call."""

import json

import http_ece
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from pydantic import ValidationError

from app.models import PushSubscription
from app.push.keys import from_base64url, public_key, to_base64url, vapid
from app.push.sender import WicketAlerts, wicket_alert
from app.routers.push import SubscribeIn
from tests.unit.helpers import play

SECRET = "a-secret-for-the-tests-with-32-characters"
BROWSER = ec.generate_private_key(ec.SECP256R1())  # a real browser keeps this to itself
P256DH = to_base64url(
    BROWSER.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
)
AUTH = to_base64url(b"0123456789abcdef")


def subscription(endpoint: str = "https://fcm.googleapis.com/fcm/send/abc", **keys: str) -> dict:
    return {"endpoint": endpoint, "keys": {"p256dh": P256DH, "auth": AUTH} | keys}


def test_the_keys_are_always_the_same_for_one_secret() -> None:
    assert len(from_base64url(public_key(SECRET))) == 65
    vapid.cache_clear()
    assert public_key(SECRET) == public_key(SECRET)
    assert public_key(SECRET) != public_key(SECRET + "x")


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc:123",
        "https://updates.push.services.mozilla.com/wpush/v2/abc",
        "https://web.push.apple.com/QGuV",
        "https://wns2-pn1p.notify.windows.com/w/?token=abc",
    ],
)
def test_real_push_services_are_accepted(endpoint: str) -> None:
    assert SubscribeIn(**subscription(endpoint)).endpoint == endpoint


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://localhost/",
        "https://postgres:5432/",
        "https://169.254.169.254/latest/meta-data/",
        "https://evil.example/?fcm.googleapis.com",
        "https://fcm.googleapis.com.evil.example/",
        "https://fcm.googleapis.com@evil.example/",
        "https://evil.example#@fcm.googleapis.com/",
        "https://evilpush.apple.com/",
        "https://fcm.googleapis.com:8000/",
        "https://fcm.googleapis.com:port/",
        "https://fcm.googleapis.com/a b",
        "https://[/",
        "fcm.googleapis.com/fcm/send/abc",
        "",
    ],
)
def test_our_server_never_calls_any_other_address(endpoint: str) -> None:
    with pytest.raises(ValidationError):
        SubscribeIn(**subscription(endpoint))


@pytest.mark.parametrize(
    "keys", [{"p256dh": "AAAA"}, {"p256dh": "?"}, {"auth": "AAAA"}, {"auth": ""}]
)
def test_broken_keys_are_refused(keys: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        SubscribeIn(**subscription(**keys))


def test_the_alert_says_who_is_out_and_the_score() -> None:
    for seed in range(20):
        card, balls = play(seed)
        for number, ball in enumerate(balls, start=1):
            if ball.wicket:
                card, _ = play(seed, number)
                break
        alert = wicket_alert(ball, card.innings[-1], "demo")
        assert alert["title"] == f"Wicket! {card.innings[-1].batting_team} {ball_score(card)}"
        assert ball.wicket["playerOut"] in alert["body"] and "None" not in alert["body"]


def ball_score(card) -> str:
    return f"{card.innings[-1].runs}/{card.innings[-1].wickets}"


def test_only_the_browser_can_read_the_message(monkeypatch: pytest.MonkeyPatch) -> None:
    sent = {}

    class Response:
        status_code, reason, text, headers = 201, "Created", "", {}

    def post(url: str, **request):
        sent.update(request, url=url)
        return Response()

    monkeypatch.setattr("requests.post", post)
    fan = PushSubscription(endpoint="https://web.push.apple.com/abc", p256dh=P256DH, auth=AUTH)
    alerts = WicketAlerts("demo", None, SECRET, "https://krik.example")
    assert alerts._send(fan, {"title": "Wicket!"}) == 201

    message = http_ece.decrypt(
        sent["data"], private_key=BROWSER, auth_secret=from_base64url(AUTH), version="aes128gcm"
    )
    assert json.loads(message) == {"title": "Wicket!"}
    # The push service checks that the sender is the site the fan signed up on
    headers = {name.lower(): value for name, value in sent["headers"].items()}
    token, key = headers["authorization"].removeprefix("vapid t=").split(",k=")
    assert key == public_key(SECRET)
    claims = jwt.decode(
        token, vapid(SECRET).public_key, algorithms=["ES256"], audience="https://web.push.apple.com"
    )
    assert claims["sub"] == "https://krik.example"
    assert (headers["ttl"], headers["urgency"]) == ("60", "high")


def test_one_bad_address_does_not_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    def post(url: str, **request):
        raise ConnectionError

    monkeypatch.setattr("requests.post", post)
    fan = PushSubscription(endpoint="https://web.push.apple.com/abc", p256dh=P256DH, auth=AUTH)
    assert WicketAlerts("demo", None, SECRET, "https://krik.example")._send(fan, {}) == 0
