"""
Client HTTP para o agent_service.

Responsabilidades:
- Encoda a mensagem em Base64 antes de enviar
- Injeta o JWT no header Authorization
- Mapeia a resposta para um dict limpo
"""

from __future__ import annotations

import base64
import logging

import httpx

from src.config import AGENT_SERVICE_URL

logger = logging.getLogger(__name__)

TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)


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
            headers={
                "Content-Type":  "application/json",
                "Authorization": f"Bearer {token}",
            },
            json={"message": encode_message(message)},
        )
        response.raise_for_status()
        return response.json()