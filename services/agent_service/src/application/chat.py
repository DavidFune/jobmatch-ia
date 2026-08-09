"""
Application Service — Use Case: ChatUseCase

Responsabilidade:
- Carregar estado da sessão pelo profile_id (ou inicializar se não existe)
- Adicionar mensagem do usuário ao histórico
- Executar o grafo LangGraph com sessão injetada
- Persistir estado atualizado
- Retornar resposta do agente

Fluxo quando profile_id=None (primeira interação):
    - Cria AgentState vazio sem buscar no banco
    - Grafo executa — se o usuário cadastrar perfil, node_add_profile
      retorna profile_id no AgentState
    - ChatUseCase persiste sessão com o novo profile_id

Fluxo quando profile_id existe (interações seguintes):
    - Busca sessão existente pelo profile_id
    - Se não encontra (sessão resetada) → inicializa estado com profile_id
    - Grafo executa com contexto restaurado
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.agent_graph import build_agent_graph
from src.domain.ports.session_repository import SessionRepository
from src.domain.session import AgentState

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChatInput:
    profile_id: str | None    # None na primeira interação — ainda sem perfil
    user_id:    str           # user_id recuperado no token
    token:      str           # JWT completo — Bearer token para o api-gateway
    message:    str


@dataclass(frozen=True)
class ChatOutput:
    profile_id:   str | None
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
            1. Se profile_id existe → busca sessão no banco
               Se profile_id é None → inicializa estado vazio
            2. Injeta user_id (JWT) no estado
            3. Adiciona mensagem do usuário ao histórico
            4. Constrói e executa o grafo LangGraph
            5. Persiste estado se profile_id disponível (novo ou existente)
            6. Retorna resposta + metadados
        """
        # 1. Carrega ou inicializa estado
        state = await self._load_or_init_state(input_data)

        # 2. Atualiza user_id (JWT sempre fresco)
        state = {**state, "user_id": input_data.user_id}

        # 3. Adiciona mensagem do usuário
        updated_messages = state["messages"] + [
            {"role": "user", "content": input_data.message}
        ]
        state = {**state, "messages": updated_messages}

        # 4. Constrói e executa grafo
        logger.info(
            "Executando agente | profile_id=%s message=%s",
            input_data.profile_id or "novo", input_data.message[:50],
        )
        graph        = build_agent_graph(session=self._db_session)
        result_state = await graph.ainvoke(state)

        print(result_state)

        # 5. Persiste estado se há profile_id (pode ter sido criado pelo grafo)
        result_profile_id = result_state.get("profile_id")
        if result_profile_id:
            await self._session_repository.save(result_state)
            logger.info("Sessão persistida | profile_id=%s", result_profile_id)

        # 6. Extrai resposta do assistente
        messages  = result_state.get("messages", [])
        assistant = next(
            (m for m in reversed(messages) if m.get("role") == "assistant"),
            None,
        )
        response_text = (
            assistant["content"] if assistant
            else "Não foi possível gerar uma resposta."
        )

        return ChatOutput(
            profile_id=result_profile_id,
            response=response_text,
            intent=result_state.get("intent"),
            job_count=len(result_state.get("job_ids", [])),
            has_analysis=result_state.get("last_analysis") is not None,
        )

    async def _load_or_init_state(self, input_data: ChatInput) -> AgentState:
        """
        Carrega sessão existente ou inicializa estado vazio.

        Casos:
        - profile_id=None → primeira interação, estado vazio
        - profile_id existe, sessão encontrada → restaura contexto
        - profile_id existe, sessão não encontrada → sessão foi resetada,
          inicializa com profile_id para manter referência ao perfil
        """
        if not input_data.profile_id:
            # Primeira interação — sem perfil ainda
            logger.info("Inicializando nova sessão sem perfil")
            return AgentState(
                profile_id=None,
                user_id=input_data.user_id,
                token=input_data.token,
                job_ids=[],
                last_analysis=None,
                messages=[],
                intent=None,
                action_result=None,
                error=None,
            )

        # Tenta carregar sessão existente pelo profile_id
        state = await self._session_repository.get(
            uuid.UUID(input_data.profile_id)
        )

        if state is not None:
            logger.info("Sessão restaurada | profile_id=%s", input_data.profile_id)
            state["token"] = input_data.token
            return state

        # Sessão não encontrada mas profile_id existe — foi resetada
        logger.info(
            "Sessão não encontrada, inicializando | profile_id=%s",
            input_data.profile_id,
        )
        return AgentState(
            profile_id=input_data.profile_id,
            user_id=input_data.user_id,
            token=input_data.token,
            job_ids=[],
            last_analysis=None,
            messages=[],
            intent=None,
            action_result=None,
            error=None,
        )