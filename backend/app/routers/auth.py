"""Signup, login and "who am I" (contract: POST /api/auth/signup and /api/auth/login)."""

from fastapi import APIRouter, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.deps import CurrentUser, RedisClient, Session
from app.errors import api_error, too_many_requests
from app.models import User
from app.schemas import AuthOut, LoginIn, SignupIn, UserOut
from app.security import create_token, hash_password, verify_password
from app.services import ratelimit

router = APIRouter(prefix="/api/auth", tags=["auth"])

SIGNUPS_PER_MINUTE = 100  # per IP address; generous, so automated tests never hit it
FAILED_LOGINS = 10  # per email and IP address...
FAILED_LOGIN_WINDOW = 300  # ...within 5 minutes


def _client_ip(request: Request) -> str:
    # Caddy sets X-Forwarded-For and uvicorn (--proxy-headers) turns it into client.host
    return request.client.host if request.client else "unknown"


def _auth_response(user: User) -> AuthOut:
    return AuthOut(token=create_token(user.id, user.role), user=UserOut.model_validate(user))


@router.post("/signup", status_code=201)
async def signup(body: SignupIn, request: Request, session: Session, redis: RedisClient) -> AuthOut:
    wait = await ratelimit.hit(redis, f"signup:{_client_ip(request)}", SIGNUPS_PER_MINUTE, 60)
    if wait:
        raise too_many_requests(wait)

    # The role is never read from the request: every signup is a fan
    user = User(
        email=body.email,
        name=body.name,
        password_hash=await hash_password(body.password),
        role="fan",
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:  # the unique constraint on email decides, even for a race
        raise api_error(409, "email_taken", "This email is already registered.") from None
    return _auth_response(user)


@router.post("/login")
async def login(body: LoginIn, request: Request, session: Session, redis: RedisClient) -> AuthOut:
    fail_key = f"login-fail:{body.email}:{_client_ip(request)}"
    if int(await redis.get(fail_key) or 0) >= FAILED_LOGINS:
        raise too_many_requests(max(1, await redis.ttl(fail_key)))

    user = await session.scalar(select(User).where(User.email == body.email))
    if not await verify_password(user.password_hash if user else None, body.password):
        async with redis.pipeline(transaction=True) as pipe:
            await pipe.incr(fail_key).expire(fail_key, FAILED_LOGIN_WINDOW).execute()
        # Same answer for "no such email" and "wrong password": don't reveal who has an account
        raise api_error(401, "bad_credentials", "Wrong email or password.")

    await redis.delete(fail_key)
    return _auth_response(user)


@router.get("/me")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)
