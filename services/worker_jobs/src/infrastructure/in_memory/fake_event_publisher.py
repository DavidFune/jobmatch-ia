"""
Fake do EventPublisher para testes unitários do worker_jobs.

Captura os eventos publicados para que os testes possam
verificar se o use case publicou o evento correto com o payload correto.
"""

from __future__ import annotations

from src.domain.events import JobIndexed, JobChunksDeleted
from src.domain.ports.event_publisher import EventPublisher


class FakeEventPublisher(EventPublisher):
    """
    Publisher in-memory para testes unitários.
    Captura JobIndexed em lista — permite assertivas precisas.
    """

    def __init__(self) -> None:
        self.job_indexed_events: list[JobIndexed] = []
        self.job_chunks_deleted: list[JobIndexed] = []

    async def publish_job_indexed(self, event: JobIndexed) -> None:
        self.job_indexed_events.append(event)
    
    async def publish_job_chunks_deleted(self, event: JobChunksDeleted) -> None:
        self.job_chunks_deleted.append(event)

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def total_published(self) -> int:
        """Total de eventos publicados."""
        return len(self.job_indexed_events)

    def last_event(self) -> JobIndexed | None:
        """Retorna o último evento publicado."""
        return self.job_indexed_events[-1] if self.job_indexed_events else None

    def clear(self) -> None:
        """Limpa os eventos capturados entre testes."""
        self.job_indexed_events.clear()