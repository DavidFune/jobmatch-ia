"""
Nó do LangGraph — análise de compatibilidade entre vaga e perfil.

Nó implementado:
    node_analyze: chama o AnalyzeJobUseCase diretamente (sem HTTP)

Diferença dos outros nós:
- Não chama o api-gateway via HTTP
- Chama o AnalyzeJobUseCase diretamente — está no mesmo serviço
- Precisa de job_id e profile_id do AgentState

Lógica de seleção de vaga:
- Se há apenas uma vaga na sessão → usa ela automaticamente
- Se há múltiplas vagas → LLM identifica qual o usuário quer
- Se não há vagas → orienta o usuário a cadastrar uma vaga
"""

from __future__ import annotations

import logging
import os

from langchain_ollama.llms import OllamaLLM
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.session import AgentState
from src.application.analyze_job import AnalyzeJobInput, AnalyzeJobUseCase
from src.infrastructure.api_clients.api_gateway_client import get_job_status
from src.infrastructure.api_clients.dtos import ApiGatewayNotFoundError
from src.application.nodes.prompts import _SELECT_JOB_PROMPT
logger = logging.getLogger(__name__)


def _build_llm() -> OllamaLLM:
    return OllamaLLM(
        model=os.getenv("LLM_MODEL", "gemma3:4b"),
        base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    )


async def _select_job_id(job_ids: list[str], message: str) -> str:
    """
    Seleciona qual job_id o usuário quer analisar.
    Com uma vaga → retorna direto.
    Com múltiplas → usa LLM para identificar.
    """
    if len(job_ids) == 1:
        return job_ids[0]

    job_list = "\n".join(f"{i}: {job_id}" for i, job_id in enumerate(job_ids))
    llm      = _build_llm()
    prompt   = _SELECT_JOB_PROMPT.format(job_list=job_list, message=message)

    try:
        response = await llm.ainvoke(prompt)
        index    = int(response.strip())
        if 0 <= index < len(job_ids):
            return job_ids[index]
    except (ValueError, IndexError):
        pass

    return job_ids[0]  # fallback para a primeira vaga


async def node_analyze(
    state:   AgentState,
    session: AsyncSession,
) -> AgentState:
    """
    Nó: analyze

    Verifica pré-condições, seleciona a vaga e executa AnalyzeJobUseCase.
    Atualiza last_analysis no estado da sessão para permitir follow-up.

    Pré-condições:
    - profile_id deve existir no estado
    - job_ids deve ter pelo menos uma vaga
    - Job deve estar com status INDEXED no api-gateway
    """
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""
    job_ids      = state.get("job_ids", [])
    profile_id   = state.get("profile_id")

    # ── Valida pré-condições ──────────────────────────────────────────────────

    if not profile_id:
        return {
            **state,
            "error": "Você ainda não tem um perfil cadastrado. "
                     "Cadastre seu perfil primeiro para poder analisar vagas.",
        }

    if not job_ids:
        return {
            **state,
            "error": "Você ainda não cadastrou nenhuma vaga nesta sessão. "
                     "Cadastre uma vaga primeiro para poder analisar.",
        }

    # ── Seleciona a vaga ──────────────────────────────────────────────────────

    try:
        job_id = await _select_job_id(job_ids, last_message)
    except Exception as e:
        logger.error("Falha ao selecionar vaga: %s", e)
        job_id = job_ids[0]

    # ── Verifica se a vaga está indexada ──────────────────────────────────────

    try:
        job_status = await get_job_status(job_id)

        if job_status.status != "indexed":
            return {
                **state,
                "error": f"A vaga ainda não foi indexada (status: {job_status.status}). "
                         f"Aguarde alguns instantes e tente novamente.",
            }
    except ApiGatewayNotFoundError:
        return {
            **state,
            "error": f"Vaga '{job_id}' não encontrada. "
                     f"Verifique se ela foi cadastrada corretamente.",
        }
    except Exception as e:
        logger.warning("Não foi possível verificar status da vaga: %s", e)
        # Continua mesmo sem verificar — o use case vai falhar se não houver chunks

    # ── Executa a análise ─────────────────────────────────────────────────────

    try:
        from src.infrastructure.repositories.sqlalchemy.sqlalchemy_analysis_repository import SQLAlchemyAnalysisRepository
        from src.infrastructure.vector_search.pgvector_search_adapter import PGVectorSearchAdapter
        from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
        from src.infrastructure.llm.ollama_llm_adapter import OllamaLLMAdapter

        use_case = AnalyzeJobUseCase(
            analysis_repository=SQLAlchemyAnalysisRepository(session),
            vector_search=PGVectorSearchAdapter(session),
            llm_port=OllamaLLMAdapter(),
            embedding_port=OllamaEmbeddingAdapter(),
        )

        logger.info(
            "Iniciando análise | job_id=%s profile_id=%s",
            job_id, profile_id,
        )

        output = await use_case.execute(AnalyzeJobInput(
            job_id=job_id,
            profile_id=profile_id,
        ))

        analysis_result = {
            "analysis_id":    output.analysis_id,
            "job_id":         output.job_id,
            "score":          output.score,
            "recommendation": output.recommendation,
            "gaps":           output.gaps,
            "details":        output.details,
        }

        logger.info(
            "Análise concluída | job_id=%s score=%.1f recommendation=%s",
            job_id, output.score, output.recommendation,
        )

        return {
            **state,
            "last_analysis": analysis_result,
            "action_result": analysis_result,
            "error":         None,
        }

    except Exception as e:
        logger.error("Falha na análise | job_id=%s erro=%s", job_id, e)
        return {
            **state,
            "error": f"Não foi possível realizar a análise: {str(e)}",
        }