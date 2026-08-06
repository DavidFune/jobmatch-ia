"""
Testes de integração — Fluxo completo de criação de Job.

O que é testado aqui:
- Use case executa com dependências reais (não fakes)
- SQLAlchemyJobRepository persiste no PostgreSQL de teste
- SQSEventPublisher publica na fila SQS do LocalStack de teste
- Verificamos banco E fila em cada cenário

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d
"""

from __future__ import annotations

import pytest
import pytest_asyncio

from src.domain.user import UserId
from src.application.create_job import CreateJobInput, CreateJobUseCase
from src.application.delete_job import DeleteJobInput, DeleteJobUseCase, JobNotFoundError
from src.application.get_job_status import GetJobStatusUseCase
from src.domain.job import JobId, JobStatus, ProfileId
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_job_repository import SQLAlchemyJobRepository
from src.infrastructure.tests.conftest import receive_messages, insert_user, insert_profile, UserInput, TEST_SQS_ENDPOINT,TEST_QUEUE_JOBS, TEST_QUEUE_PROFILE



# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def job_repository(db_session):
    return SQLAlchemyJobRepository(db_session)


@pytest.fixture
def event_publisher():
    return SQSEventPublisher(
        sqs_endpoint=TEST_SQS_ENDPOINT,
        queue_jobs_url=TEST_QUEUE_JOBS,
        queue_profile_url=TEST_QUEUE_PROFILE,
    )


@pytest_asyncio.fixture
async def create_use_case(job_repository, event_publisher):
    return CreateJobUseCase(job_repository, event_publisher)


@pytest_asyncio.fixture
async def delete_use_case(job_repository, event_publisher):
    return DeleteJobUseCase(job_repository, event_publisher)


@pytest_asyncio.fixture
async def get_status_use_case(job_repository):
    return GetJobStatusUseCase(job_repository)

def make_user() -> UserInput:
    return UserInput(
        id=UserId.new().__str__(),
        email="usertest@jobmatch.ia",
        email_verified= True,
        password_hash="5c778ed66a79ba86ec18ebc4a19c5f8acebc56c2ddbad10bd81bbd044b34d0aa",
    )
    
# ── Fluxo: criação persiste no banco ─────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_job_persists_in_database(
    db_session,
    create_use_case,
    job_repository,
):
    """
    Após CreateJobUseCase.execute(), a Job deve existir no PostgreSQL real
    com os dados corretos e status queued.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    output = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Senior Backend Engineer",
        original_text="We are looking for a senior backend engineer...",
    ))

    # Verifica diretamente no banco real
    job = await job_repository.find_by_id(profile_id, JobId.from_string(output.job_id))

    assert job is not None
    assert str(job.id)     == output.job_id
    assert job.profile_id.__eq__(profile_id)
    assert job.company     == "Anthropic"
    assert job.title       == "Senior Backend Engineer"
    assert job.status      == JobStatus.QUEUED
    assert job.error_reason is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_job_publishes_to_sqs(
    db_session,
    create_use_case,
    sqs_client,
    queue_urls,
):
    """
    Após CreateJobUseCase.execute(), deve existir uma mensagem JobCreated
    na fila queue-jobs-test com o payload correto.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    output = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Senior Backend Engineer",
        original_text="We are looking for a senior backend engineer...",
    ))

    # Verifica mensagem na fila real
    messages = receive_messages(sqs_client, queue_urls["jobs"])

    assert len(messages) == 1
    event = messages[0]

    assert event["type"]                     == "JobCreated"
    assert event["payload"]["job_id"]        == output.job_id
    assert event["payload"]["company"]       == "Anthropic"
    assert event["payload"]["title"]         == "Senior Backend Engineer"
    assert event["payload"]["original_text"] == "We are looking for a senior backend engineer..."


@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_job_banco_e_fila_consistentes(
    db_session,
    create_use_case,
    job_repository,
    sqs_client,
    queue_urls,
):
    """
    Banco e fila devem estar consistentes após a criação.
    O job_id no banco deve ser o mesmo que está no evento da fila.
    Garante que a ordem persistir → publicar foi respeitada.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    output = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="OpenAI",
        title="ML Engineer",
        original_text="Join our ML team...",
    ))

    # Verifica banco
    job = await job_repository.find_by_profile_id(profile_id)
    assert job is not None

    # Verifica fila
    messages = receive_messages(sqs_client, queue_urls["jobs"])
    assert len(messages) == 1

    # job_id deve ser o mesmo nos dois lugares
    assert messages[0]["payload"]["job_id"] == str(job[0].id)


# ── Fluxo: múltiplas Jobs ─────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_multiple_jobs_generates_independent_events(
    db_session,
    create_use_case,
    job_repository,
    sqs_client,
    queue_urls,
):
    """
    Duas Jobs criadas devem gerar dois registros no banco
    e dois eventos independentes na fila.
    """

    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    output_1 = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Job 1 description...",
    ))
    output_2 = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="OpenAI",
        title="Frontend Engineer",
        original_text="Job 2 description...",
    ))

    # Dois registros no banco
    jobs = await job_repository.find_by_profile_id(profile_id)
    assert len(jobs) == 2

    # Dois eventos na fila
    messages = receive_messages(sqs_client, queue_urls["jobs"], max_messages=10)
    assert len(messages) == 2

    # IDs distintos
    event_ids = {m["payload"]["job_id"] for m in messages}
    assert output_1.job_id in event_ids
    assert output_2.job_id in event_ids


# ── Fluxo: worker atualiza status ─────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_worker_status_update_reflected_in_get_status(
    db_session,
    create_use_case,
    get_status_use_case,
    job_repository,
):
    """
    Simula o worker atualizando o status após indexação.
    GetJobStatusUseCase deve refletir o novo status do banco real.

    Este teste simula o que o worker-jobs faria ao consumir
    o evento JobCreated da fila — sem precisar do worker real rodando.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    # Usuário cria a Job
    output = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Job description...",
    ))

    # Verifica status inicial
    status_output = await get_status_use_case.execute(profile_id, output.job_id)
    assert status_output.status == JobStatus.QUEUED.value

    # Simula worker concluindo a indexação
    job = await job_repository.find_by_id(profile_id, JobId.from_string(output.job_id))
    job.mark_as_indexed()
    await job_repository.save(job)

    status_output = await get_status_use_case.execute(profile_id, output.job_id)
    assert status_output.status == JobStatus.INDEXED.value


