"""
Fixtures para testes de integração do api-gateway.

Pré-requisito: ambiente de teste rodando via:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d

O que este conftest configura:
- Sessão async conectada ao PostgreSQL de teste (porta 5433)
- Cliente SQS apontando para LocalStack de teste (porta 4567)
- Limpeza do banco e das filas entre cada teste
- Injeção das dependências reais nos use cases
"""

from __future__ import annotations
from dotenv import load_dotenv
load_dotenv()
import json
import os

import boto3
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlalchemy import text

from src.domain.user import UserId
from src.domain.job import JobId
from src.domain.profile import ProfileId
from src._common.domain.value_objects import UUID
from src._common.domain.clock import utc_now
# ── Configuração do ambiente de teste ─────────────────────────────────────────

# Banco isolado de teste — porta 5433, banco jobmatch_test
TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://jobmatch:jobmatch@localhost:5433/jobmatch_test",
)

# LocalStack de teste — porta 4567
TEST_SQS_ENDPOINT = os.getenv("TEST_SQS_ENDPOINT", "http://localhost:4567")
TEST_QUEUE_JOBS   = os.getenv("TEST_QUEUE_JOBS_URL",    "queue-jobs-test")
TEST_QUEUE_PROFILE = os.getenv("TEST_QUEUE_PROFILE_URL", "queue-profile-test")
TEST_QUEUE_GATEWAY   = os.getenv("TEST_QUEUE_APIGATEWAY_URL",    "queue-gateway-test")


# ── Engine e session factory ──────────────────────────────────────────────────

@pytest.fixture(scope="session")
def test_engine():
    """
    Engine criado uma vez por sessão de testes.
    NullPool — sem pool de conexões, cada operação abre e fecha.
    Garante isolamento total entre testes.
    """
    return create_async_engine(
        TEST_DATABASE_URL,
        poolclass=NullPool,
        echo=False,
    )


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
    """
    Sessão async por função de teste.
    Limpa todas as tabelas após cada teste — estado sempre limpo.
    """
    async with session_factory() as session:
        yield session
        # Cleanup após o teste — ordem importa por causa das FKs
        await session.execute(__import__("sqlalchemy", fromlist=["text"]).text(
            "TRUNCATE TABLE analyses, job_chunks, profile_chunks, jobs, profiles, users "
            "RESTART IDENTITY CASCADE"
        ))
        await session.commit()


# ── Cliente SQS ───────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def sqs_client():
    """
    Cliente SQS apontando para LocalStack de teste.
    Criado uma vez por sessão.
    """
    return boto3.client(
        "sqs",
        endpoint_url=TEST_SQS_ENDPOINT,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )

@pytest.fixture(scope="session")
def queue_urls() -> dict[str, str]:
    """
    Resolve e cacheia as URLs das filas de teste.
    """
    return {
        "jobs": TEST_QUEUE_JOBS,
        "profile": TEST_QUEUE_PROFILE,
        "gateway": TEST_QUEUE_GATEWAY
    }


@pytest.fixture(autouse=True)
def purge_queues(sqs_client, queue_urls):
    """
    Purga as filas de teste antes de cada teste.
    Garante que mensagens de testes anteriores não interferem.
    autouse=True — aplicado automaticamente em todos os testes de integração.
    """
    yield
    # Purga após o teste
    for url in queue_urls.values():
        try:
            sqs_client.purge_queue(QueueUrl=url)
        except Exception:
            pass  # ignora se a fila já está vazia


# ── Helpers de asserção SQS ───────────────────────────────────────────────────

def receive_messages(sqs_client, queue_url: str, max_messages: int = 1) -> list[dict]:
    """
    Recebe e deserializa mensagens de uma fila SQS.
    Usado nos testes para verificar o que foi publicado.
    """
    response = sqs_client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=max_messages,
        WaitTimeSeconds=3,  # long polling curto para testes
    )
    messages = response.get("Messages", [])
    return [json.loads(msg["Body"]) for msg in messages]

# ── Helpers ───────────────────────────────────────────────────────────────────
from dataclasses import dataclass

@dataclass()
class UserInput:
    id: str
    email: str
    email_verified: bool
    password_hash: str

def make_user(email: str = None) -> UserInput:
    return UserInput(
        id=UserId.new().__str__(),
        email="usertest@jobmatch.ia" if email == None else email,
        email_verified= True,
        password_hash="5c778ed66a79ba86ec18ebc4a19c5f8acebc56c2ddbad10bd81bbd044b34d0aa",
    )

async def insert_user(db_session, user: UserInput) -> None:
    """Insere User mínima no banco para os testes."""
    await db_session.execute(text("""
        INSERT INTO users (id, email, email_verified, password_hash, created_at, updated_at)
        VALUES (:id, :email, :email_verified, :password_hash, NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {
        "id": user.id, 
        "email": user.email, 
        "email_verified": user.email_verified, 
        "password_hash": user.password_hash
    })
    await db_session.commit()

async def insert_job(db_session, job_id: JobId, profile_id: ProfileId) -> None:
    """Insere Job mínima no banco para os testes."""
    await db_session.execute(text("""
        INSERT INTO jobs (id, profile_id, company, title, original_text, status, created_at, updated_at)
        VALUES (:id, :profile_id, 'Empresa Teste', 'Cargo Teste', 'Texto da vaga', 'queued', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {"id": job_id.__str__(), "profile_id": profile_id.__str__()})
    await db_session.commit()


async def insert_profile(db_session, user_id: UserId, profile_id: ProfileId) -> None:
    """Insere Profile mínimo no banco para os testes."""
    await db_session.execute(text("""
        INSERT INTO profiles (id, user_id, current_text, status, created_at, updated_at)
        VALUES (:id, :user_id, 'Texto do perfil', 'queued', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {"id": profile_id.__str__(), "user_id": user_id.__str__()})
    await db_session.commit()


def publish_job_indexed(sqs_client, queue_url: str, job_id: JobId, total_chunks: int = 10) -> None:
    """Publica evento JobIndexed na fila."""
    event = {
        "type":        "JobIndexed",
        "event_id":    str(UUID.new()),
        "occurred_at": utc_now().isoformat(),
        "payload": {
            "job_id":       job_id.__str__(),
            "total_chunks": total_chunks,
        },
    }
    sqs_client.send_message(QueueUrl=queue_url, MessageBody=json.dumps(event))


def publish_profile_indexed(sqs_client, queue_url: str, profile_id: ProfileId, total_chunks: int = 8) -> None:
    """Publica evento ProfileIndexed na fila."""
    event = {
        "type":        "ProfileIndexed",
        "event_id":    UUID.new().__str__(),
        "occurred_at": utc_now().isoformat(),
        "payload": {
            "profile_id":   profile_id.__str__(),
            "total_chunks": total_chunks,
        },
    }
    sqs_client.send_message(QueueUrl=queue_url, MessageBody=json.dumps(event))