"""
Router FastAPI — endpoint conversacional do agente LangGraph.

POST /agent/chat
    Requer autenticação via JWT (Bearer token).
    profile_id e user_id extraídos do JWT via get_current_user.
    Não precisa de session_id no body — sessão identificada pelo profile_id.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession


from src.domain.analysis import ProfileId
from src.api.schemas import ChatResponse, ChatRequest, SessionResponse
from src.api.auth_middleware import CurrentUser, get_current_user
from src.application.chat import ChatInput, ChatOutput, ChatUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)

router = APIRouter(prefix="/agent", tags=["agent"])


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

    Se o usuário ainda não tem perfil (profile_id = None), o agente parte para criação do perfil.
    """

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

@router.get(
    "/session",
    response_model=SessionResponse,
    status_code=200,
    summary="Recuperar dados da sessão para o sidebar",
)
async def get_agent_session(
    current_user: CurrentUser = Depends(get_current_user),
    session:      AsyncSession = Depends(get_session),
) -> SessionResponse:
    """
    Retorna apenas os dados necessários para preencher o sidebar do Gradio.
    Chamado no on_load quando o usuário retorna ao sistema.
    """
    if not current_user.profile_id:
        return SessionResponse()
 
    repository = SQLAlchemySessionRepository(session)
    state      = await repository.get(ProfileId.from_string(current_user.profile_id))
 
    if state is None:
        return SessionResponse(profile_id=current_user.profile_id)
 
    return SessionResponse(
        profile_id=current_user.profile_id,
        job_count=len(state.get("job_ids", [])),
        has_analysis=state.get("last_analysis") is not None,
    )