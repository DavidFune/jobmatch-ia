"""
Porta de saída — abstração para geração de embeddings.

Esta porta isola o domínio de qualquer detalhe sobre qual
modelo ou provedor está sendo usado para gerar os vetores.

Dev:  OllamaEmbeddingAdapter  → bge-m3:567m (1024 dims)
Prod: OpenAIEmbeddingAdapter  → text-embedding-3-small (1536 dims)

O domínio não sabe qual está rodando — só chama embed_batch()
e recebe os vetores de volta.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.chunk import JobChunk


class EmbeddingPort(ABC):
    """
    Porta de saída para geração de embeddings em batch.

    Recebe chunks sem embedding, retorna os mesmos chunks
    com o embedding preenchido via chunk.set_embedding().

    Batch processing:
    - Evita N chamadas individuais ao modelo
    - Ollama e OpenAI suportam batch nativamente
    - Reduz latência total do pipeline significativamente
    """

    @abstractmethod
    async def embed_batch(self, chunks: list[JobChunk]) -> list[JobChunk]:
        """
        Gera embeddings para todos os chunks em uma única chamada ao modelo.

        Args:
            chunks: lista de JobChunks sem embedding (embedding=None).

        Returns:
            Os mesmos chunks com embedding preenchido via set_embedding().
            A ordem é preservada — chunk[i] corresponde ao embedding[i].

        Raises:
            EmbeddingError: se a chamada ao modelo falhar.
            O use case captura e propaga para o mecanismo de retry do SQS.
        """