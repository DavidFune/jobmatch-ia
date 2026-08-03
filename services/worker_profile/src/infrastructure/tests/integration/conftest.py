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

TEST_DATABASE_URL      = os.getenv("TEST_DATABASE_URL")
TEST_SQS_ENDPOINT      = os.getenv("TEST_SQS_ENDPOINT")
TEST_QUEUE_PROFILE     = os.getenv("TEST_QUEUE_PROFILE_URL")
TEST_QUEUE_APIGATEWAY  = os.getenv("TEST_QUEUE_APIGATEWAY_URL")
OLLAMA_URL             = os.getenv("OLLAMA_URL")
EMBEDDING_MODEL        = os.getenv("EMBEDDING_MODEL")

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
            "TRUNCATE TABLE profile_chunks RESTART IDENTITY CASCADE"
        ))
        await session.execute(text(
            "TRUNCATE TABLE profiles RESTART IDENTITY CASCADE"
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
def queue_urls() -> dict:
    return {
        "profile": TEST_QUEUE_PROFILE,
        "gateway": TEST_QUEUE_APIGATEWAY
    }



@pytest.fixture(autouse=True)
def purge_queue(sqs_client, queue_urls):
    """Purga a fila antes e após cada teste."""
    try:
        sqs_client.purge_queue(QueueUrl=queue_urls["profile"])
    except Exception:
        pass
    yield
    try:
        sqs_client.purge_queue(QueueUrl=queue_urls["gateway"])
    except Exception:
        pass


# ── Helpers ───────────────────────────────────────────────────────────────────

def publish_profile_updated(
    sqs_client,
    queue_url: str,
    profile_id: UUID,
    profile_text: str,
) -> None:
    """Publica um evento ProfileUpdated na fila de teste."""
    event = {
        "type":        "ProfileUpdated",
        "event_id":    str(UUID.new().value),
        "occurred_at": utc_now().isoformat(),
        "payload": {
            "profile_id":   str(profile_id.value),
            "profile_text": profile_text,
        },
    }
    sqs_client.send_message(
        QueueUrl=queue_url,
        MessageBody=json.dumps(event),
    )

async def insert_profile(db_session, profile_id: UUID) -> None:

    await db_session.execute(text("""
    INSERT INTO profiles(id, current_text, status, created_at, updated_at)
    VALUES(:id, :current_text, :status, NOW(), NOW())
    ON CONFLICT (id) DO NOTHING
    """), {
        "id": profile_id.value,
        "current_text": "Perfil a ser Atualzado",
        "status": "queued"
    })


PROFILE_TEXT = """
Experiência Profissional
Engenheiro Backend Sênior na JC2Sec por dois anos desenvolvendo SaaS de cibersegurança
com Python, FastAPI, SQLAlchemy, ECS Fargate, SQS e CloudFormation.

Habilidades Técnicas
Python avançado com FastAPI, SQLAlchemy, pytest e arquitetura DDD e Clean Architecture
AWS ECS Fargate, SQS, SNS, CloudFormation, RDS e observabilidade com Datadog

Conquistas
Elevei cobertura de testes de 17% para 75% no projeto Cérebro da Lu na Magalu
Migrei sistema de monitoramento de OpenTelemetry para Datadog com zero downtime

Formação
B.Sc. em Sistemas de Informação — UFOP 2019
MBA em Arquitetura Full Cycle — Faculdade Full Cycle 2025 a 2027
"""