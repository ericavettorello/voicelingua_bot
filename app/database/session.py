"""Async SQLAlchemy engine and session factory."""

from __future__ import annotations

import logging

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.database.models import Base

logger = logging.getLogger(__name__)

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the initialized session factory."""
    if _session_factory is None:
        raise RuntimeError("Database is not initialized. Call init_database() first.")
    return _session_factory


async def init_database(database_url: str) -> None:
    """Create the engine, session factory, and database tables."""
    global _engine, _session_factory
    dialect = database_url.split(":", 1)[0]
    logger.info("sqlite_init_start dialect=%s", dialect)
    try:
        _engine = create_async_engine(database_url, echo=False)
        _session_factory = async_sessionmaker(_engine, expire_on_commit=False)

        async with _engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    except Exception:
        logger.critical("sqlite_init_failed dialect=%s", dialect, exc_info=True)
        raise
    logger.info("sqlite_init_done dialect=%s", dialect)


async def close_database() -> None:
    """Dispose of the engine and reset module state."""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        logger.debug("sqlite_engine_disposed")
    _engine = None
    _session_factory = None
