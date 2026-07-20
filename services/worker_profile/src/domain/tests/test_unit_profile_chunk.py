"""
tests/domain/test_profile_chunk.py

Testes unitários para ProfileChunk e ProfileChunker.

Cenários cobertos:

ProfileChunk:
- Criação com dados válidos
- Geração de IDs únicos
- Normalização de espaços
- Invariantes: conteúdo vazio, whitespace
- Ciclo de vida do embedding: None → set_embedding → has_embedding
- Erro em vetor vazio

ProfileChunkId:
- new() gera UUID válido
- from_string() com UUID válido
- from_string() com valor inválido

ProfileChunker:
- Classificação por cada categoria via headers
- Fallback para EXPERIENCE sem header
- Múltiplas seções no mesmo texto
- Todos os chunks referenciam o mesmo profile_id
- Chunks sem embedding após chunking
- Descarte de linhas muito curtas
- Texto vazio e só whitespace
- Perfil real PT-BR com as quatro categorias
"""

from __future__ import annotations

import uuid

import pytest

from src.domain.chunk import ProfileChunk, ProfileChunkId
from src.domain.exceptions import EmptyChunkContentError, InvalidUUIDError, ProfileChunkError
from src.domain.services.profile_chunker import ProfileChunker
from src.domain.value_objects import CategoryType


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def profile_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def chunker() -> ProfileChunker:
    return ProfileChunker()


# ── ProfileChunk — criação ────────────────────────────────────────────────────

def test_profile_chunk_create_returns_valid_chunk(profile_id):
    """Chunk criado com dados válidos deve ter os atributos corretos."""
    chunk = ProfileChunk.create(
        profile_id=profile_id,
        category=CategoryType.EXPERIENCE,
        content="Engenheiro Backend com 6 anos de experiência em Python",
    )

    assert chunk.profile_id == profile_id
    assert chunk.category   == CategoryType.EXPERIENCE
    assert chunk.content    == "Engenheiro Backend com 6 anos de experiência em Python"
    assert chunk.embedding  is None
    assert chunk.created_at is not None


def test_profile_chunk_create_generates_unique_ids(profile_id):
    """Dois chunks criados devem ter IDs distintos."""
    chunk_1 = ProfileChunk.create(profile_id=profile_id, category=CategoryType.SKILL, content="Python avançado")
    chunk_2 = ProfileChunk.create(profile_id=profile_id, category=CategoryType.SKILL, content="AWS e Docker")

    assert chunk_1.id != chunk_2.id


def test_profile_chunk_create_strips_whitespace(profile_id):
    """Conteúdo com espaços extras deve ser normalizado."""
    chunk = ProfileChunk.create(
        profile_id=profile_id,
        category=CategoryType.SKILL,
        content="  Python, FastAPI, SQLAlchemy  ",
    )

    assert chunk.content == "Python, FastAPI, SQLAlchemy"


def test_profile_chunk_create_raises_on_empty_content(profile_id):
    """Conteúdo vazio deve lançar EmptyChunkContentError."""
    with pytest.raises(EmptyChunkContentError):
        ProfileChunk.create(profile_id=profile_id, category=CategoryType.EXPERIENCE, content="")


def test_profile_chunk_create_raises_on_whitespace_content(profile_id):
    """Conteúdo só com espaços deve lançar EmptyChunkContentError."""
    with pytest.raises(EmptyChunkContentError):
        ProfileChunk.create(profile_id=profile_id, category=CategoryType.EXPERIENCE, content="   ")


# ── ProfileChunk — embedding ──────────────────────────────────────────────────

def test_profile_chunk_has_no_embedding_after_create(profile_id):
    """Chunk recém-criado não deve ter embedding."""
    chunk = ProfileChunk.create(profile_id=profile_id, category=CategoryType.SKILL, content="Python")

    assert chunk.has_embedding() is False


def test_profile_chunk_set_embedding(profile_id):
    """set_embedding deve atribuir o vetor e has_embedding deve retornar True."""
    chunk  = ProfileChunk.create(profile_id=profile_id, category=CategoryType.SKILL, content="Python")
    vector = [0.1, 0.2, 0.3, 0.4]

    chunk.set_embedding(vector)

    assert chunk.has_embedding() is True
    assert chunk.embedding == vector


