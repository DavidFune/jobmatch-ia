"""
FastAPI app — ponto de entrada do agent_service.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

from src.api.middleware import SanitizeBodyMiddleware
from src.api.exception_handlers import register_exception_handlers
from src.api.routers import analyze, chat

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("agent_service iniciando | ambiente=%s", environment)
    logger.info("DATABASE_URL: %s", os.getenv("DATABASE_URL", "não configurada"))
    logger.info("OLLAMA_URL:   %s", os.getenv("OLLAMA_URL", "não configurada"))
    yield
    logger.info("agent_service encerrando.")


app = FastAPI(
    title="JobMatch AI — Agent Service",
    version="0.1.0",
    description="Serviço de análise e conversação do JobMatch AI.",
    lifespan=lifespan,
)

app.add_middleware(SanitizeBodyMiddleware)
register_exception_handlers(app)
app.include_router(analyze.router)
app.include_router(chat.router)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {
        "status":      "ok",
        "service":     "agent-service",
        "environment": os.getenv("ENVIRONMENT", "dev"),
    }