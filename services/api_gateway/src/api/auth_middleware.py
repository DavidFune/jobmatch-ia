"""
Dependency do FastAPI — extrai e valida JWT das requisições.

Uso nos endpoints protegidos:
    @router.get("/profile")
    async def get_profile(current_user: CurrentUser = Depends(get_current_user)):
        ...
"""

from __future__ import annotations

import os
import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.user_repository import SQLAlchemyUserRepository, UserId

JWT_SECRET = os.getenv("JWT_SECRET")
JWT_ALGO   = "HS256"

bearer_scheme = HTTPBearer()


class CurrentUser(BaseModel):
    """Dados do usuário autenticado extraídos do JWT."""
    user_id:    str
    email:      str
    profile_id: str | None = None
    session_id: str | None = None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session:     AsyncSession                 = Depends(get_session),
) -> CurrentUser:
    """
    Dependency do FastAPI — valida JWT e retorna o usuário atual.
    Lança 401 se token inválido ou expirado.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido ou expirado.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload  = jwt.decode(credentials.credentials, JWT_SECRET, algorithms=[JWT_ALGO])
        user_id  = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    # Carrega user do banco para ter profile_id e session_id atualizados
    repository = SQLAlchemyUserRepository(session)
    user       = await repository.get_user_context(UserId.from_string(user_id))

    if user is None:
        raise credentials_exception

    return CurrentUser(
        user_id=user.id.__str__(),
        email=user.email,
        profile_id=user.profile_id.__str__() if user.profile_id else None,
        session_id=user.session_id.__str__() if user.session_id else None,
    )