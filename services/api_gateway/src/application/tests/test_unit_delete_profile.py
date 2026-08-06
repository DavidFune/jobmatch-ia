"""
Testes unitários do use case DeleteProfileUseCase.

Cenários cobertos:
- Deleção bem-sucedida: Profile removido do repositório
- ProfileNotFoundError quando nenhum perfil existe
- Deleção não publica eventos
"""

from __future__ import annotations

import pytest

from src.domain.user import UserId
from src.application.update_profile import UpdateProfileInput, UpdateProfileUseCase
from src.application.delete_profile import DeleteProfileUseCase
from src.application.get_profile import ProfileNotFoundError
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
def update_use_case(
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher,
) -> UpdateProfileUseCase:
    return UpdateProfileUseCase(profile_repository, event_publisher)


@pytest.fixture
def delete_use_case(
    profile_repository: InMemoryProfileRepository,
    event_publisher: InMemoryEventPublisher
) -> DeleteProfileUseCase:
    return DeleteProfileUseCase(profile_repository, event_publisher)


# ── Testes ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_delete_profile_removes_from_repository(
    update_use_case: UpdateProfileUseCase,
    delete_use_case: DeleteProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Profile deve ser removido do repositório após deleção."""
    user_id = UserId.new().__str__()
    await update_use_case.execute(UpdateProfileInput(user_id=user_id, text="Meu perfil"))
    await delete_use_case.execute(user_id)

    assert profile_repository.count() == 0


@pytest.mark.asyncio
async def test_delete_profile_returns_correct_output(
    update_use_case: UpdateProfileUseCase,
    delete_use_case: DeleteProfileUseCase,
) -> None:
    """Output deve confirmar deleção com profile_id correto."""
    user_id = UserId.new().__str__()
    created = await update_use_case.execute(UpdateProfileInput(user_id=user_id, text="Meu perfil"))
    output  = await delete_use_case.execute(user_id)

    assert output.profile_id == created.profile_id
    assert output.deleted    is True


@pytest.mark.asyncio
async def test_delete_profile_raises_when_no_profile_exists(
    delete_use_case: DeleteProfileUseCase,
) -> None:
    """Deve lançar ProfileNotFoundError quando nenhum perfil existe."""
    user_id = UserId.new().__str__()
    with pytest.raises(ProfileNotFoundError):
        await delete_use_case.execute(user_id)


@pytest.mark.asyncio
async def test_delete_profile_does_not_publish_events(
    update_use_case: UpdateProfileUseCase,
    delete_use_case: DeleteProfileUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Deleção não deve publicar nenhum evento."""
    user_id = UserId.new().__str__()
    await update_use_case.execute(UpdateProfileInput(user_id=user_id, text="Meu perfil"))
    event_publisher.clear()  # Limpa o ProfileUpdated do update

    await delete_use_case.execute(user_id)

    assert event_publisher.total_published() == 0


@pytest.mark.asyncio
async def test_delete_profile_allows_new_profile_after_deletion(
    update_use_case: UpdateProfileUseCase,
    delete_use_case: DeleteProfileUseCase,
    profile_repository: InMemoryProfileRepository,
) -> None:
    """Após deleção deve ser possível cadastrar novo perfil."""
    user_id = UserId.new().__str__()
    await update_use_case.execute(UpdateProfileInput(user_id=user_id, text="Perfil original"))
    await delete_use_case.execute(user_id)

    # Cria novo perfil após deleção
    output = await update_use_case.execute(UpdateProfileInput(user_id=user_id, text="Novo perfil"))

    assert profile_repository.count() == 1
    assert output.is_new_profile is True