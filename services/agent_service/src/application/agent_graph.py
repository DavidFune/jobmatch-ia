"""
Agente LangGraph — orquestra o fluxo conversacional do JobMatch AI.

Etapa 1: classify_intent + format_response
Etapa 2: node_add_profile + node_append_profile + node_delete_profile
Etapa 3: node_add_job + node_status
Etapa 4: node_analyze ← ATUAL

Fluxo completo:
    START
      ↓
    classify_intent
      ↓
    route_intent
      ├── add_profile    → node_add_profile
      ├── append_profile → node_append_profile
      ├── delete_profile → node_delete_profile
      ├── add_job        → node_add_job
      ├── status         → node_status
      ├── analyze        → node_analyze
      └── unknown        → format_response
                               ↓ (todos convergem)
                          format_response
                               ↓
                              END
"""

from __future__ import annotations

import logging
import os
from functools import partial

from langchain_ollama.llms import OllamaLLM
from langgraph.graph import StateGraph, START, END
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.session import AgentState
from src.application.nodes.profile_nodes import (
    node_add_profile,
    node_append_profile,
    node_delete_profile,
)
from src.application.nodes.job_nodes import (
    node_add_job,
    node_status,
)
from src.application.nodes.analyze_nodes import node_analyze

logger = logging.getLogger(__name__)

# ── Intenções suportadas ──────────────────────────────────────────────────────

INTENTS = [
    "add_profile",
    "append_profile",
    "delete_profile",
    "add_job",
    "analyze",
    "status",
    "unknown",
]

# ── Prompts ───────────────────────────────────────────────────────────────────

_CLASSIFY_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Classifique a intenção da mensagem do usuário em UMA das categorias abaixo.
Responda APENAS com o nome da categoria, sem explicação.

Categorias:
- add_profile:    usuário quer cadastrar ou substituir seu perfil profissional completo
- append_profile: usuário quer adicionar novas informações ao perfil existente
- delete_profile: usuário quer apagar o perfil
- add_job:        usuário fornece o texto/descrição de uma vaga para cadastrar
- analyze:        usuário quer ver o resultado da análise de compatibilidade com uma vaga já cadastrada
- status:         usuário quer saber o status do perfil ou de uma vaga
- unknown:        intenção não se encaixa em nenhuma das categorias acima

Regra importante:
- Se a mensagem CONTÉM o texto da vaga (empresa, cargo, requisitos) → add_job
- Se a mensagem PEDE análise de uma vaga já cadastrada → analyze

Exemplos:
- "quero cadastrar meu perfil"                                    → add_profile
- "acabei de terminar um bootcamp de AWS"                         → append_profile
- "apague meu perfil"                                             → delete_profile
- "Empresa: TechCorp, Cargo: Backend Python, Requisitos: ..."     → add_job
- "estou me candidatando para essa vaga: [descrição]"             → add_job
- "cadastre essa vaga: [descrição]"                               → add_job
- "adicione essa oportunidade: [descrição]"                       → add_job
- "analise minha compatibilidade com a vaga que cadastrei"        → analyze
- "qual meu score para a última vaga?"                            → analyze
- "meu perfil já foi indexado?"                                   → status
- "qual o status da vaga?"                                        → status

Mensagem do usuário: {message}

Categoria:"""


_FORMAT_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Responda ao usuário de forma amigável, clara e direta em português.

Contexto da sessão:
- Perfil cadastrado: {has_profile}
- Vagas cadastradas: {job_count}
- Última análise disponível: {has_analysis}

Intenção detectada: {intent}
Resultado da ação: {action_result}
Erro (se houver): {error}

Mensagem original do usuário: {message}

Instruções por intenção:
- add_profile:    confirme que o perfil foi recebido e está sendo indexado em background
- append_profile: confirme o que foi adicionado e que o perfil está sendo reindexado
- delete_profile: confirme a exclusão e sugira cadastrar um novo perfil quando quiser
- add_job:        confirme o recebimento da vaga (company + title) e que está sendo indexada
- analyze:        apresente o score (0-100), recomendação (prioritize/apply/do_not_apply)
                  e os gaps principais de forma clara e construtiva
- status:         informe o status atual do perfil e das vagas de forma objetiva
- unknown:        explique o que você pode fazer e peça para reformular

Se houver erro, explique de forma amigável o que aconteceu e o que o usuário pode fazer.

Resposta:"""


# ── Nós base ──────────────────────────────────────────────────────────────────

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
        response_text = "Desculpe, ocorreu um erro. Tente novamente."

    updated_messages = messages + [{"role": "assistant", "content": response_text}]

    return {
        **state,
        "messages":      updated_messages,
        "intent":        None,
        "action_result": None,
        "error":         None,
    }


def route_intent(state: AgentState) -> str:
    """Roteador — decide qual nó de ação executar."""
    routes = {
        "add_profile":    "node_add_profile",
        "append_profile": "node_append_profile",
        "delete_profile": "node_delete_profile",
        "add_job":        "node_add_job",
        "status":         "node_status",
        "analyze":        "node_analyze",
        "unknown":        "format_response",
    }
    intent = state.get("intent", "unknown")
    dest   = routes.get(intent, "format_response")
    logger.info("Roteando | intent=%s → %s", intent, dest)
    return dest


# ── Factory do grafo ──────────────────────────────────────────────────────────

def build_agent_graph(session: AsyncSession):
    """
    Constrói e compila o grafo LangGraph com a sessão injetada.

    A sessão é necessária para o node_analyze que chama
    o AnalyzeJobUseCase diretamente (mesmo serviço).

    Chamado a cada requisição no ChatUseCase para garantir
    que a sessão está fresca — mesmo padrão dos workers.
    """
    # node_analyze precisa da sessão — usa partial para injetar
    analyze_with_session = partial(node_analyze, session=session)

    graph = StateGraph(AgentState)

    # Nós base
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("format_response", format_response)

    # Nós de perfil — Etapa 2
    graph.add_node("node_add_profile",    node_add_profile)
    graph.add_node("node_append_profile", node_append_profile)
    graph.add_node("node_delete_profile", node_delete_profile)

    # Nós de vaga — Etapa 3
    graph.add_node("node_add_job", node_add_job)
    graph.add_node("node_status",  node_status)

    # Nó de análise — Etapa 4
    graph.add_node("node_analyze", analyze_with_session)

    # Arestas
    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", route_intent)

    # Todos os nós de ação convergem para format_response
    for node in [
        "node_add_profile",
        "node_append_profile",
        "node_delete_profile",
        "node_add_job",
        "node_status",
        "node_analyze",
    ]:
        graph.add_edge(node, "format_response")

    graph.add_edge("format_response", END)

    return graph.compile()