"""
Bounded Context: Profile Context
Aggregate Root: Profile

Decisões de domínio:
- Profile tem ID próprio — preparado para evolução multi-usuário
  sem quebrar o contrato do domínio.
- Ao atualizar o texto, o Profile é substituído integralmente (always fresh).
  Não existe merge ou atualização parcial — chunks anteriores são descartados
  pelo worker-profile antes de indexar o novo conteúdo.
- ProfileStatus controla se o profile está pronto para ser usado em análises.
  Um profile PENDING não participa de análises.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from api_gateway.src._common.domain.value_objects import UUID
from api_gateway.src.domain.exceptions import (
    ProfileError
)
from api_gateway.src.domain.value_objects.profile_status import ProfileStatus
from api_gateway.src._common.domain.aggregate_root import AggregateRoot
from datetime import datetime, timezone


# ── Aggregate Root ────────────────────────────────────────────────────────────

class ProfileId(UUID):
    pass

@dataclass
class Profile(AggregateRoot):
    """
    Aggregate Root do Profile Context.

    Invariantes protegidas:
    - current_text é obrigatório e não vazio.
    - status transita apenas por sequências válidas definidas em ProfileStatus.
    - error_reason só pode ser definido quando status é ERROR.
    - total_chunks só é definido quando status é INDEXED.

    Regra de negócio explícita (always fresh):
    - Ao receber novo texto via update(), o Profile transita para UPDATING.
    - O worker-profile limpa os chunks anteriores antes de inserir os novos.
      O domínio não conhece esse detalhe — apenas sinaliza a intenção
      através do status e do Domain Event ProfileUpdated.
    """

    id:           ProfileId
    current_text: str
    status:       ProfileStatus
    total_chunks: int | None
    error_reason: str | None
    created_at:   datetime
    updated_at:   datetime

    @staticmethod
    def __timezone_utc() -> datetime:
        return datetime.now(timezone.utc)
    
    # --- Factory method -------------------------------------------------------------

    @classmethod
    def create(cls, text: str) -> 'Profile':
        """
        Cria um novo Profile com status PENDING.
        O Profile nasce aguardando indexação pelo worker-profile.
        """
        cls._validate_required(text, 'current_text')

        now = cls.__timezone_utc()

        return cls(
            id=ProfileId.new(),
            current_text=text.strip(),
            status=ProfileStatus.PENDING,
            total_chunks=None,
            error_reason=None,
            created_at=now,
            updated_at=now,
        )

    # ---- Comportamentos de domínio ----------------------------------------------------

    def update(self, new_text: str) -> None:
        """
        Substitui o texto do Profile integralmente e transita para UPDATING.

        Não existe atualização parcial — o texto é sempre substituído por completo.
        O Domain Event ProfileUpdated será publicado pelo Application Layer
        para acionar o worker-profile, que limpará os chunks anteriores
        e reindexará o novo conteúdo.
        """
        self._validate_required(new_text, 'current_text')
        self.current_text = new_text.strip()
        self.status = self.status.transition_to(ProfileStatus.UPDATING)
        self.total_chunks = None
        self.error_reason = None
        self.updated_at = self.__timezone_utc()

    def mark_as_indexed(self, total_chunks: int) -> None:
        """
        Transita o Profile para INDEXED após o worker-profile
        concluir o chunking e a geração de embeddings.

        Args:
            total_chunks: quantidade de chunks gerados e persistidos no PGVector.
        """
        if total_chunks <= 0:
            raise ProfileError(
                f"total_chunks deve ser maior que zero. Recebido: {total_chunks}"
            )
        self.status = self.status.transition_to(ProfileStatus.INDEXED)
        self.total_chunks = total_chunks
        self.error_reason = None
        self.updated_at = self.__timezone_utc()

    def mark_as_error(self, reason: str) -> None:
        """
        Transita o Profile para ERROR com o motivo registrado.
        O usuário pode submeter novamente — o status retorna a PENDING
        na próxima chamada a create() ou update().
        """
        self._validate_required(reason, "reason")
        self.status = self.status.transition_to(ProfileStatus.ERROR)
        self.error_reason = reason.strip()
        self.updated_at = self.__timezone_utc()

    def is_ready_for_analysis(self) -> bool:
        """
        Predicado de domínio — Profile só participa de análise quando indexado.
        Usado pelo Matching Context antes de iniciar a comparação.
        """
        return self.status == ProfileStatus.INDEXED

    # --- Validações internas -----------------------------------------------------


    @staticmethod
    def _validate_required(value: str, field_name: str) -> None:
        if not value or not value.strip():
            raise ProfileError(
                f"O campo '{field_name}' é obrigatório e não pode ser vazio."
            )