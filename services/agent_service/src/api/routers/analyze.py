"""
Router FastAPI — endpoint de análise de compatibilidade.

POST /analyze
    Recebe job_id + profile_id do Gradio
    Executa AnalyzeJobUseCase
    Retorna score, recommendation, gaps e details
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import AnalyzeJobRequest, AnalyzeJobResponse, GapResponse
from src.application.analyze_job import AnalyzeJobInput, AnalyzeJobUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_analysis_repository import SQLAlchemyAnalysisRepository
from src.infrastructure.vector_search.pgvector_search_adapter import PGVectorSearchAdapter
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.llm.ollama_llm_adapter import OllamaLLMAdapter

router = APIRouter(prefix="/analyze", tags=["analyze"])


# ── Dependency factories ───────────────────────────────────────────────────────

def get_analysis_repository(session: AsyncSession = Depends(get_session)):
    return SQLAlchemyAnalysisRepository(session)


def get_vector_search(session: AsyncSession = Depends(get_session)):
    return PGVectorSearchAdapter(session)


def get_embedding_adapter():
    return OllamaEmbeddingAdapter()


def get_llm_adapter():
    return OllamaLLMAdapter()


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=AnalyzeJobResponse,
    status_code=200,
    summary="Analisar compatibilidade entre vaga e perfil",
    responses={
        422: {"description": "Job não indexada ou perfil não disponível"},
        503: {"description": "LLM ou serviço de embedding indisponível"},
    },
)
async def analyze_job(
    body:                AnalyzeJobRequest,
    analysis_repository: SQLAlchemyAnalysisRepository = Depends(get_analysis_repository),
    vector_search:       PGVectorSearchAdapter         = Depends(get_vector_search),
    embedding_adapter:   OllamaEmbeddingAdapter        = Depends(get_embedding_adapter),
    llm_adapter:         OllamaLLMAdapter              = Depends(get_llm_adapter),
) -> AnalyzeJobResponse:
    """
    Analisa a compatibilidade entre uma vaga e o perfil do candidato.

    Fluxo:
    1. Busca vetorial cruzada nos chunks indexados pelo workers
    2. LLM analisa o contexto e calcula score (0-100)
    3. Recommendation derivada do score (prioritize/apply/do_not_apply)
    4. Analysis persistida para histórico

    Pré-condições:
    - Job deve estar com status INDEXED (worker_jobs concluiu)
    - Profile deve estar com status INDEXED (worker_profile concluiu)
    """
    use_case = AnalyzeJobUseCase(
        analysis_repository=analysis_repository,
        vector_search=vector_search,
        llm_port=llm_adapter,
        embedding_port=embedding_adapter,
    )

    output = await use_case.execute(AnalyzeJobInput(
        job_id=body.job_id,
        profile_id=body.profile_id,
        top_k=body.top_k,
    ))

    return AnalyzeJobResponse(
        analysis_id=output.analysis_id,
        job_id=output.job_id,
        profile_id=output.profile_id,
        score=output.score,
        recommendation=output.recommendation,
        gaps=[
            GapResponse(
                skill=g["skill"],
                description=g["description"],
                severity=g["severity"],
            )
            for g in output.gaps
        ],
        details=output.details,
    )