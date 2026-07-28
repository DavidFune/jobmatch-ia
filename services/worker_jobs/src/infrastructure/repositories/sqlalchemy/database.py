"""
Configuração do SQLAlchemy async — engine, session factory e dependency.


  Base.metadata.create_all não roda aqui
   → em produção, o schema é criado pelo init.sql no postgres
   → em testes, o schema é criado pelo init.sql no postgres-test
   → create_all automático causaria problemas em ambientes com
     migrações gerenciadas (Alembic)
"""

from __future__ import annotations

import os
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool


def _get_database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL não configurada. "
            "Defina a variável de ambiente antes de iniciar a aplicação. "
            "Exemplo: postgresql+asyncpg://user:pass@localhost:5432/jobmatch"
        )
    return url


def get_engine(url: str | None = None):
    """
    Cria o engine async do SQLAlchemy.

    Args:
        url: DATABASE_URL explícita. Se None, lê do ambiente.
             Parâmetro opcional permite injetar URL nos testes
             sem alterar variável de ambiente global.

    NullPool em testes (ENVIRONMENT=test):
        Desativa o pool de conexões — cada operação abre e fecha
        a conexão imediatamente. Necessário para SQLite in-memory
        em testes unitários e recomendado para testes de integração
        onde o banco é descartado após a suite.

    pool_pre_ping=True:
        Verifica se a conexão ainda está viva antes de usá-la.
        Evita erros silenciosos após o banco reiniciar ou a
        conexão cair por timeout.
    """
    database_url = url or _get_database_url()
    environment  = os.getenv("ENVIRONMENT", "dev")

    kwargs = {
        "pool_pre_ping": True,
        "echo": environment == "dev",  # loga SQL apenas em dev
        "pool_size":  20,
        "max_overflow":  40,
        "pool_timeout":  30,
        "pool_recycle":  3600,  # recicla conexões após 1h — evita conexões mortas
    }

    # NullPool para testes — sem pool, sem estado compartilhado entre testes
    if environment == "test":
        kwargs["poolclass"] = NullPool
        database_url = os.getenv("TEST_DATABASE_URL")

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


# ── Instâncias globais ────────────────────────────────────────────────────────
# Criadas uma única vez na inicialização do processo.
# O engine mantém o pool de conexões — não deve ser recriado por request.

_engine          = None
_session_factory = None


def _get_or_create_session_factory() -> async_sessionmaker[AsyncSession]:
    """
    Lazy initialization — cria o engine e a factory na primeira chamada.
    Evita erro se DATABASE_URL não estiver disponível no momento do import.
    """
    global _engine, _session_factory
    if _session_factory is None:
        _engine          = get_engine()
        _session_factory = get_session_factory()
    return _session_factory


# ── Base declarativa ──────────────────────────────────────────────────────────

class Base(DeclarativeBase):
    """
    Base para todos os ORM models.
    Importada pelos models para registro no metadata.
    """
    pass


# ── Dependency FastAPI ────────────────────────────────────────────────────────

async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """
    Dependency do FastAPI — injeta uma AsyncSession por request.

    Uso nos routers:
        @router.post("/jobs")
        async def create_job(session: AsyncSession = Depends(get_session)):
            ...

    Garante que:
    - A sessão é aberta no início do request
    - A sessão é fechada ao final do request (mesmo com exceção)
    - Cada request tem sua própria sessão isolada
    """
    factory = _get_or_create_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()