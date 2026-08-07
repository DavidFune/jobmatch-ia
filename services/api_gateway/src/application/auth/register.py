"""
services/api-gateway/src/application/auth/register.py

Use Case: RegisterUseCase

Fluxo:
1. Valida que email não está em uso
2. Hash da senha via bcrypt
3. Cria User (email_verified=False)
4. Persiste no banco
5. TODO: Envia email de verificação via AWS SES
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from passlib.context import CryptContext

from src.domain.user import User
from src.domain.exceptions import UserAlreadyExistsError
from src.domain.ports.user_repository import UserRepository

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


@dataclass(frozen=True)
class RegisterInput:
    email:    str
    password: str


@dataclass(frozen=True)
class RegisterOutput:
    user_id: str
    email:   str
    message: str


class RegisterUseCase:

    def __init__(self, user_repository: UserRepository) -> None:
        self._user_repository = user_repository

    async def execute(self, input_data: RegisterInput) -> RegisterOutput:
        # 1. Verifica se email já existe
        existing = await self._user_repository.find_by_email(input_data.email)
        if existing is not None:
            raise UserAlreadyExistsError(
                f"Email '{input_data.email}' já está cadastrado."
            )

        # 2. Hash da senha
        password_hash = pwd_context.hash(input_data.password)

        # 3. Cria User (email_verified=False por padrão)
        user = User.create(
            email=input_data.email,
            password_hash=password_hash,
        )

        # 4. Persiste
        await self._user_repository.save(user)

        logger.info("Usuário registrado | user_id=%s email=%s", user.id, user.email)

        # 5. TODO: enviar email de verificação via AWS SES
        # Por ora, auto-verifica para não bloquear o desenvolvimento
        user.verify_email()
        await self._user_repository.save(user)

        return RegisterOutput(
            user_id=str(user.id),
            email=user.email,
            message="Usuário cadastrado com sucesso. Pode fazer login.",
        )