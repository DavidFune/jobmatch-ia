"""

Porta de saída — busca vetorial no PGVector.

O agent_service usa busca por similaridade coseno para encontrar
os chunks mais relevantes do perfil em relação aos requisitos da vaga.

Dois tipos de busca:
- Busca de chunks de Job por similaridade com o perfil
- Busca de chunks de Profile por similaridade com os requisitos da vaga
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from src.domain.value_objects import UUID


@dataclass
class ChunkMatch:
    """
    Resultado de uma busca vetorial — chunk + score de similaridade.

    chunk_id:   ID do chunk encontrado
    content:    texto do chunk
    chunk_type: tipo/categoria do chunk (requirement, skill, etc)
    similarity: score de similaridade coseno (0-1)
    """
    chunk_id:   UUID
    content:    str
    chunk_type: str
    similarity: float


class VectorSearchPort(ABC):
    """
    Porta de saída para busca vetorial no PGVector.

    O agente LangGraph usa esta porta para recuperar contexto relevante
    antes de calcular o score de compatibilidade.
    """

    @abstractmethod
    async def search_job_chunks(
        self,
        job_id:    uuid.UUID,
        query_embedding: list[float],
        top_k:     int = 5,
    ) -> list[ChunkMatch]:
        """
        Busca os chunks mais relevantes de uma Job
        em relação a um embedding de consulta.

        Args:
            job_id:          ID da Job para filtrar os chunks.
            query_embedding: embedding da consulta (do perfil do candidato).
            top_k:           número máximo de chunks retornados.
        """
        ...

    @abstractmethod
    async def search_profile_chunks(
        self,
        profile_id:      uuid.UUID,
        query_embedding: list[float],
        top_k:           int = 5,
    ) -> list[ChunkMatch]:
        """
        Busca os chunks mais relevantes do Profile
        em relação a um embedding de consulta.

        Args:
            profile_id:      ID do Profile para filtrar os chunks.
            query_embedding: embedding da consulta (dos requisitos da vaga).
            top_k:           número máximo de chunks retornados.
        """
        ...