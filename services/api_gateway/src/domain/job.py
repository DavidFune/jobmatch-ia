"""
Bounded Context: Catalog Context
Aggregate Root: Job
 
Decisões de domínio:
- original_text é imutável após criação — não existe operação de atualização.
  Se o usuário quiser modificar, deleta e cria uma nova Job.
- Status transita em sequência estrita: queued → processing → indexed | error
  Qualquer outra transição é inválida e o domínio rejeita com exceção.
- Company não é uma Entity independente — é um atributo de Job neste contexto.
"""

from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone
from api_gateway.src.domain.value_objects.job_status import JobStatus
from api_gateway.src._common.domain.value_objects import UUID
from api_gateway.src.domain.exceptions import JobError


#-----Aggregate Root -----------------------------------------

class JobId(UUID):
    pass

@dataclass
class Job:
    """
    Aggregate Root do Catalog Context.
 
    Invariantes protegidas:
    - company e title são obrigatórios e não vazios.
    - original_text é imutável após criação.
    - status transita apenas por sequências válidas definidas em JobStatus.
    - error_reason só pode ser definido quando status é ERROR.
 
    Regra de negócio explícita:
    - Não existe operação de atualização de Job.
      Qualquer modificação exige deletar e criar uma nova.
    """

    id:            JobId
    company:       str
    title:         str
    original_text: str
    status:        JobStatus
    error_reason:  str | None
    created_at:    datetime
    updated_at:    datetime

    #----- Factory Method -----------------------------------------

    @classmethod
    def create(cls, company: str, title: str, original_text: str) -> Job:
        """
        Único ponto de criação de uma Job nova.

        Toda Job nasce com status QUEUED — pronta para ser
        enfileirada no SQS e processada pelo worker de indexação.
        """

        cls._validate_required(company, "company")
        cls._validate_required(title, "title")
        cls._validate_required(original_text, "original_text")

        now = datetime.now(timezone.utc)
        return cls(
            id=UUID.new(),
            company=company,
            title=title,
            original_text=original_text,
            status=JobStatus.QUEUED,
            error_reason=None,
            created_at=now,
            updated_at=now
        )
    
    #----- Comportamento de dominio -----------------------------------------
    @staticmethod
    def __timezone_utc() -> datetime:
        return datetime.now(timezone.utc)
    
    def start_processing(self) -> None:
        """
        Transita a Job para PROCESSING.
        Chamado pelo worker-jobs ao retirar a mensagem da fila SQS.
        """
        self.status = self.status.transition_to(JobStatus.PROCESSING)
        self.updated_at = self.__timezone_utc()

    def mark_as_indexed(self) -> None:
        """
        Transita o Job para INDEXED
        Chamado pelo worker-jobs após persistir todos os chunks do BD vetorial
        """

        self.status = self.status.transition_to(JobStatus.INDEXED)
        self.error_reason = None
        self.updated_at = self.__timezone_utc()

    def mark_as_error(self, reason: str) -> None:
        """
        Transita o Job para ERROR com o motivo registrado.
        Chamado pelo worker-jobs quandoo processo falha
        após esgotar a tentativa de retry.
        """

        self._validate_required(reason, 'reason')
        self.status = self.status.transition_to(JobStatus.ERROR)
        self.error_reason = reason
        self.updated_at = self.__timezone_utc()

    def is_ready_for_analysis(self) -> bool:
            """
            Predicado de domínio — Job só participa de análise quando indexada.
            Usado pelo Matching Context antes de iniciar a comparação.
            """
            return self.status == JobStatus.INDEXED

    @staticmethod
    def _validate_required(value: str, field_name: str) -> None:
        if not value or not value.strip():
            raise JobError(
                f"O campo '{field_name}' é obrigatório e não pode ser vazio."
            )

