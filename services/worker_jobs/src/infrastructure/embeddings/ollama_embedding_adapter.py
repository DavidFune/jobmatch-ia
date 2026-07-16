"""
Adapter de saída — geração de embeddings via Ollama (desenvolvimento).

Modelo: bge-m3:567m
Dimensão: 1024

Usa OllamaEmbeddings do langchain-ollama em vez de httpx direto —
abstrai o protocolo HTTP e gerencia conexão com o servidor Ollama.
"""

from __future__ import annotations

import logging
import os

from langchain_ollama import OllamaEmbeddings

from src.domain.chunk import JobChunk
from src.domain.ports.embedding_port import EmbeddingPort
from src.domain.exceptions import EmbeddingError

logger = logging.getLogger(__name__)


class OllamaEmbeddingAdapter(EmbeddingPort):
    """
    Gera embeddings via Ollama usando OllamaEmbeddings do langchain-ollama.
    Suporta batch nativo via embed_documents().
    """

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
    ) -> None:
        self._model = model or os.getenv("EMBEDDING_MODEL", "bge-m3:567m")

        self._embeddings = OllamaEmbeddings(
            model=self._model,
            base_url=base_url or os.getenv("OLLAMA_URL", "http://ollama:11434"),
        )

    async def embed_batch(self, chunks: list[JobChunk]) -> list[JobChunk]:
        """
        Gera embeddings para todos os chunks via embed_documents().
        OllamaEmbeddings gerencia as chamadas ao servidor internamente.
        """
        if not chunks:
            return chunks

        texts = [chunk.content for chunk in chunks]

        try:
            # embed_documents aceita lista — batch nativo
            vectors = await self._embeddings.aembed_documents(texts)
        except Exception as e:
            raise EmbeddingError(
                f"Erro ao gerar embeddings via Ollama (model={self._model}): {e}"
            ) from e

        for chunk, vector in zip(chunks, vectors):
            chunk.set_embedding(vector)

        logger.info(
            "Embeddings gerados | model=%s chunks=%d dim=%d",
            self._model, len(chunks), len(vectors[0]) if vectors else 0,
        )

        return chunks