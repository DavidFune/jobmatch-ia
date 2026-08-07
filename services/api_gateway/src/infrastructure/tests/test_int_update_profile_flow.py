"""
Testes de integração — Fluxo completo de Profile.

O que é testado aqui:
- UpdateProfileUseCase com PostgreSQL e SQS reais
- Fluxo always fresh: criação → worker indexa → atualização → worker re-indexa
- Consistência entre banco e fila em cada etapa
- Cenários de erro e re-submissão
"""

from __future__ import annotations

import pytest
import pytest_asyncio

from src.application.update_profile import UpdateProfileInput, UpdateProfileUseCase
from src.application.get_profile import GetProfileUseCase, ProfileNotFoundError
from src.application.delete_profile import DeleteProfileUseCase
from src.domain.profile import ProfileId, ProfileStatus, UserId
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher

from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import SQLAlchemyProfileRepository
from src.infrastructure.tests.conftest import (
    make_user,
    insert_user,
    receive_messages, 
    TEST_SQS_ENDPOINT, 
    TEST_QUEUE_JOBS, 
    TEST_QUEUE_PROFILE
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def profile_repository(db_session):
    return SQLAlchemyProfileRepository(db_session)


@pytest.fixture
def event_publisher():
    return SQSEventPublisher(
        sqs_endpoint=TEST_SQS_ENDPOINT,
        queue_jobs_url=TEST_QUEUE_JOBS,
        queue_profile_url=TEST_QUEUE_PROFILE,
    )


@pytest_asyncio.fixture
async def update_use_case(profile_repository, event_publisher):
    return UpdateProfileUseCase(profile_repository, event_publisher)


@pytest_asyncio.fixture
async def get_use_case(profile_repository):
    return GetProfileUseCase(profile_repository)


@pytest_asyncio.fixture
async def delete_use_case(profile_repository, event_publisher):
    return DeleteProfileUseCase(profile_repository, event_publisher)


# ── Helpers ───────────────────────────────────────────────────────────────────

async def simulate_worker_indexed(profile_repository, profile_id: str, total_chunks: int = 10):
    """Simula worker-profile concluindo indexação com sucesso."""
    profile = await profile_repository.find_by_id(ProfileId.from_string(profile_id))
    profile.mark_as_indexed(total_chunks=total_chunks)
    await profile_repository.save(profile)


async def simulate_worker_error(profile_repository, profile_id: str, reason: str = "Timeout"):
    """Simula worker-profile falhando após esgotar retries."""
    profile = await profile_repository.find_by_id(ProfileId.from_string(profile_id))
    profile.mark_as_error(reason=reason)
    await profile_repository.save(profile)


# ── Fluxo: criação ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_profile_persists_in_database(
    db_session,
    update_use_case,
    profile_repository,
):
    """
    Após UpdateProfileUseCase.execute() (criação),
    o Profile deve existir no PostgreSQL com status queue.
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    output = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Engenheiro Backend com 6 anos de experiência...")
    )

    profile = await profile_repository.find_current(user_id)

    assert profile is not None
    assert str(profile.id)      == output.profile_id
    assert profile.status       == ProfileStatus.QUEUED
    assert profile.total_chunks is None
    assert profile.error_reason is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_profile_publishes_to_sqs(
    db_session,
    update_use_case,
    sqs_client,
    queue_urls,
):
    """
    Após criação do Profile, deve existir um evento ProfileUpdated
    na fila queue-profile-test com o payload correto.
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    output = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Engenheiro Backend com 6 anos de experiência...")
    )

    messages = receive_messages(sqs_client, queue_urls["profile"])

    assert len(messages) == 1
    event = messages[0]
    assert event["type"]                   == "ProfileUpdated"
    assert event["payload"]["profile_id"]  == output.profile_id
    assert "Engenheiro Backend" in event["payload"]["profile_text"]


# ── Fluxo: always fresh ───────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_always_fresh_flow(
    db_session,
    update_use_case,
    profile_repository,
    sqs_client,
    queue_urls,
):
    """
    Fluxo always fresh completo:
    1. Usuário submete perfil → QUEUE
    2. Worker indexa → INDEXED com total_chunks
    3. Usuário atualiza → QUEUED, total_chunks resetado
    4. Worker re-indexa → INDEXED com novo total_chunks
    5. Banco reflete cada estado corretamente
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    # 1. Submissão inicial
    created = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Perfil v1: backend engineer...")
    )
    assert created.status == ProfileStatus.QUEUED.value
    assert created.is_new_profile is True

    # 2. Worker indexa
    await simulate_worker_indexed(profile_repository, created.profile_id, total_chunks=8)

    profile = await profile_repository.find_current(user_id)
    assert profile.status       == ProfileStatus.INDEXED
    assert profile.total_chunks == 8

    # 3. Usuário atualiza
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])
    updated = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Perfil v2: backend + arquitetura...")
    )
    assert updated.status        == ProfileStatus.QUEUED.value
    assert updated.is_new_profile is False

    profile = await profile_repository.find_current(user_id)
    assert profile.status       == ProfileStatus.QUEUED
    assert profile.total_chunks is None  # resetado na atualização
    assert profile.current_text == "Perfil v2: backend + arquitetura..."

    # Evento enviado para o worker re-indexar
    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1
    assert messages[0]["type"] == "ProfileUpdated"

    # 4. Worker re-indexa
    await simulate_worker_indexed(profile_repository, updated.profile_id, total_chunks=15)

    profile = await profile_repository.find_current(user_id)
    assert profile.status       == ProfileStatus.INDEXED
    assert profile.total_chunks == 15


@pytest.mark.asyncio
@pytest.mark.integration
async def test_resubmit_while_queue_publishes_new_event(
    db_session,
    update_use_case,
    profile_repository,
    sqs_client,
    queue_urls,
):
    """
    Re-submissão antes do worker processar (QUEUE).
    Deve publicar novo evento com o texto mais recente.
    O worker vai processar apenas o texto mais recente.
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil v1"))
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    # Re-submete antes do worker processar
    output = await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil v2 corrigido"))

    assert output.status == ProfileStatus.QUEUED.value

    # Banco tem o texto mais recente
    profile = await profile_repository.find_current(user_id)
    assert profile.current_text == "Perfil v2 corrigido"

    # Fila tem o evento com o texto mais recente
    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1
    assert "v2 corrigido" in messages[0]["payload"]["profile_text"]


