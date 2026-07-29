"""
AgentState — estado da sessão do agente LangGraph.

Persiste no PostgreSQL entre mensagens — o usuário pode continuar
a conversa em qualquer momento sem perder o contexto.
"""

from __future__ import annotations

from typing import TypedDict


class AgentState(TypedDict):
    """
    Estado completo da sessão do agente LangGraph.

    messages:      histórico da conversa [(role, content), ...]
    session_id:    identificador único da sessão
    profile_id:    UUID do perfil atual — None se não cadastrado
    job_ids:       lista de UUIDs das vagas cadastradas nesta sessão
    last_analysis: última análise realizada — permite follow-up
    intent:        intenção classificada pelo nó classify_intent
    action_result: resultado da ação executada — passado ao format_response
    error:         mensagem de erro se algum nó falhou
    """
    messages:       list[dict]
    session_id:     str
    profile_id:     str | None
    job_ids:        list[str]
    last_analysis:  dict | None
    intent:         str | None
    action_result:  dict | None
    error:          str | None