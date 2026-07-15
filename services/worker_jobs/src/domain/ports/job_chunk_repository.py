"""
Porta de saída — abstração de persistência para JobChunks no PGVector.

Responsabilidade exclusiva desta porta:
- Persistir chunks com embeddings (save_batch)
- Remover chunks de uma Job deletada (delete_by_job_id)

O worker_jobs nunca lê chunks de volta — leitura é responsabilidade
exclusiva do agent-service via busca por similaridade vetorial.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from src.domain.chunk import JobChunk


class JobChunkRepository(ABC):
    """
    Porta de saída do worker_jobs para persistência de chunks no PGVector.
    """

    @abstractmethod
    async def save_batch(self, chunks: list[JobChunk]) -> None:
        """
        Persiste todos os chunks de uma Job em batch.

        Todos os chunks devem ter embedding preenchido antes de chamar.
        O use case é responsável por garantir isso via has_embedding().

        Inserção em batch — evita N roundtrips ao banco.
        """

    @abstractmethod
    async def delete_by_job_id(self, job_id: uuid.UUID) -> None:
        """
        Remove todos os chunks associados a uma Job.

        Chamado quando o evento JobDeleted é consumido.
        O ON DELETE CASCADE do banco garante integridade referencial,
        mas este método é o ponto explícito de remoção no domínio.
        """