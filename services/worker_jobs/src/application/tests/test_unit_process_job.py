"""
Testes unitários do ProcessJobUseCase e DeleteJobChunksUseCase.

Cenários cobertos:
- Pipeline completo de indexação com sucesso
- Transições de status corretas ao longo do pipeline
- Chunks persistidos com embeddings
- Job não encontrada no banco (mensagem órfã)
- Falha no EmbeddingPort → Job marcada como ERROR + exceção relançada
- Falha não impede persistência do status ERROR
- DeleteJobChunksUseCase remove chunks corretamente
"""

from __future__ import annotations

import pytest

from src.domain.exceptions import EmbeddingError
from src.domain.clock import utc_now
from src.application.process_job import (
    JobNotFoundError,
    ProcessJobUseCase,
)
from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.domain.value_objects import UUID
from src.infrastructure.in_memory.in_memory_job_chunk_repository import InMemoryJobChunkRepository
from src.infrastructure.in_memory.fake_embedding_port import FakeEmbeddingPort
from src.infrastructure.in_memory.fake_event_publisher import FakeEventPublisher

JOB_TEXT = """
Responsabilidades
Desenvolver APIs REST com FastAPI e Python
Participar de code reviews e decisões de arquitetura

Requisitos
Python avançado com foco em backend
Experiência com AWS SQS, Lambda e API Gateway

Diferenciais
Conhecimento em LangGraph ou LangChain
Experiência com PGVector ou Pinecone
"""


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def chunk_repository() -> InMemoryJobChunkRepository:
    return InMemoryJobChunkRepository()


@pytest.fixture
def embedding_port() -> FakeEmbeddingPort:
    return FakeEmbeddingPort()


@pytest.fixture
def event_publisher() -> FakeEventPublisher:
    return FakeEventPublisher()

@pytest.fixture
def use_case(chunk_repository, embedding_port, event_publisher) -> ProcessJobUseCase:
    return ProcessJobUseCase(chunk_repository, embedding_port, event_publisher)

def delete_use_case(chunk_repository, event_publisher) -> DeleteJobChunksUseCase:
    return DeleteJobChunksUseCase(chunk_repository, event_publisher)

@pytest.fixture
def job_id() -> UUID:
    return UUID.new()

# ── Fluxo feliz ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pipeline_persists_chunks_with_embeddings(use_case, chunk_repository, job_id):
    """
    Chunks devem ser persistidos com embeddings após o pipeline.
    """
    await use_case.execute(job_id=job_id, original_text=JOB_TEXT)

    chunks = chunk_repository.chunks_for(job_id)
    assert len(chunks) > 0
    assert all(chunk.has_embedding() for chunk in chunks)


@pytest.mark.asyncio
async def test_pipeline_generates_correct_chunk_types(use_case, chunk_repository, job_id):
    """
    O texto com três seções deve gerar chunks dos três tipos.
    """
    from src.domain.chunk import ChunkType

    await use_case.execute(job_id=job_id, original_text=JOB_TEXT)

    chunks = chunk_repository.chunks_for(job_id)
    types  = {c.chunk_type for c in chunks}

    assert ChunkType.RESPONSIBILITY in types
    assert ChunkType.REQUIREMENT    in types
    assert ChunkType.DIFFERENTIAL   in types


@pytest.mark.asyncio
async def test_pipeline_calls_embedding_port_once(use_case, embedding_port, job_id):
    """
    EmbeddingPort deve ser chamado exatamente uma vez por execução.
    """
    await use_case.execute(job_id=job_id, original_text=JOB_TEXT)

    assert embedding_port.call_count == 1

@pytest.mark.asyncio
async def test_pipeline_publishes_job_indexed(
    use_case, event_publisher, job_id
):
    """JobIndexed deve ser publicado após o pipeline concluir."""
    await use_case.execute(job_id=job_id, original_text=JOB_TEXT)

    assert event_publisher.total_published() == 1

@pytest.mark.asyncio
async def test_pipeline_job_indexed_has_correct_job_id(
    use_case, event_publisher, job_id
):
    """JobIndexed deve conter o job_id correto."""
    await use_case.execute(job_id=job_id, original_text=JOB_TEXT)

    event = event_publisher.last_event()
    assert event.job_id == job_id


# ── Falha no EmbeddingPort ─────────────────────────────────────────────────────

@pytest.fixture
def failing_use_case(chunk_repository, event_publisher) -> ProcessJobUseCase:
    """Use case com EmbeddingPort que sempre falha."""
    return ProcessJobUseCase(
        event_publisher=event_publisher,
        job_chunk_repository=chunk_repository,
        embedding_port=FakeEmbeddingPort(should_fail=True),
    )


@pytest.mark.asyncio
async def test_embedding_failure_reraises_exception(
    failing_use_case, job_id
):
    """
    Falha no EmbeddingPort deve relançar a exceção.
    Garante que o SQS recoloca a mensagem via visibility timeout.
    """
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            job_id=job_id,
            original_text=JOB_TEXT,
        )


@pytest.mark.asyncio
async def test_embedding_failure_does_not_persist_chunks(
    failing_use_case, chunk_repository, job_id
):
    """Nenhum chunk deve ser persistido se o EmbeddingPort falhar."""
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            job_id=job_id,
            original_text=JOB_TEXT,
        )

    assert chunk_repository.count() == 0


@pytest.mark.asyncio
async def test_embedding_failure_does_not_publish_event(
    failing_use_case, event_publisher, job_id
):
    """JobIndexed não deve ser publicado se o pipeline falhar."""
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            job_id=job_id,
            original_text=JOB_TEXT,
        )

    assert event_publisher.total_published() == 0


@pytest.mark.asyncio
async def test_embedding_failure_after_delete_leaves_no_chunks(
    failing_use_case, chunk_repository, job_id
):
    """
    Se o EmbeddingPort falhar após o delete (always fresh),
    o perfil fica sem chunks até a próxima re-execução bem-sucedida.
    Isso é aceitável — o SQS fará retry do pipeline completo.
    """
    # Insere chunks simulando estado anterior
    from src.domain.chunk import JobChunk, ChunkType
    chunk = JobChunk.create(
        job_id=job_id,
        chunk_type=ChunkType.REQUIREMENT,
        content="Chunk anterior ao erro",
    )
    chunk.set_embedding([0.1] * 1024)
    await chunk_repository.save_batch([chunk])

    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            job_id=job_id,
            original_text=JOB_TEXT,
        )

    # Always fresh deletou os chunks anteriores antes de falhar
    assert chunk_repository.chunks_for(job_id) == []
    """
    Deletar chunks de uma Job inexistente não deve lançar exceção.
    Operação idempotente — mensagem pode ser reprocessada com segurança.
    """
    await delete_use_case.execute(job_id=UUID.new())