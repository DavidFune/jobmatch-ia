"""

Router FastAPI — endpoints de autenticação.

POST /auth/register  → cadastro de novo usuário
POST /auth/login     → login e geração de JWT
DELETE /auth/session → reset de sessão do agente
GET  /auth/me        → dados do usuário autenticado
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.auth_middleware import CurrentUser, get_current_user
from src.application.auth.login import LoginInput, LoginUseCase
from src.application.auth.register import RegisterInput, RegisterUseCase
from src.application.auth.reset_session import ResetSessionUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.user_repository import SQLAlchemyUserRepository, UserId

router = APIRouter(prefix="/auth", tags=["auth"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    email:    EmailStr = Field(..., description="Email válido do usuário")
    password: str      = Field(..., min_length=8, description="Senha com mínimo 8 caracteres")


class RegisterResponse(BaseModel):
    user_id: str
    email:   str
    message: str


class LoginRequest(BaseModel):
    email:    EmailStr
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type:   str
    user_id:      str
    email:        str


class MeResponse(BaseModel):
    user_id:    str
    email:      str
    profile_id: str | None = None
    session_id: str | None = None


class ResetSessionResponse(BaseModel):
    user_id: str
    message: str


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Cadastrar novo usuário",
)
async def register(
    body:    RegisterRequest,
    session: AsyncSession = Depends(get_session),
) -> RegisterResponse:
    """
    Cadastra um novo usuário no sistema.
    O email é validado automaticamente pelo Pydantic (EmailStr).
    """
    use_case = RegisterUseCase(SQLAlchemyUserRepository(session))
    output   = await use_case.execute(RegisterInput(
        email=str(body.email),
        password=body.password,
    ))
    return RegisterResponse(
        user_id=output.user_id,
        email=output.email,
        message=output.message,
    )


@router.post(
    "/login",
    response_model=LoginResponse,
    summary="Login e geração de JWT",
)
async def login(
    body:    LoginRequest,
    session: AsyncSession = Depends(get_session),
) -> LoginResponse:
    """
    Autentica o usuário e retorna um JWT válido por 24 horas.
    Use o token no header: Authorization: Bearer {token}
    """
    use_case = LoginUseCase(SQLAlchemyUserRepository(session))
    output   = await use_case.execute(LoginInput(
        email=str(body.email),
        password=body.password,
    ))
    return LoginResponse(
        access_token=output.access_token,
        token_type=output.token_type,
        user_id=output.user_id,
        email=output.email,
    )


@router.get(
    "/me",
    response_model=MeResponse,
    summary="Dados do usuário autenticado",
)
async def me(
    current_user: CurrentUser = Depends(get_current_user),
) -> MeResponse:
    """Retorna os dados do usuário autenticado via JWT."""
    return MeResponse(
        user_id=current_user.user_id,
        email=current_user.email,
        profile_id=current_user.profile_id,
        session_id=current_user.session_id,
    )


@router.delete(
    "/session",
    response_model=ResetSessionResponse,
    summary="Resetar sessão do agente",
)
async def reset_session(
    current_user: CurrentUser = Depends(get_current_user),
    session:      AsyncSession = Depends(get_session),
) -> ResetSessionResponse:
    """
    Remove a sessão atual do agente.
    O usuário começa uma nova conversa no próximo acesso ao Gradio.
    O perfil e as vagas são preservados.
    """
    use_case = ResetSessionUseCase(SQLAlchemyUserRepository(session))
    output   = await use_case.execute(UserId.from_string(current_user.user_id))
    return ResetSessionResponse(
        user_id=output.user_id,
        message=output.message,
    )