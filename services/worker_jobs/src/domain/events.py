"""
Domain Events consumidos pelo worker_jobs.

O worker_jobs só precisa deserializar — nunca publica eventos.
Define apenas os eventos que ele processa: JobCreated e JobDeleted.

O formato do payload segue o mesmo contrato do api-gateway
(serialize_event) — garantido pelo campo "type" na mensagem SQS.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.domain.clock import utc_now
from src.domain.exceptions import UnknownEventError
from src.domain.value_objects import UUID


@dataclass(frozen=True)
class JobCreated:
    """
    Evento consumido ao receber uma nova vaga para indexar.
    Payload mínimo necessário para o pipeline de indexação.
    """
    job_id:        UUID
    company:       str
    title:         str
    original_text: str
    event_id:      UUID = field(default_factory=UUID.new)
    occurred_at:   datetime  = field(default_factory=utc_now)


@dataclass(frozen=True)
class JobDeleted:
    """
    Evento consumido ao receber remoção de uma vaga.
    O worker remove os chunks do PGVector.
    """
    job_id:      UUID
    event_id:    UUID = field(default_factory=UUID.new)
    occurred_at: datetime  = field(default_factory=utc_now)

@dataclass(frozen=True)
class JobIndexed:
    job_id:       UUID
    total_chunks: int
    event_id:     UUID = field(default_factory=UUID.new)
    occurred_at:  datetime  = field(default_factory=utc_now)

@dataclass(frozen=True)
class JobChunksDeleted:
    job_id:      UUID
    event_id:    UUID = field(default_factory=UUID.new)
    occurred_at: datetime  = field(default_factory=utc_now)


# ── Deserialização ────────────────────────────────────────────────────────────

_REGISTRY = {
    "JobCreated": JobCreated,
    "JobDeleted": JobDeleted,
}



def deserialize_event(data: dict) -> JobCreated | JobDeleted:
    """
    Deserializa o dict recebido do SQS para o evento correto.

    Lança UnknownEventError para tipos não registrados —
    o consumer descarta a mensagem em vez de travar em loop de retry.
    """
    event_type  = data.get("type")
    event_class = _REGISTRY.get(event_type)

    if event_class is None:
        raise UnknownEventError(
            f"Tipo de evento não reconhecido por este worker: '{event_type}'"
        )

    payload = data.get("payload", {})

    return event_class(
        **{
            k: UUID(v) if k in ("job_id", "event_id") else v
            for k, v in payload.items()
            if k in event_class.__dataclass_fields__
        },
        event_id=UUID(data["event_id"]),
        occurred_at=datetime.fromisoformat(data["occurred_at"]),
    )

def serialize_job_indexed(event: JobIndexed) -> dict:
    """
    Serializa JobIndexed para publicação no SQS.
    Mesmo formato do serialize_event() do api-gateway.
    """
    return {
        "type":        "JobIndexed",
        "event_id":    str(event.event_id),
        "occurred_at": event.occurred_at.isoformat(),
        "payload": {
            "job_id":   str(event.job_id),
            "total_chunks": event.total_chunks,
        },
    }

def serialize_job_chunks_deleted(event: JobChunksDeleted) -> dict:
    """
    Serializa JobChunksDeleted para publicação no SQS.
    Mesmo formato do serialize_event() do api-gateway.
    """
    return {
        "type":        "JobChunksDeleted",
        "event_id":    str(event.event_id),
        "occurred_at": event.occurred_at.isoformat(),
        "payload": {
            "job_id":   str(event.job_id),
        },
    }