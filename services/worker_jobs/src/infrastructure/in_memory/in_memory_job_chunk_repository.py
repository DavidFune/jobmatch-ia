"""
Fake do JobChunkRepository para testes unitários do worker_jobs.
"""

from __future__ import annotations

from src.domain.value_objects import UUID
from src.domain.chunk import JobChunk
from src.domain.ports.job_chunk_repository import JobChunkRepository


class InMemoryJobChunkRepository(JobChunkRepository):

    def __init__(self) -> None:
        self._store: list[JobChunk] = []

    async def save_batch(self, chunks: list[JobChunk]) -> None:
        self._store.extend(chunks)

    async def delete_by_job_id(self, job_id: UUID) -> None:
        self._store = [c for c in self._store if c.job_id != job_id]

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def chunks_for(self, job_id: UUID) -> list[JobChunk]:
        return [c for c in self._store if c.job_id == job_id]

    def count(self) -> int:
        return len(self._store)