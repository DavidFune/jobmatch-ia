from __future__ import annotations
from datetime import datetime, timezone
from api_gateway.src.domain.value_objects.job_status import JobStatus
from api_gateway.src._common.domain.value_objects import UUID

#-----Aggregate Root -----------------------------------------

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
    id:            UUID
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

