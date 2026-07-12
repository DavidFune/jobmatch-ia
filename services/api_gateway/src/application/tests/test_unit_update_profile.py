"""
Testes unitários do use case UpdateProfileUseCase.

Cenários cobertos:
- Criação: Profile novo quando não existe nenhum
- Atualização: Profile existente tem texto substituído (always fresh)
- Evento publicado em ambos os casos
- Texto vazio lança EmptyProfileTextError
"""

from __future__ import annotations

import pytest

from src.application.update_profile import UpdateProfileInput, UpdateProfileUseCase
from src.domain.value_objects.profile_status import ProfileStatus
from src.domain.exceptions import ProfileError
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


# ── Testes de criação ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_profile_creates_when_none_exists(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Deve criar Profile quando não existe nenhum."""
    await use_case.execute(UpdateProfileInput(text="Meu perfil profissional"))

    assert profile_repository.count() == 1


@pytest.mark.asyncio
async def test_update_profile_returns_is_new_true_on_creation(
    use_case: UpdateProfileUseCase,
) -> None:
    """is_new_profile deve ser True na criação."""
    output = await use_case.execute(
        UpdateProfileInput(text="Meu perfil profissional")
    )

    assert output.is_new_profile is True


@pytest.mark.asyncio
async def test_update_profile_returns_pending_status_on_creation(
    use_case: UpdateProfileUseCase,
) -> None:
    """Status deve ser pending logo após a criação."""
    output = await use_case.execute(
        UpdateProfileInput(text="Meu perfil profissional")
    )

    assert output.status == ProfileStatus.PENDING.value


@pytest.mark.asyncio
async def test_update_profile_publishes_profile_updated_on_creation(
    use_case: UpdateProfileUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Deve publicar ProfileUpdated na criação."""
    output = await use_case.execute(
        UpdateProfileInput(text="Meu perfil profissional")
    )

    assert len(event_publisher.profile_updated_events) == 1
    event = event_publisher.profile_updated_events[0]
    assert event.profile_id   == output.profile_id
    assert event.profile_text == "Meu perfil profissional"


# ── Testes de atualização ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_profile_updates_when_already_exists(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Deve atualizar Profile existente sem criar um novo."""
    await use_case.execute(UpdateProfileInput(text="Perfil original"))
    await use_case.execute(UpdateProfileInput(text="Perfil atualizado"))

    # Deve continuar com apenas um Profile no repositório
    assert profile_repository.count() == 1


@pytest.mark.asyncio
async def test_update_profile_replaces_text_on_update(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Texto deve ser substituído integralmente — always fresh."""
    await use_case.execute(UpdateProfileInput(text="Perfil original"))
    await use_case.execute(UpdateProfileInput(text="Perfil atualizado"))

    profile = await profile_repository.find_current()
    assert profile.current_text == "Perfil atualizado"


@pytest.mark.asyncio
async def test_update_profile_returns_is_new_false_on_update(
    use_case: UpdateProfileUseCase,
) -> None:
    """is_new_profile deve ser False na atualização."""
    await use_case.execute(UpdateProfileInput(text="Perfil original"))
    output = await use_case.execute(UpdateProfileInput(text="Perfil atualizado"))

    assert output.is_new_profile is False


@pytest.mark.asyncio
async def test_update_profile_returns_updating_status_on_update(
    use_case: UpdateProfileUseCase,
) -> None:
    """Status deve ser updating após atualização."""
    await use_case.execute(UpdateProfileInput(text="Perfil original"))
    output = await use_case.execute(UpdateProfileInput(text="Perfil atualizado"))

    assert output.status == ProfileStatus.UPDATING.value


@pytest.mark.asyncio
async def test_update_profile_publishes_event_on_update(
    use_case: UpdateProfileUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Deve publicar ProfileUpdated tanto na criação quanto na atualização."""
    await use_case.execute(UpdateProfileInput(text="Perfil original"))
    await use_case.execute(UpdateProfileInput(text="Perfil atualizado"))

    assert len(event_publisher.profile_updated_events) == 2
    assert event_publisher.profile_updated_events[1].profile_text == "Perfil atualizado"


# ── Testes de validação ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_update_profile_raises_when_text_is_empty(
    use_case: UpdateProfileUseCase,
) -> None:
    """Texto vazio deve lançar EmptyProfileTextError."""
    with pytest.raises(ProfileError):
        await use_case.execute(UpdateProfileInput(text=""))


@pytest.mark.asyncio
async def test_update_profile_raises_when_text_is_whitespace(
    use_case: UpdateProfileUseCase,
) -> None:
    """Texto com apenas espaços deve lançar ProfileError."""
    with pytest.raises(ProfileError):
        await use_case.execute(UpdateProfileInput(text="   "))


@pytest.mark.asyncio
async def test_update_profile_does_not_persist_on_validation_error(
    use_case: UpdateProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Se a validação falhar, nada deve ser persistido."""
    with pytest.raises(ProfileError):
        await use_case.execute(UpdateProfileInput(text=""))

    assert profile_repository.count() == 0


@pytest.mark.asyncio
async def test_update_profile_does_not_publish_event_on_validation_error(
    use_case: UpdateProfileUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Nenhum evento deve ser publicado se a validação falhar."""
    with pytest.raises(ProfileError):
        await use_case.execute(UpdateProfileInput(text=""))

    assert event_publisher.total_published() == 0