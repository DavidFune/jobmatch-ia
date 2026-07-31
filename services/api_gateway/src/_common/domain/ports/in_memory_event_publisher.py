"""
Implementação in-memory do EventPublisher para testes unitários.

Captura os eventos publicados em listas — permite que os testes
verifiquem se o use case publicou o evento correto com o payload correto,
sem precisar de SQS ou LocalStack rodando.
"""

from __future__ import annotations

from src.domain.events import (
    JobCreated,
    JobDeleted,
    ProfileDeleted,
    ProfileIndexed,
    ProfileUpdated,
)
from src.domain.ports.event_publisher import EventPublisher


class InMemoryEventPublisher(EventPublisher):
    """
    Publisher in-memory para testes unitários.

    Cada tipo de evento tem sua própria lista — permite assertivas
    específicas por tipo sem precisar inspecionar um único log genérico.
    """

    def __init__(self) -> None:
        self.job_created_events:     list[JobCreated]     = []
        self.job_deleted_events:     list[JobDeleted]     = []
        self.profile_updated_events: list[ProfileUpdated] = []
        self.profile_indexed_events: list[ProfileIndexed] = []
        self.profile_deleted_events: list[ProfileDeleted] = []

    async def publish_job_created(self, event: JobCreated) -> None:
        self.job_created_events.append(event)

    async def publish_job_deleted(self, event: JobDeleted) -> None:
        self.job_deleted_events.append(event)

    async def publish_profile_updated(self, event: ProfileUpdated) -> None:
        self.profile_updated_events.append(event)

    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        self.profile_indexed_events.append(event)

    async def publish_profile_deleted(self, event: ProfileDeleted) -> None:
        self.profile_deleted_events.append(event)

    # ---- Helpers de teste ---------------------------------------------------

    def total_published(self) -> int:
        """Total de eventos publicados de qualquer tipo."""
        return (
            len(self.job_created_events)
            + len(self.job_deleted_events)
            + len(self.profile_updated_events)
            + len(self.profile_indexed_events)
        )

    def clear(self) -> None:
        """Limpa todos os eventos capturados entre testes."""
        self.job_created_events.clear()
        self.job_deleted_events.clear()
        self.profile_updated_events.clear()
        self.profile_indexed_events.clear()