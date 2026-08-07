"""
Adapter de saída — persistência do AgentState no PostgreSQL.

Sessão identificada por profile_id (UNIQUE) — uma sessão por usuário.
Restaurada automaticamente no login via JWT → user_id → profile_id.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.session import AgentState
from src.domain.ports.session_repository import SessionRepository
from src.domain.clock import utc_now
from src.infrastructure.repositories.sqlalchemy.models import ChatSessionModel


class SQLAlchemySessionRepository(SessionRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, profile_id: uuid.UUID) -> AgentState | None:
        """Carrega estado da sessão pelo profile_id."""
        result = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.profile_id == profile_id
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return None

        return AgentState(
            profile_id=str(model.profile_id),
            user_id=None,          # não persiste — vem do JWT a cada request
            job_ids=model.job_ids or [],
            last_analysis=model.last_analysis,
            messages=model.messages or [],
            intent=None,           # transiente — não persiste
            action_result=None,    # transiente — não persiste
            error=None,            # transiente — não persiste
        )

    async def save(self, state: AgentState) -> None:
        """Upsert da sessão por profile_id."""
        profile_id = uuid.UUID(state["profile_id"])

        result = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.profile_id == profile_id
            )
        )
        model = result.scalar_one_or_none()
        now   = utc_now().isoformat()

        if model is None:
            model = ChatSessionModel(
                id=uuid.uuid4(),
                profile_id=profile_id,
                job_ids=state.get("job_ids", []),
                last_analysis=state.get("last_analysis"),
                messages=state.get("messages", []),
                created_at=now,
                updated_at=now,
            )
            self._session.add(model)
        else:
            model.job_ids       = state.get("job_ids", [])
            model.last_analysis = state.get("last_analysis")
            model.messages      = state.get("messages", [])
            model.updated_at    = now

        await self._session.commit()

    async def delete(self, profile_id: uuid.UUID) -> None:
        """Remove a sessão — chamado por DELETE /auth/session."""
        result = await self._session.execute(
            select(ChatSessionModel).where(
                ChatSessionModel.profile_id == profile_id
            )
        )
        model = result.scalar_one_or_none()
        if model is None:
            return
        await self._session.delete(model)
        await self._session.commit()