"""Contract: fan chat. 5 messages per 10 seconds, abuse is refused, everyone sees the rest."""

import json
from collections.abc import Callable
from uuid import uuid4

import httpx
import pytest

from tests.contract.test_live import open_feed, read

CHAT = "/api/matches/demo/chat"

NewFan = Callable[[], dict[str, str]]


def send(api: httpx.Client, fan: dict[str, str], text: str) -> httpx.Response:
    return api.post(CHAT, headers=fan, json={"text": text})


def test_a_message_reaches_fans_on_every_instance(api: httpx.Client, new_fan: NewFan) -> None:
    text = f"What a shot! {uuid4().hex[:8]}"
    with open_feed("matchId=demo") as one, open_feed("matchId=demo") as two:
        # Two connections in a row go to different instances, where there are two
        assert {read(one)["type"], read(two)["type"]} == {"hello"}
        response = send(api, new_fan(), f"  {text}  ")
        assert response.status_code == 201, response.text
        message = response.json()["message"]
        assert (message["text"], message["name"]) == (text, "Test Fan")
        for socket in (one, two):
            while (received := read(socket))["type"] != "chat":
                pass
            assert received["message"] == message
    assert message in api.get(CHAT).json()["messages"]


def test_the_sixth_message_in_ten_seconds_is_refused(api: httpx.Client, new_fan: NewFan) -> None:
    fan = new_fan()
    codes = [send(api, fan, f"message {i}").status_code for i in range(6)]
    assert codes == [201] * 5 + [429]
    refused = send(api, fan, "one more")
    assert refused.status_code == 429
    assert 1 <= int(refused.headers["Retry-After"]) <= 10
    assert send(api, new_fan(), "hello").status_code == 201  # others are not affected


def test_abuse_is_refused_and_never_shown(api: httpx.Client, new_fan: NewFan) -> None:
    mark = uuid4().hex[:8]
    response = send(api, new_fan(), f"fuck you umpire {mark}")
    assert response.status_code == 422
    detail = response.json()["detail"]
    assert (detail["code"], detail["reason"]) == ("moderated", "abuse")
    assert mark not in json.dumps(api.get(CHAT).json())


def test_history_is_oldest_first(api: httpx.Client, new_fan: NewFan) -> None:
    fan = new_fan()
    sent = [send(api, fan, f"ball {i}").json()["message"]["id"] for i in range(3)]
    messages = api.get(CHAT, params={"limit": 100}).json()["messages"]
    ids = [m["id"] for m in messages]
    assert ids == sorted(ids)
    assert [i for i in ids if i in sent] == sent
    assert len(api.get(CHAT, params={"limit": 2}).json()["messages"]) == 2


@pytest.mark.parametrize("text", ["", "   ", "\u200b", "x" * 281, None])
def test_messages_need_1_to_280_characters(api: httpx.Client, new_fan: NewFan, text) -> None:
    assert api.post(CHAT, headers=new_fan(), json={"text": text}).status_code == 422


def test_chatting_needs_a_login_and_a_match(api: httpx.Client, new_fan: NewFan) -> None:
    assert api.post(CHAT, json={"text": "hi"}).status_code == 401
    assert api.get("/api/matches/nope/chat").status_code == 404
    url = "/api/matches/nope/chat"
    assert api.post(url, headers=new_fan(), json={"text": "hi"}).status_code == 404
