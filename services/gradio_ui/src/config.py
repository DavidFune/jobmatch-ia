"""
Configuração do Gradio UI — lê variáveis de ambiente.
"""

from __future__ import annotations

import os
from dotenv import load_dotenv

load_dotenv()

ENVIRONMENT       = os.getenv("ENVIRONMENT", "dev")
AGENT_SERVICE_URL = os.getenv("AGENT_SERVICE_URL", "http://localhost:8001").rstrip("/")
JWT_SECRET        = os.getenv("JWT_SECRET", "dev-secret")
GRADIO_HOST       = os.getenv("GRADIO_HOST", "0.0.0.0")
GRADIO_PORT       = int(os.getenv("GRADIO_PORT", "7860"))
KEYCLOAK_URL      = os.getenv("KEYCLOAK_URL")
KEYCLOAK_REALM    = os.getenv("KEYCLOAK_REALM")  
LOGIN_PAGE_URL    = os.getenv("LOGIN_PAGE_URL")  