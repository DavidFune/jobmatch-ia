from __future__ import annotations

import uuid

from dataclasses import dataclass
from enum import Enum

from src.domain.exceptions import InvalidUUIDError

@dataclass(frozen=True)
class UUID:
    """
    Value Object base -- identidade para as entidades do agent_service
    """
    value: uuid.UUID

    @classmethod
    def new(cls) -> UUID:
        return cls(value=uuid.uuid4())

    @classmethod
    def from_string(cls, raw: str) -> UUID:
        if not raw or not raw.strip():
            raise InvalidUUIDError(f"{cls.__name__}: Ovalor do ID não pode ser vazio.")
        try:
            return cls(value=uuid.UUID(raw.strip()))
        except ValueError:
            raise InvalidUUIDError(f"{cls.__name__}: {raw} não é um ID válido")

    def __str__(self) -> str:
        return str(self.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, self.__class__):
            return False
        return self.value == other.value

    def __hash__(self):
        return hash((self.__class__, self.value))

class Recommendation(str, Enum):
    """
    Value Object - recomendação final da análise de compatibilidade.

    Baseada no score calculado pelo agente LangGraph:
    >= 80 -> PRIORITIZE   (priorizar candidatura)
    74-79 -> APPLY        (aplicar)
    < 74  -> DO_NOT_APPLY (não aplicar)
    """

    PRIORITIZE   = "prioritize"    # score ≥ 80
    APPLY        = "apply"         # score 74-79
    DO_NOT_APPLY = "do_not_apply"  # score < 74

    @classmethod
    def from_score(cls, score: float) -> Recommendation:
        """
        Determina a recomendação com base no score numérico.
        Encapsula as regras de negócio do threshold no Value Object
        """
        if score >= 80:
                return cls.PRIORITIZE
        elif score >= 74:
            return cls.APPLY
        else:
            return cls.DO_NOT_APPLY