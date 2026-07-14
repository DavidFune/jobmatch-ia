"""
Bounded Context: Indexing Context
Entity: JobChunk

Decisões de domínio:
- JobChunk pertence ao Indexing Context — não ao Catalog Context.
  O aggregate Job não conhece seus chunks; chunks são criados e
  gerenciados exclusivamente pelo worker-vagas.
- embedding é opcional na criação — o chunk existe antes do embedding
  ser gerado. O EmbeddingPort preenche o embedding depois.
- ChunkType encapsula a classificação semântica do trecho da vaga.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from src.domain.value_objects import ChunkType, UUID
from src.domain.exceptions import EmptyChunkContentError, JobChunkError

class JobChunkId(UUID):
    pass

@dataclass
class JobChunk:
    """
    Entity do Indexing Context — fragmento semântico de uma vaga.

    Invariantes protegidas:
    - job_id é obrigatório — chunk sempre pertence a uma Job.
    - content é obrigatório e não vazio.
    - chunk_type define a classificação semântica do trecho.
    - embedding é None até ser preenchido pelo EmbeddingPort.
      Um chunk sem embedding não pode ser persistido no PGVector.

    Ciclo de vida:
        JobChunk.create() → embedding=None
            ↓
        EmbeddingPort.embed_batch() → chunk.embedding = vetor
            ↓
        JobChunkRepository.save_batch() → persiste no PGVector
    """

    id:         JobChunkId
    job_id:     uuid.UUID
    chunk_type: ChunkType
    content:    str
    embedding:  list[float] | None
    created_at: datetime

    @classmethod
    def create(
        cls,
        job_id: uuid.UUID,
        chunk_type: ChunkType,
        content: str,
    ) -> JobChunk:
        """
        Cria um JobChunk sem embedding.
        O embedding é preenchido após a chamada ao EmbeddingPort.
        """
        if not content or not content.strip():
            raise EmptyChunkContentError(
                "O conteúdo do chunk não pode ser vazio."
            )

        return cls(
            id=JobChunkId.new(),
            job_id=job_id,
            chunk_type=chunk_type,
            content=content.strip(),
            embedding=None,
            created_at=cls.__timezone_utc(),
        )

    def set_embedding(self, vector: list[float]) -> None:
        """
        Atribui o embedding gerado pelo EmbeddingPort ao chunk.
        Valida que o vetor não está vazio antes de atribuir.
        """
        if not vector:
            raise JobChunkError(
                "O vetor de embedding não pode ser vazio."
            )
        self.embedding = vector

    def has_embedding(self) -> bool:
        """Predicado — chunk está pronto para ser persistido no PGVector."""
        return self.embedding is not None and len(self.embedding) > 0
    
    @staticmethod
    def __timezone_utc() -> datetime:
        return datetime.now(timezone.utc)