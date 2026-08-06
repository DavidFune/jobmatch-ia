"""
Testes unitários do use case GetJobStatusUseCase.

Cenários cobertos:
- Status retornado corretamente para Job existente
- JobNotFoundError para Job inexistente
- Status reflete estado atual após modificações de domínio
"""

from __future__ import annotations

import pytest

from src.application.create_job import CreateJobInput, CreateJobUseCase
from src.application.get_job_status import GetJobStatusUseCase
from src.application.delete_job import JobNotFoundError
from src.domain.job import JobStatus, JobId, ProfileId
from src._common.domain.ports.in_memory_job_repository import InMemoryJobRepository
from src._common.domain.ports.in_memory_event_publisher import InMemoryEventPublisher


# ── Fixtures ──────────────────────────────────────────────────────────────────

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
def get_status_use_case(
    job_repository: InMemoryJobRepository,
) -> GetJobStatusUseCase:
    return GetJobStatusUseCase(job_repository)


# ── Testes ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_get_job_status_returns_queued_after_creation(
    create_use_case: CreateJobUseCase,
    get_status_use_case: GetJobStatusUseCase,
) -> None:
    """Job recém-criada deve ter status queued."""
    profile_id = ProfileId.new()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id.__str__(), company="Acme", title="Dev", original_text="...")
    )

    output = await get_status_use_case.execute(profile_id, created.job_id)

    assert output.job_id      == created.job_id
    assert output.status      == JobStatus.QUEUED.value
    assert output.error_reason is None


@pytest.mark.asyncio
async def test_get_job_status_reflects_domain_state_change(
    create_use_case: CreateJobUseCase,
    get_status_use_case: GetJobStatusUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Status deve refletir mudanças de estado feitas no domínio."""
    profile_id = ProfileId.new()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id.__str__(), company="Acme", title="Dev", original_text="...")
    )

    # Simula o worker atualizando o status
    job = await job_repository.find_by_id(
        profile_id, __import__("src.domain.job", fromlist=["JobId"]).JobId.from_string(created.job_id)
    )
    
    job.mark_as_indexed()
    await job_repository.save(job)

    output = await get_status_use_case.execute(profile_id, created.job_id)

    assert output.status == JobStatus.INDEXED.value


@pytest.mark.asyncio
async def test_get_job_status_returns_error_reason(
    create_use_case: CreateJobUseCase,
    get_status_use_case: GetJobStatusUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """error_reason deve ser retornado quando status é ERROR."""
    profile_id = ProfileId.new()
    created = await create_use_case.execute(
        CreateJobInput(profile_id=profile_id.__str__(), company="Acme", title="Dev", original_text="...")
    )

    job = await job_repository.find_by_id(profile_id, created.job_id)
    
    job.mark_as_error("Falha ao gerar embeddings")
    await job_repository.save(job)

    output = await get_status_use_case.execute(profile_id, created.job_id)

    assert output.status       == JobStatus.ERROR.value
    assert output.error_reason == "Falha ao gerar embeddings"


@pytest.mark.asyncio
async def test_get_job_status_raises_when_not_found(
    get_status_use_case: GetJobStatusUseCase,
) -> None:
    """Job inexistente deve lançar JobNotFoundError."""
    job_id = JobId.new()
    profile_id = ProfileId.new()
    with pytest.raises(JobNotFoundError):
        await get_status_use_case.execute(profile_id, job_id)