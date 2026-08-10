"""
Geração e validação de JWT.

Dev:  gera JWT local com HS256 — sem Keycloak.
Prod: token vem do Keycloak via login.html, capturado via query param ?token=
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from jose import jwt

from src.config import ENVIRONMENT, JWT_SECRET, KEYCLOAK_URL, KEYCLOAK_REALM


def generate_dev_token(
    user_id: str | None = None,
    email:   str        = "user@jobmatch.ai",
) -> str:
    """Gera JWT local para dev — sem Keycloak."""
    if ENVIRONMENT == "prod":
        raise RuntimeError(
            "generate_dev_token() não deve ser chamado em produção. "
            "O token deve vir do Keycloak via login.html."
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


def get_keycloak_logout_url(redirect_uri: str = "http://localhost:7860") -> str:
    """URL de logout do Keycloak."""
    return (
        f"{KEYCLOAK_URL}/realms/{KEYCLOAK_REALM}"
        f"/protocol/openid-connect/logout"
        f"?post_logout_redirect_uri={redirect_uri}"
        f"&client_id=jobmatch-ui"
    )