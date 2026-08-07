"""

Testes de integração — Consumer SQS interno do api-gateway.

O que é testado:
- SQSConsumer consome JobIndexed e atualiza Job para INDEXED no banco
- SQSConsumer consome ProfileIndexed e atualiza Profile para INDEXED no banco
- Mensagens são deletadas da fila após processamento
- Job/Profile inexistente é ignorado sem erro (race condition)

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.application.mark_job_indexed import MarkJobIndexedUseCase
from src.application.mark_job_error import MarkJobErrorUseCase
from src.application.mark_profile_indexed import MarkProfileIndexedUseCase
from src.domain.job import JobStatus, JobId, ProfileId
from src.domain.profile import ProfileStatus, UserId
from src.infrastructure.repositories.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_job_repository import SQLAlchemyJobRepository
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import SQLAlchemyProfileRepository
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_job_repository import JobModel
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import ProfileModel
from src.infrastructure.tests.conftest import (
    TEST_SQS_ENDPOINT,
    receive_messages,
    make_user,
    insert_user,
    insert_job,
    insert_profile,
    publish_job_indexed,
    publish_profile_indexed,
)

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def job_repository(db_session):
    return SQLAlchemyJobRepository(db_session)


@pytest_asyncio.fixture
async def profile_repository(db_session):
    return SQLAlchemyProfileRepository(db_session)


@pytest_asyncio.fixture
async def consumer(job_repository, profile_repository, queue_urls):
    return SQSConsumer(
        mark_job_indexed=MarkJobIndexedUseCase(job_repository),
        mark_job_error=MarkJobErrorUseCase(job_repository),
        mark_profile_indexed=MarkProfileIndexedUseCase(profile_repository),
        queue_gateway_url=queue_urls["gateway"],
        sqs_endpoint=TEST_SQS_ENDPOINT,
    )


# ── JobIndexed ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_job_indexed_marks_job_as_indexed_in_database(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Ao consumir JobIndexed, o api-gateway deve atualizar
    o status da Job para INDEXED no banco.
    """
    job_id = JobId.new()
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)
    await insert_job(db_session, job_id, profile_id)

    publish_job_indexed(sqs_client, queue_urls["gateway"], job_id, total_chunks=12)

    await consumer.poll()

    result = await db_session.execute(
        select(JobModel).where(JobModel.id == job_id.__str__())
    )
    job = result.scalar_one_or_none()

    assert job is not None
    assert job.status == JobStatus.INDEXED.value


@pytest.mark.asyncio
@pytest.mark.integration
async def test_job_indexed_message_deleted_from_queue(
    consumer, db_session, sqs_client, queue_urls
):
    """Mensagem JobIndexed deve ser deletada da fila após processamento."""
    job_id = JobId.new()
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)
    await insert_job(db_session, job_id, profile_id)

    publish_job_indexed(sqs_client, queue_urls["gateway"], job_id)
    await consumer.poll()

    messages = receive_messages(sqs_client, queue_urls["gateway"])
    assert messages == []


@pytest.mark.asyncio
@pytest.mark.integration
async def test_job_indexed_ignores_nonexistent_job(
    consumer, sqs_client, queue_urls
):
    """
    JobIndexed para Job inexistente não deve lançar exceção.
    Race condition esperada: Job deletada enquanto worker indexava.
    """
    job_id = JobId.new()
    publish_job_indexed(sqs_client, queue_urls["gateway"], job_id)

    # Não deve lançar exceção
    await consumer.poll()

    # Mensagem deletada mesmo sem a Job existir
    messages = receive_messages(sqs_client, queue_urls["gateway"])
    assert messages == []



# ── ProfileIndexed ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_profile_indexed_marks_profile_as_indexed_in_database(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Ao consumir ProfileIndexed, o api-gateway deve atualizar
    o status do Profile para INDEXED com total_chunks no banco.
    """
    job_id = JobId.new()
    user = make_user()
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)
    await insert_job(db_session, job_id, profile_id)

    publish_profile_indexed(sqs_client, queue_urls["gateway"], profile_id, total_chunks=8)

    await consumer.poll()

    result = await db_session.execute(
        select(ProfileModel).where(ProfileModel.id == profile_id.__str__())
    )
    profile = result.scalar_one_or_none()

    assert profile is not None
    assert profile.status == ProfileStatus.INDEXED.value
    assert profile.total_chunks == 8


@pytest.mark.asyncio
@pytest.mark.integration
async def test_profile_indexed_message_deleted_from_queue(
    consumer, db_session, sqs_client, queue_urls
):
    """Mensagem ProfileIndexed deve ser deletada da fila após processamento."""

    job_id = JobId.new()
    user = make_user(email="usertestqueue@jobmatch.ia")
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)
    await insert_job(db_session, job_id, profile_id)

    publish_profile_indexed(sqs_client, queue_urls["gateway"], profile_id)
    await consumer.poll()

    messages = receive_messages(sqs_client, queue_urls["gateway"])
    assert messages == []


@pytest.mark.asyncio
@pytest.mark.integration
async def test_profile_indexed_ignores_nonexistent_profile(
    consumer, sqs_client, queue_urls
):
    """
    ProfileIndexed para Profile inexistente não deve lançar exceção.
    Race condition esperada: Profile deletado enquanto worker indexava.
    """
    profile_id = ProfileId.new()

    publish_profile_indexed(sqs_client, queue_urls["gateway"], profile_id)

    await consumer.poll()

    messages = receive_messages(sqs_client, queue_urls["gateway"])
    assert messages == []


# ── Múltiplos eventos ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_processes_multiple_events_in_one_poll(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Um único poll deve processar múltiplos eventos de tipos diferentes.
    """

    user = make_user(email="usertestpool@jobmatch.ia")
    profile_id = ProfileId.new()

    await insert_user(db_session, user)
    await insert_profile(db_session, UserId.from_string(user.id), profile_id)

    job_id_1 = JobId.new()
    job_id_2 = JobId.new()
    await insert_job(db_session, job_id_1, profile_id)
    await insert_job(db_session, job_id_2, profile_id)

    publish_job_indexed(sqs_client, queue_urls["gateway"], job_id_1)
    publish_job_indexed(sqs_client, queue_urls["gateway"], job_id_2)

    await consumer.poll()

    await db_session.rollback()
    db_session.expire_all()

    result_1 = await db_session.execute(select(JobModel).where(JobModel.id == job_id_1.__str__()))
    result_2 = await db_session.execute(select(JobModel).where(JobModel.id == job_id_2.__str__()))

    assert result_1.scalar_one().status == JobStatus.INDEXED.value
    assert result_2.scalar_one().status == JobStatus.INDEXED.value

    # Fila deve estar vazia após o poll
    messages = receive_messages(sqs_client, queue_urls["gateway"])
    assert messages == []