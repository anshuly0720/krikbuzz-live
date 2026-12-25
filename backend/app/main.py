"""FastAPI application factory.

Why: create_app() builds the app, so tests can build their own copy. The
lifespan runs once per process: it opens the shared DB engine and Redis client
and starts the live feed at startup, and stops them all at shutdown.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from redis.asyncio import Redis

from app.ai.setup import make_llm
from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.moderation.ai import ai_check
from app.moderation.moderator import Moderator, word_list
from app.realtime.hub import Frame, Hub
from app.realtime.messages import ball_message, encode
from app.routers import admin, ask, auth, chat, health, live, matches, predictions, push
from app.services.matches import balls_after


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)

    app.state.llm = make_llm(settings, app.state.redis, app.state.sessionmaker)
    app.state.moderator = Moderator([word_list, ai_check(app.state.llm)])

    async def load_balls(match_id: str, after: int) -> list[Frame]:
        async with app.state.sessionmaker() as session:
            balls = await balls_after(session, match_id, after)
        return [(ball.seq, encode(ball_message(ball))) for ball in balls]

    hub = app.state.hub = Hub(app.state.redis, load_balls, settings.instance_id)
    tasks = [asyncio.create_task(hub.listen()), asyncio.create_task(hub.count_viewers())]
    yield  # the app serves requests while paused here
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await app.state.llm.close()
    await app.state.redis.aclose()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Krikbuzz Live API",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    if settings.cors_origin_list:  # only needed for the local Next.js dev server
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Instance-Id"],
        )

    @app.middleware("http")
    async def add_instance_id(request: Request, call_next):
        # Shows which API instance (api-1 or api-2) answered: makes load balancing visible.
        response = await call_next(request)
        response.headers["X-Instance-Id"] = settings.instance_id
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default 422 body repeats the input, which could be a password. Leave it out.
        errors = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        # The details are for our log only (Starlette writes them there after this)
        message = "Something went wrong on our side. Try again."
        return JSONResponse(
            {"detail": {"code": "server_error", "message": message}},
            status_code=500,
            headers={"X-Instance-Id": settings.instance_id},
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(matches.router)
    app.include_router(predictions.router)
    app.include_router(chat.router)
    app.include_router(ask.router)
    app.include_router(live.router)
    app.include_router(push.router)
    app.include_router(admin.router)
    return app


app = create_app()
