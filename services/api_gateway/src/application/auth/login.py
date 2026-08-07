"""
Use Case: LoginUseCase

Fluxo:
1. Busca user pelo email
2. Verifica senha via bcrypt
3. Verifica email_verified
4. Gera JWT com user_id
5. Retorna token
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from jose import jwt
from passlib.context import CryptContext

from src.domain.exceptions import (
    UserNotFoundError,
    InvalidPasswordError,
    EmailNotVerifiedError,
)
from src.domain.ports.user_repository import UserRepository

logger = logging.getLogger(__name__)

pwd_context  = CryptContext(schemes=["bcrypt"], deprecated="auto")
JWT_SECRET   = os.getenv("JWT_SECRET", "jobmatch-dev-secret-change-in-prod")
JWT_ALGO     = "HS256"
JWT_EXPIRE_H = int(os.getenv("JWT_EXPIRE_HOURS", "24"))


@dataclass(frozen=True)
class LoginInput:
    email:    str
    password: str


@dataclass(frozen=True)
class LoginOutput:
    access_token: str
    token_type:   str
    user_id:      str
    email:        str


class LoginUseCase:

    def __init__(self, user_repository: UserRepository) -> None:
        self._user_repository = user_repository

    async def execute(self, input_data: LoginInput) -> LoginOutput:
        # 1. Busca user pelo email
        user = await self._user_repository.find_by_email(input_data.email)
        if user is None:
            raise UserNotFoundError("Email ou senha incorretos.")

        # 2. Verifica senha
        if not pwd_context.verify(input_data.password, user.password_hash):
            raise InvalidPasswordError("Email ou senha incorretos.")

        # 3. Verifica email
        user.ensure_verified()

        # 4. Gera JWT
        expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRE_H)
        token  = jwt.encode(
            {
                "sub": str(user.id),
                "email": user.email,
                "exp": expire,
            },
            JWT_SECRET,
            algorithm=JWT_ALGO,
        )

        logger.info("Login realizado | user_id=%s", user.id)

        return LoginOutput(
            access_token=token,
            token_type="bearer",
            user_id=str(user.id),
            email=user.email,
        )