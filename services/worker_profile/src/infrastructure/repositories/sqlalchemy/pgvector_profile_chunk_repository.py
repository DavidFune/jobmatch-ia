"""
Adapter de saída — persistência de ProfileChunks no PGVector.

Responsabilidade:
- Persistir chunks com embeddings na tabela profile_chunks
- Remover chunks anteriores de um Profile (always fresh)
"""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.chunk import ProfileChunk
from src.domain.clock import utc_now
from src.domain.value_objects import UUID as BasicUUID
from src.infrastructure.repositories.sqlalchemy.models import ProfileChunkModel
from src.domain.ports.profile_chunk_repository import ProfileChunkRepository

class ProfileID(BasicUUID):
    pass


# ── Adapter ───────────────────────────────────────────────────────────────────

class PGVectorProfileChunkRepository(ProfileChunkRepository):
    """
    Implementação concreta do ProfileChunkRepository usando pgvector + SQLAlchemy.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_model(chunk: ProfileChunk) -> ProfileChunkModel:
        if not chunk.has_embedding():
            raise ValueError(
                f"Chunk '{chunk.id}' não tem embedding — "
                f"chame EmbeddingPort.embed_batch() antes de persistir."
            )
        return ProfileChunkModel(
            id=chunk.id.value,
            profile_id=chunk.profile_id.value,
            category=chunk.category.value,
            content=chunk.content,
            embedding=chunk.embedding,
            created_at=utc_now(),
        )

    async def save_batch(self, chunks: list[ProfileChunk]) -> None:
        """
        Persiste todos os chunks em batch.
        Valida que todos têm embedding antes de qualquer insert.
        """
        if not chunks:
            return

        models = [self._to_model(chunk) for chunk in chunks]
        self._session.add_all(models)
        await self._session.commit()

    async def delete_by_profile_id(self, profile_id: ProfileID) -> None:
        """
        Remove todos os chunks anteriores do Profile.
        Primeiro passo do fluxo always fresh.
        """
        await self._session.execute(
            delete(ProfileChunkModel).where(
                ProfileChunkModel.profile_id == profile_id.__str__()
            )
        )
        await self._session.commit()