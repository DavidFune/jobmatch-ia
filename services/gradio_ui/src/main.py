"""
services/gradio_ui/src/main.py

Ponto de entrada do Gradio UI — JobMatch AI.
Compatível com Gradio 6.x — theme e css passados no launch().
"""

from __future__ import annotations

import logging

import gradio as gr

from src.components.chat import build_chat
from src.config import GRADIO_HOST, GRADIO_PORT, ENVIRONMENT

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


if __name__ == "__main__":
    logger.info("JobMatch AI — Gradio UI iniciando | ambiente=%s", ENVIRONMENT)
    logger.info("Acessível em http://%s:%d", GRADIO_HOST, GRADIO_PORT)

    demo = build_chat()
    demo.launch(
        server_name=GRADIO_HOST,
        server_port=GRADIO_PORT,
        show_error=True,
        theme=gr.themes.Soft(),
    )