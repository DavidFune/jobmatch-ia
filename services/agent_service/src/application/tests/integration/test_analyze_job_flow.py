"""
tests/integration/test_analyze_job_flow.py

Testes de integração — Fluxo completo do agent_service.

O que é testado com ferramentas reais:
- OllamaEmbeddingAdapter gera embeddings para as queries fixas
- PGVectorSearchAdapter busca chunks relevantes por similaridade coseno
- OllamaLLMAdapter (gemma3:4b) analisa compatibilidade e retorna score
- SQLAlchemyAnalysisRepository persiste a Analysis no PostgreSQL
- AnalyzeJobUseCase orquestra tudo e retorna output coerente

Cenários:
1. Fluxo completo com perfil compatível com a vaga
2. Score está no intervalo válido (0-100)
3. Recommendation é derivada corretamente do score
4. Analysis é persistida no banco
5. Gaps são uma lista (pode ser vazia para alta compatibilidade)
6. Busca vetorial retorna chunks relevantes antes do LLM

Pré-requisito:
    docker-compose -f docker-compose.yml -f docker-compose.test.yml up -d \
        postgres-test ollama-test
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from sqlalchemy import select

from src.application.analyze_job import AnalyzeJobInput, AnalyzeJobUseCase
from src.domain.analysis import AnalysisId, JobId, ProfileId
from src.domain.value_objects import Recommendation
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.llm.ollama_llm_adapter import OllamaLLMAdapter
from src.infrastructure.repositories.sqlalchemy.models import AnalysisModel
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_analysis_repository import SQLAlchemyAnalysisRepository
from src.infrastructure.vector_search.pgvector_search_adapter import PGVectorSearchAdapter
from src.application.tests.integration.conftest import (
    OLLAMA_URL,
    EMBEDDING_MODEL,
    LLM_MODEL,
    insert_job,
    insert_job_chunks,
    insert_profile,
    insert_profile_chunks,
)


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def embedding_adapter():
    return OllamaEmbeddingAdapter(base_url=OLLAMA_URL, model=EMBEDDING_MODEL)


@pytest.fixture
def llm_adapter():
    return OllamaLLMAdapter(base_url=OLLAMA_URL, model=LLM_MODEL)


@pytest_asyncio.fixture
async def vector_search(db_session):
    return PGVectorSearchAdapter(db_session)


@pytest_asyncio.fixture
async def analysis_repository(db_session):
    return SQLAlchemyAnalysisRepository(db_session)


@pytest_asyncio.fixture
async def use_case(analysis_repository, vector_search, llm_adapter, embedding_adapter):
    return AnalyzeJobUseCase(
        analysis_repository=analysis_repository,
        vector_search=vector_search,
        llm_port=llm_adapter,
        embedding_port=embedding_adapter,
    )


@pytest_asyncio.fixture
async def indexed_job_and_profile(db_session, session_factory, embeddings_model):
    """
    Fixture que prepara Job e Profile indexados com chunks reais no PGVector.
    Usa session_factory para inserts de setup — isolado da db_session do teste.
    """
    job_id     = JobId.new()
    profile_id = ProfileId.new()

    async with session_factory() as setup_session:
        await insert_job(setup_session, job_id)
        await insert_job_chunks(setup_session, job_id, embeddings_model)
        await insert_profile(setup_session, profile_id)
        await insert_profile_chunks(setup_session, profile_id, embeddings_model)

    return job_id, profile_id


# ── Fluxo completo ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_returns_valid_output(use_case, indexed_job_and_profile):
    """
    Fluxo completo: busca vetorial + LLM + persistência.
    O output deve conter todos os campos esperados.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=str(job_id),
        profile_id=str(profile_id),
    ))

    assert output.analysis_id   != ""
    assert output.job_id        == str(job_id)
    assert output.profile_id    == str(profile_id)
    assert output.score         is not None
    assert output.recommendation != ""
    assert isinstance(output.gaps,    list)
    assert isinstance(output.details, dict)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_score_in_valid_range(use_case, indexed_job_and_profile):
    """
    Score deve estar no intervalo válido (0-100).
    Valida que o LLM retornou um valor numérico dentro dos limites do domínio.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=job_id.__str__(),
        profile_id=profile_id.__str__(),
    ))

    assert 0.0 <= output.score <= 100.0


@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_recommendation_matches_score(use_case, indexed_job_and_profile):
    """
    Recommendation deve ser derivada corretamente do score.
    Testa que o domínio aplicou os thresholds corretamente.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=str(job_id),
        profile_id=str(profile_id),
    ))

    expected = Recommendation.from_score(output.score).value
    assert output.recommendation == expected


