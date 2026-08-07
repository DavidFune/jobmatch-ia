"""
Application Service — Use Case: ChatUseCase

Responsabilidade:
- Carregar estado da sessão pelo profile_id (restauração automática no login)
- Adicionar mensagem do usuário ao histórico
- Executar o grafo LangGraph com sessão injetada
- Persistir estado atualizado
- Retornar resposta do agente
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
    profile_id: str        # UUID do perfil — chave da sessão
    user_id:    str        # sub do JWT — para chamadas ao api-gateway
    message:    str


@dataclass(frozen=True)
class ChatOutput:
    profile_id:   str
    response:     str
    intent:       str | None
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
        Processa uma mensagem e retorna a resposta do agente.

        Fluxo:
            1. Carrega estado da sessão pelo profile_id (ou cria novo)
            2. Injeta user_id no estado — api_gateway_client usa para autenticar
            3. Adiciona mensagem do usuário ao histórico
            4. Constrói e executa o grafo LangGraph
            5. Persiste estado atualizado
            6. Retorna resposta + metadados
        """
        import uuid

        # 1. Carrega ou inicializa estado
        state = await self._session_repository.get(uuid.UUID(input_data.profile_id))

        if state is None:
            logger.info("Nova sessão | profile_id=%s", input_data.profile_id)
            state = AgentState(
                profile_id=input_data.profile_id,
                user_id=input_data.user_id,
                job_ids=[],
                last_analysis=None,
                messages=[],
                intent=None,
                action_result=None,
                error=None,
            )

        # 2. Atualiza user_id (pode mudar se token renovado)
        state = {**state, "user_id": input_data.user_id}

        # 3. Adiciona mensagem do usuário
        updated_messages = state["messages"] + [
            {"role": "user", "content": input_data.message}
        ]
        state = {**state, "messages": updated_messages}

        # 4. Constrói e executa grafo
        logger.info(
            "Executando agente | profile_id=%s message=%s",
            input_data.profile_id, input_data.message[:50],
        )
        graph        = build_agent_graph(session=self._db_session)
        result_state = await graph.ainvoke(state)

        # 5. Persiste estado
        await self._session_repository.save(result_state)

        # 6. Extrai resposta do assistente
        messages  = result_state.get("messages", [])
        assistant = next(
            (m for m in reversed(messages) if m.get("role") == "assistant"),
            None,
        )
        response_text = assistant["content"] if assistant else "Não foi possível gerar uma resposta."

        return ChatOutput(
            profile_id=input_data.profile_id,
            response=response_text,
            intent=result_state.get("intent"),
            job_count=len(result_state.get("job_ids", [])),
            has_analysis=result_state.get("last_analysis") is not None,
        )