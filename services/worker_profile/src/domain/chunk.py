"""
Bounded Context: Indexing Context (Profile)
Entity: ProfileChunk

Decisões de domínio:
- ProfileChunk pertence ao Indexing Context — não ao Profile Context.
- O aggregate Profile não conhece seus chunks — chunks são criados e
  gerenciados exclusivamente pelo worker_profile.
- A categoria semântica é determinada pelo ProfileChunker via heurística.
- embedding é None na criação — preenchido pelo EmbeddingPort.

Diferença do JobChunk:
- Usa CategoryType em vez de ChunkType
- Referencia profile_id em vez de job_id
- Ciclo always fresh: ao atualizar perfil, todos os chunks anteriores
  são removidos antes de inserir os novos.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.domain.clock import utc_now
from src.domain.exceptions import EmptyChunkContentError, ProfileChunkError
from src.domain.value_objects import CategoryType, UUID


class ProfileChunkId(UUID):
    """Value Object — identidade de um ProfileChunk."""
    pass


@dataclass
class ProfileChunk:
    """
    Entity do Indexing Context — fragmento semântico de um perfil profissional.

    Invariantes protegidas:
    - profile_id é obrigatório — chunk sempre pertence a um Profile.
    - content é obrigatório e não vazio.
    - category define a classificação semântica do trecho.
    - embedding é None até ser preenchido pelo EmbeddingPort.

    Ciclo de vida (always fresh):
        1. ProfileUpdated recebido
        2. Chunks anteriores removidos do PGVector
        3. ProfileChunk.create() → embedding=None
        4. EmbeddingPort.embed_batch() → chunk.embedding = vetor
        5. ProfileChunkRepository.save_batch() → persiste no PGVector
        6. ProfileIndexed publicado → api-gateway atualiza status
    """

    id:          ProfileChunkId
    profile_id:  UUID
    category:    CategoryType
    content:     str
    embedding:   list[float] | None
    created_at:  datetime

    @classmethod
    def create(
        cls,
        profile_id: UUID,
        category:   CategoryType,
        content:    str,
    ) -> ProfileChunk:
        """
        Cria um ProfileChunk sem embedding.
        O embedding é preenchido após a chamada ao EmbeddingPort.
        """
        if not content or not content.strip():
            raise EmptyChunkContentError(
                "O conteúdo do chunk de perfil não pode ser vazio."
            )

        return cls(
            id=ProfileChunkId.new(),
            profile_id=profile_id,
            category=category,
            content=content.strip(),
            embedding=None,
            created_at=utc_now(),
        )

    def set_embedding(self, vector: list[float]) -> None:
        """
        Atribui o embedding gerado pelo EmbeddingPort ao chunk.
        """
        if not vector:
            raise ProfileChunkError(
                "O vetor de embedding não pode ser vazio."
            )
        self.embedding = vector

    def has_embedding(self) -> bool:
        """Predicado — chunk está pronto para ser persistido no PGVector."""
        return self.embedding is not None and len(self.embedding) > 0