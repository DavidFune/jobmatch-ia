"""
Fixtures para testes E2E do api-gateway.

Auth em dev: JWT gerado localmente com sub e email — sem Keycloak.
O api-gateway em ENVIRONMENT=dev decodifica sem validar assinatura.

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    worker_jobs:    PYTHONPATH=src uv run python3 src/main.py
    worker_profile: PYTHONPATH=src uv run python3 src/main.py
    api-gateway:    ENVIRONMENT=dev PYTHONPATH=src uv run uvicorn src.main:app --port 8000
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
from jose import jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from src.domain.user import UserId
load_dotenv(".env", override=True)

TEST_DATABASE_URL  = os.getenv("TEST_DATABASE_URL")
TEST_SQS_ENDPOINT  = os.getenv("TEST_SQS_ENDPOINT")
TEST_QUEUE_JOBS    = os.getenv("TEST_QUEUE_JOBS_URL")
TEST_QUEUE_PROFILE = os.getenv("TEST_QUEUE_PROFILE_URL")
TEST_QUEUE_GATEWAY = os.getenv("TEST_QUEUE_GATEWAY_URL")
API_GATEWAY_URL    = os.getenv("API_GATEWAY_URL")

INDEXING_TIMEOUT = int(os.getenv("E2E_INDEXING_TIMEOUT", "120"))
POLLING_INTERVAL = 2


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
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE job_chunks, profile_chunks, jobs, "
            "chat_sessions, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()
    yield
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE job_chunks, profile_chunks, jobs, "
            "chat_sessions, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()


# ── Auth ──────────────────────────────────────────────────────────────────────

def make_jwt(user_id: str | None = None, email: str = "test@jobmatch.ai") -> str:
    """
    Gera um JWT simples para testes em dev.
    O api-gateway em ENVIRONMENT=dev decodifica sem validar assinatura.
    """
    return jwt.encode(
        {
            "sub":   user_id or UserId.new().__str__(),
            "email": email,
        },
        key="dev-secret",
        algorithm="HS256",
    )


@pytest.fixture
def test_user_id() -> str:
    """UUID fixo por teste — garante isolamento entre usuários."""
    return UserId.new().__str__()


@pytest.fixture
def auth_token(test_user_id: str) -> str:
    """JWT do usuário de teste."""
    return make_jwt(user_id=test_user_id)


@pytest_asyncio.fixture
async def http_client(auth_token: str):
    """
    Cliente HTTP autenticado apontando para o api-gateway real.
    Todas as requisições incluem o JWT no header Authorization.
    """
    async with AsyncClient(
        base_url=API_GATEWAY_URL,
        headers={"Authorization": f"Bearer {auth_token}"},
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
    Aguarda até que o recurso atinja o status esperado via polling HTTP.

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