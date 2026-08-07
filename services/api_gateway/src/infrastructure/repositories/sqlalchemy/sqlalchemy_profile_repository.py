"""
Adapter de saída — implementação concreta do ProfileRepository usando SQLAlchemy.

Responsabilidade exclusiva nesta camada:
- Persistir e recuperar dados RELACIONAIS do Profile (id, current_text,
  status, total_chunks, error_reason, created_at, updated_at).
- Nunca gera embeddings, nunca toca PGVector, nunca conhece chunks.
  Esses dados são responsabilidade do worker-perfil via Indexing Context.

O current_text é armazenado aqui para que o api-gateway possa reenviar
o conteúdo ao worker caso seja necessário reprocessar sem que o usuário
precise submeter novamente.
"""

from __future__ import annotations

import logging
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.profile import Profile, ProfileId, ProfileStatus, UserId
from src.domain.ports.profile_repository import ProfileRepository
from src.infrastructure.repositories.sqlalchemy.models import ProfileModel

logger = logging.getLogger(__name__)
class SQLAlchemyProfileRepository(ProfileRepository):
    """
    Implementação concreta do ProfileRepository usando SQLAlchemy async.

    Recebe AsyncSession via injeção de dependência.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── Mapeamentos domínio ↔ ORM ─────────────────────────────────────────────

    @staticmethod
    def _to_model(profile: Profile) -> ProfileModel:
        """
        Converte um objeto de domínio Profile para o ORM model.
        """
        return ProfileModel(
            id=profile.id.value,
            user_id=profile.user_id.__str__(),
            current_text=profile.current_text,
            status=profile.status.value,
            total_chunks=profile.total_chunks,
            error_reason=profile.error_reason,
            created_at=profile.created_at,
            updated_at=profile.updated_at,
        )

    @staticmethod
    def _to_domain(model: ProfileModel) -> Profile:
        """
        Converte um ORM model para um objeto de domínio Profile.
        """
        return Profile(
            id=ProfileId.from_string(str(model.id)),
            user_id=UserId.from_string(str(model.user_id)),
            current_text=model.current_text,
            status=ProfileStatus(model.status),
            total_chunks=model.total_chunks,
            error_reason=model.error_reason,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    # ── Implementação do contrato ─────────────────────────────────────────────

    async def save(self, profile: Profile) -> None:
        """
        Upsert — insere se não existe, atualiza se já existe.

        Usado em três momentos:
        - criação do Profile (INSERT)
        - atualização de texto pelo usuário (UPDATE current_text + status)
        - atualização de status pelo worker (UPDATE status + total_chunks)
        """
        model = self._to_model(profile)
        await self._session.merge(model)
        await self._session.commit()

    async def find_current(self, use_id: UserId) -> Profile | None:
        """
        Retorna o Profile ativo do sistema (single user).

        Busca o registro mais recente — em caso de múltiplos registros
        (situação não esperada no escopo atual), retorna o mais novo.
        Em evolução multi-usuário, este método receberia um user_id.
        """
        result = await self._session.execute(
            select(ProfileModel)
            .where(ProfileModel.user_id == use_id.__str__())
            .order_by(ProfileModel.created_at.desc()).limit(1)
        )
        model = result.scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def find_by_user_id(self, user_id: UserId, profile_id: ProfileId) -> Profile | None:
        """
        Busca um Profile pelo ID. Retorna None se não encontrado.
        Preparado para evolução multi-usuário.
        """
        try:
            result = await self._session.execute(
                select(ProfileModel).where(
                    ProfileModel.id == profile_id.__str__(),
                    ProfileModel.user_id == user_id.__str__(),
                )
            )
            model = result.scalar_one_or_none()
            return self._to_domain(model) if model else None
        except Exception as e:
            logger.error("Falha ao buscar profile no banco - profile_is=%s", profile_id.__str__())

    async def find_by_id(self, profile_id: ProfileId) -> Profile | None:
        """
        Busca um Profile pelo ID. Retorna None se não encontrado.
        Preparado para evolução multi-usuário.
        """
        try:
            result = await self._session.execute(
                select(ProfileModel).where(ProfileModel.id == profile_id.__str__())
            )
            model = result.scalar_one_or_none()
            return self._to_domain(model) if model else None
        except Exception as e:
            logger.error("Falha ao buscar profile no banco - profile_is=%s", profile_id.__str__())

    async def delete(self, profile_id: ProfileId) -> None:
        """
        Remove um Profile pelo ID.

        Chunks associados no PGVector são removidos pelo worker-perfil —
        não é responsabilidade desta camada.
        """
        model = await self._session.get(ProfileModel, profile_id.value)
        if model:
            await self._session.delete(model)
            await self._session.commit()

    async def exists(self) -> bool:
        """
        Verifica se existe algum Profile cadastrado.
        Mais eficiente que find_current() para validação de pré-condição.
        """
        result = await self._session.execute(
            select(ProfileModel.id).limit(1)
        )
        return result.scalar_one_or_none() is not None