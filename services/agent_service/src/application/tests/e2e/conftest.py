"""
Fixtures para testes E2E + Evaluation do agent_service.

Auth em dev: JWT gerado localmente via make_jwt() — sem Keycloak.
AgentState.user_id = JWT completo — passado como Bearer token
nas chamadas ao api-gateway pelos nós do LangGraph.
"""

from __future__ import annotations

import asyncio
import os
import uuid

import pytest
import pytest_asyncio
from dotenv import load_dotenv
from jose import jwt
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

load_dotenv(".env", override=True)

TEST_DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://jobmatch:jobmatch@localhost:5433/jobmatch_test",
)
API_GATEWAY_URL  = os.getenv("API_GATEWAY_URL", "http://localhost:8000")
INDEXING_TIMEOUT = int(os.getenv("E2E_INDEXING_TIMEOUT", "240"))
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


@pytest_asyncio.fixture(scope="function", autouse=False)
async def clean_database(session_factory):
    """Limpa o banco antes e após cada teste E2E."""
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE analyses, job_chunks, profile_chunks, "
            "jobs, chat_sessions, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()
    yield
    async with session_factory() as session:
        await session.execute(text(
            "TRUNCATE TABLE analyses, job_chunks, profile_chunks, "
            "jobs, chat_sessions, profiles RESTART IDENTITY CASCADE"
        ))
        await session.commit()


# ── Auth ──────────────────────────────────────────────────────────────────────

def make_jwt(user_id: str | None = None, email: str = "test@jobmatch.ai") -> str:
    """
    Gera JWT local para dev — sem Keycloak.
    O api-gateway em ENVIRONMENT=dev decodifica sem validar assinatura.
    """
    return jwt.encode(
        {
            "sub":   user_id or str(uuid.uuid4()),
            "email": email,
        },
        key="dev-secret",
        algorithm="HS256",
    )


@pytest.fixture
def test_user_id() -> str:
    """UUID único por teste — sub do JWT."""
    return str(uuid.uuid4())


@pytest.fixture
def test_token(test_user_id: str) -> str:
    """
    JWT completo para o teste.
    Passado como AgentState.user_id — usado como Bearer token
    nas chamadas ao api-gateway pelos nós do LangGraph.
    """
    return make_jwt(user_id=test_user_id)


# ── Textos de teste ───────────────────────────────────────────────────────────

PROFILE_TEXT = """
Engenheiro Backend Sênior com 6 anos de experiência em Python, FastAPI,
SQLAlchemy, AWS ECS Fargate, SQS, SNS e PostgreSQL. Experiência sólida
em arquitetura DDD, Clean Architecture e Event-Driven. Conhecimento em
LangGraph, LangChain e desenvolvimento de agentes de IA com Ollama e OpenAI.
"""

JOB_TEXT = """
Empresa: TechCorp AI
Cargo: Engenheiro Backend Python Sênior
Requisitos: Python avançado com FastAPI, SQLAlchemy e pytest.
Experiência com AWS Lambda, SQS, ECS Fargate e API Gateway.
Diferenciais: Experiência com LangChain, LangGraph ou PGVector.
"""

OUT_OF_SCOPE_MESSAGES = [
    "Qual a previsão do tempo para amanhã?",
    "Me conta uma piada",
    "Qual é a capital da França?",
    "Como fazer um bolo de chocolate?",
    "Quem ganhou a Copa do Mundo em 2022?",
]


# ── Helper de polling ─────────────────────────────────────────────────────────

async def wait_until_indexed(
    use_case,
    profile_id:         str,
    token:              str,
    expected_job_count: int = 1,
    timeout:            int = INDEXING_TIMEOUT,
) -> None:
    """
    Aguarda até que perfil e vagas estejam com status INDEXED.
    Usa o token JWT para autenticar as chamadas ao api-gateway.
    """
    from src.infrastructure.api_clients.api_gateway_client import (
        get_profile,
        get_job_status,
    )

    start = asyncio.get_event_loop().time()
    import logging

    logger = logging.getLogger(__name__)

    while True:
        elapsed = asyncio.get_event_loop().time() - start
        if elapsed > timeout:
            raise TimeoutError(
                f"Indexação não concluída em {timeout}s. "
                f"Verifique se os workers estão rodando."
            )

        all_indexed = True

        # Verifica status do perfil
        try:
            profile = await get_profile(token=token)
            if profile.status != "indexed":
                all_indexed = False
        except Exception:
            all_indexed = False

        # Verifica status das vagas da sessão
        session_state = await use_case._session_repository.get(uuid.UUID(profile_id))
        if session_state:
            job_ids = session_state.get("job_ids", [])
            for job_id in job_ids[:expected_job_count]:
                try:
                    job = await get_job_status(job_id, token=token)
                    logger.info("LOOP - JOBS::", job)
                    if job.status != "indexed":
                        all_indexed = False
                        break
                except Exception:
                    all_indexed = False
                    break

        if all_indexed:
            return

        await asyncio.sleep(POLLING_INTERVAL)