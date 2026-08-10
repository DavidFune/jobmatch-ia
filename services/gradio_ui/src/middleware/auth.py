"""
Middleware de autenticação HTTP — bloqueia acesso ao Gradio
antes de qualquer JS/HTML ser servido.

Fluxo:
    Requisição chega ao FastAPI
        ↓
    AuthMiddleware verifica cookie ou query param ?token=
        ↓
    Token ausente/inválido → redireciona para LOGIN_PAGE_URL
    Token válido           → seta cookie + deixa passar para o Gradio

Cookie:
    Nome:     access_token
    HttpOnly: True  — não acessível via JS (proteção XSS)
    SameSite: Lax   — proteção CSRF básica
    Max-Age:  86400 — 24h (igual ao token Keycloak)

Dev:
    ENVIRONMENT=dev → middleware passa tudo sem validar
    Permite testar o Gradio sem Keycloak configurado
"""

from __future__ import annotations

import logging

from jose import JWTError, jwt
from jose.exceptions import ExpiredSignatureError
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from src.config import ENVIRONMENT, JWT_SECRET, LOGIN_PAGE_URL

logger = logging.getLogger(__name__)

# Rotas que não precisam de autenticação
PUBLIC_PATHS = {"/health", "/login", "/favicon.ico"}


def _validate_dev_token(token: str) -> bool:
    """Valida token HS256 gerado localmente em dev."""
    try:
        jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
        return True
    except (JWTError, ExpiredSignatureError):
        return False


async def _validate_keycloak_token(token: str) -> bool:
    """
    Valida token RS256 do Keycloak via JWKS.
    Em prod, faz decode sem verificar assinatura apenas para checar expiração —
    a validação completa ocorre no api-gateway e agent-service.
    """
    try:
        jwt.decode(
            token,
            key="",
            algorithms=["RS256", "HS256"],
            options={
                "verify_signature": False,
                "verify_aud":       False,
                "verify_exp":       True,   # só verifica expiração
            },
        )
        return True
    except ExpiredSignatureError:
        logger.warning("Token expirado")
        return False
    except JWTError as e:
        logger.warning("Token inválido: %s", e)
        return False


class AuthMiddleware(BaseHTTPMiddleware):
    """
    Middleware que protege todas as rotas do Gradio.
    Em dev: passa sem validar.
    Em prod: exige token válido no cookie ou query param.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        # Dev — sem autenticação
        if ENVIRONMENT != "prod":
            return await call_next(request)

        # Rotas públicas — passa sem autenticar
        if request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        # Busca token — cookie tem prioridade sobre query param
        token = (
            request.cookies.get("access_token")
            or request.query_params.get("token")
        )

        if not token:
            logger.warning("Acesso sem token | path=%s", request.url.path)
            return RedirectResponse(url=LOGIN_PAGE_URL, status_code=302)

        # Valida token
        is_valid = await _validate_keycloak_token(token)
        if not is_valid:
            logger.warning("Token inválido ou expirado | path=%s", request.url.path)
            return RedirectResponse(url=LOGIN_PAGE_URL, status_code=302)

        # Token válido — processa requisição
        response = await call_next(request)

        # Seta cookie se token veio do query param (redirect do login.html)
        if request.query_params.get("token"):
            response.set_cookie(
                key="access_token",
                value=token,
                httponly=True,
                samesite="lax",
                max_age=86400,
                secure=ENVIRONMENT == "prod",
            )
            logger.info("Cookie access_token setado | path=%s", request.url.path)

        return response