@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_persists_analysis_in_database(
    use_case, indexed_job_and_profile, db_session
):
    """
    Analysis deve ser persistida no PostgreSQL após a análise.
    Verifica que o repositório salvou corretamente.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=str(job_id),
        profile_id=str(profile_id),
    ))

    await db_session.rollback()
    db_session.expire_all()

    result = await db_session.execute(
        select(AnalysisModel).where(
            AnalysisModel.id == output.analysis_id
        )
    )
    analysis = result.scalar_one_or_none()

    assert analysis is not None
    assert analysis.score          == output.score
    assert analysis.recommendation == output.recommendation


@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_persisted_analysis_has_correct_job_and_profile(
    use_case, indexed_job_and_profile, db_session
):
    """
    Analysis persistida deve referenciar job_id e profile_id corretos.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=str(job_id),
        profile_id=str(profile_id),
    ))

    await db_session.rollback()
    db_session.expire_all()

    result = await db_session.execute(
        select(AnalysisModel).where(
            AnalysisModel.id == output.analysis_id
        )
    )
    analysis = result.scalar_one()

    str_job_id = str(analysis.job_id)
    str_profile_id = str(analysis.profile_id)

    assert str_job_id     == job_id.__str__()
    assert str_profile_id == profile_id.__str__()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_analyze_job_compatible_profile_scores_high(use_case, indexed_job_and_profile):
    """
    Perfil compatível com a vaga deve gerar score alto (>= 74).
    O perfil do conftest foi criado especificamente compatível com a vaga.

    Este é o teste de qualidade do agente — valida que o LLM
    reconhece a compatibilidade real entre os dados.
    """
    job_id, profile_id = indexed_job_and_profile

    output = await use_case.execute(AnalyzeJobInput(
        job_id=job_id.__str__(),
        profile_id=profile_id.__str__(),
    ))

    assert output.score >= 74.0, (
        f"Perfil compatível deveria ter score >= 74, obtido: {output.score}. "
        f"Recommendation: {output.recommendation}. "
        f"Details: {output.details}"
    )


# ── Busca vetorial ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_vector_search_returns_relevant_job_chunks(
    vector_search, embedding_adapter, indexed_job_and_profile
):
    """
    Busca vetorial deve retornar chunks relevantes da vaga.
    Testa o PGVectorSearchAdapter de forma isolada.
    """
    job_id, _ = indexed_job_and_profile

    query_embedding = await embedding_adapter.embed(
        "habilidades técnicas Python AWS backend"
    )

    chunks = await vector_search.search_job_chunks(
        job_id=job_id,
        query_embedding=query_embedding,
        top_k=3,
    )

    assert len(chunks) > 0
    assert all(0.0 <= c.similarity <= 1.0 for c in chunks)
    # Chunks mais relevantes devem mencionar Python ou AWS
    top_content = chunks[0].content.lower()
    assert any(term in top_content for term in ["python", "aws", "fastapi", "backend"])


@pytest.mark.asyncio
@pytest.mark.integration
async def test_vector_search_returns_relevant_profile_chunks(
    vector_search, embedding_adapter, indexed_job_and_profile
):
    """
    Busca vetorial deve retornar chunks relevantes do perfil.
    """
    _, profile_id = indexed_job_and_profile

    query_embedding = await embedding_adapter.embed(
        "requisitos técnicos obrigatórios experiência Python AWS"
    )

    chunks = await vector_search.search_profile_chunks(
        profile_id=profile_id,
        query_embedding=query_embedding,
        top_k=3,
    )

    assert len(chunks) > 0
    assert all(0.0 <= c.similarity <= 1.0 for c in chunks)


@pytest.mark.asyncio
@pytest.mark.integration
async def test_vector_search_ordered_by_similarity(
    vector_search, embedding_adapter, indexed_job_and_profile
):
    """
    Chunks retornados devem estar ordenados por similaridade decrescente.
    """
    job_id, _ = indexed_job_and_profile

    query_embedding = await embedding_adapter.embed("Python FastAPI backend")

    chunks = await vector_search.search_job_chunks(
        job_id=job_id,
        query_embedding=query_embedding,
        top_k=5,
    )

    similarities = [c.similarity for c in chunks]
    assert similarities == sorted(similarities, reverse=True)


# ── Múltiplas análises ────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_multiple_analyses_for_same_job_are_independent(
    use_case, indexed_job_and_profile, db_session
):
    """
    Múltiplas análises do mesmo job/profile devem gerar Analysis independentes.
    Cada chamada persiste uma Analysis nova com ID único.
    """
    job_id, profile_id = indexed_job_and_profile

    output_1 = await use_case.execute(AnalyzeJobInput(
        job_id=str(job_id),
        profile_id=str(profile_id),
    ))

    await db_session.rollback()
    db_session.expire_all()

    output_2 = await use_case.execute(AnalyzeJobInput(
        job_id=job_id.__str__(),
        profile_id=profile_id.__str__(),
    ))

    assert output_1.analysis_id != output_2.analysis_id

    await db_session.rollback()
    db_session.expire_all()

    result = await db_session.execute(
        select(AnalysisModel).where(AnalysisModel.job_id == job_id.__str__())
    )
    analyses = result.scalars().all()
    assert len(analyses) == 2

""" 
ERROR src/application/tests/integration/test_analyze_job_flow.py::test_analyze_job_score_in_valid_range - RuntimeError: Event loop is closed
ERROR src/application/tests/integration/test_analyze_job_flow.py::test_analyze_job_persists_analysis_in_database - RuntimeError: Event loop is closed
ERROR src/application/tests/integration/test_analyze_job_flow.py::test_analyze_job_compatible_profile_scores_high - RuntimeError: Event loop is closed
ERROR src/application/tests/integration/test_analyze_job_flow.py::test_vector_search_returns_relevant_profile_chunks - RuntimeError: Event loop is closed
ERROR src/application/tests/integration/test_analyze_job_flow.py::test_multiple_analyses_for_same_job_are_independent - RuntimeError: Event loop is closed
"""