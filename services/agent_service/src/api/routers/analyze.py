"""
Router FastAPI — endpoint de análise de compatibilidade.

POST /analyze
    Requer autenticação via JWT (Bearer token).
    profile_id extraído do JWT via get_current_user.
    Recebe apenas job_id — profile_id vem do usuário autenticado.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.auth_middleware import CurrentUser, get_current_user
from src.api.schemas import AnalyzeJobResponse, GapResponse
from src.application.analyze_job import AnalyzeJobInput, AnalyzeJobUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_analysis_repository import SQLAlchemyAnalysisRepository
from src.infrastructure.vector_search.pgvector_search_adapter import PGVectorSearchAdapter
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.llm.ollama_llm_adapter import OllamaLLMAdapter

router = APIRouter(prefix="/analyze", tags=["analyze"])


# ── Schema ────────────────────────────────────────────────────────────────────

class AnalyzeJobRequest(BaseModel):
    """
    profile_id removido do body — vem do JWT via get_current_user.
    Usuário só informa qual vaga quer analisar.
    """
    job_id: str = Field(..., description="UUID da Job a analisar")
    top_k:  int = Field(default=5, ge=1, le=20, description="Chunks por categoria na busca vetorial")


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=AnalyzeJobResponse,
    status_code=200,
    summary="Analisar compatibilidade entre vaga e perfil",
    responses={
        401: {"description": "Token JWT ausente ou inválido"},
        422: {"description": "Job não indexada ou perfil não disponível"},
        503: {"description": "LLM ou serviço de embedding indisponível"},
    },
)
async def analyze_job(
    body:         AnalyzeJobRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session:      AsyncSession = Depends(get_session),
) -> AnalyzeJobResponse:
    """
    Analisa a compatibilidade entre uma vaga e o perfil do candidato.

    profile_id extraído do JWT — o usuário só precisa informar o job_id.

    Fluxo:
    1. Busca vetorial cruzada nos chunks indexados pelos workers
    2. LLM analisa o contexto e calcula score (0-100)
    3. Recommendation derivada do score (prioritize/apply/do_not_apply)
    4. Analysis persistida para histórico

    Pré-condições:
    - Job deve estar com status INDEXED (worker_jobs concluiu)
    - Profile deve estar com status INDEXED (worker_profile concluiu)
    """
    if not current_user.profile_id:
        from fastapi import HTTPException, status
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Perfil não encontrado. Cadastre seu perfil antes de analisar vagas.",
        )

    use_case = AnalyzeJobUseCase(
        analysis_repository=SQLAlchemyAnalysisRepository(session),
        vector_search=PGVectorSearchAdapter(session),
        llm_port=OllamaLLMAdapter(),
        embedding_port=OllamaEmbeddingAdapter(),
    )

    output = await use_case.execute(AnalyzeJobInput(
        job_id=body.job_id,
        profile_id=current_user.profile_id,  # ← vem do JWT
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