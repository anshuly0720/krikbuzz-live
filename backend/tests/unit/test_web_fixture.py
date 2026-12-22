"""The matches that the website's tests use must come from today's scoring rules."""

import json

import pytest

from scripts.web_fixture import FILE, build


def test_the_website_is_tested_against_the_current_rules() -> None:
    if not FILE.exists():
        pytest.skip("the web folder isn't here (inside the API container)")
    assert FILE.read_text(encoding="utf-8") == build(), (
        "The scoring rules changed. Run: uv run python -m scripts.web_fixture"
    )


def test_the_sample_matches_contain_every_kind_of_ball() -> None:
    balls = [ball for match in json.loads(build()) for ball in match["balls"]]
    assert {b["extrasType"] for b in balls} == {None, "wide", "noball", "bye", "legbye"}
    kinds = {b["wicket"]["kind"] for b in balls if b["wicket"]}
    assert kinds == {"bowled", "caught", "lbw", "stumped", "run out"}
