"""Wicket alerts and the numbers on the admin page."""

import secrets
import time
from collections.abc import Callable, Iterator

import httpx
import pytest

from app.push.keys import public_key
from tests.contract.conftest import Headers


@pytest.fixture
def browser(api: httpx.Client) -> Iterator[dict]:
    """A subscription like a browser makes it. The address is made up, so nobody gets alerts."""
    subscription = {
        "endpoint": f"https://fcm.googleapis.com/fcm/send/krik-test-{secrets.token_hex(16)}",
        "keys": {"p256dh": public_key(secrets.token_hex(16)), "auth": secrets.token_urlsafe(16)},
    }
    yield subscription
    api.request("DELETE", "/api/push/subscribe", json={"endpoint": subscription["endpoint"]})


def wanted(api: httpx.Client, admin: Headers) -> int:
    return api.get("/api/admin/overview", headers=admin).json()["wicketAlerts"]


def test_the_public_key_is_the_same_everywhere(api: httpx.Client) -> None:
    answers = [api.get("/api/push/key") for _ in range(4)]
    assert len({answer.json()["publicKey"] for answer in answers}) == 1
    assert len(answers[0].json()["publicKey"]) == 87


def test_alerts_can_be_turned_on_and_off(api: httpx.Client, browser: dict) -> None:
    response = api.post("/api/push/subscribe", json=browser)
    assert response.status_code == 201, response.text
    in_minutes = (response.json()["until"] / 1000 - time.time()) / 60
    assert 55 < in_minutes < 65
    assert api.post("/api/push/subscribe", json=browser).status_code == 201  # renewed

    address = {"endpoint": browser["endpoint"]}
    assert api.request("DELETE", "/api/push/subscribe", json=address).status_code == 204
    assert api.request("DELETE", "/api/push/subscribe", json=address).status_code == 204


@pytest.mark.parametrize(
    "change",
    [
        {"endpoint": "https://example.com/hook"},
        {"endpoint": "http://localhost:8000/api/health"},
        {"endpoint": None},
        {"keys": {"p256dh": "nope", "auth": "nope"}},
        {"keys": None},
    ],
)
def test_a_bad_subscription_is_a_422(api: httpx.Client, browser: dict, change: dict) -> None:
    assert api.post("/api/push/subscribe", json=browser | change).status_code == 422


def test_an_unknown_match_is_a_404(api: httpx.Client, browser: dict) -> None:
    body = browser | {"matchId": "nope"}
    assert api.post("/api/push/subscribe", json=body).status_code == 404


def test_only_admins_see_the_overview(
    api: httpx.Client, new_fan: Callable[[], Headers], admin: Headers
) -> None:
    assert api.get("/api/admin/overview").status_code == 401
    assert api.get("/api/admin/overview", headers=new_fan()).status_code == 403
    overview = api.get("/api/admin/overview", headers=admin).json()
    assert isinstance(overview["wicketAlerts"], int)
    for row in overview["ai"]:
        assert row["ok"] <= row["requests"]


def test_a_new_subscription_is_counted(api: httpx.Client, browser: dict, admin: Headers) -> None:
    before = wanted(api, admin)
    api.post("/api/push/subscribe", json=browser)
    assert wanted(api, admin) >= before + 1
