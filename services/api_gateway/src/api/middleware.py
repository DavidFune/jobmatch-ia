"""
Middleware de sanitização do corpo da requisição.

Responsabilidade:
- Remover caracteres de controle do corpo JSON antes do parsing
- Prevenir erros de parsing causados por caracteres inválidos
  que podem vir de PDFs, editores de texto ou copiar/colar

Nota: campos de texto longo (original_text, text) devem ser
enviados encodados em Base64 via Base64RequestBase — este middleware
é uma camada adicional de proteção para os demais campos.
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

    Aplicado antes do parsing JSON pelo FastAPI — previne erros como:
        json.decoder.JSONDecodeError: Invalid control character at ...

    Só atua em requisições com Content-Type: application/json.
    Requisições sem corpo ou com outros Content-Types passam direto.
    """

    async def dispatch(self, request: Request, call_next) -> Response:
        content_type = request.headers.get("content-type", "")

        if "application/json" in content_type:
            try:
                body = await request.body()
                if body:
                    sanitized = _CONTROL_CHARS_RE.sub("", body.decode("utf-8", errors="replace"))

                    async def receive():
                        return {
                            "type":  "http.request",
                            "body":  sanitized.encode("utf-8"),
                            "more_body": False,
                        }

                    request = Request(request.scope, receive)
            except Exception:
                # Se falhar na sanitização, deixa o FastAPI tratar o erro
                pass

        return await call_next(request)