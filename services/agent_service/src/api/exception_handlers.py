"""
Handlers globais de exceção — mapeiam exceções de domínio para HTTP status codes.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.domain.exceptions import (
    AnalysisError,
    InvalidScoreError,
    JobNotIndexedError,
    ProfileNotReadyError,
)
from src.domain.ports.llm_port import LLMError
from src.domain.ports.embedding_port import EmbeddingError

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(JobNotIndexedError)
    async def job_not_indexed_handler(request: Request, exc: JobNotIndexedError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ProfileNotReadyError)
    async def profile_not_ready_handler(request: Request, exc: ProfileNotReadyError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(InvalidScoreError)
    async def invalid_score_handler(request: Request, exc: InvalidScoreError) -> JSONResponse:
        logger.error("Score inválido retornado pelo LLM: %s", exc)
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(LLMError)
    async def llm_error_handler(request: Request, exc: LLMError) -> JSONResponse:
        logger.error("Falha no LLM: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"detail": f"Serviço LLM indisponível: {exc}"},
        )

    @app.exception_handler(EmbeddingError)
    async def embedding_error_handler(request: Request, exc: EmbeddingError) -> JSONResponse:
        logger.error("Falha no embedding: %s", exc)
        return JSONResponse(
            status_code=503,
            content={"detail": f"Serviço de embedding indisponível: {exc}"},
        )

    @app.exception_handler(AnalysisError)
    async def analysis_error_handler(request: Request, exc: AnalysisError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(Exception)
    async def unhandled_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Erro não tratado: %s", exc)
        return JSONResponse(status_code=500, content={"detail": "Erro interno do servidor."})