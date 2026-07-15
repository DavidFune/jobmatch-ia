"""
Fake do JobRepository para testes unitários do worker_jobs.
"""

from __future__ import annotations

from src.domain.job import Job
from src.domain.ports.job_repository import JobRepository
from src.domain.value_objects import UUID


class InMemoryJobRepository(JobRepository):

    def __init__(self) -> None:
        self._store: dict[str, Job] = {}

    async def find_by_id(self, job_id: UUID) -> Job | None:
        return self._store.get(str(job_id))

    async def save(self, job: Job) -> None:
        self._store[str(job.id)] = job

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def add(self, job: Job) -> None:
        """Insere uma Job diretamente — sem passar pelo domínio."""
        self._store[str(job.id)] = job

    def get(self, job_id: UUID) -> Job | None:
        return self._store.get(str(job_id))