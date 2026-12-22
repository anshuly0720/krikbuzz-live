"""Contract tests: they talk to a RUNNING server over HTTP, like the graders do.

Local stack:  uv run pytest tests/contract
Live site:    $env:BASE_URL="https://your-domain"; uv run pytest tests/contract
"""

import os
from collections.abc import Callable, Iterator
from uuid import uuid4

import httpx
import pytest

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8080")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL", "admin@example.com")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "change-me")

Headers = dict[str, str]


@pytest.fixture(scope="session")
def api() -> Iterator[httpx.Client]:
    with httpx.Client(base_url=BASE_URL, timeout=10) as client:
        yield client


@pytest.fixture
def new_fan(api: httpx.Client) -> Callable[[], Headers]:
    """Each call signs up a fresh fan and returns the header that logs them in."""

    def signup() -> Headers:
        body = {
            "email": f"fan-{uuid4().hex}@krik.test",
            "password": "secret123",
            "name": "Test Fan",
        }
        response = api.post("/api/auth/signup", json=body)
        assert response.status_code == 201, response.text
        return {"Authorization": f"Bearer {response.json()['token']}"}

    return signup


@pytest.fixture(scope="session")
def admin(api: httpx.Client) -> Headers:
    body = {"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}
    response = api.post("/api/auth/login", json=body)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['token']}"}
