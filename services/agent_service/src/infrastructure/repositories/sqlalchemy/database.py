"""
Configuração do SQLAlchemy async — idêntico ao api-gateway e workers.
"""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool


def _get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL não configurada.")
    return url


def get_engine(url: str | None = None):
    database_url = url or _get_database_url()
    environment  = os.getenv("ENVIRONMENT", "dev")

    kwargs = {
        "pool_pre_ping": True,
        "echo": environment == "dev",
        "pool_size":  20,
        "max_overflow":  40,
        "pool_timeout":  30,
        "pool_recycle":  3600,  # recicla conexões após 1h — evita conexões mortas
    }

    if environment == "test":
        kwargs["poolclass"] = NullPool

    return create_async_engine(database_url, **kwargs)


def get_session_factory(url: str | None = None) -> async_sessionmaker[AsyncSession]:
    engine = get_engine(url)
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )


_session_factory = None


def _get_or_create_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = get_session_factory()
    return _session_factory


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency do FastAPI — injeta AsyncSession por request."""
    factory = _get_or_create_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()