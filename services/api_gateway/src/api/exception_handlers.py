"""
Handlers globais de exceção — mapeiam exceções de domínio para HTTP status codes.

Princípio: o domínio lança exceções de domínio, nunca HTTPException.
Os handlers aqui são o único ponto onde exceções viram respostas HTTP.

Registro no main.py via register_exception_handlers(app).
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.application.delete_job import JobNotFoundError
from src.application.get_profile import ProfileNotFoundError
from src.domain.job import JobError
from src.domain.exceptions import ProfileError, InvalidProfileStatusTransitionError, JobNotBelongError

logger = logging.getLogger(__name__)


def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(JobNotFoundError)
    async def job_not_found_handler(
        request: Request, exc: JobNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(ProfileNotFoundError)
    async def profile_not_found_handler(
        request: Request, exc: ProfileNotFoundError
    ) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})


    @app.exception_handler(InvalidProfileStatusTransitionError)
    async def invalid_profile_transition_handler(
        request: Request, exc: InvalidProfileStatusTransitionError
    ) -> JSONResponse:
        logger.error("Transição de status inválida: %s", exc)
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.exception_handler(JobError)
    async def job_error_handler(
        request: Request, exc: JobError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ProfileError)
    async def profile_error_handler(
        request: Request, exc: ProfileError
    ) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(JobNotBelongError)
    async def unhandled_exception_handler(
        request: Request, exc: JobNotBelongError
    ) -> JSONResponse:
        logger.exception("Erro não tratado: %s", exc)
        return JSONResponse(
            status_code=404,
            content={"detail": "Não possuie autorização para acessar esse recurso."},
        )
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception("Erro não tratado: %s", exc)
        return JSONResponse(
            status_code=500,
            content={"detail": "Erro interno do servidor."},
        )
