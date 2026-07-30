"""
Juiz LLM local para Evaluation — usa Ollama (gemma3:4b) em vez de OpenAI.

Implementa a interface DeepEvalBaseLLM para substituir o GPT-4
como juiz nas métricas GEval e AnswerRelevancyMetric.

Vantagens:
- Sem custo de API
- Sem dependência de chave OpenAI
- Roda localmente com o mesmo modelo do agent_service
"""

from __future__ import annotations

import os

from deepeval.models import DeepEvalBaseLLM
from langchain_ollama.llms import OllamaLLM


class OllamaJudge(DeepEvalBaseLLM):
    """
    Implementação do juiz LLM usando Ollama local.
    Usada como model= nas métricas GEval do DeepEval.
    """

    def __init__(
        self,
        model:    str | None = None,
        base_url: str | None = None,
    ) -> None:
        self._model_name = model    or os.getenv("LLM_MODEL",   "gemma3:4b")
        self._base_url   = base_url or os.getenv("OLLAMA_URL",  "http://localhost:11434")
        self._llm        = OllamaLLM(
            model=self._model_name,
            base_url=self._base_url,
        )

    def load_model(self) -> OllamaLLM:
        return self._llm

    def generate(self, prompt: str) -> str:
        """Chamada síncrona — usada pelo DeepEval em contextos não-async."""
        return self._llm.invoke(prompt)

    async def a_generate(self, prompt: str) -> str:
        """Chamada assíncrona — usada pelo DeepEval em contextos async."""
        return await self._llm.ainvoke(prompt)

    def get_model_name(self) -> str:
        return self._model_name