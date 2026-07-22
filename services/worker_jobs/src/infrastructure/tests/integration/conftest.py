"""
Fixtures compartilhadas para testes de integração do worker_jobs.

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test ollama-test
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import boto3
import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from urllib.parse import urlparse, urlunparse

from src.domain.value_objects import UUID

load_dotenv(".env", override=True)

# ── Configuração ──────────────────────────────────────────────────────────────

TEST_DATABASE_URL  = os.getenv("TEST_DATABASE_URL")
TEST_SQS_ENDPOINT  = os.getenv("TEST_SQS_ENDPOINT")
TEST_QUEUE_JOBS    = os.getenv("TEST_QUEUE_JOBS")
OLLAMA_URL         = os.getenv("OLLAMA_URL")
EMBEDDING_MODEL    = os.getenv("LOCAL_EMBEDDING_MODEL")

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
            "TRUNCATE TABLE job_chunks, jobs RESTART IDENTITY CASCADE"
        ))
        await session.commit()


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


def _normalize_queue_url(url: str, endpoint: str) -> str:
    """Substitui o host interno do LocalStack pelo endpoint acessível do host."""
    parsed   = urlparse(url)
    external = urlparse(endpoint)
    return urlunparse(parsed._replace(scheme=external.scheme, netloc=external.netloc))


@pytest.fixture(scope="session")
def queue_url(sqs_client) -> str:
    url = sqs_client.get_queue_url(QueueName=TEST_QUEUE_JOBS)["QueueUrl"]
    return _normalize_queue_url(url, TEST_SQS_ENDPOINT)


@pytest.fixture(autouse=True)
def purge_queue(sqs_client, queue_url):
    """Purga a fila antes e após cada teste."""
    try:
        sqs_client.purge_queue(QueueUrl=queue_url)
    except Exception:
        pass
    yield
    try:
        sqs_client.purge_queue(QueueUrl=queue_url)
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def publish_job_created(sqs_client, queue_url, job_id: UUID, original_text: str) -> None:
    """Publica um evento JobCreated na fila de teste."""
    event = {
        "type": "JobCreated",
        "event_id": str(UUID.new()),
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "job_id":        str(job_id.value),
            "company":       "Empresa Teste",
            "title":         "Engenheiro Backend",
            "original_text": original_text,
        },
    }
    sqs_client.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(event),
    )


def publish_job_deleted(sqs_client, queue_url, job_id: UUID) -> None:
    """Publica um evento JobDeleted na fila de teste."""
    event = {
        "type": "JobDeleted",
        "event_id": str(UUID.new().value),
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": {
            "job_id": str(job_id.value),
        },
    }
    sqs_client.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(event),
    )

async def insert_job(db_session, job_id: UUID) -> None:
    """
    Insere uma Job mínima no banco para satisfazer a FK de job_chunks.
    Necessário antes de qualquer operação no PGVectorJobChunkRepository.
    """
    await db_session.execute(text(f"""
        INSERT INTO jobs (id, company, title, original_text, status, created_at, updated_at)
        VALUES ('{job_id.value}', 'Empresa Teste', 'Cargo Teste', 'Texto da vaga', 'queued', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {"id": str(job_id.value)})
    await db_session.commit()

JOB_TEXT = """
Responsabilidades
Desenvolver e manter APIs REST escaláveis com FastAPI e Python
Participar de decisões de arquitetura e code reviews do time

Requisitos
Python avançado com foco em backend e APIs
Experiência com AWS SQS, Lambda e API Gateway
Conhecimento sólido em SQL e PostgreSQL

Diferenciais
Experiência com LangGraph ou LangChain
Conhecimento em PGVector ou Pinecone
"""