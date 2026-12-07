"""Async database access (SQLAlchemy 2.0, asyncpg).

Python owns all data access (AD-8). The read path only ever queries
materialized Postgres and never triggers a write or computation (AD-1, AD-10).
The engine is created lazily so the app can start and serve `/health` even when
DATABASE_URL is unset (e.g. local dev without a database).
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from app.config import get_settings

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker | None = None

# At most 5 connections per process (Ops 27, #213). Supabase's session pooler
# allows 15 in total, and SQLAlchemy's default (5 + 10 overflow) let one busy API
# process take all of them: a deploy's `alembic upgrade head` then failed with
# EMAXCONNSESSION (2026-12-07). Once both API versions use this cap, old + new
# + one pipeline/ops process use at most 5 + 5 + 5 = 15. The deploy migration
# uses one NullPool connection BEFORE its new API starts. The current pipeline
# checks out one at a time, so normal overlap uses less. The first rollout's old
# instance still has its former cap. A burst past 5 waits up to pool_timeout (30 s), then
# raises TimeoutError if no connection becomes available (HTTP 500 in the API).
POOL_SIZE = 3
MAX_OVERFLOW = 2


def get_engine() -> AsyncEngine | None:
    """Return the shared async engine, or None if DATABASE_URL is unset."""
    global _engine, _sessionmaker
    if _engine is not None:
        return _engine
    database_url = get_settings().database_url
    if not database_url:
        return None
    _engine = create_async_engine(
        database_url,
        pool_pre_ping=True,
        pool_size=POOL_SIZE,
        max_overflow=MAX_OVERFLOW,
    )
    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)
    return _engine


def get_sessionmaker() -> async_sessionmaker | None:
    if _sessionmaker is None:
        get_engine()
    return _sessionmaker
