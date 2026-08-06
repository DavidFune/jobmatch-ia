"""
Testes unitários do use case UpdateProfileUseCase simulando
a interação com o worker-perfil via fila SQS.

Diferença dos testes em test_update_profile.py:
- Aquele cobre o fluxo sem processamento do worker (submissão → queue).
- Este cobre o fluxo completo: submissão → worker processa → novo texto.

O worker é simulado chamando diretamente os métodos de domínio
(mark_as_indexed, mark_as_error) — sem SQS real, sem LocalStack.
Isso é suficiente para testes unitários: o que testamos aqui é
o comportamento do use case e do domínio, não a infraestrutura de fila.

Cenários cobertos:
- Fluxo feliz: submit → worker indexa → usuário atualiza
- Fluxo de erro: submit → worker falha → usuário re-submete
- Worker indexa → usuário atualiza → worker re-indexa
- Múltiplas atualizações após indexação
"""

from __future__ import annotations

import pytest

from src.application.update_profile import UpdateProfileUseCase
from src.application.dto.profile_dto import UpdateProfileInput
from src.application.get_profile import GetProfileUseCase
from src.domain.profile import ProfileId, ProfileStatus, UserId
from src._common.domain.ports.in_memory_profile_repository import InMemoryProfileRepository
from src._common.domain.ports.in_memory_event_publisher import InMemoryEventPublisher


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def profile_repository() -> InMemoryProfileRepository:
    return InMemoryProfileRepository()


@pytest.fixture
def event_publisher() -> InMemoryEventPublisher:
    return InMemoryEventPublisher()


