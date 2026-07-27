"""
Porta de saída — persistência de Analysis.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.analysis import Analysis, AnalysisId, JobId


class AnalysisRepository(ABC):

    @abstractmethod
    async def save(self, analysis: Analysis) -> None:
        """Persiste uma Analysis nova."""
        ...

    @abstractmethod
    async def find_by_id(self, analysis_id: AnalysisId) -> Analysis | None:
        """Busca uma Analysis pelo ID."""
        ...

    @abstractmethod
    async def find_by_job_id(self, job_id: JobId) -> list[Analysis]:
        """
        Retorna todas as Analyses de uma Job.
        Usado pelo Gradio para exibir histórico de análises por vaga.
        """
        ...