"""
Adapter de saída — implementação concreta do JobChunkRepository usando PGVector.

Responsabilidade:
- Persistir chunks com embeddings no PostgreSQL via pgvector
- Remover chunks de uma Job deletada

Inserção em batch via INSERT ... VALUES (...), (...) —
evita N roundtrips ao banco para datasets de chunks típicos (5-30 por vaga).
"""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.chunk import JobChunk
from src.domain.value_objects import UUID
from src.infrastructure.repositories.sqlalchemy.models import JobChunkModel
from src.domain.exceptions import OrphanJobError

class PGVectorJobChunkRepository:
    """
    Implementação concreta do JobChunkRepository usando pgvector + SQLAlchemy.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_model(chunk: JobChunk) -> JobChunkModel:
        if not chunk.has_embedding():
            raise ValueError(
                f"Chunk '{chunk.id}' não tem embedding — "
                f"chame EmbeddingPort.embed_batch() antes de persistir."
            )
        return JobChunkModel(
            id=chunk.id.value,
            job_id=chunk.job_id.value,
            chunk_type=chunk.chunk_type.value,
            content=chunk.content,
            embedding=chunk.embedding,
            created_at=chunk.created_at,
        )

    async def save_batch(self, chunks: list[JobChunk]) -> None:
        if not chunks:
            return
        try:
            # Valida todos antes de inserir — falha atômica se algum estiver sem embedding
            models = [self._to_model(chunk) for chunk in chunks]
            self._session.add_all(models)
            await self._session.commit()
        except Exception as exc:
            await self._session.rollback()
            # FK violation — Job não existe no banco
            if "ForeignKeyViolationError" in type(exc.__cause__).__name__ if exc.__cause__ else "":
                raise OrphanJobError(
                    f"Job não existe no banco — chunks órfãos descartados: {exc}"
                ) from exc
            raise

    async def delete_by_job_id(self, job_id: UUID) -> None:
        """
        Remove todos os chunks da Job do PGVector.
        Chamado ao consumir o evento JobDeleted.
        """
        await self._session.execute(
            delete(JobChunkModel).where(JobChunkModel.job_id == job_id.value)
        )
        await self._session.commit()