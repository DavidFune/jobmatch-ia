"""
AgentState — estado da sessão do agente LangGraph.

Persiste no PostgreSQL via chat_sessions.profile_id (UNIQUE).
Restaurado automaticamente no login via JWT → user_id → profile_id.

Campos transientes (intent, action_result, error):
    Não são persistidos — são estado temporário do grafo por turno.
    Sempre retornam None ao carregar do banco.
"""

from __future__ import annotations

from typing import TypedDict


class AgentState(TypedDict):
    """
    Estado completo da sessão do agente LangGraph.

    profile_id:    UUID do perfil — chave da sessão
    user_id:       sub do JWT Keycloak — para chamadas ao api-gateway
    job_ids:       lista de UUIDs das vagas cadastradas nesta sessão
    last_analysis: última análise realizada — permite follow-up
    messages:      histórico da conversa [{role, content}]
    intent:        intenção classificada — transiente, não persiste
    action_result: resultado da ação executada — transiente, não persiste
    error:         mensagem de erro — transiente, não persiste
    """
    profile_id:    str | None
    user_id:       str | None
    token:         str | None
    job_ids:       list[str]
    last_analysis: dict | None
    messages:      list[dict]
    intent:        str | None
    action_result: dict | None
    error:         str | None