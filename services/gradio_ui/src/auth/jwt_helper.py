"""
Geração de JWT para autenticação no agent_service e api-gateway.

Dev:  gera JWT local com user_id e email — sem Keycloak.
Prod: integração com Keycloak (a implementar na Fase 7).

O token gerado aqui é o mesmo que o api-gateway e agent_service
validam em ENVIRONMENT=dev (sem verificar assinatura).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from jose import jwt

from src.config import ENVIRONMENT, JWT_SECRET


def generate_token(user_id: str | None = None, email: str = "user@jobmatch.ai") -> str:
    """
    Gera JWT para uso no Gradio.

    Em dev: token HS256 simples com sub e email.
    Em prod: deve ser obtido via Keycloak (OAuth2 flow).

    Args:
        user_id: sub do token — UUID único por usuário.
                 Se None, gera um novo UUID (sessão anônima de teste).
        email:   email do usuário — exibido no header do chat.
    """
    if ENVIRONMENT == "prod":
        raise NotImplementedError(
            "Em produção, o token deve ser obtido via Keycloak. "
            "Implemente o OAuth2 flow na Fase 7."
        )

    expire = datetime.now(timezone.utc) + timedelta(hours=24)

    return jwt.encode(
        {
            "sub":   user_id or str(uuid.uuid4()),
            "email": email,
            "exp":   expire,
        },
        key=JWT_SECRET,
        algorithm="HS256",
    )