"""
Porta de saída — abstração de persistência para Job no worker_jobs.

Diferença do JobRepository do api-gateway:
- O api-gateway precisa de find_all, find_indexed, delete, exists
- O worker_jobs só precisa de find_by_id e save
  (carrega a Job para atualizar status, persiste depois)
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from src.domain.job import Job


class JobRepository(ABC):
    """
    Porta de saída do worker_jobs para acesso à Job.

    Operações mínimas para o pipeline de indexação:
    - find_by_id: carrega a Job para verificar estado e atualizar status
    - save: persiste as transições de status (processing → indexed | error)
    """

    @abstractmethod
    async def find_by_id(self, job_id: uuid.UUID) -> Job | None:
        """
        Carrega a Job pelo ID.
        Retorna None se não encontrada — o use case decide como tratar.
        """
        ...

    @abstractmethod
    async def save(self, job: Job) -> None:
        """
        Persiste o estado atual da Job.
        Usado para atualizar status após cada etapa do pipeline.
        """