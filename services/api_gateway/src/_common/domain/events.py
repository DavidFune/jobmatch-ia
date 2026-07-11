from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime, timezone
from api_gateway.src._common.domain.value_objects import UUID

@dataclass(frozen=True)
class DomainEvent:
    """
    Base para todos os Domain Events do sistema.
 
    event_id:    identificador único do evento — usado para idempotência no consumer.
    occurred_at: momento em que o fato aconteceu no domínio.
                 Imutável — representa um fato passado, não uma intenção futura.
    """

    event_id: UUID = field(default_factory=UUID.new)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def event_name(self):
        """Nome canonico do evento - usado como tipo da mensagem SQS"""
        return self.__class__.__name__
