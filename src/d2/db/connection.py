"""
Async SQLAlchemy engine + session factory.

Both the FastAPI routes (via `d2.api.deps.get_db`) and the streaming worker
(via `d2.streaming.worker`) call into this module. Engine is created lazily
on first call and cached at module scope.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from d2.config import Settings, get_settings

_engine: AsyncEngine | None = None
_session_maker: async_sessionmaker[AsyncSession] | None = None


def get_engine(settings: Settings | None = None) -> AsyncEngine:
    """Return a cached AsyncEngine. Safe to call from anywhere."""
    global _engine
    if _engine is None:
        cfg = settings or get_settings()
        _engine = create_async_engine(
            cfg.database_url,
            pool_size=5,
            max_overflow=5,
            pool_pre_ping=True,
            future=True,
            connect_args=_connect_args(cfg),
        )
    return _engine


def get_session_maker(settings: Settings | None = None) -> async_sessionmaker[AsyncSession]:
    """Return a cached async_sessionmaker bound to the engine."""
    global _session_maker
    if _session_maker is None:
        _session_maker = async_sessionmaker(
            get_engine(settings),
            expire_on_commit=False,
            class_=AsyncSession,
        )
    return _session_maker


async def dispose_engine() -> None:
    """Used by tests / FastAPI shutdown to drop the cached engine."""
    global _engine, _session_maker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_maker = None


def _connect_args(cfg: Settings) -> dict[str, Any]:
    """asyncpg honors `ssl="require"` to enable TLS without a custom context."""
    if cfg.pg_ssl_required:
        return {"ssl": "require"}
    return {}
