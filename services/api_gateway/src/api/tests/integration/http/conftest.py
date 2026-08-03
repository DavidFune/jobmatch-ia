"""
tests/integration/http/conftest.py

Fixtures para testes de integração HTTP do api-gateway.

Usa httpx.AsyncClient com ASGITransport para testar as rotas
diretamente sem subir um servidor HTTP real.

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test
"""

from __future__ import annotations

import base64
import os
import boto3
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from httpx import AsyncClient, ASGITransport
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

load_dotenv(".env.test", override=True)

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://jobmatch:jobmatch@localhost:5433/jobmatch_test",
)
TEST_SQS_ENDPOINT  = os.getenv("TEST_SQS_ENDPOINT",  "http://localhost:4566")
TEST_QUEUE_JOBS    = os.getenv("TEST_QUEUE_JOBS_URL",    "queue-jobs")
TEST_QUEUE_PROFILE = os.getenv("TEST_QUEUE_PROFILE_URL", "queue-profile")


# ── Engine ────────────────────────────────────────────────────────────────────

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
async def db_session(session_factory):
    async with session_factory() as session:
        yield session
        await session.execute(text(
            "TRUNCATE TABLE job_chunks, profile_chunks, jobs, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()


# ── HTTP Client ───────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def http_client():
    """
    Cliente HTTP que chama o app FastAPI diretamente via ASGI.
    Não precisa de servidor rodando — mais rápido e isolado.
    """
    from src.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


# ── SQS ───────────────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def sqs_client():
    return boto3.client(
        "sqs",
        endpoint_url=TEST_SQS_ENDPOINT,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )


@pytest.fixture(scope="session")
def queue_urls(sqs_client) -> dict:
    from urllib.parse import urlparse, urlunparse

    return {
        "jobs":    TEST_QUEUE_JOBS,
        "profile": TEST_QUEUE_PROFILE,
    }


@pytest.fixture(autouse=True)
def purge_queues(sqs_client, queue_urls):
    """Purga as filas antes e após cada teste."""
    for url in queue_urls.values():
        try:
            sqs_client.purge_queue(QueueUrl=url)
        except Exception:
            pass
    yield
    for url in queue_urls.values():
        try:
            sqs_client.purge_queue(QueueUrl=url)
        except Exception:
            pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def b64(text: str) -> str:
    """Encoda texto em Base64 — formato esperado pelos endpoints."""
    return base64.b64encode(text.encode()).decode()


def receive_messages(sqs_client, queue_url: str) -> list[dict]:
    response = sqs_client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=10,
        WaitTimeSeconds=2,
    )
    return response.get("Messages", [])