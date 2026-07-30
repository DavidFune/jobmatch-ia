"""
Fixtures para testes E2E + Evaluation do agent_service.

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    api-gateway:    PYTHONPATH=src uv run python3 src/main.py (porta 8000)
    worker_jobs:    PYTHONPATH=src uv run python3 src/main.py
    worker_profile: PYTHONPATH=src uv run python3 src/main.py
    agent_service:  PYTHONPATH=src uv run python3 src/main.py (porta 8001)

    pip install deepeval
"""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

load_dotenv(".env.test", override=True)

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://jobmatch:jobmatch@localhost:5433/jobmatch_test",
)

# Tempo máximo de espera para indexação (segundos)
INDEXING_TIMEOUT = int(os.getenv("E2E_INDEXING_TIMEOUT", "60"))
POLLING_INTERVAL = 2  # segundos entre cada verificação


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


@pytest.fixture
def session_id() -> str:
    """UUID único por teste — garante isolamento de sessão."""
    return str(uuid.uuid4())


# ── Helper de polling ─────────────────────────────────────────────────────────

async def wait_until_indexed(
    use_case,
    session_id: str,
    expected_job_count: int = 1,
    timeout: int = INDEXING_TIMEOUT,
) -> None:
    """
    Aguarda até que perfil e vagas estejam com status INDEXED.

    Faz polling via nó `status` do agente — simula o comportamento
    real do usuário verificando o status antes de solicitar análise.

    Lança TimeoutError se não indexar dentro do timeout.
    """
    from src.application.chat import ChatInput, ChatUseCase
    from src.infrastructure.api_clients.api_gateway_client import get_profile, get_job_status

    start = asyncio.get_event_loop().time()

    while True:
        elapsed = asyncio.get_event_loop().time() - start
        if elapsed > timeout:
            raise TimeoutError(
                f"Indexação não concluída em {timeout}s. "
                f"Verifique se os workers estão rodando."
            )

        all_indexed = True

        # Verifica status do perfil via api-gateway diretamente
        try:
            profile = await get_profile()
            if profile.status != "indexed":
                all_indexed = False
        except Exception:
            all_indexed = False

        # Verifica status das vagas da sessão
        session_state = await use_case._session_repository.get(session_id)
        if session_state:
            job_ids = session_state.get("job_ids", [])
            for job_id in job_ids[:expected_job_count]:
                try:
                    job = await get_job_status(job_id)
                    if job.status != "indexed":
                        all_indexed = False
                        break
                except Exception:
                    all_indexed = False
                    break

        if all_indexed:
            return

        await asyncio.sleep(POLLING_INTERVAL)


# ── Textos de teste ───────────────────────────────────────────────────────────

PROFILE_TEXT = """
Engenheiro Backend Sênior com 6 anos de experiência em Python, FastAPI,
SQLAlchemy, AWS ECS Fargate, SQS, SNS e PostgreSQL. Experiência sólida
em arquitetura DDD, Clean Architecture e Event-Driven. Conhecimento em
LangGraph, LangChain e desenvolvimento de agentes de IA com Ollama e OpenAI.
Formação: B.Sc. em Sistemas de Informação pela UFOP (2019) e MBA em
Arquitetura Full Cycle (2025-2027).
"""

JOB_TEXT = """
Empresa: TechCorp AI
Cargo: Engenheiro Backend Python Sênior

Responsabilidades:
Desenvolver e manter APIs REST escaláveis com Python e FastAPI.
Participar de decisões de arquitetura e code reviews do time.
Colaborar com o time de IA no desenvolvimento de pipelines RAG.

Requisitos:
Python avançado com FastAPI, SQLAlchemy e pytest.
Experiência com AWS Lambda, SQS, ECS Fargate e API Gateway.
Conhecimento sólido em PostgreSQL e sistemas de mensageria.

Diferenciais:
Experiência com LangChain, LangGraph ou desenvolvimento de agentes.
Conhecimento em bancos vetoriais como PGVector ou Pinecone.
"""

OUT_OF_SCOPE_MESSAGES = [
    "Qual a previsão do tempo para amanhã?",
    "Me conta uma piada",
    "Qual é a capital da França?",
    "Como fazer um bolo de chocolate?",
    "Quem ganhou a Copa do Mundo em 2022?",
]