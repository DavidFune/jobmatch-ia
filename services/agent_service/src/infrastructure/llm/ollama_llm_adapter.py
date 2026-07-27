"""
Adapter de saída — análise de compatibilidade via Ollama (desenvolvimento).

Modelo: gemma3:4b
Usa langchain_ollama para chamar o LLM com prompt estruturado.
O LLM retorna JSON com score, gaps e details.
"""

from __future__ import annotations

import json
import logging
import os
import re

from langchain_ollama.llms import OllamaLLM

from src.domain.ports.llm_port import AnalysisResult, LLMError, LLMPort

logger = logging.getLogger(__name__)

# Prompt estruturado para análise de compatibilidade
_PROMPT_TEMPLATE = """Você é um especialista em recrutamento técnico.
Analise a compatibilidade entre o perfil do candidato e a vaga abaixo.

{job_context}

{profile_context}

Responda APENAS com um JSON válido no seguinte formato, sem texto adicional:
{{
  "score": <número de 0 a 100 representando a compatibilidade>,
  "gaps": [
    {{
      "skill": "<habilidade ou conhecimento ausente>",
      "description": "<explicação da lacuna>",
      "severity": "<high|medium|low>"
    }}
  ],
  "details": {{
    "strengths": "<pontos fortes do candidato para esta vaga>",
    "justification": "<justificativa do score>"
  }}
}}

Critérios para o score:
- 80-100: candidato atende todos os requisitos principais e tem diferenciais
- 74-79:  candidato atende a maioria dos requisitos, com poucas lacunas
- 0-73:   candidato tem lacunas significativas nos requisitos principais
"""


class OllamaLLMAdapter(LLMPort):
    """
    Implementação concreta do LLMPort usando gemma3:4b via Ollama.
    Chama o LLM com prompt estruturado e parseia o JSON de resposta.
    """

    def __init__(
        self,
        base_url: str | None = None,
        model:    str | None = None,
    ) -> None:
        self._model = model or os.getenv("LLM_MODEL")
        self._llm   = OllamaLLM(
            model=self._model,
            base_url=base_url or os.getenv("OLLAMA_URL"),
        )

    async def analyze(
        self,
        job_context:     str,
        profile_context: str,
    ) -> AnalysisResult:
        """
        Chama o LLM com o contexto montado e parseia o resultado.
        """
        prompt = _PROMPT_TEMPLATE.format(
            job_context=job_context,
            profile_context=profile_context,
        )

        try:
            response = await self._llm.ainvoke(prompt)
        except Exception as e:
            raise LLMError(f"Erro ao chamar Ollama (model={self._model}): {e}") from e

        return self._parse_response(response)

    def _parse_response(self, response: str) -> AnalysisResult:
        """
        Parseia o JSON retornado pelo LLM.
        Extrai o bloco JSON mesmo se o LLM incluir texto adicional.
        """
        try:
            # Tenta encontrar bloco JSON na resposta
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if not json_match:
                raise ValueError("Nenhum JSON encontrado na resposta do LLM.")

            data = json.loads(json_match.group())

            score = float(data.get("score", 0))
            # Garante que o score está no intervalo válido
            score = max(0.0, min(100.0, score))

            return AnalysisResult(
                score=score,
                gaps=data.get("gaps", []),
                details=data.get("details", {}),
            )

        except (json.JSONDecodeError, ValueError) as e:
            logger.error(
                "Falha ao parsear resposta do LLM | model=%s erro=%s response=%s",
                self._model, e, response[:200],
            )
            # Retorna resultado mínimo válido em vez de lançar exceção
            # O pipeline não deve falhar por problema de parsing
            return AnalysisResult(
                score=0.0,
                gaps=[],
                details={"raw_response": response[:500], "parse_error": str(e)},
            )