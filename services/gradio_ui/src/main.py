"""
FastAPI + Gradio — ponto de entrada do Gradio UI.

O Gradio é montado como sub-aplicação do FastAPI na rota /app.
O AuthMiddleware bloqueia qualquer acesso não autenticado antes
de servir qualquer JS/HTML do Gradio.

Rotas:
    /health → health check (público)
    /app    → Gradio UI (protegido pelo AuthMiddleware em prod)
"""

from __future__ import annotations

import logging

import gradio as gr
from fastapi import FastAPI
from fastapi.responses import JSONResponse

from src.components.chat import build_chat
from src.config import ENVIRONMENT, GRADIO_HOST, GRADIO_PORT
from src.middleware.auth import AuthMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ── FastAPI app ───────────────────────────────────────────────────────────────

app = FastAPI(
    title="JobMatch AI — UI",
    version="0.1.0",
    docs_url=None,    # desabilita Swagger em prod
    redoc_url=None,
)

# Middleware de autenticação — primeiro da fila
app.add_middleware(AuthMiddleware)


@app.get("/health")
async def health() -> JSONResponse:
    return JSONResponse({
        "status":      "ok",
        "service":     "gradio-ui",
        "environment": ENVIRONMENT,
    })


# ── Gradio montado no FastAPI ─────────────────────────────────────────────────

demo = build_chat()

app = gr.mount_gradio_app(
    app,
    demo,
    path="/app",
)

# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn

    logger.info("JobMatch AI — Gradio UI iniciando | ambiente=%s", ENVIRONMENT)
    logger.info("Acessível em http://%s:%d/app", GRADIO_HOST, GRADIO_PORT)

    uvicorn.run(
        "src.main:app",
        host=GRADIO_HOST,
        port=GRADIO_PORT,
        reload=ENVIRONMENT != "prod",
    )