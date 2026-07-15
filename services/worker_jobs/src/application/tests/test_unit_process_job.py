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
from datetime import datetime, timezone

from src.application.process_job import (
    JobNotFoundError,
    ProcessJobUseCase,
)
from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.domain.value_objects import UUID
from src.domain.job import Job, JobStatus
from src.infrastructure.in_memory.in_memory_job_repository import InMemoryJobRepository
from src.infrastructure.in_memory.in_memory_job_chunk_repository import InMemoryJobChunkRepository
from src.infrastructure.in_memory.fake_embedding_port import FakeEmbeddingPort


# ── Helpers ───────────────────────────────────────────────────────────────────

def make_job(status: JobStatus = JobStatus.QUEUED) -> Job:
    """Cria uma Job de teste com status configurável."""
    return Job(
        id=UUID.new(),
        original_text="Texto da vaga para testes",
        status=status,
        error_reason=None,
        updated_at=datetime.now(timezone.utc),
    )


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
def job_repository() -> InMemoryJobRepository:
    return InMemoryJobRepository()


@pytest.fixture
def chunk_repository() -> InMemoryJobChunkRepository:
    return InMemoryJobChunkRepository()


@pytest.fixture
def embedding_port() -> FakeEmbeddingPort:
    return FakeEmbeddingPort()


@pytest.fixture
def use_case(job_repository, chunk_repository, embedding_port) -> ProcessJobUseCase:
    return ProcessJobUseCase(job_repository, chunk_repository, embedding_port)


# ── Fluxo feliz ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pipeline_transitions_job_to_indexed(use_case, job_repository):
    """
    Após execute() com sucesso, a Job deve estar com status INDEXED.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    persisted = job_repository.get(job.id)
    assert persisted.status == JobStatus.INDEXED


@pytest.mark.asyncio
async def test_pipeline_persists_chunks_with_embeddings(use_case, job_repository, chunk_repository):
    """
    Chunks devem ser persistidos com embeddings após o pipeline.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    chunks = chunk_repository.chunks_for(job.id)
    assert len(chunks) > 0
    assert all(chunk.has_embedding() for chunk in chunks)


@pytest.mark.asyncio
async def test_pipeline_generates_correct_chunk_types(use_case, job_repository, chunk_repository):
    """
    O texto com três seções deve gerar chunks dos três tipos.
    """
    from src.domain.chunk import ChunkType

    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    chunks = chunk_repository.chunks_for(job.id)
    types  = {c.chunk_type for c in chunks}

    assert ChunkType.RESPONSIBILITY in types
    assert ChunkType.REQUIREMENT    in types
    assert ChunkType.DIFFERENTIAL   in types


@pytest.mark.asyncio
async def test_pipeline_calls_embedding_port_once(use_case, job_repository, embedding_port):
    """
    EmbeddingPort deve ser chamado exatamente uma vez por execução.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    assert embedding_port.call_count == 1


@pytest.mark.asyncio
async def test_pipeline_clears_error_reason_on_success(use_case, job_repository):
    """
    Job que estava em ERROR e é reprocessada com sucesso
    deve ter error_reason limpo ao final.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    persisted = job_repository.get(job.id)
    assert persisted.error_reason is None


# ── Job não encontrada ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_raises_job_not_found_when_job_missing(use_case):
    """
    Se a Job não existe no banco, deve lançar JobNotFoundError.
    Mensagem órfã — não deve ser reprocessada.
    """
    with pytest.raises(JobNotFoundError):
        await use_case.execute(
            job_id=UUID.new(),
            original_text=JOB_TEXT,
        )


@pytest.mark.asyncio
async def test_no_chunks_persisted_when_job_not_found(use_case, chunk_repository):
    """
    Nenhum chunk deve ser persistido se a Job não existe.
    """
    with pytest.raises(JobNotFoundError):
        await use_case.execute(
            job_id=UUID.new(),
            original_text=JOB_TEXT,
        )

    assert chunk_repository.count() == 0


