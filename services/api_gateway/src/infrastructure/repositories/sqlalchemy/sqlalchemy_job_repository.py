"""
Adapter de saída — implementação concreta do JobRepository usando SQLAlchemy.

Responsabilidade exclusiva nesta camada:
- Persistir e recuperar dados RELACIONAIS da Job (id, company, title,
  original_text, status, error_reason, created_at, updated_at).
- Nunca gera embeddings, nunca toca PGVector, nunca conhece chunks.
  Esses dados são responsabilidade do worker-vagas via Indexing Context.

Mapeamento:
    Domain Object (Job)  ←→  ORM Model (JobModel)  ←→  PostgreSQL (tabela jobs)

O domínio nunca importa JobModel — o mapeamento acontece exclusivamente
nesta camada. Isso garante que o domínio continue agnóstico à persistência.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.job import Job, JobId, JobStatus
from src.domain.ports.job_repository import JobRepository, ProfileId
from src.infrastructure.repositories.sqlalchemy.models import JobModel


class SQLAlchemyJobRepository(JobRepository):
    """
    Implementação concreta do JobRepository usando SQLAlchemy async.

    Recebe AsyncSession via injeção de dependência — nunca cria
    a sessão internamente. Isso permite que o Application Layer
    controle o ciclo de vida da transação quando necessário.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── Mapeamentos domínio ↔ ORM ─────────────────────────────────────────────

    @staticmethod
    def _to_model(job: Job) -> JobModel:
        """
        Converte um objeto de domínio Job para o ORM model.
        Chamado antes de persistir — o domínio não conhece JobModel.
        """
        return JobModel(
            id=job.id.value,
            profile_id=job.profile_id.__str__(),
            company=job.company,
            title=job.title,
            original_text=job.original_text,
            status=job.status.value,
            error_reason=job.error_reason,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    @staticmethod
    def _to_domain(model: JobModel) -> Job:
        """
        Converte um ORM model para um objeto de domínio Job.
        Chamado após consultas — o domínio recebe Job, nunca JobModel.
        """
        return Job(
            id=JobId.from_string(str(model.id)),
            profile_id=ProfileId.from_string(str(model.profile_id)),
            company=model.company,
            title=model.title,
            original_text=model.original_text,
            status=JobStatus(model.status),
            error_reason=model.error_reason,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    # ── Implementação do contrato ─────────────────────────────────────────────

    async def save(self, job: Job) -> None:
        """
        Upsert — insere se não existe, atualiza se já existe.

        Usa merge() do SQLAlchemy que resolve o upsert automaticamente
        com base na primary key. Adequado para os dois momentos de uso:
        - criação da Job (INSERT)
        - atualização de status pelo worker (UPDATE)
        """
        model = self._to_model(job)
        await self._session.merge(model)
        await self._session.commit()

    async def find_by_id(self, profile_id: ProfileId, job_id: JobId) -> Job | None:
        """
        Busca uma Job pelo ID. Retorna None se não encontrada.
        """
        result = await self._session.execute(
            select(JobModel).where(
                JobModel.profile_id == profile_id.__str__(),
                JobModel.id == job_id.__str__()
            )
        )
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def find_by_profile_id(
        self,
        profile_id:       ProfileId,
        status_filter: JobStatus | None = None,
    ) -> list[Job]:
        """
        Lista todas as vagas do usuário com filtro opcional de status.
        Ordenadas por data de criação decrescente — mais recentes primeiro.
        """
        query = (
            select(JobModel)
            .where(JobModel.profile_id == profile_id.__str__())
            .order_by(JobModel.created_at.desc())
        )

        if status_filter is not None:
            query = query.where(JobModel.status == status_filter.value)

        result = await self._session.execute(query)
        return [self._to_domain(model) for model in result.scalars().all()]

    async def find_all(self) -> list[Job]:
        """
        Retorna todas as Jobs ordenadas por data de criação (mais recentes primeiro).
        Usado pela interface Gradio para exibir a lista completa de vagas.
        """
        result = await self._session.execute(
            select(JobModel).order_by(JobModel.created_at.desc())
        )
        return [self._to_domain(m) for m in result.scalars().all()]

    async def find_indexed(self, profile_id: ProfileId) -> list[Job]:
        """
        Retorna apenas Jobs com status INDEXED.
        Usado pelo Matching Context — só vagas indexadas participam de análise.
        """
        result = await self._session.execute(
            select(JobModel)
            .where(
                JobModel.profile_id ==profile_id.__str__(), 
                JobModel.status == JobStatus.INDEXED.value
            )
            .order_by(JobModel.created_at.desc())
        )
        return [self._to_domain(m) for m in result.scalars().all()]

    async def delete(self, profile_id: ProfileId, job_id: JobId) -> None:
        """
        Remove uma Job pelo ID.

        Chunks associados no PGVector são removidos pelo worker-vagas
        ao consumir o evento JobDeleted — não é responsabilidade desta camada.
        """
        model = await self._session.get(JobModel, job_id.value)
        if not str(profile_id) == str(model.profile_id):
            raise Exception(f"O job={job_id.__str__()} não pertence ao perfil {profile_id.__str__()}")
        if model:
            await self._session.delete(model)
            await self._session.commit()

    async def exists(self, profile_id: ProfileId, job_id: JobId) -> bool:
        """
        Verifica existência sem carregar o objeto completo.
        Mais eficiente que find_by_id quando só precisamos confirmar existência.
        """
        result = await self._session.execute(
            select(JobModel.id).where(
                JobModel.profile_id ==profile_id.__str__(), 
                JobModel.id == job_id.__str__()
            )
        )
        return result.scalar_one_or_none() is not None