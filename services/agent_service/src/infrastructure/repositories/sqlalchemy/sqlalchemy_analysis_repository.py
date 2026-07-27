"""
Adapter de saída — persistência de Analysis no PostgreSQL.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.analysis import Analysis, AnalysisId, Gap, JobId, ProfileId
from src.domain.clock import utc_now
from src.domain.value_objects import Recommendation
from src.domain.ports.analysis_repository import AnalysisRepository
from src.infrastructure.repositories.sqlalchemy.models import AnalysisModel


class SQLAlchemyAnalysisRepository(AnalysisRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_model(analysis: Analysis) -> AnalysisModel:
        return AnalysisModel(
            id=analysis.id.__str__(),
            job_id=analysis.job_id.__str__(),
            profile_id=analysis.profile_id.__str__(),
            score=analysis.score,
            recommendation=analysis.recommendation.value,
            gaps=[
                {"skill": g.skill, "description": g.description, "severity": g.severity}
                for g in analysis.gaps
            ],
            details=analysis.details,
            created_at=utc_now(),
        )

    @staticmethod
    def _to_domain(model: AnalysisModel) -> Analysis:
        gaps = [
            Gap(
                skill=g["skill"],
                description=g["description"],
                severity=g.get("severity", "medium"),
            )
            for g in (model.gaps or [])
        ]
        return Analysis(
            id=AnalysisId.from_string(str(model.id)),
            job_id=JobId.from_string(str(model.job_id)),
            profile_id=ProfileId.from_string(str(model.profile_id)),
            score=model.score,
            recommendation=Recommendation(model.recommendation),
            gaps=gaps,
            details=model.details or {},
            created_at=model.created_at,
        )

    async def save(self, analysis: Analysis) -> None:
        model = self._to_model(analysis)
        self._session.add(model)
        await self._session.commit()

    async def find_by_id(self, analysis_id: AnalysisId) -> Analysis | None:
        result = await self._session.execute(
            select(AnalysisModel).where(AnalysisModel.id == analysis_id.value)
        )
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def find_by_job_id(self, job_id: JobId) -> list[Analysis]:
        result = await self._session.execute(
            select(AnalysisModel)
            .where(AnalysisModel.job_id == job_id.value)
            .order_by(AnalysisModel.created_at.desc())
        )
        return [self._to_domain(m) for m in result.scalars().all()]