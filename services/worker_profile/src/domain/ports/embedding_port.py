"""
Porta de saída — geração de embeddings para chunks de perfil.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.chunk import ProfileChunk


class EmbeddingPort(ABC):

    @abstractmethod
    async def embed_batch(self, chunks: list[ProfileChunk]) -> list[ProfileChunk]:
        """
        Gera embeddings para todos os chunks em batch.
        Retorna os mesmos chunks com embedding preenchido.
        """
        ...