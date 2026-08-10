"""
Client HTTP para o agent_service.

Responsabilidades:
- Encoda a mensagem em Base64 antes de enviar
- Injeta o JWT no header Authorization
- Recupera sessão existente para restaurar contexto
"""

from __future__ import annotations

import base64
import logging

import httpx

from src.config import AGENT_SERVICE_URL

logger = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(
    connect=10.0,
    read=600.0,    # 10 minutos — Ollama em dev pode demorar
    write=30.0,
    pool=10.0,
)


def _headers(token: str) -> dict:
    return {
        "Content-Type":  "application/json",
        "Authorization": f"Bearer {token}",
    }


def encode_message(message: str) -> str:
    """Encoda mensagem em Base64 — formato esperado pelo agent_service."""
    return base64.b64encode(message.encode("utf-8")).decode("utf-8")


async def send_message(message: str, token: str) -> dict:
    """
    Envia mensagem ao agent_service via POST /agent/chat.

    Args:
        message: texto da mensagem em linguagem natural (texto puro)
        token:   JWT do usuário — Bearer token

    Returns:
        dict com: response, profile_id, job_count, has_analysis, intent
    """
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.post(
            f"{AGENT_SERVICE_URL}/agent/chat",
            headers=_headers(token),
            json={"message": encode_message(message)},
        )
        response.raise_for_status()
        return response.json()


async def get_session(token: str) -> dict:
    """
    Recupera estado da sessão atual via GET /agent/session.
    Usado no on_load para restaurar contexto quando usuário retorna.

    Returns:
        dict com: profile_id, job_ids, has_analysis, messages
        Retorna dict vazio se sessão não existe.
    """
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.get(
            f"{AGENT_SERVICE_URL}/agent/session",
            headers=_headers(token),
        )
        if response.status_code == 404:
            return {}
        response.raise_for_status()
        return response.json()