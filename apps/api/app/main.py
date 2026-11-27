"""FastAPI application entry point and middleware assembly."""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.router import build_root_router
from app.core.config import Settings, get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging, get_logger
from app.core.security import SECURITY_RESPONSE_HEADERS
from app.db.redis import close_redis, init_redis
from app.db.session import close_database, init_database

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize and cleanly dispose shared infrastructure resources."""
    settings: Settings = app.state.settings
    logger = get_logger(__name__)

    init_database(settings)
    init_redis(settings)
    logger.info(
        "api_startup",
        environment=settings.ENVIRONMENT,
        version=settings.APP_VERSION,
        api_v1_prefix=settings.API_V1_PREFIX,
    )
    try:
        yield
    finally:
        await close_redis()
        await close_database()
        logger.info("api_shutdown")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured FastAPI application instance."""
    resolved_settings = settings or get_settings()
    configure_logging(
        log_level=resolved_settings.LOG_LEVEL,
        json_logs=resolved_settings.LOG_JSON,
    )

    docs_url = "/docs" if not resolved_settings.is_production else None
    redoc_url = "/redoc" if not resolved_settings.is_production else None
    openapi_url = (
        f"{resolved_settings.API_V1_PREFIX}/openapi.json"
        if not resolved_settings.is_production
        else None
    )

    app = FastAPI(
        title=f"{resolved_settings.APP_NAME} API",
        version=resolved_settings.APP_VERSION,
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    if settings is not None:
        app.dependency_overrides[get_settings] = lambda: resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Request-ID",
            "X-Organization-Id",
            "Idempotency-Key",
            resolved_settings.CSRF_HEADER_NAME,
        ],
        expose_headers=["X-Request-ID", resolved_settings.CSRF_HEADER_NAME],
    )

    @app.middleware("http")
    async def request_context_and_security_headers(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id if _SAFE_REQUEST_ID_RE.match(incoming_id) else str(uuid.uuid4())
        request.state.request_id = request_id

        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        )

        started = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)

        response.headers["X-Request-ID"] = request_id
        for header_name, header_value in SECURITY_RESPONSE_HEADERS.items():
            response.headers.setdefault(header_name, header_value)

        get_logger("app.http").info(
            "http_request",
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        structlog.contextvars.clear_contextvars()
        return response

    register_exception_handlers(app, resolved_settings)
    app.include_router(build_root_router(resolved_settings))
    return app


app = create_app()
