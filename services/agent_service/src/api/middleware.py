"""
Middleware de sanitização do corpo da requisição.
Remove caracteres de controle inválidos do JSON antes do parsing.
Mesmo padrão do api-gateway — necessário para mensagens com quebras de linha.
"""

from __future__ import annotations

import re

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# Caracteres de controle exceto \n, \r, \t que são válidos em JSON
_CONTROL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


class SanitizeBodyMiddleware(BaseHTTPMiddleware):
    """
    Remove caracteres de controle inválidos do corpo da requisição.
    Previne JSONDecodeError em mensagens com quebras de linha literais.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        content_type = request.headers.get("content-type", "")

        if "application/json" in content_type:
            try:
                body = await request.body()
                if body:
                    sanitized = _CONTROL_CHARS_RE.sub(
                        "", body.decode("utf-8", errors="replace")
                    )

                    async def receive():
                        return {
                            "type":      "http.request",
                            "body":      sanitized.encode("utf-8"),
                            "more_body": False,
                        }

                    request = Request(request.scope, receive)
            except Exception:
                pass

        return await call_next(request)