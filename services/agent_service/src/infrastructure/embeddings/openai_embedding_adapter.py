"""
Adapter de saída — geração de embeddings para queries via OpenAI (produção).

Mesmo modelo e dimensão dos workers (text-embedding-3-small, dimensions=1024)
para garantir compatibilidade dos vetores de query com os vetores do PGVector.

Ambiente: prod
Para dev, use OllamaEmbeddingAdapter.
"""

from __future__ import annotations

import logging
import os

from openai import AsyncOpenAI

from src.domain.ports.embedding_port import EmbeddingError, EmbeddingPort

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIM   = 1024


class OpenAIEmbeddingAdapter(EmbeddingPort):
    """
    Gera embeddings para queries via OpenAI API.

    Usa dimensions=1024 para manter compatibilidade com os vetores
    armazenados pelos workers (bge-m3:567m gera 1024 dims).
    """

    def __init__(
        self,
        api_key:    str | None = None,
        model:      str = EMBEDDING_MODEL,
        dimensions: int = EMBEDDING_DIM,
    ) -> None:
        self._client     = AsyncOpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
        self._model      = model
        self._dimensions = dimensions

    async def embed(self, text: str) -> list[float]:
        """
        Gera embedding para um texto de query.

        Usa aembed_query — chamada única, não batch.
        O agent_service gera embeddings para 7 queries fixas por análise.
        """
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=text,
                dimensions=self._dimensions,
            )
            vector = response.data[0].embedding

            logger.debug(
                "Embedding gerado via OpenAI | model=%s dim=%d",
                self._model, len(vector),
            )

            return vector

        except Exception as e:
            raise EmbeddingError(
                f"Erro ao chamar OpenAI Embeddings API (model={self._model}): {e}"
            ) from e