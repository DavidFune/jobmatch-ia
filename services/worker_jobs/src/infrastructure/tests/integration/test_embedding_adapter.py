"""
Testes de integração — OllamaEmbeddingAdapter com Ollama real.

O que é testado:
- Geração de embeddings reais via bge-m3:567m
- Dimensão correta dos vetores (1024)
- Batch processing — múltiplos chunks por chamada
- Chunks retornados com embedding preenchido
- Textos diferentes geram vetores diferentes
- Textos similares geram vetores próximos (similaridade coseno)
"""

from __future__ import annotations

import math
import uuid

import pytest

from src.domain.chunk import ChunkType, JobChunk
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.tests.integration.conftest import OLLAMA_URL, EMBEDDING_MODEL

EXPECTED_DIM = 1024


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def adapter():
    return OllamaEmbeddingAdapter(base_url=OLLAMA_URL, model=EMBEDDING_MODEL)


def make_chunk(content: str) -> JobChunk:
    return JobChunk.create(
        job_id=uuid.uuid4(),
        chunk_type=ChunkType.REQUIREMENT,
        content=content,
    )


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Calcula similaridade coseno entre dois vetores."""
    dot     = sum(x * y for x, y in zip(a, b))
    norm_a  = math.sqrt(sum(x ** 2 for x in a))
    norm_b  = math.sqrt(sum(x ** 2 for x in b))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


# ── Testes de geração ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_embed_batch_returns_chunks_with_embeddings(adapter):
    """Chunks retornados devem ter embedding preenchido."""
    chunks = [make_chunk("Python avançado com foco em backend e APIs")]

    result = await adapter.embed_batch(chunks)

    assert all(chunk.has_embedding() for chunk in result)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_embed_batch_returns_correct_dimension(adapter):
    """Vetores gerados pelo bge-m3:567m devem ter 1024 dimensões."""
    chunks = [make_chunk("Experiência com AWS Lambda e SQS")]

    result = await adapter.embed_batch(chunks)

    assert len(result[0].embedding) == EXPECTED_DIM


@pytest.mark.asyncio
@pytest.mark.integration
async def test_embed_batch_processes_multiple_chunks(adapter):
    """Batch com múltiplos chunks deve gerar embeddings para todos."""
    chunks = [
        make_chunk("Python avançado com foco em APIs"),
        make_chunk("Experiência com AWS SQS e Lambda"),
        make_chunk("Conhecimento em LangGraph ou LangChain"),
    ]

    result = await adapter.embed_batch(chunks)

    assert len(result) == 3
    assert all(chunk.has_embedding() for chunk in result)
    assert all(len(chunk.embedding) == EXPECTED_DIM for chunk in result)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_embed_batch_empty_list_returns_empty(adapter):
    """Lista vazia não deve causar erro."""
    result = await adapter.embed_batch([])
    assert result == []


@pytest.mark.asyncio
@pytest.mark.integration
async def test_embed_batch_preserves_chunk_order(adapter):
    """A ordem dos chunks deve ser preservada após o batch."""
    contents = [
        "Python avançado",
        "AWS Lambda e SQS",
        "LangGraph e LangChain",
    ]
    chunks = [make_chunk(c) for c in contents]

    result = await adapter.embed_batch(chunks)

    for original, returned in zip(chunks, result):
        assert original.content == returned.content


# ── Testes de qualidade dos vetores ───────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_different_texts_produce_different_vectors(adapter):
    """Textos diferentes devem gerar vetores distintos."""
    chunks = [
        make_chunk("Python avançado com foco em backend"),
        make_chunk("Experiência com infraestrutura AWS e Kubernetes"),
    ]

    result = await adapter.embed_batch(chunks)

    v1 = result[0].embedding
    v2 = result[1].embedding
    assert v1 != v2


@pytest.mark.asyncio
@pytest.mark.integration
async def test_similar_texts_produce_similar_vectors(adapter):
    """
    Textos semanticamente similares devem ter alta similaridade coseno.
    bge-m3:567m é um modelo multilingual de alta qualidade — threshold 0.85.
    """
    chunks = [
        make_chunk("Experiência com Python e FastAPI para desenvolvimento de APIs REST"),
        make_chunk("Conhecimento em Python e FastAPI para construção de APIs RESTful"),
    ]

    result = await adapter.embed_batch(chunks)

    similarity = cosine_similarity(result[0].embedding, result[1].embedding)
    assert similarity > 0.85, f"Similaridade esperada > 0.85, obtida: {similarity:.4f}"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_unrelated_texts_produce_distant_vectors(adapter):
    """
    Textos semanticamente diferentes devem ter baixa similaridade coseno.
    """
    chunks = [
        make_chunk("Python avançado para desenvolvimento de APIs REST com FastAPI"),
        make_chunk("Culinária brasileira: receita de feijoada com arroz e farofa"),
    ]

    result = await adapter.embed_batch(chunks)

    similarity = cosine_similarity(result[0].embedding, result[1].embedding)
    assert similarity < 0.7, f"Similaridade esperada < 0.7, obtida: {similarity:.4f}"


@pytest.mark.asyncio
@pytest.mark.integration
async def test_same_text_produces_same_vector(adapter):
    """
    O mesmo texto deve gerar sempre o mesmo vetor — modelo determinístico.
    """
    content = "Experiência com Python e FastAPI"
    chunks_1 = [make_chunk(content)]
    chunks_2 = [make_chunk(content)]

    result_1 = await adapter.embed_batch(chunks_1)
    result_2 = await adapter.embed_batch(chunks_2)

    assert result_1[0].embedding == result_2[0].embedding