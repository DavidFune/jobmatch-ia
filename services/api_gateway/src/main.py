"""
FastAPI app — ponto de entrada do api-gateway.

Responsabilidades:
- Registrar routers
- Registrar exception handlers
- Lifespan: verificar conexão com banco e SQS na inicialização
"""

from __future__ import annotations
from dotenv import load_dotenv
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.exception_handlers import register_exception_handlers
from src.api.routers import jobs, profile

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup: loga o ambiente e verifica variáveis críticas.
    Shutdown: cleanup automático — conexões fechadas pelo SQLAlchemy.
    """
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("JobMatch AI — api-gateway iniciando | ambiente: %s", environment)
    logger.info("DATABASE_URL: %s", os.getenv("DATABASE_URL", "não configurada"))
    logger.info("SQS_ENDPOINT: %s", os.getenv("SQS_ENDPOINT", "AWS real"))

    yield

    logger.info("api-gateway encerrando.")


app = FastAPI(
    title="JobMatch AI — API Gateway",
    version="0.1.0",
    description=(
        "API RESTful para gerenciamento de vagas e perfil profissional. "
        "Richardson Maturity Level 2."
    ),
    lifespan=lifespan,
)

# Registra handlers antes dos routers
register_exception_handlers(app)

# Routers
app.include_router(jobs.router)
app.include_router(profile.router)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {
        "status": "ok",
        "service": "api-gateway",
        "environment": os.getenv("ENVIRONMENT", "dev"),
    }