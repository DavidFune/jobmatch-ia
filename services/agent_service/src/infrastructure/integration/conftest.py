"""
Fixtures para testes de integração do worker_profile.

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test ollama-test
"""

from __future__ import annotations

import json
import os
from urllib.parse import urlparse, urlunparse

import boto3
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.domain.value_objects import UUID
from src.domain.clock import utc_now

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
            "TRUNCATE TABLE chat_sessions RESTART IDENTITY CASCADE"
        ))
        await session.commit()