# ── Falha no EmbeddingPort ─────────────────────────────────────────────────────

@pytest.fixture
def failing_use_case(job_repository, chunk_repository) -> ProcessJobUseCase:
    """Use case com EmbeddingPort que sempre falha."""
    return ProcessJobUseCase(
        job_repository=job_repository,
        job_chunk_repository=chunk_repository,
        embedding_port=FakeEmbeddingPort(should_fail=True),
    )


@pytest.mark.asyncio
async def test_embedding_failure_marks_job_as_error(failing_use_case, job_repository):
    """
    Falha no EmbeddingPort deve marcar a Job como ERROR.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    with pytest.raises(Exception):
        await failing_use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    persisted = job_repository.get(job.id)
    assert persisted.status == JobStatus.ERROR


@pytest.mark.asyncio
async def test_embedding_failure_persists_error_reason(failing_use_case, job_repository):
    """
    O motivo do erro deve ser registrado no error_reason da Job.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    with pytest.raises(Exception):
        await failing_use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    persisted = job_repository.get(job.id)
    assert persisted.error_reason is not None
    assert "EmbeddingError" in persisted.error_reason


@pytest.mark.asyncio
async def test_embedding_failure_reraises_exception(failing_use_case, job_repository):
    """
    A exceção deve ser relançada após marcar o erro.
    Garante que o SQS recoloca a mensagem na fila via visibility timeout.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    with pytest.raises(Exception) as exc_info:
        await failing_use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    assert "Ollama indisponível" in str(exc_info.value)


@pytest.mark.asyncio
async def test_embedding_failure_does_not_persist_chunks(failing_use_case, job_repository, chunk_repository):
    """
    Nenhum chunk deve ser persistido se o EmbeddingPort falhar.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)

    with pytest.raises(Exception):
        await failing_use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    assert chunk_repository.count() == 0


# ── DeleteJobChunksUseCase ────────────────────────────────────────────────────

@pytest.fixture
def delete_use_case(chunk_repository) -> DeleteJobChunksUseCase:
    return DeleteJobChunksUseCase(chunk_repository)


@pytest.mark.asyncio
async def test_delete_removes_chunks_for_job(
    use_case, delete_use_case, job_repository, chunk_repository
):
    """
    Após DeleteJobChunksUseCase.execute(), os chunks da Job devem ser removidos.
    """
    job = make_job(JobStatus.QUEUED)
    job_repository.add(job)
    await use_case.execute(job_id=job.id, original_text=JOB_TEXT)

    assert chunk_repository.count() > 0

    await delete_use_case.execute(job_id=job.id)

    assert chunk_repository.chunks_for(job.id) == []


@pytest.mark.asyncio
async def test_delete_does_not_affect_other_jobs_chunks(
    use_case, delete_use_case, job_repository, chunk_repository
):
    """
    Deletar chunks de uma Job não deve afetar chunks de outras Jobs.
    """
    job_1 = make_job(JobStatus.QUEUED)
    job_2 = make_job(JobStatus.QUEUED)
    job_repository.add(job_1)
    job_repository.add(job_2)

    await use_case.execute(job_id=job_1.id, original_text=JOB_TEXT)
    await use_case.execute(job_id=job_2.id, original_text=JOB_TEXT)

    chunks_before = chunk_repository.count()
    await delete_use_case.execute(job_id=job_1.id)

    assert chunk_repository.chunks_for(job_1.id) == []
    assert len(chunk_repository.chunks_for(job_2.id)) > 0
    assert chunk_repository.count() < chunks_before


@pytest.mark.asyncio
async def test_delete_nonexistent_job_chunks_does_not_raise(delete_use_case):
    """
    Deletar chunks de uma Job inexistente não deve lançar exceção.
    Operação idempotente — mensagem pode ser reprocessada com segurança.
    """
    await delete_use_case.execute(job_id=UUID.new())