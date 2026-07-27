"""
Adapter de saída — análise de compatibilidade via OpenAI (produção).
Modelo: gpt-4o-mini
Comentado por padrão.
"""

from __future__ import annotations

# import json
# import logging
# import os
# import re
#
# from openai import AsyncOpenAI
#
# from src.domain.ports.llm_port import AnalysisResult, LLMError, LLMPort
#
# logger = logging.getLogger(__name__)
#
# _PROMPT_TEMPLATE = """..."""  # mesmo template do Ollama
#
#
# class OpenAILLMAdapter(LLMPort):
#
#     def __init__(
#         self,
#         api_key: str | None = None,
#         model:   str = "gpt-4o-mini",
#     ) -> None:
#         self._client = AsyncOpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))
#         self._model  = model
#
#     async def analyze(self, job_context: str, profile_context: str) -> AnalysisResult:
#         prompt = _PROMPT_TEMPLATE.format(
#             job_context=job_context,
#             profile_context=profile_context,
#         )
#         try:
#             response = await self._client.chat.completions.create(
#                 model=self._model,
#                 messages=[{"role": "user", "content": prompt}],
#                 response_format={"type": "json_object"},  # força JSON válido
#             )
#             data = json.loads(response.choices[0].message.content)
#             return AnalysisResult(
#                 score=float(data.get("score", 0)),
#                 gaps=data.get("gaps", []),
#                 details=data.get("details", {}),
#             )
#         except Exception as e:
#             raise LLMError(f"Erro ao chamar OpenAI (model={self._model}): {e}") from e