"""
Application Service — Use Case: ChatUseCase

Responsabilidade:
- Carregar o estado da sessão do banco
- Adicionar a nova mensagem do usuário ao histórico
- Construir e executar o grafo LangGraph com a sessão injetada
- Persistir o estado atualizado
- Retornar a resposta do agente
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.agent_graph import build_agent_graph
from src.domain.ports.session_repository import SessionRepository
from src.domain.session import AgentState

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatInput:
    session_id: str
    message:    str


@dataclass(frozen=True)
class ChatOutput:
    session_id:   str
    response:     str
    intent:       str | None
    profile_id:   str | None
    job_count:    int
    has_analysis: bool


class ChatUseCase:

    def __init__(
        self,
        session_repository: SessionRepository,
        db_session:         AsyncSession,
    ) -> None:
        self._session_repository = session_repository
        self._db_session         = db_session

    async def execute(self, input_data: ChatInput) -> ChatOutput:
        """
        Processa uma mensagem do usuário e retorna a resposta do agente.

        Fluxo:
            1. Carrega estado da sessão (ou cria novo)
            2. Adiciona mensagem do usuário ao histórico
            3. Constrói grafo com sessão injetada
            4. Executa o grafo LangGraph
            5. Persiste estado atualizado
            6. Retorna resposta + metadados da sessão
        """
        # 1. Carrega ou inicializa estado da sessão
        state = await self._session_repository.get(input_data.session_id)

        if state is None:
            logger.info("Nova sessão | session_id=%s", input_data.session_id)
            state = AgentState(
                session_id=input_data.session_id,
                profile_id=None,
                job_ids=[],
                last_analysis=None,
                messages=[],
                intent=None,
                action_result=None,
                error=None,
            )

        # 2. Adiciona mensagem do usuário
        updated_messages = state["messages"] + [
            {"role": "user", "content": input_data.message}
        ]
        state = {**state, "messages": updated_messages}

        # 3. Constrói grafo com sessão injetada
        # A sessão é necessária para o node_analyze
        graph = build_agent_graph(session=self._db_session)

        # 4. Executa o grafo
        logger.info(
            "Executando agente | session_id=%s message=%s",
            input_data.session_id, input_data.message[:50],
        )
        result_state = await graph.ainvoke(state)

        # 5. Persiste estado atualizado
        await self._session_repository.save(result_state)

        # 6. Extrai resposta do assistente
        messages  = result_state.get("messages", [])
        assistant = next(
            (m for m in reversed(messages) if m.get("role") == "assistant"),
            None,
        )
        response_text = assistant["content"] if assistant else "Não foi possível gerar uma resposta."

        logger.info(
            "Resposta gerada | session_id=%s",
            input_data.session_id,
        )

        return ChatOutput(
            session_id=input_data.session_id,
            response=response_text,
            intent=result_state.get("intent"),
            profile_id=result_state.get("profile_id"),
            job_count=len(result_state.get("job_ids", [])),
            has_analysis=result_state.get("last_analysis") is not None,
        )