@pytest.fixture
def use_case(
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> UpdateProfileUseCase:
    return UpdateProfileUseCase(profile_repository, event_publisher)


@pytest.fixture
def get_use_case(
    profile_repository: InMemoryProfileRepository,
) -> GetProfileUseCase:
    return GetProfileUseCase(profile_repository)


async def simulate_worker_indexed(
    profile_repository: InMemoryProfileRepository,
    profile_id: str,
    total_chunks: int = 10,
) -> None:
    """
    Simula o worker-perfil concluindo a indexação com sucesso.
    Equivale ao worker consumindo a mensagem SQS e chamando
    mark_as_indexed() após gerar embeddings no PGVector.
    """
    profile = await profile_repository.find_by_id(
        ProfileId.from_string(profile_id)
    )
    profile.mark_as_indexed(total_chunks=total_chunks)
    await profile_repository.save(profile)


async def simulate_worker_error(
    profile_repository: InMemoryProfileRepository,
    profile_id: str,
    reason: str = "Timeout ao gerar embeddings",
) -> None:
    """
    Simula o worker-perfil falhando após esgotar retries.
    Equivale ao worker enviando a mensagem para a DLQ e
    chamando mark_as_error() no Profile.
    """
    profile = await profile_repository.find_by_id(
        ProfileId.from_string(profile_id)
    )
    profile.mark_as_error(reason=reason)
    await profile_repository.save(profile)


# ── Fluxo feliz: submit → worker indexa → atualiza ───────────────────────────

@pytest.mark.asyncio
async def test_full_flow_submit_index_update(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """
    Fluxo completo: usuário submete → worker indexa → usuário atualiza.

    Após indexação, a atualização deve transitar INDEXED → QUEUED.
    """
    # 1. Usuário submete perfil
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    assert created.status == ProfileStatus.QUEUED.value

    # 2. Worker processa e indexa (simula consumo da fila SQS)
    await simulate_worker_indexed(profile_repository, created.profile_id)

    profile = await profile_repository.find_current(user_id)
    assert profile.status == ProfileStatus.INDEXED

    # 3. Usuário atualiza o perfil - volta para fila
    updated = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v2"))
    assert updated.status        == ProfileStatus.QUEUED.value
    assert updated.is_new_profile is False

    profile = await profile_repository.find_current(user_id)
    assert profile.current_text == "Perfil v2"
    assert profile.total_chunks is None  # resetado na atualização


@pytest.mark.asyncio
async def test_full_flow_publishes_event_on_each_submit(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """
    Cada submissão deve publicar um ProfileUpdated — independente do status.
    O worker-perfil precisa do evento para iniciar (ou reiniciar) a indexação.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_indexed(profile_repository, created.profile_id)
    await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v2"))

    # Dois eventos: um na criação, um na atualização
    assert len(event_publisher.profile_updated_events) == 2
    assert event_publisher.profile_updated_events[0].profile_text == "Perfil v1"
    assert event_publisher.profile_updated_events[1].profile_text == "Perfil v2"


@pytest.mark.asyncio
async def test_full_flow_worker_reindexes_after_update(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """
    Após atualização, o worker re-indexa e o Profile volta para INDEXED.
    total_chunks reflete o novo valor da re-indexação.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_indexed(profile_repository, created.profile_id, total_chunks=8)
    await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v2"))

    # Worker re-indexa o novo texto
    await simulate_worker_indexed(profile_repository, created.profile_id, total_chunks=15)

    profile = await profile_repository.find_current(user_id)
    assert profile.status       == ProfileStatus.INDEXED
    assert profile.total_chunks == 15
    assert profile.current_text == "Perfil v2"


@pytest.mark.asyncio
async def test_multiple_updates_after_indexing(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """
    Múltiplas atualizações após indexação — cada uma dispara nova indexação.
    O repositório deve conter apenas um Profile ao final.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_indexed(profile_repository, created.profile_id)

    await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v2"))
    await simulate_worker_indexed(profile_repository, created.profile_id)

    await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v3"))
    await simulate_worker_indexed(profile_repository, created.profile_id)

    assert profile_repository.count() == 1
    assert len(event_publisher.profile_updated_events) == 3

    profile = await profile_repository.find_current(user_id)
    assert profile.current_text == "Perfil v3"
    assert profile.status       == ProfileStatus.INDEXED


# ── Fluxo de erro: submit → worker falha → re-submit ─────────────────────────

@pytest.mark.asyncio
async def test_worker_error_allows_resubmit(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """
    Se o worker falhar, o usuário deve conseguir re-submeter o perfil.

    O status vai de ERROR → QUEUE via Profile.create() no use case
    (upsert semântico: deleta e cria, ou o domínio trata como novo).

    Nota: ERROR → QUEUED é uma transição válida no domínio.
    O use case deve detectar o estado ERROR e tratar como nova criação.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_error(profile_repository, created.profile_id)

    profile = await profile_repository.find_current(user_id)
    assert profile.status == ProfileStatus.ERROR

    # Re-submissão após erro
    resubmitted = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(), text="Perfil corrigido"))
    assert resubmitted.status == ProfileStatus.QUEUED.value

    profile = await profile_repository.find_current(user_id)
    assert profile.current_text == "Perfil corrigido"


@pytest.mark.asyncio
async def test_worker_error_publishes_new_event_on_resubmit(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """
    Re-submissão após erro deve publicar novo ProfileUpdated.
    O worker precisa do evento para tentar a indexação novamente.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_error(profile_repository, created.profile_id)
    event_publisher.clear()
    await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil corrigido"))

    assert len(event_publisher.profile_updated_events) == 1
    assert event_publisher.profile_updated_events[0].profile_text == "Perfil corrigido"


@pytest.mark.asyncio
async def test_worker_error_then_success_flow(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """
    Fluxo completo com falha e recuperação:
    submit → erro → re-submit → indexação bem-sucedida.
    """
    user_id = UserId.new()
    created = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(),text="Perfil v1"))
    await simulate_worker_error(profile_repository, created.profile_id)

    resubmitted = await use_case.execute(UpdateProfileInput(user_id=user_id.__str__(), text="Perfil corrigido"))
    await simulate_worker_indexed(profile_repository, resubmitted.profile_id)

    profile = await profile_repository.find_current(user_id)
    assert profile.status       == ProfileStatus.INDEXED
    assert profile.current_text == "Perfil corrigido"
    assert profile.error_reason is None