@pytest.mark.asyncio
@pytest.mark.integration
async def test_worker_error_reflected_in_get_status(
    db_session,
    create_use_case,
    get_status_use_case,
    job_repository,
):
    """
    Simula o worker falhando após esgotar retries.
    O status ERROR e o error_reason devem ser refletidos no banco.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    output = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Job description...",
    ))

    # Simula worker falhando
    job = await job_repository.find_by_id(profile_id, JobId.from_string(output.job_id))
    job.mark_as_error("Timeout ao conectar no Ollama")
    await job_repository.save(job)

    status_output = await get_status_use_case.execute(profile_id, output.job_id)
    assert status_output.status       == JobStatus.ERROR.value
    assert status_output.error_reason == "Timeout ao conectar no Ollama"


# ── Fluxo: deleção ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_job_removes_from_database(
    db_session,
    create_use_case,
    delete_use_case,
    job_repository,
):
    """
    Após DeleteJobUseCase.execute(), a Job não deve mais existir no banco.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    created = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Job description...",
    ))

    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id.__str__(),job_id=created.job_id))

    job = await job_repository.find_by_id(profile_id, JobId.from_string(created.job_id))
    assert job is None


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_job_publishes_job_deleted_event(
    db_session,
    create_use_case,
    delete_use_case,
    sqs_client,
    queue_urls,
):
    """
    Após DeleteJobUseCase.execute(), deve existir um evento JobDeleted
    na fila com o job_id correto.
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    created = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Job description...",
    ))

    # Purga o JobCreated antes de deletar
    sqs_client.purge_queue(QueueUrl=queue_urls["jobs"])

    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id.__str__(), job_id=created.job_id))

    messages = receive_messages(sqs_client, queue_urls["jobs"])
    assert len(messages) == 1
    assert messages[0]["type"]               == "JobDeleted"
    assert messages[0]["payload"]["job_id"]  == created.job_id


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_nonexistent_job_raises_error(
    db_session,
    delete_use_case,
    sqs_client,
    queue_urls,
):
    """
    Tentar deletar uma Job inexistente deve lançar JobNotFoundError
    e não publicar nenhum evento na fila.
    """
    user = make_user()
    profile_id = ProfileId.new()
    job_id = JobId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    with pytest.raises(JobNotFoundError):
        await delete_use_case.execute(
            DeleteJobInput(
                profile_id=profile_id.__str__(),
                job_id=job_id.__str__()
            )
        )

    messages = receive_messages(sqs_client, queue_urls["jobs"])
    assert len(messages) == 0


@pytest.mark.asyncio
@pytest.mark.integration
async def test_full_job_lifecycle(
    db_session,
    create_use_case,
    delete_use_case,
    get_status_use_case,
    job_repository,
    sqs_client,
    queue_urls,
):
    """
    Ciclo de vida completo de uma Job:
    criar → worker indexa → deletar → verificar ausência no banco
    """
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    # 1. Cria
    created = await create_use_case.execute(CreateJobInput(
        profile_id=profile_id.__str__(),
        company="Anthropic",
        title="Backend Engineer",
        original_text="Full lifecycle job...",
    ))
    assert created.status == JobStatus.QUEUED.value

    # 2. Simula worker indexando
    job = await job_repository.find_by_id(profile_id, JobId.from_string(created.job_id))
    job.mark_as_indexed()
    await job_repository.save(job)

    status = await get_status_use_case.execute(profile_id, created.job_id)
    assert status.status == JobStatus.INDEXED.value

    # 3. Deleta
    sqs_client.purge_queue(QueueUrl=queue_urls["jobs"])
    await delete_use_case.execute(DeleteJobInput(profile_id=profile_id.__str__(), job_id=created.job_id))

    # 4. Verifica ausência no banco
    job = await job_repository.find_by_profile_id(profile_id)
    assert len(job) == 0

    # 5. Verifica evento de deleção na fila
    messages = receive_messages(sqs_client, queue_urls["jobs"])
    assert messages[0]["type"] == "JobDeleted"