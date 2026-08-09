"""
services/agent_service/src/api/routers/chat.py

Router FastAPI — endpoint conversacional do agente LangGraph.

POST /agent/chat
    Requer autenticação via JWT (Bearer token).
    profile_id e user_id extraídos do JWT via get_current_user.
    Não precisa de session_id no body — sessão identificada pelo profile_id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.auth_middleware import CurrentUser, get_current_user
from src.application.chat import ChatInput, ChatOutput, ChatUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)

router = APIRouter(prefix="/agent", tags=["agent"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    """
    Corpo da requisição POST /agent/chat.
    session_id removido — sessão identificada pelo profile_id do JWT.
    """
    message: str = Field(
        ...,
        min_length=1,
        description="Mensagem do usuário em linguagem natural",
    )


class ChatResponse(BaseModel):
    profile_id:   str | None = None
    response:     str
    intent:       str | None = None
    job_count:    int        = 0
    has_analysis: bool       = False


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=200,
    summary="Enviar mensagem ao agente JobMatch AI",
    responses={
        401: {"description": "Token JWT ausente ou inválido"},
        403: {"description": "Sem permissão"},
    },
)
async def chat(
    body:         ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    session:      AsyncSession = Depends(get_session),
) -> ChatResponse:
    """
    Processa uma mensagem em linguagem natural e retorna a resposta do agente.

    A sessão é identificada pelo profile_id extraído do JWT — sem session_id
    no body. O contexto da conversa é restaurado automaticamente no login.

    Se o usuário ainda não tem perfil (profile_id = None), o agente orienta
    a criar um antes de continuar.
    """
    # Usuário sem perfil — orienta a criar antes de usar o chat
    if not current_user.profile_id:
        return ChatResponse(
            profile_id=None,
            response=(
                "Você ainda não tem um perfil cadastrado. "
                "Cadastre seu perfil profissional no JobMatch AI para começar."
            ),
            intent="unknown",
            job_count=0,
            has_analysis=False,
        )

    use_case = ChatUseCase(
        session_repository=SQLAlchemySessionRepository(session),
        db_session=session,
    )

    output = await use_case.execute(ChatInput(
        profile_id=current_user.profile_id,
        user_id=current_user.user_id,
        token=current_user.token, 
        message=body.message,
    ))

    return ChatResponse(
        profile_id=output.profile_id,
        response=output.response,
        intent=output.intent,
        job_count=output.job_count,
        has_analysis=output.has_analysis,
    )