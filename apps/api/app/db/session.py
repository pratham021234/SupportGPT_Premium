"""Async SQLAlchemy engine, session factory, and database health checks."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import Settings, get_settings

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def init_database(settings: Settings) -> AsyncEngine:
    """Initialize the shared async SQLAlchemy engine and session factory."""
    global _engine, _session_factory
    if _engine is None:
        _engine = create_async_engine(
            settings.DATABASE_URL,
            pool_pre_ping=True,
            pool_size=settings.DATABASE_POOL_SIZE,
            max_overflow=settings.DATABASE_MAX_OVERFLOW,
            echo=False,
        )
        _session_factory = async_sessionmaker(
            bind=_engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _engine


async def close_database() -> None:
    """Dispose the async SQLAlchemy engine cleanly on shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return initialized session factory, creating lazily if needed."""
    if _session_factory is None:
        init_database(get_settings())
    assert _session_factory is not None
    return _session_factory


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    factory = get_session_factory()
    async with factory() as session:
        yield session


async def check_database_health(settings: Settings) -> tuple[str, float | None, str | None]:
    """Verify PostgreSQL connectivity via `SELECT 1` within configured timeout."""
    if not settings.DATABASE_URL:
        return ("not_configured", None, "DATABASE_URL is not configured")

    engine = init_database(settings)
    started = time.perf_counter()
    try:
        async with asyncio.timeout(settings.HEALTHCHECK_TIMEOUT_SECONDS):
            async with engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return ("healthy", latency_ms, None)
    except TimeoutError:
        return ("unavailable", None, "database_timeout")
    except Exception as exc:
        return ("unavailable", None, f"database_error:{type(exc).__name__}")
