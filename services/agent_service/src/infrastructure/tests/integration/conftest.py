"""
Fixtures para testes de integração do worker_profile.

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test ollama-test
"""

from __future__ import annotations

import os
import uuid
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool


load_dotenv(".env", override=True)

# ── Configuração ──────────────────────────────────────────────────────────────

TEST_DATABASE_URL   = os.getenv("TEST_DATABASE_URL")


# ── Engine e session factory ──────────────────────────────────────────────────

@pytest.fixture(scope="session")
def test_engine():
    return create_async_engine(TEST_DATABASE_URL, poolclass=NullPool, echo=False)


@pytest.fixture(scope="session")
def session_factory(test_engine):
    return async_sessionmaker(
        bind=test_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autocommit=False,
        autoflush=False,
    )


@pytest_asyncio.fixture(scope="function")
async def db_session(session_factory) -> AsyncSession:
    """Sessão isolada por teste — limpa tabelas ao final."""
    async with session_factory() as session:
        yield session
        await session.execute(text(
            "TRUNCATE TABLE analyses, job_chunks, profile_chunks, "
            "jobs, chat_sessions, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()


# ── Setup helpers ─────────────────────────────────────────────────────────────

async def insert_profile(
    session:    AsyncSession,
    profile_id: uuid.UUID,
    user_id:    uuid.UUID | None = None,
) -> None:
    """
    Insere Profile mínimo para satisfazer FK de profile_chunks e jobs.
    user_id = sub do Keycloak (sem FK — referência por valor).
    """
    await session.execute(text("""
        INSERT INTO profiles (id, user_id, current_text, status, created_at, updated_at)
        VALUES (:id, :user_id, 'Texto do perfil', 'indexed', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {
        "id":      profile_id,
        "user_id": user_id or uuid.uuid4(),  # sub do Keycloak simulado
    })
    await session.commit()