def test_profile_chunk_set_embedding_raises_on_empty_vector(profile_id):
    """Vetor vazio deve lançar ProfileChunkError."""
    chunk = ProfileChunk.create(profile_id=profile_id, category=CategoryType.SKILL, content="Python")

    with pytest.raises(ProfileChunkError):
        chunk.set_embedding([])


# ── ProfileChunkId ────────────────────────────────────────────────────────────

def test_profile_chunk_id_new_generates_uuid():
    chunk_id = ProfileChunkId.new()
    assert isinstance(chunk_id.value, uuid.UUID)


def test_profile_chunk_id_from_string_valid():
    raw      = str(uuid.uuid4())
    chunk_id = ProfileChunkId.from_string(raw)
    assert str(chunk_id) == raw


def test_profile_chunk_id_from_string_invalid():
    with pytest.raises(InvalidUUIDError):
        ProfileChunkId.from_string("nao-e-um-uuid")


def test_profile_chunk_id_from_string_empty():
    with pytest.raises(InvalidUUIDError):
        ProfileChunkId.from_string("")


# ── ProfileChunker — classificação por categoria ──────────────────────────────

def test_chunker_classifies_experience(profile_id, chunker):
    """Seção com header de experiência deve gerar chunks EXPERIENCE."""
    text = """
    Experiência Profissional
    Engenheiro Backend Sênior na JC2Sec por 2 anos
    Desenvolvedor Full Stack na E-Smart por 1 ano e 8 meses
    """
    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0
    assert all(c.category == CategoryType.EXPERIENCE for c in chunks)


def test_chunker_classifies_skills(profile_id, chunker):
    """Seção com header de habilidades deve gerar chunks SKILL."""
    text = """
    Habilidades Técnicas
    Python avançado com FastAPI, SQLAlchemy e pytest
    AWS: ECS Fargate, SQS, SNS, CloudFormation, Lambda
    Docker, Docker Compose, PostgreSQL, Redis
    """
    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0
    assert all(c.category == CategoryType.SKILL for c in chunks)


def test_chunker_classifies_achievements(profile_id, chunker):
    """Seção com header de conquistas deve gerar chunks ACHIEVEMENT."""
    text = """
    Conquistas e Resultados
    Elevei a cobertura de testes de 17% para 75% no projeto Cérebro da Lu
    Reduzi o tempo de deploy em 40% através de automação do pipeline CI/CD
    Liderança técnica de time de 3 pessoas no JC2Sec
    """
    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0
    assert all(c.category == CategoryType.ACHIEVEMENT for c in chunks)


def test_chunker_classifies_education(profile_id, chunker):
    """Seção com header de formação deve gerar chunks EDUCATION."""
    text = """
    Formação Acadêmica
    B.Sc. em Sistemas de Informação — UFOP (2019)
    MBA em Arquitetura Full Cycle — Faculdade Full Cycle (2025–2027)
    """
    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0
    assert all(c.category == CategoryType.EDUCATION for c in chunks)


def test_chunker_fallback_to_experience_without_header(profile_id, chunker):
    """Texto sem header reconhecido deve usar EXPERIENCE como fallback."""
    text = "Profissional com sólida experiência em desenvolvimento backend e arquitetura de sistemas."

    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0
    assert all(c.category == CategoryType.EXPERIENCE for c in chunks)


# ── ProfileChunker — múltiplas seções ─────────────────────────────────────────

def test_chunker_handles_multiple_sections(profile_id, chunker):
    """Texto com múltiplas seções deve gerar chunks com categorias distintas."""
    text = """
    Experiência Profissional
    Engenheiro Backend Sênior com foco em Python e AWS

    Habilidades
    Python, FastAPI, SQLAlchemy, AWS, Docker, PostgreSQL

    Conquistas
    Elevei cobertura de testes de 17% para 75% no projeto principal

    Formação
    B.Sc. em Sistemas de Informação — UFOP (2019)
    """
    chunks = chunker.chunk(profile_id, text)
    types  = {c.category for c in chunks}

    assert CategoryType.EXPERIENCE  in types
    assert CategoryType.SKILL       in types
    assert CategoryType.ACHIEVEMENT in types
    assert CategoryType.EDUCATION   in types


