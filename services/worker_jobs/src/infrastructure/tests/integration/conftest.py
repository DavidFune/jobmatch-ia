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
TEST_QUEUE_JOBS    = os.getenv("TEST_QUEUE_JOBS_URL")
TEST_GATEWAY_JOBS    = os.getenv("TEST_QUEUE_APIGATEWAY_URL")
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


@pytest.fixture(autouse=True)
def purge_queue(sqs_client):
    """Purga a fila antes e após cada teste."""
    try:
        sqs_client.purge_queue(QueueUrl=TEST_QUEUE_JOBS)
    except Exception:
        pass
    yield
    try:
        sqs_client.purge_queue(QueueUrl=TEST_GATEWAY_JOBS)
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def publish_job_created(sqs_client, job_id: UUID, original_text: str) -> None:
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
        QueueUrl=TEST_QUEUE_JOBS,
        MessageBody=json.dumps(event),
    )


def publish_job_deleted(sqs_client, job_id: UUID) -> None:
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
        QueueUrl=TEST_QUEUE_JOBS,
        MessageBody=json.dumps(event),
    )

async def insert_job(db_session, job_id: UUID, profile_id: UUID) -> None:
    """Insere Job mínima no banco para os testes."""
    await db_session.execute(text("""
        INSERT INTO jobs (id, profile_id, company, title, original_text, status, created_at, updated_at)
        VALUES (:id, :profile_id, 'Empresa Teste', 'Cargo Teste', 'Texto da vaga', 'queued', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {"id": job_id.__str__(), "profile_id": profile_id.__str__()})
    await db_session.commit()

async def insert_profile(db_session, user_id: UUID, profile_id: UUID) -> None:
    """Insere Profile mínimo no banco para os testes."""
    await db_session.execute(text("""
        INSERT INTO profiles (id, user_id, current_text, status, created_at, updated_at)
        VALUES (:id, :user_id, 'Texto do perfil', 'queued', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {"id": profile_id.__str__(), "user_id": user_id.__str__()})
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