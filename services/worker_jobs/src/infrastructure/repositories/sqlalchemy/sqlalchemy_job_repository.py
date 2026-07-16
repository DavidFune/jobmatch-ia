"""
Adapter de saída — implementação concreta do JobRepository para o worker_jobs.

Diferença do SQLAlchemyJobRepository do api-gateway:
- Apenas find_by_id e save — interface mínima do worker
- O ORM model (JobModel) é idêntico — mesma tabela, mesmo banco
- Mapeamento mínimo — só os campos que o worker usa

Nota sobre o ORM model:
- Em um projeto maior, o JobModel seria compartilhado via pacote comum.
- Aqui ele é redefinido localmente para manter o isolamento entre serviços.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from services.worker_jobs.src.domain.value_objects import UUID
from src.domain.job import Job, JobStatus
from src.infrastructure.repositories.sqlalchemy.models import JobModel

class SQLAlchemyJobRepository:
    """
    Implementação concreta do JobRepository usando SQLAlchemy async.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(model: JobModel) -> Job:
        return Job(
            id=model.id,
            original_text=model.original_text,
            status=JobStatus(model.status),
            error_reason=model.error_reason,
            updated_at=datetime.now(timezone.utc),  # não usamos o valor do banco — só para satisfazer o dataclass
        )

    @staticmethod
    def _to_model(job: Job) -> JobModel:
        return JobModel(
            id=job.id,
            original_text=job.original_text,
            status=job.status.value,
            error_reason=job.error_reason,
            updated_at=job.updated_at.isoformat(),
        )

    async def find_by_id(self, job_id: UUID) -> Job | None:
        result = await self._session.execute(
            select(JobModel).where(JobModel.id == job_id.value)
        )
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def save(self, job: Job) -> None:
        """
        Atualiza apenas status, error_reason e updated_at.
        O worker nunca altera company, title ou original_text.
        """
        model = await self._session.get(JobModel, job.id)
        if model:
            model.status       = job.status.value
            model.error_reason = job.error_reason
            model.updated_at   = job.updated_at.isoformat()
            await self._session.commit()