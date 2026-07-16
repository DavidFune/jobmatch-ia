"""
services/worker_jobs/src/infrastructure/embeddings/openai_embedding_adapter.py

Adapter de saída — geração de embeddings via OpenAI (produção).

Modelo: text-embedding-3-small
Dimensão: 1024 (configurado via dimensions=1024 na API)

A OpenAI suporta redução de dimensão nativamente — usando dimensions=1024
mantém compatibilidade com o PGVector configurado para bge-m3:567m (dev).

Ambiente: prod
Comentado por padrão — ativo apenas quando ENVIRONMENT=prod.

Para ativar:
1. Defina OPENAI_API_KEY no .env.prod
2. Substitua OllamaEmbeddingAdapter por OpenAIEmbeddingAdapter no main.py
"""

from __future__ import annotations

import logging
import os
from openai import AsyncOpenAI
from src.domain.chunk import JobChunk
from src.domain.ports.embedding_port import EmbeddingPort
from src.domain.exceptions import EmbeddingError

logger = logging.getLogger(__name__)

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIM   = 1024

class OpenAIEmbeddingAdapter(EmbeddingPort):
    """
    Gera embeddings via OpenAI API usando text-embedding-3-small.
    Suporta batch nativo — envia todos os textos em uma única chamada.
    Mais eficiente que Ollama (que requer chamadas individuais).
    """
    def __init__(
        self,
        api_key: str | None = None,
        model: str = EMBEDDING_MODEL,
        dimensions: int = EMBEDDING_DIM,
    ) -> None:
        self._client     = AsyncOpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
        self._model      = model
        self._dimensions = dimensions
    async def embed_batch(self, chunks: list[JobChunk]) -> list[JobChunk]:
        """
        Gera embeddings para todos os chunks em uma única chamada à API.
        A OpenAI aceita múltiplos textos por request — batch nativo.
        """
        if not chunks:
            return chunks
        texts = [chunk.content for chunk in chunks]
        try:
            response = await self._client.embeddings.create(
                model=self._model,
                input=texts,
                dimensions=self._dimensions,  # reduz de 1536 para 1024
            )
        except Exception as e:
            raise EmbeddingError(f"Erro ao chamar OpenAI Embeddings API: {e}") from e
        embeddings = [item.embedding for item in response.data]
        for chunk, vector in zip(chunks, embeddings):
            chunk.set_embedding(vector)
        logger.info(
            "Embeddings gerados via OpenAI | model=%s chunks=%d dim=%d",
            self._model, len(chunks), self._dimensions,
        )
        return chunks