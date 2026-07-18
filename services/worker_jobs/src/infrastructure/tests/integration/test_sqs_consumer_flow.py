"""
Testes de integração — Fluxo completo via SQSConsumer.

O que é testado:
- Publicação de JobCreated na fila SQS real (LocalStack)
- SQSConsumer consome e executa ProcessJobUseCase
- SQLAlchemyJobRepository atualiza status no PostgreSQL real
- OllamaEmbeddingAdapter gera embeddings reais via Ollama
- PGVectorJobChunkRepository persiste chunks no PostgreSQL real
- Fluxo de deleção via JobDeleted

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test ollama-test
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select, text

from src.domain.value_objects import UUID
from src.application.process_job import ProcessJobUseCase
from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.domain.job import JobStatus
from src.infrastructure.consumers.sqs_consumer import SQSConsumer
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.repositories.sqlalchemy.job_repository import SQLAlchemyJobRepository
from src.infrastructure.repositories.sqlalchemy.pgvector_job_chunk_repository import PGVectorJobChunkRepository
from src.infrastructure.repositories.sqlalchemy.models import JobModel, JobChunkModel
from src.infrastructure.tests.integration.conftest import (
    JOB_TEXT,
    OLLAMA_URL,
    EMBEDDING_MODEL,
    TEST_SQS_ENDPOINT,
    TEST_QUEUE_JOBS,
    insert_job,
    publish_job_created,
    publish_job_deleted,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def job_repository(db_session):
    return SQLAlchemyJobRepository(db_session)


@pytest_asyncio.fixture
async def chunk_repository(db_session):
    return PGVectorJobChunkRepository(db_session)


@pytest.fixture
def embedding_adapter():
    return OllamaEmbeddingAdapter(base_url=OLLAMA_URL, model=EMBEDDING_MODEL)


@pytest_asyncio.fixture
async def process_use_case(job_repository, chunk_repository, embedding_adapter):
    return ProcessJobUseCase(job_repository, chunk_repository, embedding_adapter)


@pytest_asyncio.fixture
async def delete_use_case(chunk_repository):
    return DeleteJobChunksUseCase(chunk_repository)


@pytest_asyncio.fixture
async def consumer(process_use_case, delete_use_case, queue_url):
    return SQSConsumer(
        process_job_use_case=process_use_case,
        delete_job_chunks_use_case=delete_use_case,
        queue_url=queue_url,
        sqs_endpoint=TEST_SQS_ENDPOINT,
    )


# ── Fluxo completo: JobCreated ────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_processes_job_created_and_indexes(
    consumer, db_session, sqs_client, queue_url
):
    """
    Fluxo completo:
    1. Insere Job no banco com status queued
    2. Publica JobCreated na fila SQS
    3. Consumer consome e processa
    4. Verifica status INDEXED no banco
    5. Verifica chunks persistidos no PGVector
    """
    job_id = UUID.new()
    await insert_job(db_session, job_id)

    # Publica evento na fila
    publish_job_created(sqs_client, queue_url, job_id, JOB_TEXT)

    # Consumer processa uma rodada de polling
    await consumer._poll()

    # Verifica status no banco
    result = await db_session.execute(
        select(JobModel).where(JobModel.id == job_id.value)
    )
    job = result.scalar_one_or_none()

    assert job is not None
    assert job.status == JobStatus.INDEXED.value

    # Verifica chunks no PGVector
    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    chunks = result.scalars().all()

    assert len(chunks) > 0
    assert all(chunk.embedding is not None for chunk in chunks)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_chunks_have_correct_types(
    consumer, db_session, sqs_client, queue_url
):
    """
    Chunks gerados devem conter os três tipos semânticos.
    Valida que o JobChunker classificou corretamente o texto da vaga.
    """
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    publish_job_created(sqs_client, queue_url, job_id, JOB_TEXT)

    await consumer._poll()

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    chunks = result.scalars().all()
    types  = {chunk.chunk_type for chunk in chunks}

    assert "requirement"    in types
    assert "responsibility" in types
    assert "differential"   in types


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_message_deleted_after_success(
    consumer, db_session, sqs_client, queue_url
):
    """
    Após processamento bem-sucedido, a mensagem deve ser deletada da fila.
    Verifica que não há mensagens visíveis após o poll.
    """
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    publish_job_created(sqs_client, queue_url, job_id, JOB_TEXT)

    await consumer._poll()

    # Aguarda visibilidade — mensagem deletada não deve reaparecer
    response = sqs_client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=2,
    )
    assert response.get("Messages", []) == []


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_discards_orphan_job_created(
    consumer, db_session, sqs_client, queue_url
):
    """
    JobCreated para uma Job que não existe no banco deve ser descartado.
    A mensagem é deletada (JobNotFoundError) sem marcar erro no banco.
    """
    job_id = UUID.new()  # Job não inserida no banco
    publish_job_created(sqs_client, queue_url, job_id, JOB_TEXT)

    # Não deve lançar exceção
    await consumer._poll()

    # Mensagem deve ter sido deletada (sem retry)
    response = sqs_client.receive_message(
        QueueUrl=queue_url,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=2,
    )
    assert response.get("Messages", []) == []


# ── Fluxo completo: JobDeleted ────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_processes_job_deleted_removes_chunks(
    consumer, db_session, sqs_client, queue_url
):
    """
    Fluxo de deleção:
    1. Indexa uma Job (chunks no PGVector)
    2. Publica JobDeleted
    3. Consumer remove os chunks
    4. Verifica ausência dos chunks no banco
    """
    job_id = UUID.new()
    await insert_job(db_session, job_id)

    # Indexa a Job primeiro
    publish_job_created(sqs_client, queue_url, job_id, JOB_TEXT)
    await consumer._poll()

    # Confirma que chunks existem
    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    assert len(result.scalars().all()) > 0

    # Publica JobDeleted
    publish_job_deleted(sqs_client, queue_url, job_id)
    await consumer._poll()

    # Verifica remoção dos chunks
    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    assert result.scalars().all() == []