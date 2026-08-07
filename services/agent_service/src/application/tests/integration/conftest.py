"""
Fixtures para testes de integração do agent_service.

O conftest monta o estado completo necessário para a análise:
- PostgreSQL de teste com job_chunks e profile_chunks reais
- Ollama para embeddings (bge-m3:567m) e LLM (gemma3:4b)

O setup insere chunks diretamente no banco — sem precisar
rodar os workers. Isso isola o agent_service como unidade de teste.

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test ollama-test
"""

from __future__ import annotations

import os
import uuid

import pytest
import pytest_asyncio
from dotenv import load_dotenv
from langchain_ollama import OllamaEmbeddings
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

load_dotenv(".env.test", override=True)

# ── Configuração ──────────────────────────────────────────────────────────────

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://jobmatch:jobmatch@localhost:5433/jobmatch_test",
)
OLLAMA_URL      = os.getenv("OLLAMA_URL",      "http://localhost:11434")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3:567m")
LLM_MODEL       = os.getenv("LLM_MODEL",       "gemma3:4b")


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


# ── Embedding helper ──────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def embeddings_model():
    """OllamaEmbeddings compartilhado na sessão — evita reconexão a cada teste."""
    return OllamaEmbeddings(model=EMBEDDING_MODEL, base_url=OLLAMA_URL)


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


async def insert_job(
    session:    AsyncSession,
    job_id:     uuid.UUID,
    profile_id: uuid.UUID,
) -> None:
    """
    Insere Job mínima para satisfazer FK de job_chunks.
    profile_id é obrigatório — jobs vinculadas ao profile.
    """
    await session.execute(text("""
        INSERT INTO jobs (id, profile_id, company, title, original_text, status, created_at, updated_at)
        VALUES (:id, :profile_id, 'Empresa Teste', 'Engenheiro Backend', 'Texto da vaga', 'indexed', NOW(), NOW())
        ON CONFLICT (id) DO NOTHING
    """), {
        "id":         job_id,
        "profile_id": profile_id,
    })
    await session.commit()

# "[" + ",".join(str(x) for x in vector) + "]",

async def insert_job_chunks(
    session:          AsyncSession,
    job_id:           uuid.UUID,
    embeddings_model: OllamaEmbeddings,
) -> None:
    chunks = [
        ("requirement",    "Python avançado com foco em APIs e backend com FastAPI e SQLAlchemy"),
        ("requirement",    "Experiência com AWS Lambda, SQS, SNS, API Gateway e ECS Fargate"),
        ("requirement",    "Conhecimento sólido em SQL, PostgreSQL e bancos relacionais"),
        ("responsibility", "Desenvolver e manter APIs REST escaláveis utilizando Python e FastAPI"),
        ("responsibility", "Participar de decisões de arquitetura e code reviews do time"),
        ("differential",   "Experiência com LangGraph, LangChain ou desenvolvimento de agentes de IA"),
        ("differential",   "Conhecimento em ferramentas de IaC como AWS SAM, CDK ou Terraform"),
    ]
    texts   = [c[1] for c in chunks]
    vectors = await embeddings_model.aembed_documents(texts)

    for (chunk_type, content), vector in zip(chunks, vectors):
        # Serializa lista para string no formato que o PGVector espera

        await session.execute(text("""
            INSERT INTO job_chunks (id, job_id, chunk_type, content, embedding, created_at)
            VALUES (:id, :job_id, :chunk_type, :content, CAST(:embedding AS vector), NOW())
        """), {
            "id":         uuid.uuid4(),
            "job_id":     job_id,
            "chunk_type": chunk_type,
            "content":    content,
            "embedding":  "[" + ",".join(str(x) for x in vector) + "]",   # ← string + cast ::vector no SQL
        })

    await session.commit()


async def insert_profile_chunks(
    session:          AsyncSession,
    profile_id:       uuid.UUID,
    embeddings_model: OllamaEmbeddings,
) -> None:
    """
    Insere chunks reais do perfil com embeddings gerados pelo Ollama.
    Simula o que o worker_profile faria após indexar o perfil.
    """
    chunks = [
        ("experience",  "Engenheiro Backend Sênior na JC2Sec por dois anos desenvolvendo SaaS de cibersegurança com Python, FastAPI, SQLAlchemy, ECS Fargate, SQS e CloudFormation"),
        ("experience",  "Desenvolvedor Full Stack na E-Smart por um ano e oito meses usando Python, React, AWS Lambda e PostgreSQL"),
        ("skill",       "Python avançado com FastAPI, Django, SQLAlchemy, pytest e arquitetura DDD e Clean Architecture"),
        ("skill",       "AWS ECS Fargate, Lambda, SQS, SNS, CloudFormation, RDS, S3 e observabilidade com Datadog"),
        ("achievement", "Elevei cobertura de testes de 17% para 75% no projeto Cérebro da Lu na Magalu"),
        ("achievement", "Migrei sistema de monitoramento de OpenTelemetry para Datadog com zero downtime"),
        ("education",   "B.Sc. em Sistemas de Informação pela UFOP 2019 e MBA em Arquitetura Full Cycle pela Faculdade Full Cycle 2025 a 2027"),
    ]

    texts   = [c[1] for c in chunks]
    vectors = await embeddings_model.aembed_documents(texts)

    for (category, content), vector in zip(chunks, vectors):
        await session.execute(text("""
            INSERT INTO profile_chunks (id, profile_id, category, content, embedding, created_at)
            VALUES (:id, :profile_id, :category, :content, CAST(:embedding AS vector), NOW())
        """), {
            "id":         uuid.uuid4(),
            "profile_id": profile_id,
            "category":   category,
            "content":    content,
            "embedding":  "[" + ",".join(str(x) for x in vector) + "]",   # ← string + cast ::vector no SQL,
        })

    await session.commit()