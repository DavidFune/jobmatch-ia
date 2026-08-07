"""
Cliente HTTP base — encapsula httpx e tratamento de erros.

Responsabilidade:
- Criar sessão httpx com timeout, headers padrão e JWT de autenticação
- Mapear status codes para exceções específicas
- Log de todas as requisições e erros

O api-gateway espera:
- Header Authorization: Bearer {token} em todas as rotas protegidas
- Texto encodado em Base64 nos campos 'text' e 'original_text'
"""

from __future__ import annotations

import base64
import logging
import os

import httpx

from src.infrastructure.api_clients.dtos import (
    ApiGatewayError,
    ApiGatewayNotFoundError,
    ApiGatewayUnprocessableError,
    ApiGatewayUnavailableError,
)

logger = logging.getLogger(__name__)

DEFAULT_TIMEOUT = httpx.Timeout(
    connect=5.0,
    read=60.0,
    write=10.0,
    pool=5.0,
)


def get_api_gateway_url() -> str:
    url = os.getenv("API_GATEWAY_URL", "http://api-gateway:8000")
    return url.rstrip("/")


def encode_base64(text: str) -> str:
    """Encoda texto em Base64 para envio ao api-gateway."""
    return base64.b64encode(text.encode("utf-8")).decode("utf-8")


def create_http_client(token: str) -> httpx.AsyncClient:
    """
    Cria cliente httpx com JWT no header Authorization.

    O token é o sub do Keycloak (user_id) passado pelo AgentState
    a cada turno da conversa — sempre fresco, nunca cacheado.
    """
    return httpx.AsyncClient(
        base_url=get_api_gateway_url(),
        timeout=DEFAULT_TIMEOUT,
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {token}",
        },
    )


def raise_for_status(response: httpx.Response) -> None:
    """Mapeia status codes HTTP para exceções específicas."""
    if response.is_success:
        return

    try:
        detail = response.json().get("detail", response.text)
    except Exception:
        detail = response.text

    logger.error(
        "api-gateway retornou erro | status=%d url=%s detail=%s",
        response.status_code, str(response.url), detail,
    )

    if response.status_code == 404:
        raise ApiGatewayNotFoundError(response.status_code, detail)
    elif response.status_code == 422:
        raise ApiGatewayUnprocessableError(response.status_code, detail)
    elif response.status_code >= 500:
        raise ApiGatewayUnavailableError(response.status_code, detail)
    else:
        raise ApiGatewayError(response.status_code, detail)