"""
services/api-gateway/src/api/routers/profile.py

Router FastAPI — endpoints de Profile.

POST   /profile         → criar ou substituir perfil (UpdateProfileUseCase)
POST   /profile/append  → incrementar perfil existente (AppendProfileUseCase)
GET    /profile         → consultar perfil atual (GetProfileUseCase)
DELETE /profile         → remover perfil (DeleteProfileUseCase + ProfileDeleted)

"""

from __future__ import annotations

import os
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.append_profile import (
    AppendProfileInput, 
    AppendProfileUseCase
)
from src.api.schemas import (
    AppendProfileRequest,
    DeleteProfileResponse,
    GetProfileResponse,
    UpdateProfileRequest,
    UpdateProfileResponse,
    AppendProfileResponse,
)
from src.api.auth_middleware import CurrentUser, get_current_user
from src.application.delete_profile import DeleteProfileUseCase
from src.application.get_profile import GetProfileUseCase
from src.application.update_profile import UpdateProfileInput, UpdateProfileUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import SQLAlchemyProfileRepository
router = APIRouter(prefix="/profile", tags=["profile"])

QUEUE_JOBS    = os.getenv("QUEUE_JOBS_URL")
QUEUE_PROFILE = os.getenv("QUEUE_PROFILE_URL")
SQS_ENDPOINT  = os.getenv("SQS_ENDPOINT")

# ── Dependency factories ───────────────────────────────────────────────────────

def get_profile_repository(session: AsyncSession = Depends(get_session)):
    return SQLAlchemyProfileRepository(session)


def get_event_publisher():
    return SQSEventPublisher(
        sqs_endpoint=SQS_ENDPOINT,
        queue_jobs_url=QUEUE_JOBS,
        queue_profile_url=QUEUE_PROFILE
    )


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
    current_user: CurrentUser=Depends(get_current_user),
    repository=Depends(get_profile_repository),
    publisher=Depends(get_event_publisher),
) -> UpdateProfileResponse:
    """
    Cria o perfil se não existe, atualiza se já existe (upsert).
    Publica ProfileUpdated na fila SQS — worker-perfil reindexará o conteúdo.

    O campo is_new_profile indica se foi criação (True) ou atualização (False).
    """
    use_case = UpdateProfileUseCase(repository, publisher)
        
    output   = await use_case.execute(UpdateProfileInput(user_id= current_user.user_id, text=body.text))
    return UpdateProfileResponse(
        profile_id=output.profile_id,
        status=output.status,
        is_new_profile=output.is_new_profile,
    )

@router.post(
    "/append",
    response_model=AppendProfileResponse,
    status_code=200,
    summary="Incrementar perfil com novo conteúdo",
)
async def append_profile(
    body:       AppendProfileRequest,
    current_user: CurrentUser=Depends(get_current_user),
    repository: SQLAlchemyProfileRepository = Depends(get_profile_repository),
    publisher:  SQSEventPublisher           = Depends(get_event_publisher),
) -> AppendProfileResponse:
    """
    Adiciona novo conteúdo ao perfil existente sem substituir o anterior.
    Ideal para incrementar com cursos, certificações e novas experiências.
 
    O worker_profile reindexo o perfil completo (anterior + novo) via always fresh.
    """
    use_case = AppendProfileUseCase(repository, publisher)
    
    output   = await use_case.execute(AppendProfileInput(user_id= current_user.user_id, text=body.text))
    return AppendProfileResponse(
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
    current_user: CurrentUser=Depends(get_current_user),
    repository=Depends(get_profile_repository),
) -> GetProfileResponse:
    """
    Retorna o estado atual do perfil.
    Usado pelo Gradio para exibir status de indexação e total de chunks.
    """
    use_case = GetProfileUseCase(repository)
    output   = await use_case.execute(current_user.user_id)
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
    current_user: CurrentUser=Depends(get_current_user),
    repository=Depends(get_profile_repository),
    publisher=Depends(get_event_publisher),
) -> DeleteProfileResponse:
    """
    Remove o perfil do banco.
    Chunks no PGVector são limpos pelo worker-perfil na próxima submissão.
    """
    use_case = DeleteProfileUseCase(repository, publisher)
    output   = await use_case.execute(current_user.user_id)
    return DeleteProfileResponse(
        profile_id=output.profile_id,
        deleted=output.deleted,
    )