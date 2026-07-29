"""
Nós do LangGraph — operações de perfil profissional.

Nós implementados:
    node_add_profile:    POST /profile via api-gateway
    node_append_profile: POST /profile/append via api-gateway
    node_delete_profile: DELETE /profile via api-gateway

Cada nó:
1. Extrai informações necessárias da mensagem do usuário via LLM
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
    append_profile,
    create_profile,
    delete_profile,
)
from src.infrastructure.api_clients.dtos import (
    AppendProfileInput,
    CreateProfileInput,
    ApiGatewayError,
    ApiGatewayNotFoundError,
)
from src.application.nodes.prompts import (
    _EXTRACT_APPEND_TEXT_PROMPT,
    _EXTRACT_PROFILE_TEXT_PROMPT
)

logger = logging.getLogger(__name__)


def _build_llm() -> OllamaLLM:
    return OllamaLLM(
        model=os.getenv("LLM_MODEL", "gemma3:4b"),
        base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    )


async def _extract_text(prompt_template: str, message: str) -> str:
    """Usa o LLM para extrair o texto relevante da mensagem do usuário."""
    llm    = _build_llm()
    prompt = prompt_template.format(message=message)
    result = await llm.ainvoke(prompt)
    return result.strip()


# ── Nós ───────────────────────────────────────────────────────────────────────

async def node_add_profile(state: AgentState) -> AgentState:
    """
    Nó: add_profile

    Extrai o texto do perfil da mensagem e chama POST /profile.
    Atualiza profile_id no estado da sessão.
    """
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    try:
        # Extrai o texto do perfil da mensagem natural
        profile_text = await _extract_text(
            _EXTRACT_PROFILE_TEXT_PROMPT, last_message
        )

        if not profile_text:
            return {
                **state,
                "error": "Não consegui extrair o conteúdo do perfil da sua mensagem. "
                         "Por favor, envie o texto do seu perfil profissional.",
            }

        logger.info("Criando perfil | chars=%d", len(profile_text))

        # Chama o api-gateway
        result = await create_profile(CreateProfileInput(text=profile_text))

        logger.info("Perfil criado | profile_id=%s status=%s", result.profile_id, result.status)

        return {
            **state,
            "profile_id":    result.profile_id,
            "action_result": {
                "profile_id":     result.profile_id,
                "status":         result.status,
                "is_new_profile": result.is_new_profile,
            },
            "error": None,
        }

    except ApiGatewayError as e:
        logger.error("Falha ao criar perfil: %s", e)
        return {
            **state,
            "error": f"Não foi possível cadastrar o perfil: {e.detail}",
        }
    except Exception as e:
        logger.error("Erro inesperado ao criar perfil: %s", e)
        return {
            **state,
            "error": "Ocorreu um erro inesperado ao cadastrar o perfil. Tente novamente.",
        }


async def node_append_profile(state: AgentState) -> AgentState:
    """
    Nó: append_profile

    Extrai o novo conteúdo da mensagem e chama POST /profile/append.
    Não altera o profile_id — o perfil já existe.
    """
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    # Verifica se existe perfil para fazer append
    if not state.get("profile_id"):
        return {
            **state,
            "error": "Você ainda não tem um perfil cadastrado. "
                     "Envie seu perfil completo primeiro antes de adicionar informações.",
        }

    try:
        # Extrai apenas o novo conteúdo da mensagem
        new_content = await _extract_text(
            _EXTRACT_APPEND_TEXT_PROMPT, last_message
        )

        if not new_content:
            return {
                **state,
                "error": "Não consegui extrair o conteúdo a ser adicionado. "
                         "Por favor, descreva o que deseja adicionar ao seu perfil.",
            }

        logger.info(
            "Adicionando ao perfil | profile_id=%s chars=%d",
            state["profile_id"], len(new_content),
        )

        # Chama o api-gateway
        result = await append_profile(AppendProfileInput(text=new_content))

        logger.info(
            "Perfil atualizado | profile_id=%s status=%s",
            result.profile_id, result.status,
        )

        return {
            **state,
            "profile_id":    result.profile_id,
            "action_result": {
                "profile_id":  result.profile_id,
                "status":      result.status,
                "new_content": new_content,
            },
            "error": None,
        }

    except ApiGatewayNotFoundError:
        return {
            **state,
            "error": "Perfil não encontrado. Cadastre seu perfil primeiro.",
        }
    except ApiGatewayError as e:
        logger.error("Falha ao adicionar ao perfil: %s", e)
        return {
            **state,
            "error": f"Não foi possível atualizar o perfil: {e.detail}",
        }
    except Exception as e:
        logger.error("Erro inesperado ao adicionar ao perfil: %s", e)
        return {
            **state,
            "error": "Ocorreu um erro inesperado ao atualizar o perfil. Tente novamente.",
        }


async def node_delete_profile(state: AgentState) -> AgentState:
    """
    Nó: delete_profile

    Chama DELETE /profile e limpa profile_id do estado da sessão.
    """
    if not state.get("profile_id"):
        return {
            **state,
            "error": "Você não tem um perfil cadastrado para remover.",
        }

    try:
        logger.info("Deletando perfil | profile_id=%s", state["profile_id"])

        result = await delete_profile()

        logger.info("Perfil deletado | profile_id=%s", result.profile_id)

        return {
            **state,
            "profile_id":    None,      # limpa o profile_id da sessão
            "last_analysis": None,      # análises anteriores ficam inválidas
            "action_result": {
                "profile_id": result.profile_id,
                "deleted":    result.deleted,
            },
            "error": None,
        }

    except ApiGatewayNotFoundError:
        # Perfil já foi deletado — limpa o estado da sessão mesmo assim
        return {
            **state,
            "profile_id":    None,
            "last_analysis": None,
            "action_result": {"deleted": True, "note": "Perfil já havia sido removido."},
            "error": None,
        }
    except ApiGatewayError as e:
        logger.error("Falha ao deletar perfil: %s", e)
        return {
            **state,
            "error": f"Não foi possível remover o perfil: {e.detail}",
        }
    except Exception as e:
        logger.error("Erro inesperado ao deletar perfil: %s", e)
        return {
            **state,
            "error": "Ocorreu um erro inesperado ao remover o perfil. Tente novamente.",
        }