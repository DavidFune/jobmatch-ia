"""
services/worker_profile/src/domain/services/profile_chunker.py

Domain Service: ProfileChunker

Responsabilidade:
- Receber o texto do perfil profissional e dividir em chunks semânticos
  classificados por CategoryType (experience, skill, achievement, education).

Diferença:
- Perfis não têm headers tão consistentes quanto vagas
- Usa keywords mais amplas e classifica por contexto
- Fallback: CategoryType.EXPERIENCE (mais genérico para perfis)

Estratégia: heurística por keywords/headers — sem LLM.
"""

from __future__ import annotations

import uuid

from src.domain.chunk import ProfileChunk
from src.domain.value_objects import CategoryType
from src.domain.value_objects import UUID
from src.domain.services.profile_keywords import detect_category

class ProfileChunker:
    """
    Domain Service puro — divide o texto do perfil em chunks semânticos.

    Algoritmo:
    1. Divide o texto em linhas
    2. Detecta headers pelo conteúdo da linha (keywords)
    3. Acumula linhas seguintes até o próximo header
    4. Cria um ProfileChunk por bloco com a CategoryType do header
    5. Linhas sem header → CategoryType.EXPERIENCE (fallback)

    Complexidade: O(n) onde n = número de linhas do texto.
    """

    _MIN_CONTENT_LENGTH = 10

    def chunk(self, profile_id: uuid.UUID, profile_text: str) -> list[ProfileChunk]:
        """
        Divide o texto do perfil em chunks semânticos classificados.

        Args:
            profile_id:   UUID do Profile — todos os chunks referenciam este ID.
            profile_text: texto completo do perfil (já decodificado de Base64).

        Returns:
            Lista de ProfileChunks sem embedding (embedding=None).
        """
        chunks: list[ProfileChunk] = []
        current_category = CategoryType.EXPERIENCE  # fallback
        current_lines: list[str] = []

        lines = profile_text.splitlines()

        for line in lines:
            stripped = line.strip()

            if not stripped:
                if current_lines:
                    self._flush(chunks, profile_id, current_category, current_lines)
                    current_lines = []
                continue

            detected = detect_category(stripped)
            is_header = self._is_header(stripped, detected)
            
            if is_header:
                if current_lines:
                    self._flush(chunks, profile_id, current_category, current_lines)
                    current_lines = []
                current_category = detected
            else:
                current_lines.append(stripped)

        if current_lines:
            self._flush(chunks, profile_id, current_category, current_lines)

        return chunks

    def _flush(
        self,
        chunks: list[ProfileChunk],
        profile_id: UUID,
        category: CategoryType,
        lines: list[str],
    ) -> None:
        content = " ".join(lines).strip()

        if len(content) < self._MIN_CONTENT_LENGTH:
            return

        chunks.append(
            ProfileChunk.create(
                profile_id=profile_id,
                category=category,
                content=content,
            )
        )
    
    def _is_header(self, line: str, detected: CategoryType | None) -> bool:
        """
        Uma linha é header apenas se:
        1. Foi detectada uma categoria via keyword
        2. A linha é curta — títulos têm poucas palavras
        """
        if detected is None:
            return False
        return len(line.split()) <= 5