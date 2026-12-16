import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from redis import Redis
from redis.backoff import NoBackoff
from redis.exceptions import RedisError
from redis.retry import Retry
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.exceptions import HTTPException as StarletteHTTPException

from repomind import (
    assistant,
    browsing,
    github,
    identity,
    intelligence,
    mcp_tools,
    repositories,
    review,
    search,
)
from repomind.config import Settings
from repomind.database import open_engine
from repomind.health import ServiceStatus, inspect_services
from repomind.ingestion import relay
from repomind.observability import configure_logs, correlate, logger
from repomind.security import BodyLimit, get_session


def get_status(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> ServiceStatus:
    return inspect_services(session, request.app.state.broker)


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    code: str
    request_id: str


def problem(request: Request, exc: Exception) -> JSONResponse:
    headers: dict[str, str] = {}
    if isinstance(exc, StarletteHTTPException):
        status = exc.status_code
        headers.update(exc.headers or {})
    elif isinstance(exc, RequestValidationError):
        status = 422
    elif isinstance(exc, (SQLAlchemyError, RedisError)):
        status = 503
        headers["Retry-After"] = "5"
        logger.error(
            "dependency",
            extra={
                "event": "dependency.error",
                "request_id": request.state.request_id,
                "error_type": type(exc).__name__,
            },
        )
    else:
        status = 500
        logger.error(
            "failure",
            extra={
                "event": "failure",
                "request_id": request.state.request_id,
                "error_type": type(exc).__name__,
            },
        )
    error = Problem(
        title=HTTPStatus(status).phrase,
        status=status,
        code=HTTPStatus(status).name.lower(),
        request_id=request.state.request_id,
    )
    headers["X-Request-ID"] = error.request_id
    headers["Cache-Control"] = "no-store"
    return JSONResponse(
        error.model_dump(),
        status_code=status,
        headers=headers,
        media_type="application/problem+json",
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        configure_logs()
        engine = open_engine(config)
        broker = Redis.from_url(
            config.broker_url,
            socket_connect_timeout=1,
            socket_timeout=1,
            max_connections=4,
            retry=Retry(NoBackoff(), 0),
        )
        app.state.engine, app.state.broker = engine, broker
        task = asyncio.create_task(relay(engine)) if config.relay_enabled else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            broker.close()
            engine.dispose()

    app = FastAPI(title="RepoMind", version="0.8.0", lifespan=lifespan)
    app.include_router(github.router)
    app.include_router(mcp_tools.router)
    app.include_router(browsing.router)
    app.include_router(intelligence.router)
    app.include_router(review.router)
    app.include_router(search.router)
    app.include_router(assistant.router)
    app.state.settings = config
    app.include_router(identity.router)
    app.include_router(repositories.router)
    app.add_middleware(BodyLimit)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(url).rstrip("/") for url in config.cors_origins],
        allow_methods=["GET"],
        allow_headers=["X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.middleware("http")(correlate)
    for kind in (
        StarletteHTTPException,
        RequestValidationError,
        SQLAlchemyError,
        RedisError,
        Exception,
    ):
        app.add_exception_handler(kind, problem)

    @app.get("/health/live", tags=["health"])
    async def live() -> dict[str, Literal["alive"]]:
        return {"status": "alive"}

    @app.get(
        "/health/ready",
        tags=["health"],
        responses={
            503: {
                "content": {
                    "application/problem+json": {"schema": Problem.model_json_schema()}
                }
            }
        },
    )
    def ready(
        status: Annotated[ServiceStatus, Depends(get_status)],
    ) -> dict[str, Literal["ready"]]:
        if not status.ready:
            raise HTTPException(503, headers={"Retry-After": "5"})
        return {"status": "ready"}

    @app.get("/api/v1/status", tags=["system"])
    def system_status(
        status: Annotated[ServiceStatus, Depends(get_status)],
    ) -> ServiceStatus:
        return status

    return app
