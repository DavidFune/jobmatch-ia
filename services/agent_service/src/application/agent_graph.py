"""
Agente LangGraph — orquestra o fluxo conversacional do JobMatch AI.

Etapa 1: classify_intent + format_response
    O agente entende a intenção do usuário e responde em linguagem natural.

Intenções suportadas nesta etapa:
    - add_profile:     adicionar perfil profissional
    - append_profile:  incrementar perfil com novas experiências
    - delete_profile:  apagar perfil
    - add_job:         cadastrar nova vaga
    - analyze:         analisar compatibilidade com uma vaga
    - status:          verificar status do perfil/vaga
    - unknown:         intenção não reconhecida

Fluxo do grafo:
    START → classify_intent → route → [nó de ação] → format_response → END
"""

from __future__ import annotations

import logging
import os

from langchain_ollama.llms import OllamaLLM
from langgraph.graph import StateGraph, START, END

from src.domain.session import AgentState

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

# ── Prompt de classificação ───────────────────────────────────────────────────

_CLASSIFY_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Classifique a intenção da mensagem do usuário em UMA das categorias abaixo.
Responda APENAS com o nome da categoria, sem explicação.

Categorias:
- add_profile:    usuário quer cadastrar ou substituir seu perfil profissional
- append_profile: usuário quer adicionar informações ao perfil existente (curso, certificação, experiência nova)
- delete_profile: usuário quer apagar o perfil
- add_job:        usuário quer cadastrar uma nova vaga para análise
- analyze:        usuário quer analisar a compatibilidade com uma vaga
- status:         usuário quer saber o status do perfil ou de uma vaga
- unknown:        intenção não se encaixa em nenhuma das categorias acima

Mensagem do usuário: {message}

Categoria:"""

# ── Prompt de resposta ────────────────────────────────────────────────────────

_FORMAT_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Responda ao usuário em linguagem natural, de forma amigável e direta.

Contexto da sessão:
- Perfil cadastrado: {has_profile}
- Vagas cadastradas: {job_count}
- Última análise: {has_analysis}

Intenção detectada: {intent}
Resultado da ação: {action_result}
Erro (se houver): {error}

Mensagem original do usuário: {message}

Instruções por intenção:
- add_profile/append_profile: confirme que o perfil foi recebido e está sendo indexado
- delete_profile: confirme a exclusão e oriente o próximo passo
- add_job: confirme o recebimento da vaga e que está sendo indexada
- analyze: apresente o score, a recomendação e os gaps de forma clara
- status: informe o status atual do perfil/vagas
- unknown: explique que não entendeu e peça para reformular

Resposta:"""


# ── Nós do grafo ──────────────────────────────────────────────────────────────

def build_llm() -> OllamaLLM:
    return OllamaLLM(
        model=os.getenv("LLM_MODEL", "gemma3:4b"),
        base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
    )


async def classify_intent(state: AgentState) -> AgentState:
    """
    Nó 1 — classifica a intenção da última mensagem do usuário.
    Usa o LLM para entender linguagem natural.
    """
    messages = state.get("messages", [])
    if not messages:
        return {**state, "intent": "unknown"}

    last_message = messages[-1].get("content", "")

    llm    = build_llm()
    prompt = _CLASSIFY_PROMPT.format(message=last_message)

    try:
        response = await llm.ainvoke(prompt)
        intent   = response.strip().lower()

        # Garante que a resposta é uma intenção válida
        if intent not in INTENTS:
            intent = "unknown"

        logger.info("Intenção classificada | intent=%s message=%s", intent, last_message[:50])

    except Exception as e:
        logger.error("Falha ao classificar intenção: %s", e)
        intent = "unknown"

    return {**state, "intent": intent}


async def format_response(state: AgentState) -> AgentState:
    """
    Nó final — gera resposta em linguagem natural para o usuário.
    Usa o LLM com o contexto completo da sessão.
    """
    messages = state.get("messages", [])
    last_message = messages[-1].get("content", "") if messages else ""

    llm    = build_llm()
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
        response = await llm.ainvoke(prompt)
        response_text = response.strip()
    except Exception as e:
        logger.error("Falha ao formatar resposta: %s", e)
        response_text = "Desculpe, ocorreu um erro ao processar sua mensagem. Tente novamente."

    # Adiciona resposta do assistente ao histórico
    updated_messages = messages + [{"role": "assistant", "content": response_text}]

    return {
        **state,
        "messages": updated_messages,
        "intent":        None,  # limpa para próximo turno
        "action_result": None,
        "error":         None,
    }


def route_intent(state: AgentState) -> str:
    """
    Roteador — decide qual nó de ação executar baseado na intenção.
    Etapa 1: todos os intents vão direto para format_response.
    Nas próximas etapas, cada intent terá seu próprio nó de ação.
    """
    intent = state.get("intent", "unknown")

    # Etapa 1 — rota direta para format_response
    # Etapas seguintes adicionarão nós específicos aqui
    return "format_response"


# ── Construção do grafo ───────────────────────────────────────────────────────

def build_agent_graph() -> StateGraph:
    """
    Constrói e compila o grafo LangGraph do agente.

    Etapa 1:
        START → classify_intent → format_response → END

    Próximas etapas adicionarão nós de ação entre classify e format:
        START → classify_intent → [ação] → format_response → END
    """
    graph = StateGraph(AgentState)

    # Nós
    graph.add_node("classify_intent", classify_intent)
    graph.add_node("format_response", format_response)

    # Arestas
    graph.add_edge(START, "classify_intent")
    graph.add_conditional_edges("classify_intent", route_intent)
    graph.add_edge("format_response", END)

    return graph.compile()


# Instância compilada — criada uma vez, reutilizada por todas as requisições
agent_graph = build_agent_graph()