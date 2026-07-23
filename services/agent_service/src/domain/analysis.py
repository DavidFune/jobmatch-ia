"""
Bounded Context: Matching Context
Aggregate Root: Analysis

Decisões de domínio

- Analysis é um Aggregate Root idependente - tem ciclo de vida pópio,
    não é deletado com um Job é removido.

- Referencia job_id por valor (não FK com CASCADE) - análises são registros
    históricos que devem se preservados mesmo após a Job ser deletada.

-score é calculado pelo agente LangGraph e encapsulado no domínio.

-gaps são as lacunas identificadas entre o perfil e os requisitos da vaga.

- recommendation é derivada de score via Recommendation.from_score().

"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from src.domain.value_objects import UUID, Recommendation
from src.domain.clock import utc_now
from src.domain.exceptions import AnalysisError, InvalidScoreError

_SEVERITY = ("hig", "medium", "low")

class AnalysisId(UUID):
    "Value Object - identidade de uma Analysis."
    pass

class JobId(UUID):
    "Value Object - referência ao Id do Job analisado."
    pass

class ProfileId(UUID):
    "Value Object - referência ao Id do Profile analisado."
    pass

@dataclass
class Gap:
    """
    Value Object - lacuna Identificada entre perfil e requisito da vaga.

    skill:       habilidade ou conhecimneto ausente no perfil
    description: explicação detalhada da lacuna identificada pelo agente
    severity:    "high" "medium" | "low" - impacto na candidatura
    """

    skill:       str
    description: str
    severity:    str

    def __post__init__(self) -> None:
        if self.severity not in _SEVERITY:
            raise AnalysisError(
                f"severity inválido: '{self.severity}'"
                "Valores aceitos: {_SEVERITY}."
            )

@dataclass
class Analysis:
    """
    Aggregate Root do Matching Context.

    Representa o resultado da análise de compatibilidade entre 
    o perfil profissional e os requisitos de uma vaga específica

    Invariantes protegidas:
    - score deve estar entre 0 e 100.
    - recomendation e sempre derivada do score - nunca definida diretamente.
    - gaps é um lista de lacunas identificadas - pode ser vazia
    - job_id e profile_id são referências por valor - sem FK CACADE.
    """

    id:             AnalysisId
    job_id:         JobId
    profile_id:     ProfileId
    score:          float
    recommendation: Recommendation
    gaps:           list[Gap]
    details:        dict
    created_at:     datetime

    @classmethod
    def create(
        cls,
        id:             AnalysisId,
        job_id:         JobId,
        profile_id:     ProfileId,
        score:          float,
        recommendation: Recommendation,
        gaps:           list[Gap],
        details:        dict,
        created_at:     datetime
    ) -> Analysis:
        """
        Cria uma nova Analysis com recomendação derivada do score.

        Args:
            job_id:     ID da Job analisada.
            profile_id: ID do Profile analisado.
            score:      score de compatibilidade (0-100) calculado pelo agente.
            gaps:       lacunas identificadas entre perfil e requisitos.
            details:    detalhes extras do agente (justificativas, pontos fortes).
        """

        if not(0 <= score <= 100):
            raise InvalidScoreError(
                f"Score deve star entre 0 e 100. Recebido: {score}"
            )

        return cls(
            id=AnalysisId.new(),
            job_id=job_id,
            profile_id=profile_id,
            score=score,
            recommendation=Recommendation.from_score(score),
            gaps=gaps,
            details=details,
            created_at=utc_now(),
        )
    def is_recommended(self) -> bool:
        """
        Predicado — Analysis recomenda candidatura (PRIORITIZE ou APPLY).
        """
        return self.recommendation in (Recommendation.PRIORITIZE, Recommendation.APPLY)
 
    def should_prioritize(self) -> bool:
        """
        Predicado — Analysis recomenda priorizar candidatura (score ≥ 80).
        """
        return self.recommendation == Recommendation.PRIORITIZE