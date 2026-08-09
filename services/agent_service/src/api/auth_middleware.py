"""
Middleware de autenticação — valida JWT do Keycloak.

Mesmo design do api-gateway:
- Dev: decodifica sem validar assinatura (ENVIRONMENT != prod)
- Prod: valida contra Keycloak JWKS (RS256)

Diferença do api-gateway:
- Busca profile_id pelo user_id no banco local
- Retorna CurrentUser com user_id, email e profile_id
  para o ChatUseCase restaurar o contexto da sessão
"""

from __future__ import annotations

import logging
import os
import uuid
from functools import lru_cache

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.models import ProfileModel

logger = logging.getLogger(__name__)

ENV            = os.getenv("ENVIRONMENT", "dev")
KEYCLOAK_URL   = os.getenv("KEYCLOAK_URL",   "http://keycloak:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "jobmatch")
KEYCLOAK_AUD   = os.getenv("KEYCLOAK_AUD",   "jobmatch-api")
JWT_ALGO       = "RS256"

bearer_scheme = HTTPBearer()


class CurrentUser(BaseModel):
    """Dados do usuário autenticado extraídos do JWT + banco."""
    user_id:    str
    email:      str
    profile_id: str | None = None  # None se usuário ainda não criou perfil
    token:      str                # token atual do usuário


@lru_cache(maxsize=1)
def _get_jwks_uri() -> str:
    return (
        f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}"
        f"/.well-known/openid-configuration"
    )


async def _fetch_jwks() -> dict:
    """Busca chaves públicas do Keycloak via JWKS endpoint."""
    async with httpx.AsyncClient() as client:
        config   = await client.get(_get_jwks_uri())
        jwks_uri = config.json()["jwks_uri"]
        jwks     = await client.get(jwks_uri)
        return jwks.json()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session:     AsyncSession                 = Depends(get_session),
) -> CurrentUser:
    """
    Dependency do FastAPI — valida JWT e retorna o usuário atual.

    Fluxo:
        1. Decodifica JWT (dev: sem validar assinatura / prod: Keycloak JWKS)
        2. Extrai user_id (sub) e email do payload
        3. Busca profile_id pelo user_id no banco local
        4. Retorna CurrentUser com os três campos
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido ou expirado.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        if ENV != "prod":
            # Dev — decodifica sem validar assinatura
            payload = jwt.decode(
                credentials.credentials,
                key="",
                algorithms=[JWT_ALGO, "HS256"],
                options={
                    "verify_signature": False,
                    "verify_aud":       False,
                    "verify_exp":       False,
                },
            )
        else:
            # Prod — valida assinatura contra Keycloak JWKS
            jwks    = await _fetch_jwks()
            payload = jwt.decode(
                credentials.credentials,
                jwks,
                algorithms=[JWT_ALGO],
                audience=KEYCLOAK_AUD,
            )

        user_id = payload.get("sub")
        email   = payload.get("email", "")

        if not user_id:
            raise credentials_exception

        # Busca profile_id pelo user_id — uma query leve por request
        result = await session.execute(
            select(ProfileModel.id).where(
                ProfileModel.user_id == uuid.UUID(user_id)
            )
        )
        profile_id = result.scalar_one_or_none()

        return CurrentUser(
            user_id=user_id,
            email=email,
            profile_id=str(profile_id) if profile_id else None,
            token=credentials.credentials,  # ← JWT completo
        )

    except ExpiredSignatureError:
        logger.warning("Token expirado")
        raise credentials_exception
    except JWTError as e:
        logger.warning("Token inválido: %s", e)
        raise credentials_exception
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Erro ao validar token: %s", e)
        raise credentials_exception