"""
Router FastAPI — endpoints de sessão.

Registro e login são gerenciados pelo Keycloak.
O api-gateway só gerencia a sessão do agente.

GET    /auth/me      → dados do usuário autenticado (extraídos do JWT)
DELETE /auth/session → reseta sessão do agente (começa conversa do zero)
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.auth_middleware import CurrentUser, get_current_user
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import (
    SQLAlchemyProfileRepository,
)

router = APIRouter(prefix="/auth", tags=["auth"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class MeResponse(BaseModel):
    user_id:    str
    email:      str
    profile_id: str | None = None


class ResetSessionResponse(BaseModel):
    message: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get(
    "/me",
    response_model=MeResponse,
    summary="Dados do usuário autenticado",
)
async def me(
    current_user: CurrentUser             = Depends(get_current_user),
    session:      AsyncSession            = Depends(get_session),
) -> MeResponse:
    """Retorna os dados do usuário extraídos do JWT do Keycloak."""
    repository = SQLAlchemyProfileRepository(session)
    profile    = await repository.find_by_user_id(uuid.UUID(current_user.user_id))

    return MeResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        profile_id=str(profile.id.value) if profile else None,
    )


@router.delete(
    "/session",
    response_model=ResetSessionResponse,
    summary="Resetar sessão do agente",
)
async def reset_session(
    current_user: CurrentUser  = Depends(get_current_user),
    session:      AsyncSession = Depends(get_session),
) -> ResetSessionResponse:
    """
    Remove a sessão do agente vinculada ao perfil do usuário.
    O usuário começa uma nova conversa no próximo acesso ao Gradio.
    Perfil e vagas são preservados — apenas o histórico de chat é removido.
    """
    from src.infrastructure.repositories.sqlalchemy.models import ChatSessionModel

    # Busca profile_id do usuário
    profile_repo = SQLAlchemyProfileRepository(session)
    profile      = await profile_repo.find_by_user_id(uuid.UUID(current_user.user_id))

    if profile is None:
        return ResetSessionResponse(message="Nenhuma sessão encontrada.")

    # Deleta chat_session vinculada ao profile
    await session.execute(
        delete(ChatSessionModel).where(
            ChatSessionModel.profile_id == profile.id.value
        )
    )
    await session.commit()

    return ResetSessionResponse(
        message="Sessão encerrada. Uma nova conversa será iniciada no próximo acesso.",
    )