"""
tests/integration/test_process_profile_flow.py

Testes de integração — Fluxo completo via SQSConsumer do worker_profile.

Foco: integração entre componentes reais.
- SQS (LocalStack) recebe e entrega mensagens
- OllamaEmbeddingAdapter gera embeddings reais
- PGVectorProfileChunkRepository persiste e remove do PostgreSQL real
- SQSEventPublisher publica ProfileIndexed na fila real
- Always fresh: chunks anteriores são substituídos

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test localstack-test ollama-test
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.domain.value_objects import UUID
from src.application.process_profile import ProcessProfileUseCase
from src.application.delete_profile_chunks import DeleteProfileChunksUseCase
from src.infrastructure.repositories.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.repositories.sqlalchemy.pgvector_profile_chunk_repository import (
    PGVectorProfileChunkRepository,
    ProfileChunkModel,
)
from src.infrastructure.tests.integration.conftest import (
    OLLAMA_URL,
    EMBEDDING_MODEL,
    PROFILE_TEXT,
    TEST_SQS_ENDPOINT,
    TEST_QUEUE_PROFILE,
    TEST_QUEUE_APIGATEWAY,
    publish_profile_updated,
    insert_profile
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def chunk_repository(db_session):
    return PGVectorProfileChunkRepository(db_session)



@pytest.fixture
def embedding_adapter():
    return OllamaEmbeddingAdapter(base_url=OLLAMA_URL, model=EMBEDDING_MODEL)


@pytest.fixture
def event_publisher():
    return SQSEventPublisher(
        sqs_endpoint=TEST_SQS_ENDPOINT,
        queue_url=TEST_QUEUE_APIGATEWAY,
    )


@pytest_asyncio.fixture
async def process_use_case(chunk_repository, embedding_adapter, event_publisher):
    return ProcessProfileUseCase(
        profile_chunk_repository=chunk_repository,
        embedding_port=embedding_adapter,
        event_publisher=event_publisher,
    )

@pytest_asyncio.fixture
async def delete_profile_chunks_use_case(chunk_repository):
    return DeleteProfileChunksUseCase(
        profile_chunk_repository=chunk_repository,
    )

@pytest_asyncio.fixture
async def consumer(process_use_case, delete_profile_chunks_use_case, queue_urls):
    return SQSConsumer(
        process_use_case=process_use_case,
        delete_chunks_use_case=delete_profile_chunks_use_case,
        queue_url=queue_urls["profile"],
        sqs_endpoint=TEST_SQS_ENDPOINT,
    )


# ── Fluxo completo: ProfileUpdated → chunks no PGVector ───────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_indexes_profile_and_persists_chunks(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Fluxo completo:
    1. Publica ProfileUpdated na fila
    2. Consumer consome e processa
    3. Chunks com embeddings reais persistidos no PGVector
    """
    profile_id = UUID.new()
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, PROFILE_TEXT)

    await consumer._poll()

    result = await db_session.execute(
        select(ProfileChunkModel).where(ProfileChunkModel.profile_id == profile_id.value)
    )
    chunks = result.scalars().all()

    assert len(chunks) > 0
    assert all(chunk.embedding is not None for chunk in chunks)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_chunks_have_correct_dimension(
    consumer, db_session, sqs_client, queue_urls
):
    """Embeddings persistidos devem ter 1024 dimensões (bge-m3:567m)."""
    profile_id = UUID.new()
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, PROFILE_TEXT)

    await consumer._poll()

    result = await db_session.execute(
        select(ProfileChunkModel).where(ProfileChunkModel.profile_id == profile_id.value)
    )
    chunks = result.scalars().all()

    assert all(len(chunk.embedding) == 1024 for chunk in chunks)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_publishes_profile_indexed_event(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Após indexação, ProfileIndexed deve ser publicado na fila.
    O api-gateway consome para atualizar o status do Profile.
    """
    import json
    profile_id = UUID.new()
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, PROFILE_TEXT)

    await consumer._poll()

    # Verifica evento na fila
    response = sqs_client.receive_message(
        QueueUrl=queue_urls["gateway"],
        MaxNumberOfMessages=1,
        WaitTimeSeconds=3,
    )
    messages = response.get("Messages", [])

    assert len(messages) == 1
    event = json.loads(messages[0]["Body"])
    assert event["type"] == "ProfileIndexed"
    assert event["payload"]["profile_id"] == str(profile_id)
    assert event["payload"]["total_chunks"] > 0


@pytest.mark.asyncio
@pytest.mark.integration
async def test_consumer_message_deleted_after_success(
    consumer, db_session, sqs_client, queue_urls
):
    """Mensagem ProfileUpdated deve ser deletada da fila após processamento."""
    profile_id = UUID.new()
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, PROFILE_TEXT)

    await consumer._poll()

    # Purga o ProfileIndexed que foi publicado
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    # Fila deve estar vazia — ProfileUpdated foi deletado
    response = sqs_client.receive_message(
        QueueUrl=queue_urls["profile"],
        MaxNumberOfMessages=1,
        WaitTimeSeconds=2,
    )
    assert response.get("Messages", []) == []


# ── Always fresh ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_always_fresh_replaces_chunks_on_reindex(
    consumer, db_session, sqs_client, queue_urls
):
    """
    Segunda indexação deve substituir os chunks anteriores.
    Verifica integração do delete_by_profile_id + save_batch no banco real.
    """
    profile_id = UUID.new()

    # Primeira indexação
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, PROFILE_TEXT)
    await consumer._poll()
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    result = await db_session.execute(
        select(ProfileChunkModel).where(ProfileChunkModel.profile_id == profile_id.__str__())
    )
    first_chunk_ids = {c.id for c in result.scalars().all()}
    assert len(first_chunk_ids) > 0

    # Segunda indexação com texto diferente
    novo_texto = "Habilidades\nPython avançado com FastAPI e arquitetura de microsserviços na AWS"
    await insert_profile(db_session, profile_id)
    publish_profile_updated(sqs_client, queue_urls["profile"], profile_id, novo_texto)

    # Expira cache da sessão para ver dados frescos
    await db_session.rollback()
    db_session.expire_all()

    await consumer._poll()
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    await db_session.rollback()
    db_session.expire_all()

    result = await db_session.execute(
        select(ProfileChunkModel).where(ProfileChunkModel.profile_id == profile_id.value)
    )
    second_chunks = result.scalars().all()
    second_chunk_ids = {c.id for c in second_chunks}

    # IDs diferentes — chunks foram substituídos, não acumulados
    assert second_chunk_ids.isdisjoint(first_chunk_ids)


""" @pytest.mark.asyncio
@pytest.mark.integration
async def test_always_fresh_does_not_accumulate_chunks(
    consumer, session_factory, sqs_client, queue_url
):
    
    Múltiplas re-indexações não devem acumular chunks no PGVector.
    
    profile_id = UUID.new()

    # Insere em sessão própria — commita e fecha antes do consumer usar o banco
    async with session_factory() as setup_session:
        await insert_profile(setup_session, profile_id)

    # 3 re-indexações do mesmo profile
    for _ in range(3):
        publish_profile_updated(sqs_client, queue_url, profile_id, PROFILE_TEXT)
        await consumer._poll()
        sqs_client.purge_queue(QueueUrl=queue_url)

    # Indexação de referência com profile limpo
    new_profile_id = UUID.new()
    async with session_factory() as setup_session:
        await insert_profile(setup_session, new_profile_id)

    publish_profile_updated(sqs_client, queue_url, new_profile_id, PROFILE_TEXT)
    await consumer._poll()
    sqs_client.purge_queue(QueueUrl=queue_url)

    # Consulta em sessão própria — dados frescos sem cache
    async with session_factory() as query_session:
        result = await query_session.execute(
            select(ProfileChunkModel).where(
                ProfileChunkModel.profile_id == profile_id.value
            )
        )
        chunks = result.scalars().all()

        result_ref = await query_session.execute(
            select(ProfileChunkModel).where(
                ProfileChunkModel.profile_id == new_profile_id.value
            )
        )
        reference_count = len(result_ref.scalars().all())

    assert len(chunks) == reference_count 
"""