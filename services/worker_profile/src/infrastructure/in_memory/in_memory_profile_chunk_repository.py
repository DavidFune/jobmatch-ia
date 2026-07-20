"""
Fake do ProfileChunkRepository para testes unitários.
"""

from __future__ import annotations

import uuid

from src.domain.chunk import ProfileChunk
from src.domain.ports.profile_chunk_repository import ProfileChunkRepository


class InMemoryProfileChunkRepository(ProfileChunkRepository):

    def __init__(self) -> None:
        self._store: list[ProfileChunk] = []

    async def save_batch(self, chunks: list[ProfileChunk]) -> None:
        self._store.extend(chunks)

    async def delete_by_profile_id(self, profile_id: uuid.UUID) -> None:
        self._store = [c for c in self._store if c.profile_id != profile_id]

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def chunks_for(self, profile_id: uuid.UUID) -> list[ProfileChunk]:
        """Retorna chunks de um profile específico."""
        return [c for c in self._store if c.profile_id == profile_id]

    def count(self) -> int:
        """Total de chunks armazenados."""
        return len(self._store)

    def clear(self) -> None:
        """Limpa o repositório entre testes."""
        self._store.clear()