"""
Middleware de autenticação — valida JWT do Keycloak.

O Keycloak assina os tokens com RS256 (chave privada).
O api-gateway valida a assinatura com a chave pública do Keycloak
via JWKS endpoint — sem query no banco por request.

Fluxo:
    1. Extrai Bearer token do header Authorization
    2. Busca chave pública no Keycloak JWKS endpoint (cacheada)
    3. Valida assinatura e expiração do JWT
    4. Extrai user_id do claim 'sub'
    5. Retorna CurrentUser com user_id e email
"""

from __future__ import annotations

import logging
import os
from functools import lru_cache

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.repositories.sqlalchemy.models import ProfileModel
from src.infrastructure.repositories.sqlalchemy.database import get_session

logger = logging.getLogger(__name__)

KEYCLOAK_URL   = os.getenv("KEYCLOAK_URL",   "http://keycloak:8080")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM", "jobmatch")
KEYCLOAK_AUD   = os.getenv("KEYCLOAK_AUD",   "jobmatch-api")
JWT_ALGO       = "RS256"
ENV            = os.getenv("ENVIRONMENT", "dev")

bearer_scheme = HTTPBearer()


class CurrentUser(BaseModel):
    """Dados do usuário autenticado extraídos do JWT do Keycloak."""
    user_id:    str   # sub do token Keycloak
    profile_id: str | None = None
    email:      str


@lru_cache(maxsize=1)
def _get_jwks_uri() -> str:
    return (
        f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}"
        f"/.well-known/openid-configuration"
    )


async def _fetch_jwks() -> dict:
    """
    Busca as chaves públicas do Keycloak via JWKS endpoint.
    Em produção, adicionar cache com TTL para não bater no Keycloak a cada request.
    """
    async with httpx.AsyncClient() as client:
        # Busca a URL do JWKS via OpenID configuration
        config   = await client.get(_get_jwks_uri())
        jwks_uri = config.json()["jwks_uri"]

        # Busca as chaves públicas
        jwks = await client.get(jwks_uri)
        return jwks.json()


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    session:     AsyncSession                 = Depends(get_session),
) -> CurrentUser:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token inválido ou expirado.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        if ENV != "prod":
            # Dev — decodifica sem validar assinatura
            # Token ainda precisa ser um JWT válido com sub e email
            payload = jwt.decode(
                credentials.credentials,
                key="",
                algorithms=[JWT_ALGO],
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
                ProfileModel.user_id == user_id
            )
        )
        profile_id = result.scalar_one_or_none()

        return CurrentUser(
            user_id=user_id,
            email=email,
            profile_id=str(profile_id) if profile_id else None,
        )

    except ExpiredSignatureError:
        logger.warning("Token expirado")
        raise credentials_exception
    except JWTError as e:
        logger.warning("Token inválido: %s", e)
        raise credentials_exception
    except Exception as e:
        logger.error("Erro ao validar token: %s", e)
        raise credentials_exception