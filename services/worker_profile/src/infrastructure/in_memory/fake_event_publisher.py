"""
Fake do EventPublisher para testes unitários do worker_profile.

Captura os eventos publicados para que os testes possam
verificar se o use case publicou o evento correto com o payload correto.
"""

from __future__ import annotations

from src.domain.events import ProfileIndexed
from src.domain.ports.event_publisher import EventPublisher


class FakeEventPublisher(EventPublisher):
    """
    Publisher in-memory para testes unitários.
    Captura ProfileIndexed em lista — permite assertivas precisas.
    """

    def __init__(self) -> None:
        self.profile_indexed_events: list[ProfileIndexed] = []

    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        self.profile_indexed_events.append(event)

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def total_published(self) -> int:
        """Total de eventos publicados."""
        return len(self.profile_indexed_events)

    def last_event(self) -> ProfileIndexed | None:
        """Retorna o último evento publicado."""
        return self.profile_indexed_events[-1] if self.profile_indexed_events else None

    def clear(self) -> None:
        """Limpa os eventos capturados entre testes."""
        self.profile_indexed_events.clear()