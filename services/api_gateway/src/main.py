"""
FastAPI app — ponto de entrada do api-gateway.
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()

from src.api.exception_handlers import register_exception_handlers
from src.api.middleware import SanitizeBodyMiddleware
from src.api.routers import jobs, profile, auth
from src.worker import run_event_consumer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Startup: inicia consumer SQS em background.
    Shutdown: sinaliza parada e aguarda o consumer encerrar.
    """
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("JobMatch AI — api-gateway iniciando | ambiente: %s", environment)
    logger.info("DATABASE_URL: %s", os.getenv("DATABASE_URL", "não configurada"))
    logger.info("SQS_ENDPOINT: %s", os.getenv("SQS_ENDPOINT", "AWS real"))

    stop          = asyncio.Event()
    consumer_task = asyncio.create_task(run_event_consumer(stop))
    logger.info("CONSUMER INICIADO")

    yield

    logger.info("api-gateway encerrando — parando event consumer...")
    stop.set()
    consumer_task.cancel()
    try:
        await consumer_task
    except asyncio.CancelledError:
        pass
    logger.info("api-gateway encerrado.")


app = FastAPI(
    title="JobMatch AI — API Gateway",
    version="0.1.0",
    description="API RESTful para gerenciamento de vagas e perfil profissional.",
    lifespan=lifespan,
)

app.add_middleware(SanitizeBodyMiddleware)
register_exception_handlers(app)
app.include_router(jobs.router)
app.include_router(profile.router)
app.include_router(auth.router)


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {
        "status":      "ok",
        "service":     "api-gateway",
        "environment": os.getenv("ENVIRONMENT", "dev"),
    }