"""Password hashing, login tokens and the admin check."""

from datetime import UTC, datetime, timedelta

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import get_settings
from app.deps import AdminUser, get_current_user
from app.models import User
from app.security import create_token, hash_password, read_token, verify_password


async def test_password_is_hashed_with_argon2id_and_verifies() -> None:
    stored = await hash_password("secret123")
    assert stored.startswith("$argon2id$")
    assert "secret123" not in stored
    assert await verify_password(stored, "secret123")
    assert not await verify_password(stored, "wrong-password")


async def test_unknown_user_never_verifies() -> None:
    assert not await verify_password(None, "no-such-user")


def test_token_round_trip() -> None:
    assert read_token(create_token(42, "fan")) == 42


def test_bad_tokens_are_rejected() -> None:
    secret = get_settings().jwt_secret
    past = datetime.now(UTC) - timedelta(minutes=1)
    future = datetime.now(UTC) + timedelta(minutes=5)
    forged_secret = "x" * 40
    assert read_token("not-a-token") is None
    assert read_token(jwt.encode({"sub": "1", "exp": past}, secret, "HS256")) is None
    assert read_token(jwt.encode({"sub": "1", "exp": future}, forged_secret, "HS256")) is None
    assert read_token(jwt.encode({"sub": "1", "exp": future}, None, "none")) is None
    assert read_token(jwt.encode({"sub": "1"}, secret, "HS256")) is None  # never expires


def _status_as(role: str) -> int:
    """Call an admin-only route as a logged-in user with this role."""
    app = FastAPI()

    @app.get("/admin-only")
    async def admin_only(user: AdminUser) -> dict[str, str]:
        return {"role": user.role}

    app.dependency_overrides[get_current_user] = lambda: User(id=1, role=role)
    return TestClient(app).get("/admin-only").status_code


def test_admin_routes_refuse_fans() -> None:
    assert _status_as("fan") == 403
    assert _status_as("admin") == 200
