"""
Adapter de saída — persistência de User no PostgreSQL.
"""

from __future__ import annotations

from sqlalchemy import select, outerjoin
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.repositories.sqlalchemy.models import ChatSessionModel
from src.domain.user import User, UserId
from src.domain.ports.user_repository import UserRepository
from src.domain.clock import parse_utc, utc_now
from src.infrastructure.repositories.sqlalchemy.models import ProfileModel, UserModel, ChatSessionModel

class SQLAlchemyUserRepository(UserRepository):

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_domain(model: UserModel) -> User:
        return User(
            id=model.id,
            email=model.email,
            email_verified=model.email_verified,
            password_hash=model.password_hash,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    @staticmethod
    def _to_model(user: User) -> UserModel:
        return UserModel(
            id=user.id,
            email=user.email,
            email_verified=user.email_verified,
            password_hash=user.password_hash,
            created_at=user.created_at,
            updated_at=user.updated_at,
        )

    async def save(self, user: User) -> None:
        existing = await self._session.get(UserModel, user.id)
        if existing is None:
            self._session.add(self._to_model(user))
        else:
            existing.email          = user.email
            existing.email_verified = user.email_verified
            existing.password_hash  = user.password_hash
            existing.updated_at     = user.updated_at
        await self._session.commit()


    async def get_user_context(self, user_id: UserId) -> dict | None:
        result = await self._session.execute(
            select(
                UserModel.id.label("user_id"),
                ProfileModel.id.label("profile_id"),
                ChatSessionModel.id.label("session_id"),
            )
            .select_from(UserModel)
            .outerjoin(ProfileModel,      ProfileModel.user_id    == UserModel.id)
            .outerjoin(ChatSessionModel,  ChatSessionModel.profile_id == ProfileModel.id)
            .where(UserModel.id == user_id)
        )
        row = result.one_or_none()
        if row is None:
            return None
        return {
            "user_id":    row.user_id,
            "profile_id": row.profile_id,    # None se não tem perfil
            "session_id": row.session_id,    # None se não tem sessão
        }

    async def find_by_id(self, user_id: UserId) -> User | None:
        model = await self._session.get(UserModel, user_id.__str__())
        return self._to_domain(model) if model else None

    async def find_by_email(self, email: str) -> User | None:
        result = await self._session.execute(
            select(UserModel).where(UserModel.email == email.lower().strip())
        )
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None