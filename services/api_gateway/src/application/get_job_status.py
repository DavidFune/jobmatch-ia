"""
Application Service — Use Case: GetJobStatus

Responsabilidade:
- Retornar o status atual de uma Job pelo seu ID.
- Usado pelo Gradio para fazer polling após o cadastro da vaga,
  acompanhando a progressão: queued → indexed | error.

Este use case é de leitura pura — não modifica estado, não publica eventos.
"""

from __future__ import annotations
from src.application.dto.get_status_dto import GetJobStatusOutput
from src.domain.job import JobId, ProfileId
from src.domain.ports.job_repository import JobRepository
from src.application.delete_job import JobNotFoundError
from src.domain.exceptions import JobNotBelongError


class GetJobStatusUseCase:

    def __init__(self, job_repository: JobRepository) -> None:
        self._job_repository = job_repository

    async def execute(self, profile_id: ProfileId, job_id: JobId) -> GetJobStatusOutput:
        """
        Retorna o status atual da Job.

        Lança JobNotFoundError se o job_id não existir —
        mapeado para HTTP 404 pelo FastAPI router.
        """
        job = await self._job_repository.find_by_id(job_id)

        if job is None:
            raise JobNotFoundError(f"Job não encontrada: '{job_id.__str__()}'")

        if not job.profile_id.__eq__(profile_id):
            raise JobNotBelongError(f"Job não pertence ao perfil: '{profile_id.__str__()}'")

        return GetJobStatusOutput(
            job_id=str(job.id),
            status=job.status.value,
            error_reason=job.error_reason,
        )