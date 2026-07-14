"""
Representação da Job no Indexing Context (worker_jobs).

Decisão de design:
- O worker_jobs não importa o domain do api-gateway.
  Cada serviço é autônomo com seu próprio modelo de domínio.
- A Job aqui é uma representação mínima — só o que o worker precisa:
  id, original_text para chunking, e status para atualizar.
- As transições de status são as mesmas do api-gateway (JobStatus),
  mas definidas localmente para manter o isolamento entre serviços.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum


class JobStatus(str, Enum):
    """
    Ciclo de vida da Job — mesmos valores do api-gateway.
    Definido localmente para não criar dependência entre serviços.
    """
    QUEUED     = "queued"
    PROCESSING = "processing"
    INDEXED    = "indexed"
    ERROR      = "error"


_VALID_TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.QUEUED:     {JobStatus.PROCESSING},
    JobStatus.PROCESSING: {JobStatus.INDEXED, JobStatus.ERROR},
    JobStatus.INDEXED:    set(),
    JobStatus.ERROR:      set(),
}


class JobError(Exception):
    """Base para exceções de domínio da Job no worker_jobs."""


class InvalidStatusTransitionError(JobError):
    """Transição de status inválida."""


@dataclass
class Job:
    """
    Representação mínima da Job no Indexing Context.
    Carregada do banco pelo JobRepository antes do pipeline de indexação.
    """

    id:            uuid.UUID
    original_text: str
    status:        JobStatus
    error_reason:  str | None
    updated_at:    datetime

    def start_processing(self) -> None:
        """Transita QUEUED → PROCESSING."""
        self._transition_to(JobStatus.PROCESSING)

    def mark_as_indexed(self) -> None:
        """Transita PROCESSING → INDEXED após pipeline concluído."""
        self._transition_to(JobStatus.INDEXED)
        self.error_reason = None

    def mark_as_error(self, reason: str) -> None:
        """Transita PROCESSING → ERROR com motivo registrado."""
        self._transition_to(JobStatus.ERROR)
        self.error_reason = reason

    def _transition_to(self, next_status: JobStatus) -> None:
        allowed = _VALID_TRANSITIONS.get(self.status, set())
        if next_status not in allowed:
            raise InvalidStatusTransitionError(
                f"Transição inválida: {self.status.value} → {next_status.value}"
            )
        self.status     = next_status
        self.updated_at = self.__timezone_utc()
    
    @staticmethod
    def __timezone_utc() -> datetime:
        return datetime.now(timezone.utc)