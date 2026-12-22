"""Password hashing and login tokens.

Why: passwords are stored only as Argon2id hashes (slow on purpose, so a stolen
database is hard to crack). A login returns a signed JWT: any API instance can
check the signature by itself, so no session storage is shared between them.

Hashing takes several milliseconds of pure CPU. Running it directly in an async
function would freeze every other request, so it runs in a thread (to_thread).
"""

import asyncio
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

ALGORITHM = "HS256"

# OWASP's recommended Argon2id settings: 19 MiB of memory, 2 passes, 1 thread
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

# Checked when the email is unknown, so both kinds of failed login take equally long
_DUMMY_HASH = _hasher.hash("no-such-user")


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


async def verify_password(password_hash: str | None, password: str) -> bool:
    """password_hash is None when no such user exists: do the same work, then say no."""
    matches = await asyncio.to_thread(_verify, password_hash or _DUMMY_HASH, password)
    return matches and password_hash is not None


def create_token(user_id: int, role: str) -> str:
    settings = get_settings()
    expires = datetime.now(UTC) + timedelta(minutes=settings.jwt_ttl_minutes)
    claims = {"sub": str(user_id), "role": role, "exp": expires}
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM)


def read_token(token: str) -> int | None:
    """Return the user id, or None if the token is forged, expired or malformed."""
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],  # never trust the algorithm named inside the token
            options={"require": ["sub", "exp"]},
        )
        return int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError):
        return None
