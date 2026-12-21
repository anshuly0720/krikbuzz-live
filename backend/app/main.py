"""FastAPI application factory.

Why: create_app() builds the app, so tests can build their own copy. The
lifespan runs once per process: it opens the shared DB engine and Redis client
at startup and closes them at shutdown.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis

from app.config import get_settings
from app.db import make_engine, make_sessionmaker
from app.routers import health


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.redis = Redis.from_url(settings.redis_url, decode_responses=True)
    yield  # the app serves requests while paused here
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

    app.include_router(health.router)
    return app


app = create_app()
