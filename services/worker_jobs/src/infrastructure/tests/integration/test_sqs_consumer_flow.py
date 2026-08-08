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
import json

from src.domain.value_objects import UUID
from src.application.process_job import ProcessJobUseCase
from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.infrastructure.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.sqs.sqs_publisher import SQSPublisher
from src.infrastructure.repositories.sqlalchemy.pgvector_job_chunk_repository import PGVectorJobChunkRepository
from src.infrastructure.repositories.sqlalchemy.models import JobChunkModel
from src.infrastructure.tests.integration.conftest import (
    JOB_TEXT,
    OLLAMA_URL,
    EMBEDDING_MODEL,
    TEST_SQS_ENDPOINT,
    TEST_QUEUE_JOBS,
    TEST_GATEWAY_JOBS,
    insert_profile,
    insert_job,
    publish_job_created,
    publish_job_deleted,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
def event_publisher() -> SQSPublisher:
    return SQSPublisher(
        queue_url=TEST_GATEWAY_JOBS,
        sqs_endpoint=TEST_SQS_ENDPOINT,
    )

@pytest_asyncio.fixture
async def chunk_repository(db_session):
    return PGVectorJobChunkRepository(db_session)


@pytest.fixture
def embedding_adapter():
    return OllamaEmbeddingAdapter(base_url=OLLAMA_URL, model=EMBEDDING_MODEL)


@pytest_asyncio.fixture
async def process_use_case(chunk_repository, embedding_adapter, event_publisher):
    return ProcessJobUseCase(chunk_repository, embedding_adapter, event_publisher)


@pytest_asyncio.fixture
async def delete_use_case(chunk_repository, event_publisher):
    return DeleteJobChunksUseCase(chunk_repository, event_publisher)


@pytest_asyncio.fixture
async def consumer(process_use_case, delete_use_case):
    return SQSConsumer(
        process_job_use_case=process_use_case,
        delete_job_chunks_use_case=delete_use_case,
        queue_url=TEST_QUEUE_JOBS,
        sqs_endpoint=TEST_SQS_ENDPOINT,
    )


# ── Fluxo completo: JobCreated ────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_processes_job_created_and_indexes(
    consumer, db_session, sqs_client
):
    """
    Fluxo completo:
    1. Insere Job no banco com status queued
    2. Publica JobCreated na fila SQS
    3. Consumer consome e processa
    4. Verifica status INDEXED na Fila
    5. Verifica chunks persistidos no PGVector
    """
    job_id     = UUID.new()
    profile_id = UUID.new()
    user_id    = UUID.new()
    
    await insert_profile(db_session, user_id, profile_id)
    await insert_job(db_session, job_id, profile_id)

    # Publica evento na fila
    publish_job_created(sqs_client, job_id, JOB_TEXT)

    # Consumer processa uma rodada de polling
    await consumer._poll()

    # Verifica status no fila

    response = sqs_client.receive_message(
        QueueUrl=TEST_GATEWAY_JOBS,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=3,
    )
    
    messages = response.get("Messages", [])

    assert len(messages) == 1
    event = json.loads(messages[0]["Body"])
    assert event["type"] == "JobIndexed"
    assert event["payload"]["job_id"] == str(job_id.value)
    assert event["payload"]["total_chunks"] > 0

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
    consumer, db_session, sqs_client
):
    """
    Chunks gerados devem conter os três tipos semânticos.
    Valida que o JobChunker classificou corretamente o texto da vaga.
    """
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    publish_job_created(sqs_client, job_id, JOB_TEXT)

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
async def test_consumer_discards_orphan_job_created(
    consumer, sqs_client
):
    """
    JobCreated para uma Job que não existe no banco deve ser descartado.
    A mensagem é deletada (JobNotFoundError) sem marcar erro no banco.
    """
    job_id = UUID.new()  # Job não inserida no banco
    publish_job_created(sqs_client, job_id, JOB_TEXT)

    # Não deve lançar exceção
    await consumer._poll()

    # Mensagem deve ter sido deletada (sem retry)
    response = sqs_client.receive_message(
        QueueUrl=TEST_QUEUE_JOBS,
        MaxNumberOfMessages=1,
        WaitTimeSeconds=2,
    )
    assert response.get("Messages", []) == []


# ── Fluxo completo: JobDeleted ────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_processes_job_deleted_removes_chunks(
    consumer, db_session, sqs_client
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
    publish_job_created(sqs_client, job_id, JOB_TEXT)
    await consumer._poll()

    # Confirma que chunks existem
    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    assert len(result.scalars().all()) > 0

    # Publica JobDeleted
    publish_job_deleted(sqs_client, job_id)
    await consumer._poll()

    # Verifica remoção dos chunks
    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    assert result.scalars().all() == []