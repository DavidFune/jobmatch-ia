"""
Implementação in-memory do JobRepository para testes unitários.

Substitui o SQLAlchemyJobRepository nos testes — os use cases
não sabem a diferença porque dependem da interface JobRepository,
não da implementação concreta.

Não usa banco, não usa SQLAlchemy, não precisa de infraestrutura rodando.
"""

from __future__ import annotations

from src.domain.job import Job, JobId, JobStatus, ProfileId
from src.domain.ports.job_repository import JobRepository


class InMemoryJobRepository(JobRepository):
    """
    Repositório in-memory para testes unitários.
    Armazena Jobs em um dict indexado por JobId.
    """

    def __init__(self) -> None:
        # Dict simula o banco — chave é string do UUID para simplicidade
        self._store: dict[str, Job] = {}

    async def save(self, job: Job) -> None:
        self._store[str(job.id)] = job

    async def find_by_id(self, profile_id: ProfileId, job_id: JobId) -> Job | None:
        job = self._store.get(str(job_id), None)

        if job == None:
            return None
        
        if not job.profile_id.__eq__(profile_id):
            raise Exception("Perfil não relacionado a Vaga")

        return job

    async def find_by_profile_id(
        self,
        profile_id:       ProfileId,
        status_filter: JobStatus | None = None,
    ) -> list[Job]:
        jobs = [
            job for job in self._store.values()
            if job.profile_id.__eq__(profile_id)
            and (status_filter is None or job.status == status_filter)
        ]
        return jobs
    
    async def find_all(self) -> list[Job]:
        return list(self._store.values())

    async def find_indexed(self, profile_id: ProfileId) -> list[Job]:
        return [
            job for job in self._store.values()
            if job.status == JobStatus.INDEXED and job.profile_id.__eq__(profile_id)
        ]

    async def delete(self, profile_id: ProfileId, job_id: JobId) -> None:
        job = self._store.get(job_id.__str__(), None)
        if job and job.profile_id.__eq__(profile_id):
            self._store.pop(str(job_id), None)

    async def exists(self, profile_id: ProfileId, job_id: JobId) -> bool:
        job = self._store.get(job_id.__str__(), None)
        if job and job.profile_id.__eq__(profile_id):
            return True
        return False

    # ---- Helpers de teste ------------------------------------------------

    def count(self) -> int:
        """Retorna o total de Jobs armazenadas — útil para asserções."""
        return len(self._store)

    def clear(self) -> None:
        """Limpa o repositório entre testes."""
        self._store.clear()