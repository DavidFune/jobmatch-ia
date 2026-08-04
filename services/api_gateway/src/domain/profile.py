"""
Bounded Context: Profile Context
Aggregate Root: Profile

Decisões de domínio:
- Profile tem ID próprio e user_id — cada usuário tem seu próprio perfil.
- Ao atualizar o texto, o Profile é substituído integralmente (always fresh).
  Não existe merge ou atualização parcial — chunks anteriores são descartados
  pelo worker-profile antes de indexar o novo conteúdo.
- ProfileStatus controla se o profile está pronto para ser usado em análises.
  Um profile QUEUED não participa de análises.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from src._common.domain.value_objects import UUID
from src._common.domain.aggregate_root import AggregateRoot
from src.domain.exceptions import ProfileError
from src.domain.value_objects.profile_status import ProfileStatus
from src.domain.user import UserId
from src.domain.clock import utc_now

# ── Aggregate Root ────────────────────────────────────────────────────────────

class ProfileId(UUID):
    pass


@dataclass
class Profile(AggregateRoot):
    """
    Aggregate Root do Profile Context.

    Invariantes protegidas:
    - user_id é obrigatório — todo perfil pertence a um usuário.
    - current_text é obrigatório e não vazio.
    - status transita apenas por sequências válidas definidas em ProfileStatus.
    - error_reason só pode ser definido quando status é ERROR.
    - total_chunks só é definido quando status é INDEXED.

    Regra de negócio explícita (always fresh):
    - Ao receber novo texto via update(), o Profile transita para QUEUED.
    - O worker-profile limpa os chunks anteriores antes de inserir os novos.
    """

    id:           ProfileId
    user_id:      UserId       # ← vincula ao usuário dono do perfil
    current_text: str
    status:       ProfileStatus
    total_chunks: int | None
    error_reason: str | None
    created_at:   datetime
    updated_at:   datetime


    # ── Factory method ────────────────────────────────────────────────────────

    @classmethod
    def create(cls, user_id: UserId, text: str) -> Profile:
        """
        Cria um novo Profile com status QUEUED vinculado ao usuário.
        """
        cls._validate_required(text, "current_text")

        now = cls.utc_now()

        return cls(
            id=ProfileId.new(),
            user_id=user_id,
            current_text=text.strip(),
            status=ProfileStatus.QUEUED,
            total_chunks=None,
            error_reason=None,
            created_at=now,
            updated_at=now,
        )

    # ── Comportamentos de domínio ─────────────────────────────────────────────

    def update(self, new_text: str) -> None:
        """
        Substitui o texto do Profile integralmente e transita para QUEUED.
        """
        self._validate_required(new_text, "current_text")
        self.current_text = new_text.strip()
        self.status = (
            self.status
            if self.status == ProfileStatus.QUEUED
            else self.status.transition_to(ProfileStatus.QUEUED)
        )
        self.total_chunks = None
        self.error_reason = None
        self.updated_at   = utc_now()

    def mark_as_indexed(self, total_chunks: int) -> None:
        """Transita para INDEXED após o worker-profile concluir a indexação."""
        if total_chunks <= 0:
            raise ProfileError(
                f"total_chunks deve ser maior que zero. Recebido: {total_chunks}"
            )
        self.status       = self.status.transition_to(ProfileStatus.INDEXED)
        self.total_chunks = total_chunks
        self.error_reason = None
        self.updated_at   = utc_now()

    def mark_as_error(self, reason: str) -> None:
        """Transita para ERROR com o motivo registrado."""
        self._validate_required(reason, "reason")
        self.status       = self.status.transition_to(ProfileStatus.ERROR)
        self.error_reason = reason.strip()
        self.updated_at   = utc_now()

    def is_ready_for_analysis(self) -> bool:
        """Profile só participa de análise quando INDEXED."""
        return self.status == ProfileStatus.INDEXED

    # ── Validações internas ───────────────────────────────────────────────────

    @staticmethod
    def _validate_required(value: str, field_name: str) -> None:
        if not value or not value.strip():
            raise ProfileError(
                f"O campo '{field_name}' é obrigatório e não pode ser vazio."
            )