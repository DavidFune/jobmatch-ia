"""
Domain Service: JobChunker

Responsabilidade:
- Receber o texto original de uma vaga e dividi-lo em chunks semânticos
  classificados por ChunkType (requirement, differential, responsibility).

Estratégia: heurística por headers/keywords (sem LLM)

Decisão de design:
- Vagas brasileiras geralmente têm headers explícitos como
  "Responsabilidades", "Requisitos", "Diferenciais".
- Heurística cobre 90%+ dos casos com custo zero e de forma determinística.
- Fallback: chunk sem header reconhecido → ChunkType.REQUIREMENT (conservador).
- Se no futuro vagas mal formatadas gerarem scores ruins, ativa-se
  classificação via LLM como opção configurável — sem mudar esta interface.
"""

from __future__ import annotations

from src.domain.value_objects import UUID
from src.domain.chunk import JobChunk
from src.domain.services.job_keywords import detect_chunk_type, ChunkType


class JobChunker:
    """
    Domain Service puro — zero dependência de infraestrutura.

    Recebe o texto original da vaga e retorna uma lista de JobChunks
    classificados semanticamente por heurística de headers/keywords.

    Algoritmo:
    1. Divide o texto em linhas
    2. Detecta headers pelo conteúdo da linha (keywords)
    3. Acumula linhas seguintes até o próximo header
    4. Cria um JobChunk por bloco com o ChunkType do header
    5. Linhas sem header anterior → ChunkType.REQUIREMENT (fallback)

    Complexidade: O(n) onde n = número de linhas do texto.
    """

    # Tamanho mínimo de conteúdo para criar um chunk — evita chunks vazios
    _MIN_CONTENT_LENGTH = 10

    def chunk(self, job_id: UUID, original_text: str) -> list[JobChunk]:
        """
        Divide o texto da vaga em chunks semânticos classificados.

        Args:
            job_id:        UUID da Job — todos os chunks referenciam este ID.
            original_text: texto completo da vaga (já decodificado de Base64).

        Returns:
            Lista de JobChunks sem embedding (embedding=None).
            O EmbeddingPort preenche os embeddings antes da persistência.
        """
        chunks: list[JobChunk] = []
        current_type    = ChunkType.REQUIREMENT  # fallback para início do texto
        current_lines: list[str] = []

        lines = original_text.splitlines()

        for line in lines:
            stripped = line.strip()

            if not stripped:
                # Linha vazia — pode ser separador entre seções
                # Só cria chunk se acumulou conteúdo suficiente
                if current_lines:
                    self._flush(chunks, job_id, current_type, current_lines)
                    current_lines = []
                continue

            detected_type = detect_chunk_type(stripped)

            if detected_type is not None:
                # Linha é um header — flush do bloco anterior e muda o tipo
                if current_lines:
                    self._flush(chunks, job_id, current_type, current_lines)
                    current_lines = []
                current_type = detected_type
                # O header em si não vira chunk — só serve para classificar
                # as linhas seguintes
            else:
                current_lines.append(stripped)

        # Flush do último bloco
        if current_lines:
            self._flush(chunks, job_id, current_type, current_lines)

        return chunks

    def _flush(
        self,
        chunks: list[JobChunk],
        job_id: UUID,
        chunk_type: ChunkType,
        lines: list[str],
    ) -> None:
        """
        Cria um JobChunk a partir das linhas acumuladas, se tiver
        conteúdo suficiente. Linhas muito curtas são descartadas.
        """
        content = " ".join(lines).strip()

        if len(content) < self._MIN_CONTENT_LENGTH:
            return

        chunks.append(
            JobChunk.create(
                job_id=job_id,
                chunk_type=chunk_type,
                content=content,
            )
        )