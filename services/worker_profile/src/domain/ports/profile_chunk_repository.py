"""
Porta de saída — persistência de ProfileChunks no PGVector.

"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from src.domain.chunk import ProfileChunk


class ProfileChunkRepository(ABC):

    @abstractmethod
    async def save_batch(self, chunks: list[ProfileChunk]) -> None:
        """Persiste todos os chunks do perfil em batch."""
        ...

    @abstractmethod
    async def delete_by_profile_id(self, profile_id: uuid.UUID) -> None:
        """
        Remove todos os chunks anteriores do perfil.
        Chamado no início do fluxo always fresh, antes de gerar novos chunks.
        """
        ...