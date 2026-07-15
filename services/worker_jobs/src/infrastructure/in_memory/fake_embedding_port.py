"""
Fake do EmbeddingPort para testes unitários do worker_jobs.

Gera vetores determinísticos sem chamar Ollama ou OpenAI.
Permite testar o pipeline completo sem dependência externa.
"""

from __future__ import annotations

from src.domain.chunk import JobChunk
from src.domain.ports.embedding_port import EmbeddingPort
from src.domain.exceptions import EmbeddingError


class FakeEmbeddingPort(EmbeddingPort):
    """
    Gera embeddings falsos de dimensão fixa (1024).
    Cada chunk recebe um vetor único baseado no índice — determinístico.
    """

    EMBEDDING_DIM = 1024

    def __init__(self, should_fail: bool = False) -> None:
        # should_fail: simula falha do modelo para testar tratamento de erro
        self._should_fail = should_fail
        self.call_count   = 0

    async def embed_batch(self, chunks: list[JobChunk]) -> list[JobChunk]:
        self.call_count += 1

        if self._should_fail:
            raise EmbeddingError("Ollama indisponível — simulado para testes")

        for i, chunk in enumerate(chunks):
            # Vetor determinístico — posição i tem valor i/1000
            vector = [float(i) / 1000.0] * self.EMBEDDING_DIM
            chunk.set_embedding(vector)

        return chunks