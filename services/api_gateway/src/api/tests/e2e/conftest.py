"""
Fixtures para testes E2E do api-gateway.

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    worker_jobs:    PYTHONPATH=src uv run python3 src/main.py
    worker_profile: PYTHONPATH=src uv run python3 src/main.py
    api-gateway:    PYTHONPATH=src uv run uvicorn src.main:app --port 8000

Os workers consomem as filas e atualizam os status no banco.
O api-gateway consome queue-gateway via SQSConsumer no lifespan.
"""

from __future__ import annotations

import asyncio
import base64
import os

import boto3
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy import text

load_dotenv(".env", override=True)

TEST_DATABASE_URL  = os.getenv("TEST_DATABASE_URL")
TEST_SQS_ENDPOINT  = os.getenv("TEST_SQS_ENDPOINT")
TEST_QUEUE_JOBS    = os.getenv("TEST_QUEUE_JOBS_URL")
TEST_QUEUE_PROFILE = os.getenv("TEST_QUEUE_PROFILE_URL")
TEST_QUEUE_GATEWAY = os.getenv("TEST_QUEUE_APIGATEWAY_URL")
API_GATEWAY_URL    = os.getenv("API_GATEWAY_URL", "http://localhost:8000")

# Tempo máximo para indexação (workers + Ollama)
INDEXING_TIMEOUT   = int(os.getenv("E2E_INDEXING_TIMEOUT", "120"))
POLLING_INTERVAL   = 2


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


@pytest_asyncio.fixture(scope="function", autouse=True)
async def clean_database(session_factory):
    """Limpa o banco antes e após cada teste E2E."""
    # Limpa antes — garante estado limpo mesmo se teste anterior falhou
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE job_chunks, profile_chunks, jobs, profiles "
            "RESTART IDENTITY CASCADE"
        ))
        await session.commit()

    yield

    # Limpa após
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE job_chunks, profile_chunks, jobs, profiles "
            "RESTART IDENTITY CASCADE"
        ))
        await session.commit()

# ── HTTP Client ───────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def http_client():
    """Cliente HTTP apontando para o api-gateway real rodando na porta 8000."""
    async with AsyncClient(base_url=API_GATEWAY_URL) as client:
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
def queue_urls() -> dict:
    return {
        "jobs":    TEST_QUEUE_JOBS,
        "profile": TEST_QUEUE_PROFILE,
        "gateway": TEST_QUEUE_GATEWAY,
    }


@pytest.fixture(autouse=True)
def purge_queues(sqs_client, queue_urls):
    """Purga todas as filas antes e após cada teste."""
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
    return base64.b64encode(text.encode()).decode()


async def wait_until_status(
    http_client: AsyncClient,
    resource: str,
    resource_id: str | None,
    expected_status: str,
    timeout: int = INDEXING_TIMEOUT,
) -> None:
    """
    Aguarda até que o recurso (profile ou job) atinja o status esperado.
    Faz polling via HTTP no api-gateway a cada POLLING_INTERVAL segundos.

    Args:
        resource:        "profile" ou "job"
        resource_id:     ID da job (None para profile)
        expected_status: "indexed" | "error"
        timeout:         segundos máximos de espera
    """
    start = asyncio.get_event_loop().time()

    while True:
        elapsed = asyncio.get_event_loop().time() - start
        if elapsed > timeout:
            raise TimeoutError(
                f"{resource} não atingiu status '{expected_status}' em {timeout}s. "
                f"Verifique se os workers e o worker-gateway estão rodando."
            )

        if resource == "profile":
            response = await http_client.get("/profile")
            if response.status_code == 200:
                if response.json().get("status") == expected_status:
                    return
        elif resource == "job":
            response = await http_client.get(f"/jobs/{resource_id}/status")
            if response.status_code == 200:
                if response.json().get("status") == expected_status:
                    return

        await asyncio.sleep(POLLING_INTERVAL)