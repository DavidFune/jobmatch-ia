"""
Testes unitários para JobChunk e JobChunker.

Cenários cobertos:
- Criação de JobChunk com dados válidos
- Invariantes: conteúdo vazio, embedding vazio
- set_embedding e has_embedding
- JobChunker: classificação por headers
- JobChunker: fallback para REQUIREMENT
- JobChunker: texto sem headers
- JobChunker: texto com múltiplas seções
- JobChunker: linhas muito curtas descartadas
- JobChunker: vaga real em PT-BR
"""

from __future__ import annotations

import uuid

import pytest

from src.domain.chunk import (
    ChunkType,
    EmptyChunkContentError,
    JobChunk,
    JobChunkError,
    JobChunkId,
)
from src.domain.services.job_chunker import JobChunker
from src.domain.exceptions import InvalidUUIDError

# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def job_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def chunker() -> JobChunker:
    return JobChunker()


# ── JobChunk — criação ────────────────────────────────────────────────────────

def test_job_chunk_create_returns_valid_chunk(job_id):
    """Chunk criado com dados válidos deve ter os atributos corretos."""
    chunk = JobChunk.create(
        job_id=job_id,
        chunk_type=ChunkType.REQUIREMENT,
        content="Experiência com Python e FastAPI",
    )

    assert chunk.job_id     == job_id
    assert chunk.chunk_type == ChunkType.REQUIREMENT
    assert chunk.content    == "Experiência com Python e FastAPI"
    assert chunk.embedding  is None
    assert chunk.created_at is not None


def test_job_chunk_create_generates_unique_ids(job_id):
    """Dois chunks criados devem ter IDs distintos."""
    chunk_1 = JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="Python")
    chunk_2 = JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="AWS")

    assert chunk_1.id != chunk_2.id


def test_job_chunk_create_strips_whitespace(job_id):
    """Conteúdo com espaços extras deve ser normalizado."""
    chunk = JobChunk.create(
        job_id=job_id,
        chunk_type=ChunkType.DIFFERENTIAL,
        content="  Conhecimento em Terraform  ",
    )

    assert chunk.content == "Conhecimento em Terraform"


def test_job_chunk_create_raises_on_empty_content(job_id):
    """Conteúdo vazio deve lançar EmptyChunkContentError."""
    with pytest.raises(EmptyChunkContentError):
        JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="")


def test_job_chunk_create_raises_on_whitespace_content(job_id):
    """Conteúdo só com espaços deve lançar EmptyChunkContentError."""
    with pytest.raises(EmptyChunkContentError):
        JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="   ")


# ── JobChunk — embedding ──────────────────────────────────────────────────────

def test_job_chunk_has_no_embedding_after_create(job_id):
    """Chunk recém-criado não deve ter embedding."""
    chunk = JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="Python")

    assert chunk.has_embedding() is False


def test_job_chunk_set_embedding(job_id):
    """set_embedding deve atribuir o vetor e has_embedding deve retornar True."""
    chunk  = JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="Python")
    vector = [0.1, 0.2, 0.3, 0.4]

    chunk.set_embedding(vector)

    assert chunk.has_embedding() is True
    assert chunk.embedding == vector


def test_job_chunk_set_embedding_raises_on_empty_vector(job_id):
    """Vetor vazio deve lançar JobChunkError."""
    chunk = JobChunk.create(job_id=job_id, chunk_type=ChunkType.REQUIREMENT, content="Python")

    with pytest.raises(JobChunkError):
        chunk.set_embedding([])


# ── JobChunkId ────────────────────────────────────────────────────────────────

def test_job_chunk_id_new_generates_uuid():
    """JobChunkId.new() deve gerar um UUID válido."""
    chunk_id = JobChunkId.new()
    assert isinstance(chunk_id.value, uuid.UUID)


def test_job_chunk_id_from_string_valid():
    """from_string com UUID válido deve funcionar."""
    raw      = str(uuid.uuid4())
    chunk_id = JobChunkId.from_string(raw)
    assert str(chunk_id) == raw


def test_job_chunk_id_from_string_invalid():
    """from_string com valor inválido deve lançar InvalidUUIDError."""
    with pytest.raises(InvalidUUIDError):
        JobChunkId.from_string("nao-e-um-uuid")


# ── JobChunker — classificação por headers ────────────────────────────────────

def test_chunker_classifies_responsibilities(job_id, chunker):
    """Seção com header 'Responsabilidades' deve gerar chunks RESPONSIBILITY."""
    text = """
    Responsabilidades
    Desenvolver APIs REST com FastAPI
    Realizar code reviews no time
    """
    chunks = chunker.chunk(job_id, text)

    assert len(chunks) > 0
    assert all(c.chunk_type == ChunkType.RESPONSIBILITY for c in chunks)


def test_chunker_classifies_requirements(job_id, chunker):
    """Seção com header 'Requisitos' deve gerar chunks REQUIREMENT."""
    text = """
    Requisitos
    Python avançado com foco em APIs e backend
    Experiência com AWS Lambda e SQS
    """
    chunks = chunker.chunk(job_id, text)

    assert len(chunks) > 0
    assert all(c.chunk_type == ChunkType.REQUIREMENT for c in chunks)


