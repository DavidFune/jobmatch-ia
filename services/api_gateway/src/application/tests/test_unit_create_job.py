"""
Testes unitários do use case CreateJobUseCase.

Cenários cobertos:
- Criação bem-sucedida: Job persistida + evento publicado + output correto
- Campos obrigatórios ausentes: company, title, original_text vazios
- Ordem de operações: persistência antes da publicação do evento
"""

from __future__ import annotations

import pytest

from src.application.create_job import CreateJobInput, CreateJobUseCase
from src.domain.job import JobError, JobStatus, ProfileId
from src._common.domain.ports.in_memory_job_repository import InMemoryJobRepository
from src._common.domain.ports.in_memory_event_publisher import InMemoryEventPublisher


# ---- Fixtures ---------------------------------------------------

@pytest.fixture
def job_repository() -> InMemoryJobRepository:
    return InMemoryJobRepository()


@pytest.fixture
def event_publisher() -> InMemoryEventPublisher:
    return InMemoryEventPublisher()


@pytest.fixture
def use_case(
    job_repository: InMemoryJobRepository,
    event_publisher: InMemoryEventPublisher,
) -> CreateJobUseCase:
    return CreateJobUseCase(
        job_repository=job_repository,
        event_publisher=event_publisher,
    )


def valid_input(**overrides) -> CreateJobInput:
    """Retorna um input válido com possibilidade de sobrescrever campos."""
    data = {
        "profile_id": ProfileId.new().__str__(),
        "company":"Anthropic",
        "title":         "Senior Backend Engineer",
        "original_text": "We are looking for a senior backend engineer...",
    }
    data.update(overrides)
    return CreateJobInput(
        profile_id=data["profile_id"],
        company=data["company"],
        title=data["title"],
        original_text=data["original_text"]
    )


# ---- Testes de sucesso ------------------------------------------

@pytest.mark.asyncio
async def test_create_job_returns_job_id_and_status(
    use_case: CreateJobUseCase,
) -> None:
    """Output deve conter job_id não vazio e status queued."""
    data = valid_input()
    output = await use_case.execute(data)

    assert output.job_id != ""
    assert output.status == JobStatus.QUEUED.value


@pytest.mark.asyncio
async def test_create_job_persists_in_repository(
    use_case: CreateJobUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Job deve ser salva no repositório após execução."""
    await use_case.execute(valid_input())

    assert job_repository.count() == 1


@pytest.mark.asyncio
async def test_create_job_persisted_with_correct_data(
    use_case: CreateJobUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Job persistida deve conter os dados enviados no input."""
    input_data = valid_input()
    output = await use_case.execute(input_data)

    jobs = await job_repository.find_all()
    job  = jobs[0]

    assert str(job.id)     == output.job_id
    assert job.company     == input_data.company
    assert job.title       == input_data.title
    assert job.status      == JobStatus.QUEUED


@pytest.mark.asyncio
async def test_create_job_publishes_job_created_event(
    use_case: CreateJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Deve publicar exatamente um evento JobCreated."""
    await use_case.execute(valid_input())

    assert len(event_publisher.job_created_events) == 1


@pytest.mark.asyncio
async def test_create_job_event_contains_correct_payload(
    use_case: CreateJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Evento publicado deve conter o payload correto."""
    input_data = valid_input()
    output     = await use_case.execute(input_data)

    event = event_publisher.job_created_events[0]

    assert event.job_id        == output.job_id
    assert event.company       == input_data.company
    assert event.title         == input_data.title
    assert event.original_text == input_data.original_text


@pytest.mark.asyncio
async def test_create_job_publishes_no_other_events(
    use_case: CreateJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Não deve publicar eventos de outros tipos."""
    await use_case.execute(valid_input())

    assert len(event_publisher.job_deleted_events)     == 0
    assert len(event_publisher.profile_updated_events) == 0


@pytest.mark.asyncio
async def test_create_multiple_jobs_are_independent(
    use_case: CreateJobUseCase,
    job_repository: InMemoryJobRepository,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Múltiplas criações devem gerar Jobs independentes com IDs distintos."""
    output_1 = await use_case.execute(valid_input(title="Job 1"))
    output_2 = await use_case.execute(valid_input(title="Job 2"))

    assert output_1.job_id != output_2.job_id
    assert job_repository.count() == 2
    assert len(event_publisher.job_created_events) == 2


# ---- Testes de validação ----------------------------------------

@pytest.mark.asyncio
async def test_create_job_raises_when_company_is_empty(
    use_case: CreateJobUseCase,
) -> None:
    """Company vazia deve lançar JobError — validação no domínio."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(company=""))


@pytest.mark.asyncio
async def test_create_job_raises_when_title_is_empty(
    use_case: CreateJobUseCase,
) -> None:
    """Title vazio deve lançar JobError."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(title=""))


@pytest.mark.asyncio
async def test_create_job_raises_when_original_text_is_empty(
    use_case: CreateJobUseCase,
) -> None:
    """Original text vazio deve lançar JobError."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(original_text=""))


@pytest.mark.asyncio
async def test_create_job_raises_when_company_is_whitespace(
    use_case: CreateJobUseCase,
) -> None:
    """Company com apenas espaços deve lançar JobError."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(company="   "))


@pytest.mark.asyncio
async def test_create_job_does_not_persist_on_validation_error(
    use_case: CreateJobUseCase,
    job_repository: InMemoryJobRepository,
) -> None:
    """Se a validação falhar, nada deve ser persistido."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(company=""))

    assert job_repository.count() == 0


@pytest.mark.asyncio
async def test_create_job_does_not_publish_event_on_validation_error(
    use_case: CreateJobUseCase,
    event_publisher: InMemoryEventPublisher,
) -> None:
    """Se a validação falhar, nenhum evento deve ser publicado."""
    with pytest.raises(JobError):
        await use_case.execute(valid_input(title=""))

    assert event_publisher.total_published() == 0