"""
Use Case: ListJobsUseCase — lista as vagas do usuário com filtro opcional de status.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from domain.ports.job_repository import JobRepository


@dataclass(frozen=True)
class JobSummaryOutput:
    job_id:  str
    company: str
    title:   str
    status:  str


class ListJobsUseCase:

    def __init__(self, job_repository: JobRepository) -> None:
        self._job_repository = job_repository

    async def execute(
        self,
        user_id:       uuid.UUID,
        status_filter: str | None = None,
    ) -> list[JobSummaryOutput]:
        """
        Lista todas as vagas do usuário.

        Args:
            user_id:       filtra vagas do usuário autenticado
            status_filter: filtra por status (queued, indexed, error)
        """
        jobs = await self._job_repository.find_by_user_id(
            user_id=user_id,
            status_filter=status_filter,
        )

        return [
            JobSummaryOutput(
                job_id=str(job.id.value),
                company=job.company,
                title=job.title,
                status=job.status.value,
            )
            for job in jobs
        ]