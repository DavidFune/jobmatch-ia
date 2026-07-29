"""
Domain Events consumidos e publicados pelo worker_profile.

Consome: ProfileUpdated (api-gateway publica)
Publica: ProfileIndexed (api-gateway consome para atualizar status)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.domain.clock import utc_now, parse_utc
from src.domain.value_objects import UUID
from src.domain.exceptions import UnknownEventError


@dataclass(frozen=True)
class ProfileUpdated:
    """
    Evento consumido ao receber novo texto de perfil para indexar.

    Fluxo always fresh:
    1. Remove todos os chunks anteriores do PGVector
    2. Gera novos chunks + embeddings
    3. Persiste no PGVector
    4. Publica ProfileIndexed
    """
    profile_id:   UUID
    profile_text: str
    event_id:     UUID = field(default_factory=UUID.new)
    occurred_at:  datetime  = field(default_factory=utc_now)
 
@dataclass(frozen=True)
class ProfileDeleted:
    """
    Perfil foi deletado pelo usuário.
    Worker remove todos os chunks do PGVector — evita órfãos.
    """
    profile_id:  UUID
    event_id:    UUID = field(default_factory=UUID.new)
    occurred_at: datetime  = field(default_factory=utc_now)
 

@dataclass(frozen=True)
class ProfileIndexed:
    """
    Evento publicado após indexação bem-sucedida do perfil.
    O api-gateway consome para atualizar status do Profile para INDEXED
    e registrar o total_chunks.
    """
    profile_id:   UUID
    total_chunks: int
    event_id:     UUID = field(default_factory=UUID.new)
    occurred_at:  datetime  = field(default_factory=utc_now)


# ── Deserialização ────────────────────────────────────────────────────────────

_REGISTRY = {
    "ProfileUpdated": ProfileUpdated,
}


def deserialize_event(data: dict) -> ProfileUpdated:
    """
    Deserializa dict recebido do SQS para o evento correto.
    Só reconhece ProfileUpdated — outros tipos lançam UnknownEventError.
    """
    event_type  = data.get("type")
    event_class = _REGISTRY.get(event_type)

    if event_class is None:
        raise UnknownEventError(
            f"Tipo de evento não reconhecido por este worker: '{event_type}'"
        )

    payload = data.get("payload", {})

    return event_class(
        profile_id=UUID(payload["profile_id"]),
        profile_text=payload["profile_text"],
        event_id=UUID(data["event_id"]),
        occurred_at=parse_utc(data["occurred_at"]),
    )


def serialize_profile_indexed(event: ProfileIndexed) -> dict:
    """
    Serializa ProfileIndexed para publicação no SQS.
    Mesmo formato do serialize_event() do api-gateway.
    """
    return {
        "type":        "ProfileIndexed",
        "event_id":    str(event.event_id),
        "occurred_at": event.occurred_at.isoformat(),
        "payload": {
            "profile_id":   str(event.profile_id),
            "total_chunks": event.total_chunks,
        },
    }