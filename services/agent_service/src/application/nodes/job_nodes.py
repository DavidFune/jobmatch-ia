"""
Nós do LangGraph — operações de vagas.

Nós implementados:
    node_add_job: POST /jobs via api-gateway
    node_status:  GET /jobs/{job_id}/status + GET /profile via api-gateway

Cada nó:
1. Extrai informações necessárias da mensagem via LLM
2. Chama o api-gateway via api_gateway_client
3. Atualiza o AgentState com o resultado
4. Passa para format_response via action_result
"""

from __future__ import annotations

import logging
import os

from langchain_ollama.llms import OllamaLLM

from src.domain.session import AgentState
from src.infrastructure.api_clients.api_gateway_client import (
    create_job,
    get_job_status,
    get_profile,
)
from src.infrastructure.api_clients.dtos import (
    CreateJobInput,
    ApiGatewayError,
    ApiGatewayNotFoundError,
)

from src.application.nodes.prompts import (
    _EXTRACT_JOB_PROMPT
)

logger = logging.getLogger(__name__)


def _build_llm() -> OllamaLLM:
    return OllamaLLM(
        model=os.getenv("LLM_MODEL", "gemma3:4b"),
        base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    )


async def _extract_job_info(message: str) -> dict:
    """Usa o LLM para extrair company, title e text da mensagem do usuário."""
    import json
    import re

    llm    = _build_llm()
    prompt = _EXTRACT_JOB_PROMPT.format(message=message)

    try:
        response   = await llm.ainvoke(prompt)
        json_match = re.search(r'\{.*\}', response, re.DOTALL)
        if not json_match:
            raise ValueError("Nenhum JSON encontrado na resposta do LLM.")
        return json.loads(json_match.group())
    except Exception as e:
        logger.error("Falha ao extrair informações da vaga: %s", e)
        # Fallback — usa a mensagem completa como texto da vaga
        return {
            "company": "Não informado",
            "title":   "Não informado",
            "text":    message,
        }


# ── Nós ───────────────────────────────────────────────────────────────────────

async def node_add_job(state: AgentState) -> AgentState:
    """
    Nó: add_job

    Extrai informações da vaga da mensagem e chama POST /jobs.
    Adiciona o job_id à lista de vagas da sessão.
    """
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    try:
        # Extrai company, title e text da mensagem
        job_info = await _extract_job_info(last_message)

        company = job_info.get("company", "Não informado")
        title   = job_info.get("title",   "Não informado")
        text    = job_info.get("text",    last_message)

        if not text.strip():
            return {
                **state,
                "error": "Não consegui extrair o texto da vaga da sua mensagem. "
                         "Por favor, envie a descrição completa da vaga.",
            }

        logger.info("Criando vaga | company=%s title=%s", company, title)

        result  = await create_job(CreateJobInput(
            company=company,
            title=title,
            original_text=text,
        ))

        # Adiciona job_id à lista da sessão
        job_ids = list(state.get("job_ids", []))
        job_ids.append(result.job_id)

        logger.info("Vaga criada | job_id=%s status=%s", result.job_id, result.status)

        return {
            **state,
            "job_ids":       job_ids,
            "action_result": {
                "job_id":  result.job_id,
                "company": company,
                "title":   title,
                "status":  result.status,
            },
            "error": None,
        }

    except ApiGatewayError as e:
        logger.error("Falha ao criar vaga: %s", e)
        return {
            **state,
            "error": f"Não foi possível cadastrar a vaga: {e.detail}",
        }
    except Exception as e:
        logger.error("Erro inesperado ao criar vaga: %s", e)
        return {
            **state,
            "error": "Ocorreu um erro inesperado ao cadastrar a vaga. Tente novamente.",
        }


async def node_status(state: AgentState) -> AgentState:
    """
    Nó: status

    Consulta o status do perfil e/ou das vagas cadastradas.
    Se o usuário mencionar uma vaga específica, busca o status dela.
    Caso contrário, retorna o status de todas as vagas + perfil.
    """
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""
    job_ids      = state.get("job_ids", [])

    status_info: dict = {}

    try:
        # Status do perfil
        if state.get("profile_id"):
            try:
                profile = await get_profile()
                status_info["profile"] = {
                    "profile_id": profile.profile_id,
                    "status":     profile.status,
                    "total_chunks": profile.total_chunks,
                }
            except ApiGatewayNotFoundError:
                status_info["profile"] = {"status": "não encontrado"}
        else:
            status_info["profile"] = {"status": "não cadastrado"}

        # Status das vagas
        if job_ids:
            jobs_status = []
            for job_id in job_ids:
                try:
                    job = await get_job_status(job_id)
                    jobs_status.append({
                        "job_id":       job.job_id,
                        "status":       job.status,
                        "error_reason": job.error_reason,
                    })
                except ApiGatewayNotFoundError:
                    jobs_status.append({
                        "job_id": job_id,
                        "status": "não encontrado",
                    })
            status_info["jobs"] = jobs_status
        else:
            status_info["jobs"] = []

        logger.info(
            "Status consultado | profile=%s jobs=%d",
            status_info["profile"].get("status"), len(status_info.get("jobs", [])),
        )

        return {
            **state,
            "action_result": status_info,
            "error":         None,
        }

    except Exception as e:
        logger.error("Erro ao consultar status: %s", e)
        return {
            **state,
            "error": "Não foi possível consultar o status. Tente novamente.",
        }