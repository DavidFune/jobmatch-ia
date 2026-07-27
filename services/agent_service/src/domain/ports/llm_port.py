"""
Porta de saída — interface com o LLM para análise de compatibilidade.

O agente LangGraph usa esta porta para chamar o LLM
(Ollama em dev, OpenAI em prod) e calcular o score.

Dev:  OllamaLLMAdapter  → gemma3:4b
Prod: OpenAILLMAdapter  → gpt-4o-mini
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class AnalysisResult:
    """
    Resultado retornado pelo LLM após análise de compatibilidade.

    score:    compatibilidade entre perfil e vaga (0-100)
    gaps:     lacunas identificadas [{skill, description, severity}]
    details:  justificativas e pontos fortes identificados pelo LLM
    """
    score:   float
    gaps:    list[dict]
    details: dict


class LLMPort(ABC):
    """
    Porta de saída para o LLM de análise de compatibilidade.

    Recebe o contexto montado pelo agente LangGraph
    (chunks relevantes da vaga + perfil) e retorna o score.
    """

    @abstractmethod
    async def analyze(
        self,
        job_context:     str,
        profile_context: str,
    ) -> AnalysisResult:
        """
        Analisa a compatibilidade entre vaga e perfil.

        Args:
            job_context:     chunks relevantes da vaga concatenados.
            profile_context: chunks relevantes do perfil concatenados.

        Returns:
            AnalysisResult com score, gaps e details.
        """
        ...


class LLMError(Exception):
    """Levantada quando a chamada ao LLM falha."""