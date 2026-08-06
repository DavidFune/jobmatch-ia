"""
Testes unitários do use case DeleteJobUseCase.

Cenários cobertos:
- Deleção bem-sucedida: Job removida + evento publicado
- Job inexistente: lança JobNotFoundError
- Job removida não afeta outras Jobs
"""

from __future__ import annotations

import pytest

from src.domain.job import JobId, ProfileId
from src.application.create_job import CreateJobInput, CreateJobUseCase
from src.application.delete_job import DeleteJobInput, DeleteJobUseCase, JobNotFoundError
from src._common.domain.ports.in_memory_job_repository import InMemoryJobRepository
from src._common.domain.ports.in_memory_event_publisher import InMemoryEventPublisher


# ---- Fixtures ----------------------------------------------------------------------

@pytest.fixture
def job_repository() -> InMemoryJobRepository:
    return InMemoryJobRepository()


@pytest.fixture
def event_publisher() -> InMemoryEventPublisher:
    return InMemoryEventPublisher()


@pytest.fixture
def create_use_case(
    job_repository: InMemoryJobRepository,
    event_publisher: InMemoryEventPublisher,
) -> CreateJobUseCase:
    return CreateJobUseCase(job_repository, event_publisher)


@pytest.fixture
def delete_use_case(
    job_repository: InMemoryJobRepository,
    event_publisher: InMemoryEventPublisher,
) -> DeleteJobUseCase:
    return DeleteJobUseCase(job_repository, event_publisher)


# ---- Testes de sucesso ---------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_job_removes_from_repository(
    create_use_case: CreateJobUseCase,
    delete_use_case: DeleteJobUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Job deve ser removida do repositório após deleção."""
    profile_id = ProfileId.new().__str__()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id, company="Acme", title="Dev", original_text="...")
    )

    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id, job_id=created.job_id))

    assert job_repository.count() == 0


@pytest.mark.asyncio
async def test_delete_job_returns_correct_output(
    create_use_case: CreateJobUseCase,
    delete_use_case: DeleteJobUseCase,
) -> None:
    """Output deve confirmar deleção com o job_id correto."""
    profile_id = ProfileId.new().__str__()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id, company="Acme", title="Dev", original_text="...")
    )

    output = await delete_use_case.execute(DeleteJobInput(profile_id=profile_id, job_id=created.job_id))

    assert output.job_id  == created.job_id
    assert output.deleted is True


@pytest.mark.asyncio
async def test_delete_job_publishes_job_deleted_event(
    create_use_case: CreateJobUseCase,
    delete_use_case: DeleteJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Deve publicar exatamente um evento JobDeleted."""
    profile_id = ProfileId.new().__str__()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id, company="Acme", title="Dev", original_text="...")
    )
    event_publisher.clear()  # Limpa o JobCreated do create

    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id, job_id=created.job_id))

    assert len(event_publisher.job_deleted_events) == 1
    assert event_publisher.job_deleted_events[0].job_id == created.job_id


@pytest.mark.asyncio
async def test_delete_job_does_not_affect_other_jobs(
    create_use_case: CreateJobUseCase,
    delete_use_case: DeleteJobUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Deletar uma Job não deve afetar outras Jobs existentes."""
    profile_id = ProfileId.new().__str__()
    created_1 = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id, company="Acme", title="Job 1", original_text="...")
    )
    created_2 = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id, company="Beta", title="Job 2", original_text="...")
    )

    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id, job_id=created_1.job_id))

    assert job_repository.count() == 1
    remaining = await job_repository.find_all()
    assert str(remaining[0].id) == created_2.job_id


# ---- Testes de erro --------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_job_raises_when_not_found(
    delete_use_case: DeleteJobUseCase,
) -> None:
    """Job inexistente deve lançar JobNotFoundError."""
    profile_id = ProfileId.new().__str__()
    job_id = JobId.new().__str__()
    with pytest.raises(JobNotFoundError):
        await delete_use_case.execute(
            DeleteJobInput(profile_id=profile_id, job_id=job_id)
        )


@pytest.mark.asyncio
async def test_delete_job_does_not_publish_event_when_not_found(
    delete_use_case: DeleteJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Nenhum evento deve ser publicado se a Job não existe."""
    profile_id = ProfileId.new().__str__()
    job_id = JobId.new().__str__()
    with pytest.raises(JobNotFoundError):
        await delete_use_case.execute(
            DeleteJobInput(profile_id=profile_id, job_id=job_id)
        )

    assert event_publisher.total_published() == 0