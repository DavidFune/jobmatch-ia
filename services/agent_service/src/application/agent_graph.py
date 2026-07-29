"""
Agente LangGraph — orquestra o fluxo conversacional do JobMatch AI.

Etapa 1: classify_intent + format_response
Etapa 2: node_add_profile + node_append_profile + node_delete_profile ← ATUAL

Fluxo:
    START
      ↓
    classify_intent
      ↓
    route_intent ──────────────────────────────────┐
      ↓                                             │
    node_add_profile    (intent: add_profile)       │
    node_append_profile (intent: append_profile)    │
    node_delete_profile (intent: delete_profile)    │
    [Etapa 3: node_add_job, node_status]            │
    [Etapa 4: node_analyze]                         │
      ↓                                             │
    format_response ◄──────────────────────────────┘
      ↓
    END
"""

from __future__ import annotations

import logging
import os

from langchain_ollama.llms import OllamaLLM
from langgraph.graph import StateGraph, START, END

from src.domain.session import AgentState
from src.application.nodes.profile_nodes import (
    node_add_profile,
    node_append_profile,
    node_delete_profile,
)

from src.application.prompts.agent_graph import (
    _CLASSIFY_PROMPT,
    _FORMAT_PROMPT,
    INTENTS
)
logger = logging.getLogger(__name__)

# ── Nós base do grafo ─────────────────────────────────────────────────────────

def _build_llm() -> OllamaLLM:
    return OllamaLLM(
        model=os.getenv("LLM_MODEL", "gemma3:4b"),
        base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    )


async def classify_intent(state: AgentState) -> AgentState:
    """Nó 1 — classifica a intenção da última mensagem do usuário."""
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    if not last_message:
        return {**state, "intent": "unknown"}

    llm    = _build_llm()
    prompt = _CLASSIFY_PROMPT.format(message=last_message)

    try:
        response = await llm.ainvoke(prompt)
        intent   = response.strip().lower()
        if intent not in INTENTS:
            intent = "unknown"
        logger.info("Intenção classificada | intent=%s", intent)
    except Exception as e:
        logger.error("Falha ao classificar intenção: %s", e)
        intent = "unknown"

    return {**state, "intent": intent}


async def format_response(state: AgentState) -> AgentState:
    """Nó final — gera resposta em linguagem natural para o usuário."""
    messages     = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    llm    = _build_llm()
    prompt = _FORMAT_PROMPT.format(
        has_profile="Sim" if state.get("profile_id") else "Não",
        job_count=len(state.get("job_ids", [])),
        has_analysis="Sim" if state.get("last_analysis") else "Não",
        intent=state.get("intent", "unknown"),
        action_result=state.get("action_result") or "Nenhuma ação executada",
        error=state.get("error") or "Nenhum",
        message=last_message,
    )

    try:
        response_text = (await llm.ainvoke(prompt)).strip()
    except Exception as e:
        logger.error("Falha ao formatar resposta: %s", e)
        response_text = "Desculpe, ocorreu um erro ao processar sua mensagem. Tente novamente."

    updated_messages = messages + [{"role": "assistant", "content": response_text}]

    return {
        **state,
        "messages":      updated_messages,
        "intent":        None,
        "action_result": None,
        "error":         None,
    }


def route_intent(state: AgentState) -> str:
    """
    Roteador — decide qual nó de ação executar baseado na intenção.

    Etapa 1: unknown → format_response (direto)
    Etapa 2: add_profile, append_profile, delete_profile → nós de perfil
    Etapa 3: add_job, status → nós de vaga (a implementar)
    Etapa 4: analyze → nó de análise (a implementar)
    """
    routes = {
        "add_profile":    "node_add_profile",
        "append_profile": "node_append_profile",
        "delete_profile": "node_delete_profile",
        "add_job":        "format_response",   # Etapa 3
        "analyze":        "format_response",   # Etapa 4
        "status":         "format_response",   # Etapa 3
        "unknown":        "format_response",
    }
    intent = state.get("intent", "unknown")
    dest   = routes.get(intent, "format_response")
    logger.info("Roteando | intent=%s → %s", intent, dest)
    return dest


# ── Construção do grafo ───────────────────────────────────────────────────────

def build_agent_graph():
    """
    Constrói e compila o grafo LangGraph do agente.

    Etapa 1: START → classify_intent → format_response → END
    Etapa 2: + node_add_profile, node_append_profile, node_delete_profile
    """
    graph = StateGraph(AgentState)

    # Nós base
    graph.add_node("classify_intent",    classify_intent)
    graph.add_node("format_response",    format_response)

    # Nós de perfil — Etapa 2
    graph.add_node("node_add_profile",    node_add_profile)
    graph.add_node("node_append_profile", node_append_profile)
    graph.add_node("node_delete_profile", node_delete_profile)

    # Arestas
    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", route_intent)

    # Todos os nós de ação convergem para format_response
    graph.add_edge("node_add_profile",    "format_response")
    graph.add_edge("node_append_profile", "format_response")
    graph.add_edge("node_delete_profile", "format_response")
    graph.add_edge("format_response",     END)

    return graph.compile()


agent_graph = build_agent_graph()