"""
tests/integration/test_session_repository.py

Testes de integração — AgentState + SQLAlchemySessionRepository.

O que é testado:
- Persistência do AgentState no PostgreSQL
- Carregamento do estado por session_id
- Upsert — atualiza se já existe, cria se não existe
- Estado inicial correto para nova sessão
- Persistência de profile_id, job_ids, last_analysis e messages
- Isolamento entre sessões diferentes

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d postgres-test
"""

from __future__ import annotations

import pytest
import pytest_asyncio

from src.domain.value_objects import UUID
from src.domain.session import AgentState
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def repository(db_session) -> SQLAlchemySessionRepository:
    return SQLAlchemySessionRepository(db_session)


def make_state(
    session_id:    str | None      = None,
    profile_id:    str | None      = None,
    job_ids:       list[str]       | None = None,
    last_analysis: dict | None     = None,
    messages:      list[dict]      | None = None,
) -> AgentState:
    return AgentState(
        session_id=session_id or UUID.new().__str__(),
        profile_id=profile_id,
        job_ids=job_ids or [],
        last_analysis=last_analysis,
        messages=messages or [],
        intent=None,
        action_result=None,
        error=None,
    )


# ── get — sessão inexistente ──────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_returns_none_for_unknown_session(repository):
    """get() deve retornar None para session_id desconhecido."""
    result = await repository.get(UUID.new().__str__())
    assert result is None


# ── save + get — fluxo básico ─────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_returns_same_session_id(repository):
    """Estado salvo deve ser recuperado pelo mesmo session_id."""
    state = make_state()
    await repository.save(state)

    loaded = await repository.get(state["session_id"])
    assert loaded is not None
    assert loaded["session_id"] == state["session_id"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_profile_id(repository):
    """profile_id deve ser persistido e recuperado corretamente."""
    profile_id = UUID.new().__str__()
    state      = make_state(profile_id=profile_id)

    await repository.save(state)
    loaded = await repository.get(state["session_id"])

    assert loaded["profile_id"] == profile_id


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_job_ids(repository):
    """job_ids deve ser persistido como lista e recuperado corretamente."""
    job_ids = [UUID.new().__str__(), UUID.new().__str__()]
    state   = make_state(job_ids=job_ids)

    await repository.save(state)
    loaded = await repository.get(state["session_id"])

    assert loaded["job_ids"] == job_ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_messages(repository):
    """Histórico de mensagens deve ser persistido e recuperado."""
    messages = [
        {"role": "user",      "content": "quero analisar uma vaga"},
        {"role": "assistant", "content": "Claro! Me informe o job_id."},
    ]
    state = make_state(messages=messages)

    await repository.save(state)
    loaded = await repository.get(state["session_id"])

    assert loaded["messages"] == messages


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_last_analysis(repository):
    """last_analysis deve ser persistido como JSONB."""
    last_analysis = {
        "job_id":         UUID.new().__str__(),
        "score":          85.0,
        "recommendation": "prioritize",
    }
    state = make_state(last_analysis=last_analysis)

    await repository.save(state)
    loaded = await repository.get(state["session_id"])

    assert loaded["last_analysis"] == last_analysis


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_none_profile_id(repository):
    """profile_id None deve ser persistido e recuperado como None."""
    state = make_state(profile_id=None)

    await repository.save(state)
    loaded = await repository.get(state["session_id"])

    assert loaded["profile_id"] is None


# ── Upsert ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_updates_existing_session(repository):
    """Segunda chamada a save() deve atualizar o estado existente."""
    session_id = UUID.new().__str__()
    state_v1   = make_state(session_id=session_id, profile_id=None)
    await repository.save(state_v1)

    profile_id = UUID.new().__str__()
    state_v2   = make_state(session_id=session_id, profile_id=profile_id)
    await repository.save(state_v2)

    loaded = await repository.get(session_id)
    assert loaded["profile_id"] == profile_id


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_accumulates_messages(repository):
    """Mensagens acumuladas em múltiplos saves devem ser preservadas."""
    session_id = UUID.new().__str__()

    state_v1 = make_state(
        session_id=session_id,
        messages=[{"role": "user", "content": "olá"}],
    )
    await repository.save(state_v1)

    state_v2 = make_state(
        session_id=session_id,
        messages=[
            {"role": "user",      "content": "olá"},
            {"role": "assistant", "content": "olá! como posso ajudar?"},
        ],
    )
    await repository.save(state_v2)

    loaded = await repository.get(session_id)
    assert len(loaded["messages"]) == 2


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_updates_job_ids(repository):
    """job_ids deve ser atualizado corretamente no upsert."""
    session_id = UUID.new().__str__()
    job_1      = UUID.new().__str__()
    job_2      = UUID.new().__str__()

    await repository.save(make_state(session_id=session_id, job_ids=[job_1]))
    await repository.save(make_state(session_id=session_id, job_ids=[job_1, job_2]))

    loaded = await repository.get(session_id)
    assert loaded["job_ids"] == [job_1, job_2]


# ── Isolamento entre sessões ──────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_sessions_are_isolated(repository):
    """Sessões diferentes não devem interferir entre si."""
    profile_1 = UUID.new().__str__()
    profile_2 = UUID.new().__str__()

    state_1 = make_state(profile_id=profile_1)
    state_2 = make_state(profile_id=profile_2)

    await repository.save(state_1)
    await repository.save(state_2)

    loaded_1 = await repository.get(state_1["session_id"])
    loaded_2 = await repository.get(state_2["session_id"])

    assert loaded_1["profile_id"] == profile_1
    assert loaded_2["profile_id"] == profile_2
    assert loaded_1["session_id"] != loaded_2["session_id"]


# ── Estado inicial limpo ──────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_loaded_state_has_clean_transient_fields(repository):
    """
    Campos transientes (intent, action_result, error) devem ser None
    ao carregar o estado — não são persistidos entre mensagens.
    """
    state = make_state()
    await repository.save(state)

    loaded = await repository.get(state["session_id"])

    assert loaded["intent"]        is None
    assert loaded["action_result"] is None
    assert loaded["error"]         is None