"""
Adapter de saída — persistência do AgentState no PostgreSQL.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.value_objects import UUID
from src.domain.session import AgentState
from src.domain.ports.session_repository import SessionRepository
from src.domain.clock import utc_now
from src.infrastructure.repositories.sqlalchemy.models import ChatSessionModel


class SQLAlchemySessionRepository(SessionRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, session_id: str) -> AgentState | None:
        result = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.session_id == session_id
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None

        return AgentState(
            session_id=model.session_id,
            profile_id=str(model.profile_id) if model.profile_id else None,
            job_ids=model.job_ids or [],
            last_analysis=model.last_analysis,
            messages=model.messages or [],
            intent=None,
            action_result=None,
            error=None,
        )

    async def save(self, state: AgentState) -> None:
        existing = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.session_id == state["session_id"]
            )
        )
        model = existing.scalar_one_or_none()
        now   = utc_now()

        if model is None:
            model = ChatSessionModel(
                id=UUID.new().__str__(),
                session_id=state["session_id"],
                profile_id=UUID.from_string(state["profile_id"]).__str__() if state.get("profile_id") else None,
                job_ids=state.get("job_ids", []),
                last_analysis=state.get("last_analysis"),
                messages=state.get("messages", []),
                created_at=now,
                updated_at=now,
            )
            self._session.add(model)
        else:
            model.profile_id    = UUID.from_string(state["profile_id"]).__str__() if state.get("profile_id") else None
            model.job_ids       = state.get("job_ids", [])
            model.last_analysis = state.get("last_analysis")
            model.messages      = state.get("messages", [])
            model.updated_at    = now

        await self._session.commit()