def test_chunker_all_chunks_reference_same_profile_id(profile_id, chunker):
    """Todos os chunks devem referenciar o mesmo profile_id."""
    text = """
    Experiência
    Backend Engineer na empresa X

    Habilidades
    Python e AWS
    """
    chunks = chunker.chunk(profile_id, text)

    assert all(c.profile_id == profile_id for c in chunks)


def test_chunker_all_chunks_have_no_embedding(profile_id, chunker):
    """Chunks gerados pelo chunker não devem ter embedding."""
    text = "Engenheiro Backend com experiência em Python e AWS para desenvolvimento de APIs."

    chunks = chunker.chunk(profile_id, text)

    assert all(c.embedding is None for c in chunks)
    assert all(not c.has_embedding() for c in chunks)


# ── ProfileChunker — casos extremos ───────────────────────────────────────────

def test_chunker_discards_very_short_lines(profile_id, chunker):
    """Linhas muito curtas (< MIN_CONTENT_LENGTH) devem ser descartadas."""
    text = """
    Habilidades
    OK
    Python avançado com foco em backend e APIs REST escaláveis
    """
    chunks = chunker.chunk(profile_id, text)

    for chunk in chunks:
        assert len(chunk.content) >= 10


def test_chunker_empty_text_returns_no_chunks(profile_id, chunker):
    """Texto vazio não deve gerar nenhum chunk."""
    chunks = chunker.chunk(profile_id, "")
    assert chunks == []


def test_chunker_only_whitespace_returns_no_chunks(profile_id, chunker):
    """Texto só com espaços e quebras de linha não deve gerar chunks."""
    chunks = chunker.chunk(profile_id, "\n\n   \n\n")
    assert chunks == []


# ── ProfileChunker — perfil real PT-BR ───────────────────────────────────────

def test_chunker_real_profile(profile_id, chunker):
    """
    Teste com texto real de perfil profissional brasileiro.
    Valida que o chunker classifica corretamente as quatro categorias.
    """
    text = """
    Experiência Profissional
    Engenheiro de Software Sênior na JC2Sec (2023–2025)
    Arquitetei e desenvolvi um SaaS de cibersegurança do zero usando Python,
    FastAPI, SQLAlchemy, ECS Fargate, SQS/SNS e CloudFormation.

    Desenvolvedor Full Stack na E-Smart (2021–2023)
    Desenvolvimento end-to-end de SaaS para codificação de rodovias usando
    Python, React, AWS Lambda e PostgreSQL.

    Habilidades Técnicas
    Python avançado: FastAPI, Django, SQLAlchemy, pytest
    AWS: ECS Fargate, Lambda, SQS, SNS, S3, CloudFormation, RDS
    Observabilidade: Datadog, CloudWatch, OpenTelemetry
    IA/ML: LangGraph, Google ADK, Ollama, OpenAI

    Conquistas
    Elevei cobertura de testes de 17% para 75% no projeto Cérebro da Lu
    Migrei sistema de monitoramento de OpenTelemetry para Datadog
    Implementei arquitetura Event-Driven com SQS/SNS no JC2Sec

    Formação
    B.Sc. em Sistemas de Informação — UFOP (2019)
    MBA em Arquitetura Full Cycle — Faculdade Full Cycle (2025–2027)
    """
    chunks = chunker.chunk(profile_id, text)

    assert len(chunks) > 0

    types = {c.category for c in chunks}
    assert CategoryType.EXPERIENCE  in types
    assert CategoryType.SKILL       in types
    assert CategoryType.ACHIEVEMENT in types
    assert CategoryType.EDUCATION   in types

    assert all(chunk.content for chunk in chunks)
    assert all(not chunk.has_embedding() for chunk in chunks)