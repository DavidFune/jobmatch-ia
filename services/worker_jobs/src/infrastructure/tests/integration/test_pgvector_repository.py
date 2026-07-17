"""
Testes de integração — PGVectorJobChunkRepository com dados vetoriais reais.

O que é testado:
- Persistência de chunks com embeddings no PostgreSQL real
- Remoção de chunks por job_id
- Dimensão dos vetores armazenados
- Integridade dos dados persistidos
- Isolamento entre Jobs diferentes
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.domain.value_objects import UUID
from src.domain.chunk import ChunkType, JobChunk
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.repositories.sqlalchemy.pgvector_job_chunk_repository import PGVectorJobChunkRepository
from src.infrastructure.repositories.sqlalchemy.models import JobChunkModel
from src.infrastructure.repositories.sqlalchemy.job_repository import SQLAlchemyJobRepository
from src.infrastructure.tests.integration.conftest import insert_job, OLLAMA_URL, EMBEDDING_MODEL

EXPECTED_DIM = 1024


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


def make_chunk(job_id: UUID, content: str, chunk_type=ChunkType.REQUIREMENT) -> JobChunk:
    return JobChunk.create(job_id=job_id, chunk_type=chunk_type, content=content)

async def make_chunks_with_embeddings(
    adapter: OllamaEmbeddingAdapter,
    job_id: UUID,
    texts: list[str],
) -> list[JobChunk]:
    """Cria chunks e gera embeddings reais via Ollama."""
    chunks = [make_chunk(job_id, text) for text in texts]
    return await adapter.embed_batch(chunks)


# ── Testes de persistência ─────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_batch_persists_chunks(chunk_repository, embedding_adapter, db_session):
    """Chunks com embeddings devem ser persistidos no banco."""
    
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    chunks = await make_chunks_with_embeddings(
        embedding_adapter, job_id,
        ["Python avançado com foco em backend", "AWS Lambda e SQS"],
    )

    await chunk_repository.save_batch(chunks)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    persisted = result.scalars().all()

    assert len(persisted) == 2


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_batch_stores_correct_embedding_dimension(
    chunk_repository, embedding_adapter, db_session
):
    """Embeddings armazenados devem ter 1024 dimensões."""
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    chunks = await make_chunks_with_embeddings(
        embedding_adapter, job_id,
        ["Experiência com FastAPI e SQLAlchemy"],
    )

    await chunk_repository.save_batch(chunks)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    persisted = result.scalar_one()

    assert len(persisted.embedding) == EXPECTED_DIM


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_batch_preserves_chunk_type(
    chunk_repository, embedding_adapter, db_session
):
    """O tipo do chunk deve ser preservado após persistência."""
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    chunks = [
        make_chunk(job_id, "Desenvolver APIs REST com FastAPI", ChunkType.RESPONSIBILITY),
        make_chunk(job_id, "Python avançado com foco em backend", ChunkType.REQUIREMENT),
        make_chunk(job_id, "Conhecimento em Terraform ou CDK", ChunkType.DIFFERENTIAL),
    ]
    chunks = await embedding_adapter.embed_batch(chunks)

    await chunk_repository.save_batch(chunks)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    persisted = result.scalars().all()
    types     = {c.chunk_type for c in persisted}

    assert "responsibility" in types
    assert "requirement"    in types
    assert "differential"   in types


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_batch_preserves_content(
    chunk_repository, embedding_adapter, db_session
):
    """O conteúdo dos chunks deve ser preservado após persistência."""
    job_id  = UUID.new()
    await insert_job(db_session, job_id)
    content = "Python avançado com foco em backend e APIs REST"
    chunks  = await make_chunks_with_embeddings(embedding_adapter, job_id, [content])

    await chunk_repository.save_batch(chunks)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    persisted = result.scalar_one()

    assert persisted.content == content


@pytest.mark.asyncio
@pytest.mark.integration
async def test_save_batch_empty_list_does_not_raise(chunk_repository):
    """Lista vazia não deve causar erro."""
    await chunk_repository.save_batch([])


# ── Testes de remoção ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_by_job_id_removes_chunks(
    chunk_repository, embedding_adapter, db_session
):
    """delete_by_job_id deve remover todos os chunks da Job."""
    job_id = UUID.new()
    await insert_job(db_session, job_id)
    chunks = await make_chunks_with_embeddings(
        embedding_adapter, job_id,
        ["Python avançado", "AWS Lambda e SQS"],
    )
    await chunk_repository.save_batch(chunks)

    await chunk_repository.delete_by_job_id(job_id)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
    )
    assert result.scalars().all() == []


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_by_job_id_does_not_affect_other_jobs(
    chunk_repository, embedding_adapter, db_session
):
    """Remoção de chunks de uma Job não deve afetar outras Jobs."""
    job_id_1 = UUID.new()
    job_id_2 = UUID.new()
    
    await insert_job(db_session, job_id_1)
    await insert_job(db_session, job_id_2)
    
    chunks_1 = await make_chunks_with_embeddings(
        embedding_adapter, job_id_1, ["Python avançado"]
    )
    chunks_2 = await make_chunks_with_embeddings(
        embedding_adapter, job_id_2, ["AWS Lambda e SQS"]
    )

    await chunk_repository.save_batch(chunks_1)
    await chunk_repository.save_batch(chunks_2)

    await chunk_repository.delete_by_job_id(job_id_1)

    result = await db_session.execute(
        select(JobChunkModel).where(JobChunkModel.job_id == job_id_2.value)
    )
    assert len(result.scalars().all()) == 1


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_nonexistent_job_chunks_is_idempotent(chunk_repository):
    """Deletar chunks de Job inexistente não deve lançar exceção."""
    await chunk_repository.delete_by_job_id(UUID.new())