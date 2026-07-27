"""
services/agent_service/src/infrastructure/embeddings/ollama_embedding_adapter.py

Adapter de saída — geração de embeddings para queries via Ollama.

Mesmo modelo dos workers (bge-m3:567m) — garante compatibilidade
dos vetores de query com os vetores armazenados no PGVector.
"""

from __future__ import annotations

import logging
import os

from langchain_ollama import OllamaEmbeddings

from src.domain.ports.embedding_port import EmbeddingError, EmbeddingPort

logger = logging.getLogger(__name__)


class OllamaEmbeddingAdapter(EmbeddingPort):

    def __init__(
        self,
        base_url: str | None = None,
        model:    str | None = None,
    ) -> None:
        self._model = model or os.getenv("EMBEDDING_MODEL")
        self._embeddings = OllamaEmbeddings(
            model=self._model,
            base_url=base_url or os.getenv("OLLAMA_URL"),
        )

    async def embed(self, text: str) -> list[float]:
        """Gera embedding para um texto de query."""
        try:
            vector = await self._embeddings.aembed_query(text)
            return vector
        except Exception as e:
            raise EmbeddingError(
                f"Erro ao gerar embedding via Ollama (model={self._model}): {e}"
            ) from e