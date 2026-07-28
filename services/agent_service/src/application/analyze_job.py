"""
Application Service — Use Case: AnalyzeJobUseCase

Responsabilidade:
- Orquestrar a análise de compatibilidade entre uma vaga e o perfil.
- Usar busca vetorial cruzada entre categorias complementares.
- Chamar o LLM com o contexto montado.
- Persistir e retornar a Analysis.

Estratégia de busca cruzada por categoria:
- Requisitos da vaga  ←→ Habilidades e experiência do perfil
- Responsabilidades   ←→ Experiência e conquistas do perfil
- Diferenciais        ←→ Habilidades e formação do perfil

Isso aproveita o trabalho semântico do JobChunker e ProfileChunker —
busca cruzada entre categorias complementares é mais precisa
que embed do texto completo.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.domain.analysis import Analysis, Gap, JobId, ProfileId
from src.domain.ports.analysis_repository import AnalysisRepository
from src.domain.ports.vector_search_port import VectorSearchPort, ChunkMatch
from src.domain.ports.llm_port import LLMPort
from src.domain.ports.embedding_port import EmbeddingPort
from src.domain.exceptions import JobNotIndexedError, ProfileNotReadyError
logger = logging.getLogger(__name__)

# ── Queries fixas por categoria ───────────────────────────────────────────────
# Queries direcionadas para busca cruzada entre categorias complementares.
# O embedding dessas queries é usado para buscar chunks relevantes no PGVector.

_QUERIES = {
    # Para buscar requisitos/responsabilidades da vaga → compara com perfil
    "job_requirements":     "requisitos técnicos obrigatórios experiência necessária habilidades",
    "job_responsibilities": "responsabilidades atividades funções do cargo",
    "job_differentials":    "diferenciais desejáveis conhecimentos extras nice to have",

    # Para buscar contexto do perfil → compara com vaga
    "profile_skills":       "habilidades técnicas linguagens frameworks ferramentas stack",
    "profile_experience":   "experiência profissional cargo empresa atuação trajetória",
    "profile_achievements": "conquistas resultados impacto liderança realizações",
    "profile_education":    "formação acadêmica certificações cursos graduação",
}


# ── Input / Output ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AnalyzeJobInput:
    """
    DTO de entrada do use case.
    O Gradio envia os IDs após confirmar que Job está INDEXED.
    """
    job_id:     str
    profile_id: str
    top_k:      int = 5  # chunks por categoria na busca vetorial


@dataclass(frozen=True)
class AnalyzeJobOutput:
    """
    DTO de saída — dados necessários para o Gradio exibir o relatório.
    """
    analysis_id:    str
    job_id:         str
    profile_id:     str
    score:          float
    recommendation: str
    gaps:           list[dict]
    details:        dict


# ── Use Case ──────────────────────────────────────────────────────────────────

class AnalyzeJobUseCase:
    """
    Orquestra a análise de compatibilidade entre uma Job e o Profile.

    Fluxo:
        1. Gera embeddings para as queries fixas por categoria
        2. Busca chunks relevantes da Job via VectorSearchPort
        3. Busca chunks relevantes do Profile via VectorSearchPort
        4. Monta contexto (job_context + profile_context)
        5. Chama LLMPort.analyze() → score, gaps, details
        6. Cria Analysis com Recommendation derivada do score
        7. Persiste via AnalysisRepository
        8. Retorna AnalyzeJobOutput
    """

    def __init__(
        self,
        analysis_repository: AnalysisRepository,
        vector_search:       VectorSearchPort,
        llm_port:            LLMPort,
        embedding_port:      EmbeddingPort,
    ) -> None:
        self._analysis_repository = analysis_repository
        self._vector_search       = vector_search
        self._llm_port            = llm_port
        self._embedding_port      = embedding_port

    async def execute(self, input_data: AnalyzeJobInput) -> AnalyzeJobOutput:
        """
        Executa a análise de compatibilidade.

        Args:
            input_data: job_id + profile_id enviados pelo Gradio.

        Returns:
            AnalyzeJobOutput com score, recommendation, gaps e details.
        """
        job_id     = JobId.from_string(input_data.job_id)
        profile_id = ProfileId.from_string(input_data.profile_id)

        # 1. Gera embeddings para as queries
        embeddings = await self._generate_query_embeddings()

        # 2. Busca chunks relevantes da Job — cruzando com contexto do perfil
        job_chunks = await self._search_job_chunks(job_id, embeddings, input_data.top_k)
        if not job_chunks:
            raise JobNotIndexedError(
                f"Nenhum chunk encontrado para a vaga '{job_id}'. "
                f"Verifique se a vaga está com status INDEXED."
            )

        # 3. Busca chunks relevantes do Profile — cruzando com contexto da vaga
        profile_chunks = await self._search_profile_chunks(profile_id, embeddings, input_data.top_k)
        if not profile_chunks:
            raise ProfileNotReadyError(
                f"Nenhum chunk encontrado para o perfil '{profile_id}'. "
                f"Verifique se o perfil está com status INDEXED."
            )

        logger.info(
            "Iniciando análise | job_id=%s profile_id=%s",
            job_id, profile_id,
        )

        # 4. Monta contexto para o LLM
        job_context     = self._build_context(job_chunks,     label="VAGA")
        profile_context = self._build_context(profile_chunks, label="PERFIL")

        logger.info(
            "Contexto montado | job_chunks=%d profile_chunks=%d",
            len(job_chunks), len(profile_chunks),
        )

        # 5. Chama o LLM para análise
        result = await self._llm_port.analyze(
            job_context=job_context,
            profile_context=profile_context,
        )

        # 6. Cria Analysis com Recommendation derivada do score
        gaps = [
            Gap(
                skill=g["skill"],
                description=g["description"],
                severity=g.get("severity", "medium"),
            )
            for g in result.gaps
        ]

        analysis = Analysis.create(
            job_id=JobId(value=job_id),
            profile_id=ProfileId(value=profile_id),
            score=result.score,
            gaps=gaps,
            details=result.details,
        )

        # 7. Persiste
        await self._analysis_repository.save(analysis)

        logger.info(
            "Análise concluída | job_id=%s score=%.1f recommendation=%s",
            job_id, analysis.score, analysis.recommendation.value,
        )

        # 8. Retorna output
        return AnalyzeJobOutput(
            analysis_id=analysis.id.__str__(),
            job_id=input_data.job_id.__str__(),
            profile_id=input_data.profile_id.__str__(),
            score=analysis.score,
            recommendation=analysis.recommendation.value,
            gaps=[
                {
                    "skill":       g.skill,
                    "description": g.description,
                    "severity":    g.severity,
                }
                for g in analysis.gaps
            ],
            details=analysis.details,
        )

    # ── Métodos privados ──────────────────────────────────────────────────────

    async def _generate_query_embeddings(self) -> dict[str, list[float]]:
        """
        Gera embeddings para todas as queries fixas de uma vez.
        Cache em dict para não repetir chamadas ao modelo.
        """
        embeddings = {}
        for key, query in _QUERIES.items():
            embeddings[key] = await self._embedding_port.embed(query)
        return embeddings

    async def _search_job_chunks(
        self,
        job_id:     JobId,
        embeddings: dict[str, list[float]],
        top_k:      int,
    ) -> list[ChunkMatch]:
        """
        Busca chunks da Job usando queries do perfil como consulta.
        Busca cruzada: usa contexto do perfil para encontrar o que é relevante na vaga.
        """
        results: list[ChunkMatch] = []
        # Requisitos da vaga buscados com query de habilidades do perfil
        results += await self._vector_search.search_job_chunks(
            job_id=job_id,
            query_embedding=embeddings["profile_skills"],
            top_k=top_k,
        )

        # Responsabilidades da vaga buscadas com query de experiência do perfil
        results += await self._vector_search.search_job_chunks(
            job_id=job_id,
            query_embedding=embeddings["profile_experience"],
            top_k=top_k,
        )

        return self._deduplicate(results)

    async def _search_profile_chunks(
        self,
        profile_id: ProfileId,
        embeddings: dict[str, list[float]],
        top_k:      int,
    ) -> list[ChunkMatch]:
        """
        Busca chunks do Profile usando queries da vaga como consulta.
        Busca cruzada: usa contexto da vaga para encontrar o que é relevante no perfil.
        """
        results: list[ChunkMatch] = []

        # Habilidades do perfil buscadas com query de requisitos da vaga
        results += await self._vector_search.search_profile_chunks(
            profile_id=profile_id,
            query_embedding=embeddings["job_requirements"],
            top_k=top_k,
        )

        # Experiência do perfil buscada com query de responsabilidades da vaga
        results += await self._vector_search.search_profile_chunks(
            profile_id=profile_id,
            query_embedding=embeddings["job_responsibilities"],
            top_k=top_k,
        )

        # Conquistas do perfil buscadas com query de diferenciais da vaga
        results += await self._vector_search.search_profile_chunks(
            profile_id=profile_id,
            query_embedding=embeddings["job_differentials"],
            top_k=top_k,
        )

        return self._deduplicate(results)

    @staticmethod
    def _build_context(chunks: list[ChunkMatch], label: str) -> str:
        """
        Monta o contexto textual para o LLM a partir dos chunks encontrados.
        Ordena por similaridade — chunks mais relevantes primeiro.
        """
        if not chunks:
            return f"[{label}]\nNenhum contexto disponível."

        sorted_chunks = sorted(chunks, key=lambda c: c.similarity, reverse=True)
        lines = [f"[{label}]"]
        for chunk in sorted_chunks:
            lines.append(f"[{chunk.chunk_type.upper()}] {chunk.content}")

        return "\n".join(lines)

    @staticmethod
    def _deduplicate(chunks: list[ChunkMatch]) -> list[ChunkMatch]:
        """
        Remove chunks duplicados — mesmo chunk pode aparecer em múltiplas buscas.
        Mantém o com maior similaridade quando há duplicata.
        """
        seen:   dict[str, ChunkMatch] = {}
        for chunk in chunks:
            key = str(chunk.chunk_id)
            if key not in seen or chunk.similarity > seen[key].similarity:
                seen[key] = chunk
        return list(seen.values())