def test_chunker_classifies_differentials(job_id, chunker):
    """Seção com header 'Diferenciais' deve gerar chunks DIFFERENTIAL."""
    text = """
    Diferenciais
    Experiência com Terraform ou CDK
    Conhecimento em Apache Iceberg
    """
    chunks = chunker.chunk(job_id, text)

    assert len(chunks) > 0
    assert all(c.chunk_type == ChunkType.DIFFERENTIAL for c in chunks)


def test_chunker_fallback_to_requirement_without_header(job_id, chunker):
    """Texto sem header reconhecido deve gerar chunks REQUIREMENT (fallback)."""
    text = "Buscamos um engenheiro backend com experiência em Python e AWS."

    chunks = chunker.chunk(job_id, text)

    assert len(chunks) > 0
    assert all(c.chunk_type == ChunkType.REQUIREMENT for c in chunks)


# ── JobChunker — múltiplas seções ─────────────────────────────────────────────

def test_chunker_handles_multiple_sections(job_id, chunker):
    """Texto com múltiplas seções deve gerar chunks com tipos distintos."""
    text = """
    Responsabilidades
    Desenvolver e manter APIs REST escaláveis
    Participar de decisões de arquitetura do time

    Requisitos
    Python avançado com foco em backend
    Experiência com AWS e microsserviços

    Diferenciais
    Conhecimento em LangChain ou LangGraph
    Experiência com PGVector ou Pinecone
    """
    chunks = chunker.chunk(job_id, text)

    types = {c.chunk_type for c in chunks}

    assert ChunkType.RESPONSIBILITY in types
    assert ChunkType.REQUIREMENT    in types
    assert ChunkType.DIFFERENTIAL   in types


def test_chunker_all_chunks_reference_same_job_id(job_id, chunker):
    """Todos os chunks devem referenciar o mesmo job_id."""
    
    text = """
    Responsabilidades
    Desenvolver APIs

    Requisitos
    Python avançado

    Diferenciais
    Terraform
    """
    chunks = chunker.chunk(job_id, text)

    assert all(c.job_id == job_id for c in chunks)


def test_chunker_all_chunks_have_no_embedding(job_id, chunker):
    """Chunks gerados pelo chunker não devem ter embedding — só o EmbeddingPort preenche."""
    text = """
    Requisitos
    Python avançado com foco em backend e APIs
    """
    chunks = chunker.chunk(job_id, text)

    assert all(c.embedding is None for c in chunks)


# ── JobChunker — casos extremos ───────────────────────────────────────────────

def test_chunker_discards_very_short_lines(job_id, chunker):
    """Linhas muito curtas (< MIN_CONTENT_LENGTH) devem ser descartadas."""
    text = """
    Requisitos
    OK
    Python avançado com foco em APIs e backend e cloud AWS
    """
    chunks = chunker.chunk(job_id, text)

    # "OK" tem menos de 10 caracteres — não deve virar chunk isolado
    for chunk in chunks:
        assert len(chunk.content) >= 10


def test_chunker_empty_text_returns_no_chunks(job_id, chunker):
    """Texto vazio não deve gerar nenhum chunk."""
    chunks = chunker.chunk(job_id, "")
    assert chunks == []


def test_chunker_only_whitespace_returns_no_chunks(job_id, chunker):
    """Texto só com espaços e quebras de linha não deve gerar chunks."""
    chunks = chunker.chunk(job_id, "\n\n   \n\n")
    assert chunks == []


# ── JobChunker — vaga real PT-BR ──────────────────────────────────────────────

def test_chunker_real_job_posting(job_id, chunker):
    """
    Teste com texto real de vaga brasileira.
    Valida que o chunker classifica corretamente os três tipos.
    """
    
    text = """
    Sobre a Vaga
    Estamos buscando um Engenheiro Backend Sênior para integrar nosso time.

    Principais Responsabilidades
    Desenvolver e manter APIs REST escaláveis utilizando Python e FastAPI
    Projetar e implementar arquiteturas de microsserviços na AWS
    Realizar code reviews e mentoria de desenvolvedores juniores

    Requisitos Técnicos
    Python avançado com foco em APIs e backend
    Experiência com AWS Lambda, SQS, SNS e API Gateway
    Conhecimento sólido em SQL e bancos relacionais
    Experiência com Docker e Kubernetes

    Diferenciais
    Experiência com ferramentas de IaC como AWS SAM, CDK ou Terraform
    Conhecimento em observabilidade com Datadog ou CloudWatch
    Familiaridade com LangChain ou LangGraph para agentes de IA
    """
    chunks = chunker.chunk(job_id, text)

    assert len(chunks) > 0

    types = {c.chunk_type for c in chunks}
    assert ChunkType.RESPONSIBILITY in types
    assert ChunkType.REQUIREMENT    in types
    assert ChunkType.DIFFERENTIAL   in types

    # Nenhum chunk deve estar vazio
    assert all(chunk.content for chunk in chunks)

    # Nenhum chunk deve ter embedding ainda
    assert all(not chunk.has_embedding() for chunk in chunks)