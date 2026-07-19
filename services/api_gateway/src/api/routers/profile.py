"""
services/api-gateway/src/api/routers/profile.py

Router FastAPI — endpoints de Profile.

Richardson Maturity Level 2:
- Recurso singular /profile (existe apenas um perfil no sistema)
- POST para criação e atualização (upsert semântico)
- GET para leitura, DELETE para remoção
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import (
    DeleteProfileResponse,
    GetProfileResponse,
    UpdateProfileRequest,
    UpdateProfileResponse,
)
from src.application.delete_profile import DeleteProfileUseCase
from src.application.get_profile import GetProfileUseCase
from src.application.update_profile import UpdateProfileInput, UpdateProfileUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import SQLAlchemyProfileRepository
from src.api.routers.halpers import decoder_text
router = APIRouter(prefix="/profile", tags=["profile"])


# ── Dependency factories ───────────────────────────────────────────────────────

def get_profile_repository(session: AsyncSession = Depends(get_session)):
    return SQLAlchemyProfileRepository(session)


def get_event_publisher():
    return SQSEventPublisher()


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post(
    "",
    response_model=UpdateProfileResponse,
    status_code=200,
    summary="Criar ou atualizar perfil profissional",
    responses={422: {"description": "Texto do perfil vazio ou inválido"}},
)
async def update_profile(
    body: UpdateProfileRequest,
    repository=Depends(get_profile_repository),
    publisher=Depends(get_event_publisher),
) -> UpdateProfileResponse:
    """
    Cria o perfil se não existe, atualiza se já existe (upsert).
    Publica ProfileUpdated na fila SQS — worker-perfil reindexará o conteúdo.

    O campo is_new_profile indica se foi criação (True) ou atualização (False).
    """
    use_case = UpdateProfileUseCase(repository, publisher)
    
    text = decoder_text(body.text)
    
    output   = await use_case.execute(UpdateProfileInput(text=text))
    return UpdateProfileResponse(
        profile_id=output.profile_id,
        status=output.status,
        is_new_profile=output.is_new_profile,
    )


@router.get(
    "",
    response_model=GetProfileResponse,
    summary="Consultar perfil atual",
    responses={404: {"description": "Nenhum perfil cadastrado"}},
)
async def get_profile(
    repository=Depends(get_profile_repository),
) -> GetProfileResponse:
    """
    Retorna o estado atual do perfil.
    Usado pelo Gradio para exibir status de indexação e total de chunks.
    """
    use_case = GetProfileUseCase(repository)
    output   = await use_case.execute()
    return GetProfileResponse(
        profile_id=output.profile_id,
        status=output.status,
        total_chunks=output.total_chunks,
        error_reason=output.error_reason,
    )


@router.delete(
    "",
    response_model=DeleteProfileResponse,
    summary="Remover perfil",
    responses={404: {"description": "Nenhum perfil cadastrado"}},
)
async def delete_profile(
    repository=Depends(get_profile_repository),
) -> DeleteProfileResponse:
    """
    Remove o perfil do banco.
    Chunks no PGVector são limpos pelo worker-perfil na próxima submissão.
    """
    use_case = DeleteProfileUseCase(repository)
    output   = await use_case.execute()
    return DeleteProfileResponse(
        profile_id=output.profile_id,
        deleted=output.deleted,
    )