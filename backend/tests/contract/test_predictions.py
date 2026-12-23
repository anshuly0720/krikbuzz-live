"""Contract: over predictions (one per fan, locked at the first ball), points, leaderboard."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tests.contract.test_feed import balls_since, wait_for_balls

PREDICTIONS = "/api/matches/demo/predictions"
LEADERBOARD = "/api/matches/demo/leaderboard"
BUCKETS = ["0-5", "6-10", "11+"]

NewFan = Callable[[], dict[str, str]]


def code(response: httpx.Response) -> str:
    return response.json()["detail"]["code"]


def an_over_far_away(api: httpx.Client) -> dict[str, int]:
    """An over that surely doesn't start during the test: the match's last one, if possible."""
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        detail = api.get("/api/matches/demo").json()
        last = {"innings": 2, "over": detail["match"]["oversPerInnings"] - 1}
        window = detail["predictionWindow"]
        if window and (window["innings"] == 1 or window["over"] < last["over"]):
            return last
        time.sleep(0.5)
    pytest.fail("no open over found")


def next_over(api: httpx.Client) -> dict[str, int]:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if window := api.get("/api/matches/demo").json()["predictionWindow"]:
            return window
        time.sleep(0.2)
    pytest.fail("no open over found")


def test_one_prediction_per_fan_per_over(api: httpx.Client, new_fan: NewFan) -> None:
    fan, over = new_fan(), an_over_far_away(api)
    first = api.post(PREDICTIONS, headers=fan, json=over | {"bucket": "6-10"})
    assert first.status_code == 201, first.text
    assert over.items() <= first.json()["prediction"].items()
    assert first.json()["prediction"]["bucket"] == "6-10"

    again = api.post(PREDICTIONS, headers=fan, json=over | {"bucket": "11+"})
    assert (again.status_code, code(again)) == (409, "duplicate")
    # Another fan can still predict the same over
    other = api.post(PREDICTIONS, headers=new_fan(), json=over | {"bucket": "0-5"})
    assert other.status_code == 201

    mine = api.get(PREDICTIONS, headers=fan).json()["predictions"]
    assert [(p["over"], p["bucket"], p["status"]) for p in mine] == [
        (over["over"], "6-10", "pending")
    ]


def test_ten_requests_at_once_make_one_prediction(api: httpx.Client, new_fan: NewFan) -> None:
    fan, body = new_fan(), an_over_far_away(api) | {"bucket": "0-5"}

    def send(_: int) -> httpx.Response:
        return api.post(PREDICTIONS, headers=fan, json=body)

    with ThreadPoolExecutor(10) as pool:
        codes = sorted(r.status_code for r in pool.map(send, range(10)))
    assert codes == [201] + [409] * 9


def test_an_over_that_has_started_is_locked(api: httpx.Client, new_fan: NewFan) -> None:
    fan = new_fan()
    ball = wait_for_balls(api, 0, 1)[-1]
    body = {"innings": ball["innings"], "over": ball["over"], "bucket": "0-5"}
    response = api.post(PREDICTIONS, headers=fan, json=body)
    if response.status_code == 201:  # a new match began this moment, so the over is new again
        pytest.skip("the match ended during the test")
    assert (response.status_code, code(response)) == (409, "over_locked")


@pytest.mark.parametrize(
    "change",
    [{"bucket": "7-9"}, {"bucket": None}, {"innings": 3}, {"innings": 0}, {"over": -1},
     {"over": 99}, {"over": 10**12}, {"over": "first"}],
)  # fmt: skip
def test_invalid_predictions(api: httpx.Client, new_fan: NewFan, change: dict) -> None:
    body = {"innings": 2, "over": 1, "bucket": "0-5"} | change
    assert api.post(PREDICTIONS, headers=new_fan(), json=body).status_code == 422


def test_predicting_needs_a_login_and_a_match(api: httpx.Client, new_fan: NewFan) -> None:
    body = {"innings": 2, "over": 1, "bucket": "0-5"}
    assert api.post(PREDICTIONS, json=body).status_code == 401
    assert api.get(PREDICTIONS).status_code == 401
    url = "/api/matches/nope"
    assert api.post(f"{url}/predictions", headers=new_fan(), json=body).status_code == 404
    assert api.get(f"{url}/leaderboard").status_code == 404


def test_points_follow_from_the_runs_in_the_over(api: httpx.Client, new_fan: NewFan) -> None:
    """Three fans pick the three ranges for the next over. Then the balls decide."""
    fans = dict(zip(BUCKETS, (new_fan(), new_fan(), new_fan()), strict=True))
    for _ in range(4):  # the over may never be bowled, if the innings ends early
        over = next_over(api)
        answers = [
            api.post(PREDICTIONS, headers=fan, json=over | {"bucket": bucket})
            for bucket, fan in fans.items()
        ]
        if any(a.status_code != 201 for a in answers):
            continue  # it started just now
        loop = answers[0].json()["prediction"]["loop"]
        mine = {}
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            mine = {
                bucket: api.get(PREDICTIONS, headers=fan).json() for bucket, fan in fans.items()
            }
            if all(m["standing"] for m in mine.values()):
                break
            time.sleep(0.5)
        else:
            continue  # void: nobody gets points

        key = (loop, over["innings"], over["over"])
        balls = [b for b in balls_since(api, 0) if (b["loop"], b["innings"], b["over"]) == key]
        runs = sum(b["runs"] for b in balls)
        actual = 0 if runs <= 5 else 1 if runs <= 10 else 2
        expected = {b: {0: 10, 1: 3, 2: 0}[abs(i - actual)] for i, b in enumerate(BUCKETS)}
        assert {b: m["standing"]["points"] for b, m in mine.items()} == expected

        board = api.get(LEADERBOARD).json()["leaderboard"]
        assert [row["rank"] for row in board] == list(range(1, len(board) + 1))
        assert [row["points"] for row in board] == sorted(
            (r["points"] for r in board), reverse=True
        )
        if len(board) < 50:  # otherwise three new fans may not make the list
            assert mine[BUCKETS[actual]]["standing"] in board
        return
    pytest.fail("no predicted over was completed")