# ── Fluxo: erro e recuperação ─────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_error_then_resubmit_flow(
    db_session,
    update_use_case,
    get_use_case,
    profile_repository,
    sqs_client,
    queue_urls,
):
    """
    Fluxo de recuperação após erro:
    1. Submete → worker falha → ERROR
    2. Re-submete → novo ciclo QUEUE
    3. Worker indexa → INDEXED
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    # 1. Submissão inicial
    created = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Perfil original...")
    )

    # Worker falha
    await simulate_worker_error(
        profile_repository,
        created.profile_id,
        reason="Ollama indisponível"
    )

    get_output = await get_use_case.execute(user_id)
    assert get_output.status       == ProfileStatus.ERROR.value
    assert get_output.error_reason == "Ollama indisponível"

    # 2. Re-submissão após erro — novo ciclo
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])
    resubmitted = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Perfil corrigido...")
    )

    # ERROR → cria novo Profile → is_new_profile=True
    assert resubmitted.status        == ProfileStatus.QUEUED.value
    assert resubmitted.is_new_profile is False

    # Novo evento publicado
    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1
    assert messages[0]["type"] == "ProfileUpdated"

    # 3. Worker indexa com sucesso
    await simulate_worker_indexed(profile_repository, resubmitted.profile_id)

    get_output = await get_use_case.execute(user_id)
    assert get_output.status       == ProfileStatus.INDEXED.value
    assert get_output.error_reason is None


# ── Fluxo: deleção ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_profile_removes_from_database(
    db_session,
    update_use_case,
    delete_use_case,
    profile_repository,
):
    """
    Após DeleteProfileUseCase.execute(),
    o Profile não deve existir no banco.
    """

    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil para deletar"))

    await delete_use_case.execute(user_id)

    profile = await profile_repository.find_current(user_id)
    assert profile is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_profile_publishes_profile_deleted_event(
    db_session,
    update_use_case,
    delete_use_case,
    sqs_client,
    queue_urls,
):
    """
    Deleção do perfil deve publicar ProfileDeleted na fila-perfil.
    O worker_profile consome e remove os chunks do PGVector.
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil para deletar"))
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    await delete_use_case.execute(user_id)

    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1

    import json
    event = messages[0]
    assert event["type"] == "ProfileDeleted"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_profile_raises_after_deletion(
    db_session,
    update_use_case,
    delete_use_case,
    get_use_case,
):
    """
    GetProfileUseCase deve lançar ProfileNotFoundError após deleção.
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil para deletar"))
    await delete_use_case.execute(user_id)

    with pytest.raises(ProfileNotFoundError):
        await get_use_case.execute(user_id)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_profile_lifecycle(
    db_session,
    update_use_case,
    get_use_case,
    delete_use_case,
    profile_repository,
    sqs_client,
    queue_urls,
):
    """
    Ciclo de vida completo do Profile:
    criar → indexar → atualizar → re-indexar → deletar
    """
    user = make_user()
    user_id = UserId.from_string(user.id)
    await insert_user(db_session, user)

    # Cria
    created = await update_use_case.execute(
        UpdateProfileInput(user.id, text="Perfil v1")
    )
    assert created.status == ProfileStatus.QUEUED.value

    # Worker indexa
    await simulate_worker_indexed(profile_repository, created.profile_id, total_chunks=5)
    output = await get_use_case.execute(user_id)
    assert output.status       == ProfileStatus.INDEXED.value
    assert output.total_chunks == 5

    # Atualiza
    updated = await update_use_case.execute(UpdateProfileInput(user.id, text="Perfil v2"))
    assert updated.status == ProfileStatus.QUEUED.value

    # Worker re-indexa
    await simulate_worker_indexed(profile_repository, updated.profile_id, total_chunks=12)
    output = await get_use_case.execute(user_id)
    assert output.status       == ProfileStatus.INDEXED.value
    assert output.total_chunks == 12

    # Deleta
    await delete_use_case.execute(user_id)

    with pytest.raises(ProfileNotFoundError):
        await get_use_case.execute(user_id)