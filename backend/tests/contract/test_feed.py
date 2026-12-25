"""Contract: match list, ball feed (order, replay, correct score) and /simulate."""

import time
from collections import defaultdict
from collections.abc import Callable

import httpx
import pytest

BALLS = "/api/matches/demo/balls"
SIMULATE = "/api/matches/demo/simulate"


def balls_since(api: httpx.Client, seq: int | str) -> list[dict]:
    response = api.get(BALLS, params={"since": seq})
    assert response.status_code == 200
    return response.json()["balls"]


def wait_for_balls(api: httpx.Client, seq: int, count: int) -> list[dict]:
    deadline = time.monotonic() + count * 3 + 3
    while time.monotonic() < deadline:
        if len(balls := balls_since(api, seq)) >= count:
            return balls
        time.sleep(0.2)
    pytest.fail(f"no {count} new balls after seq {seq}")


def test_the_demo_match_is_listed(api: httpx.Client) -> None:
    wait_for_balls(api, 0, 1)
    demo = next(m for m in api.get("/api/matches").json()["matches"] if m["id"] == "demo")
    assert demo["score"]["runs"] >= 0
    assert demo["lastSeq"] > 0


def test_the_status_says_that_the_match_is_live(api: httpx.Client) -> None:
    wait_for_balls(api, 0, 1)
    status = api.get("/api/status").json()
    assert (status["live"], status["db"], status["redis"]) == (True, True, True)
    assert api.head("/api/status").status_code == 200


def test_balls_are_in_order_without_gaps(api: httpx.Client) -> None:
    balls = wait_for_balls(api, 0, 3)
    seqs = [b["seq"] for b in balls]
    assert seqs == list(range(seqs[0], seqs[0] + len(seqs)))
    assert all(b["type"] == "ball" and b["matchId"] == "demo" for b in balls)


def test_since_returns_exactly_the_missed_balls(api: httpx.Client) -> None:
    everything = wait_for_balls(api, 0, 4)
    seen = everything[-4]["seq"]
    missed = balls_since(api, seen)
    assert missed[:3] == everything[-3:]
    assert missed[0]["seq"] == seen + 1


def test_since_edge_cases(api: httpx.Client) -> None:
    wait_for_balls(api, 0, 1)
    assert api.get(BALLS).json()["balls"]
    assert balls_since(api, -5)
    assert balls_since(api, "")  # "?since=" with nothing behind it counts as not given
    assert balls_since(api, 10**12) == []
    assert api.get(BALLS, params={"since": "abc"}).status_code == 422
    assert api.get(BALLS, params={"since": 10**30}).status_code == 422
    assert api.get("/api/matches/nope/balls").status_code == 404
    assert api.get("/api/matches/nope").status_code == 404


def test_a_ball_arrives_at_least_every_three_seconds(api: httpx.Client) -> None:
    last = wait_for_balls(api, 0, 1)[-1]["seq"]
    stamps = [b["ts"] for b in wait_for_balls(api, last - 1, 5)]
    assert max(b - a for a, b in zip(stamps, stamps[1:], strict=False)) <= 3000


def test_the_score_is_correct_to_the_ball(api: httpx.Client) -> None:
    """Add up the raw balls here, separately from the server's own scorecard code."""
    balls = wait_for_balls(api, 0, 3)
    newest = balls[-1]["loop"]
    totals: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for ball in (b for b in balls if b["loop"] == newest):
        total = totals[ball["innings"]]
        total[0] += ball["runs"]
        total[1] += ball["wicket"] is not None
        total[2] += ball["extrasType"] not in ("wide", "noball")
        runs, wickets, legal = total
        score = ball["score"]
        assert ball["runs"] == ball["batRuns"] + ball["extras"]
        assert (score["runs"], score["wickets"], score["legalBalls"]) == (runs, wickets, legal)
        assert score["overs"] == f"{legal // 6}.{legal % 6}"
        assert score["runRate"] == (round(runs * 6 / legal, 2) if legal else 0)


def test_scorecard_matches_the_feed(api: httpx.Client) -> None:
    wait_for_balls(api, 0, 1)
    detail = api.get("/api/matches/demo").json()
    ball = next(b for b in balls_since(api, 0) if b["seq"] == detail["lastSeq"])
    innings = detail["scorecard"]["innings"][ball["innings"] - 1]
    for key in ("runs", "wickets", "overs", "runRate"):
        assert innings[key] == ball["score"][key]


def test_simulate_is_admin_only(
    api: httpx.Client, new_fan: Callable[[], dict[str, str]], admin: dict[str, str]
) -> None:
    assert api.post(SIMULATE).status_code == 401
    assert api.post(SIMULATE, headers=new_fan()).status_code == 403
    response = api.post(SIMULATE, headers=admin)  # an empty body must work
    assert response.status_code == 202
    assert response.json() == {"accepted": True, "action": "next"}
    assert api.post(SIMULATE, headers=admin, json={"action": "event"}).status_code == 422
    assert api.post("/api/matches/nope/simulate", headers=admin).status_code == 404


def test_admin_can_force_a_wicket(api: httpx.Client, admin: dict[str, str]) -> None:
    last = wait_for_balls(api, 0, 1)[-1]["seq"]
    assert api.post(SIMULATE, headers=admin, json={"event": "wicket"}).status_code == 202
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if any(b["wicket"] for b in balls_since(api, last)):
            return
        time.sleep(0.1)
    pytest.fail("the forced wicket never arrived")
