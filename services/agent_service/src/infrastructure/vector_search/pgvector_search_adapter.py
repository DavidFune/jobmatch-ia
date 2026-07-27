"""
Adapter de saída — busca vetorial por similaridade coseno no PGVector.

Lê das tabelas job_chunks e profile_chunks criadas pelos workers.
Usa operador <=> do pgvector para calcular distância coseno.
"""

from __future__ import annotations

from sqlalchemy import Column, String, Text, select
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import DeclarativeBase

try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    Vector = None

from src.domain.ports.vector_search_port import ChunkMatch, VectorSearchPort
from src.domain.analysis import JobId

# ── ORM Models (somente leitura) ──────────────────────────────────────────────

class Base(DeclarativeBase):
    pass


class JobChunkModel(Base):
    """
    ORM model de leitura da tabela job_chunks — criada pelo worker_jobs.
    O agent_service nunca escreve nessa tabela.
    """
    __tablename__ = "job_chunks"

    id         = Column(UUID(as_uuid=True), primary_key=True)
    job_id     = Column(UUID(as_uuid=True), nullable=False)
    chunk_type = Column(String(50), nullable=False)
    content    = Column(Text, nullable=False)
    embedding  = Column(Vector(1024) if Vector else Text, nullable=True)


class ProfileChunkModel(Base):
    """
    ORM model de leitura da tabela profile_chunks — criada pelo worker_profile.
    O agent_service nunca escreve nessa tabela.
    """
    __tablename__ = "profile_chunks"

    id         = Column(UUID(as_uuid=True), primary_key=True)
    profile_id = Column(UUID(as_uuid=True), nullable=False)
    category   = Column(String(50), nullable=False)
    content    = Column(Text, nullable=False)
    embedding  = Column(Vector(1024) if Vector else Text, nullable=True)


# ── Adapter ───────────────────────────────────────────────────────────────────

class PGVectorSearchAdapter(VectorSearchPort):
    """
    Implementação concreta do VectorSearchPort usando pgvector.

    Usa o operador <=> (distância coseno) do pgvector para ordenar
    os chunks por similaridade com o embedding da query.

    Similaridade = 1 - distância coseno.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def search_job_chunks(
        self,
        job_id:          JobId,
        query_embedding: list[float],
        top_k:           int = 5,
    ) -> list[ChunkMatch]:
        """
        Busca os top_k chunks mais similares de uma Job.
        Filtra por job_id e ordena por distância coseno crescente.
        """
        distance = JobChunkModel.embedding.cosine_distance(query_embedding)

        result = await self._session.execute(
            select(
                JobChunkModel.id,
                JobChunkModel.content,
                JobChunkModel.chunk_type,
                (1 - distance).label("similarity"),
            )
            .where(JobChunkModel.job_id == job_id.__str__())
            .where(JobChunkModel.embedding.is_not(None))
            .order_by(distance)
            .limit(top_k)
        )

        return [
            ChunkMatch(
                chunk_id=row.id,
                content=row.content,
                chunk_type=row.chunk_type,
                similarity=float(row.similarity),
            )
            for row in result.all()
        ]

    async def search_profile_chunks(
        self,
        profile_id:      UUID,
        query_embedding: list[float],
        top_k:           int = 5,
    ) -> list[ChunkMatch]:
        """
        Busca os top_k chunks mais similares do Profile.
        Filtra por profile_id e ordena por distância coseno crescente.
        """
        distance = ProfileChunkModel.embedding.cosine_distance(query_embedding)

        result = await self._session.execute(
            select(
                ProfileChunkModel.id,
                ProfileChunkModel.content,
                ProfileChunkModel.category.label("chunk_type"),
                (1 - distance).label("similarity"),
            )
            .where(ProfileChunkModel.profile_id == profile_id.__str__())
            .where(ProfileChunkModel.embedding.is_not(None))
            .order_by(distance)
            .limit(top_k)
        )

        return [
            ChunkMatch(
                chunk_id=row.id,
                content=row.content,
                chunk_type=row.chunk_type,
                similarity=float(row.similarity),
            )
            for row in result.all()
        ]