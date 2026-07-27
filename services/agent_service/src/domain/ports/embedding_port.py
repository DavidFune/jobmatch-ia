"""
Porta de saída — geração de embeddings para queries de busca vetorial.

O agent_service usa embeddings para converter texto em vetores
antes de fazer busca por similaridade no PGVector.

Mesmo modelo dos workers — garante compatibilidade dos vetores:
Dev:  bge-m3:567m (Ollama)
Prod: text-embedding-3-small com dimensions=1024 (OpenAI)
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class EmbeddingPort(ABC):

    @abstractmethod
    async def embed(self, text: str) -> list[float]:
        """
        Gera embedding para um texto de consulta.

        Usado pelo agente antes de chamar VectorSearchPort
        para converter a query em vetor.

        Args:
            text: texto a ser convertido em embedding.

        Returns:
            Vetor de floats com 1024 dimensões.
        """
        ...


class EmbeddingError(Exception):
    """Levantada quando a geração de embedding falha."""