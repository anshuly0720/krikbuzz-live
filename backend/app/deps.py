"""Dependencies shared by the routers.

Why: a route that declares `user: CurrentUser` or `admin: AdminUser` can't forget
the check: FastAPI runs the dependency first and stops the request if it raises.
401 = we don't know who you are. 403 = we know, and you're not allowed.
"""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import api_error
from app.models import User
from app.security import read_token

# auto_error=False: we raise our own 401 instead of FastAPI's default
_bearer = HTTPBearer(auto_error=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One database session per request, always closed afterwards."""
    async with request.app.state.sessionmaker() as session:
        yield session


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


def client_ip(request: Request) -> str:
    # Caddy sets X-Forwarded-For and uvicorn (--proxy-headers) turns it into client.host
    return request.client.host if request.client else "unknown"


Session = Annotated[AsyncSession, Depends(get_session)]
RedisClient = Annotated[Redis, Depends(get_redis)]


async def get_current_user(
    session: Session,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    user_id = read_token(credentials.credentials) if credentials else None
    # Load the user every time: a role change or deleted account applies immediately,
    # instead of waiting for the token to expire.
    user = await session.get(User, user_id) if user_id is not None else None
    if user is None:
        raise api_error(
            401, "not_authenticated", "Please log in.", headers={"WWW-Authenticate": "Bearer"}
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def token_owner(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> int | None:
    """The id in a valid token, or None. For routes that work without a login too."""
    return read_token(credentials.credentials) if credentials else None


OptionalUserId = Annotated[int | None, Depends(token_owner)]


async def require_admin(user: CurrentUser) -> User:
    if user.role != "admin":
        raise api_error(403, "admin_only", "Only admins can do this.")
    return user


AdminUser = Annotated[User, Depends(require_admin)]
