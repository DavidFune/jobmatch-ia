"""
Testes de integração — AgentState + SQLAlchemySessionRepository.

O que é testado:
- Persistência do AgentState no PostgreSQL
- Carregamento do estado por profile_id (chave da sessão)
- Upsert — atualiza se já existe, cria se não existe
- Persistência de job_ids, last_analysis e messages
- Isolamento entre sessões de profiles diferentes
- Campos transientes (intent, action_result, error) não persistem

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d postgres-test
"""

from __future__ import annotations

import uuid

import pytest
import pytest_asyncio

from src.domain.session import AgentState
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)
from src.infrastructure.tests.integration.conftest import insert_profile


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def repository(db_session) -> SQLAlchemySessionRepository:
    return SQLAlchemySessionRepository(db_session)


async def make_state_with_profile(
    db_session,
    profile_id:    uuid.UUID | None = None,
    job_ids:       list[str]        | None = None,
    last_analysis: dict | None      = None,
    messages:      list[dict]       | None = None,
) -> AgentState:
    """
    Cria AgentState com profile inserido no banco.
    profile_id é a chave da sessão — precisa existir em profiles.
    """
    pid = profile_id or uuid.uuid4()
    await insert_profile(db_session, pid)

    return AgentState(
        profile_id=str(pid),
        user_id=str(uuid.uuid4()),   # sub do JWT — não persiste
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
async def test_get_returns_none_for_unknown_profile_id(repository):
    """get() deve retornar None para profile_id sem sessão cadastrada."""
    result = await repository.get(uuid.uuid4())
    assert result is None


# ── save + get — fluxo básico ─────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_returns_same_profile_id(repository, db_session):
    """Estado salvo deve ser recuperado pelo mesmo profile_id."""
    state = await make_state_with_profile(db_session)
    await repository.save(state)

    loaded = await repository.get(uuid.UUID(state["profile_id"]))
    assert loaded is not None
    assert loaded["profile_id"] == state["profile_id"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_job_ids(repository, db_session):
    """job_ids deve ser persistido como lista e recuperado corretamente."""
    job_ids = [str(uuid.uuid4()), str(uuid.uuid4())]
    state   = await make_state_with_profile(db_session, job_ids=job_ids)

    await repository.save(state)
    loaded = await repository.get(uuid.UUID(state["profile_id"]))

    assert loaded["job_ids"] == job_ids


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_messages(repository, db_session):
    """Histórico de mensagens deve ser persistido e recuperado."""
    messages = [
        {"role": "user",      "content": "quero analisar uma vaga"},
        {"role": "assistant", "content": "Claro! Me informe o job_id."},
    ]
    state = await make_state_with_profile(db_session, messages=messages)

    await repository.save(state)
    loaded = await repository.get(uuid.UUID(state["profile_id"]))

    assert loaded["messages"] == messages


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_and_get_persists_last_analysis(repository, db_session):
    """last_analysis deve ser persistido como JSONB."""
    last_analysis = {
        "job_id":         str(uuid.uuid4()),
        "score":          85.0,
        "recommendation": "prioritize",
    }
    state = await make_state_with_profile(db_session, last_analysis=last_analysis)

    await repository.save(state)
    loaded = await repository.get(uuid.UUID(state["profile_id"]))

    assert loaded["last_analysis"] == last_analysis


# ── user_id não persiste ──────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_user_id_not_persisted(repository, db_session):
    """
    user_id vem do JWT a cada request — não é persistido no banco.
    Ao carregar o estado, user_id deve ser None.
    """
    state = await make_state_with_profile(db_session)
    assert state["user_id"] is not None  # tem user_id antes de salvar

    await repository.save(state)
    loaded = await repository.get(uuid.UUID(state["profile_id"]))

    assert loaded["user_id"] is None  # não persiste


# ── Upsert ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_updates_existing_session(repository, db_session):
    """Segunda chamada a save() deve atualizar o estado existente."""
    profile_id = uuid.uuid4()
    state_v1   = await make_state_with_profile(db_session, profile_id=profile_id)
    await repository.save(state_v1)

    state_v2 = {
        **state_v1,
        "job_ids": [str(uuid.uuid4())],
    }
    await repository.save(state_v2)

    loaded = await repository.get(profile_id)
    assert loaded["job_ids"] == state_v2["job_ids"]


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_accumulates_messages(repository, db_session):
    """Mensagens acumuladas em múltiplos saves devem ser preservadas."""
    profile_id = uuid.uuid4()

    state_v1 = await make_state_with_profile(
        db_session,
        profile_id=profile_id,
        messages=[{"role": "user", "content": "olá"}],
    )
    await repository.save(state_v1)

    state_v2 = {
        **state_v1,
        "messages": [
            {"role": "user",      "content": "olá"},
            {"role": "assistant", "content": "olá! como posso ajudar?"},
        ],
    }
    await repository.save(state_v2)

    loaded = await repository.get(profile_id)
    assert len(loaded["messages"]) == 2


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_updates_job_ids(repository, db_session):
    """job_ids deve ser atualizado corretamente no upsert."""
    profile_id = uuid.uuid4()
    job_1      = str(uuid.uuid4())
    job_2      = str(uuid.uuid4())

    state = await make_state_with_profile(db_session, profile_id=profile_id, job_ids=[job_1])
    await repository.save(state)

    await repository.save({**state, "job_ids": [job_1, job_2]})

    loaded = await repository.get(profile_id)
    assert loaded["job_ids"] == [job_1, job_2]


# ── Delete ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_removes_session(repository, db_session):
    """delete() deve remover a sessão do banco."""
    state = await make_state_with_profile(db_session)
    await repository.save(state)

    profile_id = uuid.UUID(state["profile_id"])
    assert await repository.get(profile_id) is not None

    await repository.delete(profile_id)
    assert await repository.get(profile_id) is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_nonexistent_session_is_noop(repository):
    """delete() com profile_id sem sessão não deve lançar exceção."""
    await repository.delete(uuid.uuid4())  # não lança exceção


# ── Isolamento entre sessões ──────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_sessions_are_isolated(repository, db_session):
    """Sessões de profiles diferentes não devem interferir entre si."""
    state_1 = await make_state_with_profile(db_session, job_ids=[str(uuid.uuid4())])
    state_2 = await make_state_with_profile(db_session, job_ids=[str(uuid.uuid4())])

    await repository.save(state_1)
    await repository.save(state_2)

    loaded_1 = await repository.get(uuid.UUID(state_1["profile_id"]))
    loaded_2 = await repository.get(uuid.UUID(state_2["profile_id"]))

    assert loaded_1["profile_id"] != loaded_2["profile_id"]
    assert loaded_1["job_ids"]    != loaded_2["job_ids"]


# ── Campos transientes ────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_loaded_state_has_clean_transient_fields(repository, db_session):
    """
    Campos transientes (intent, action_result, error) devem ser None
    ao carregar — não são persistidos entre mensagens.
    """
    state = await make_state_with_profile(db_session)
    await repository.save(state)

    loaded = await repository.get(uuid.UUID(state["profile_id"]))

    assert loaded["intent"]        is None
    assert loaded["action_result"] is None
    assert loaded["error"]         is None