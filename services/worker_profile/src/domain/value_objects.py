"""
Value Objects do domínio do worker_profile.
"""

import uuid
from enum import Enum
from dataclasses import dataclass
from src.domain.exceptions import InvalidUUIDError

@dataclass(frozen=True)
class UUID:
    """
    Value Object — identidade para Entidades.
 
    Encapsula o UUID para deixar explícito no código que estamos
    falando de identidade de Entidade, não de qualquer UUID genérico.
    """
    value: uuid.UUID
 
    @classmethod
    def new(cls) -> 'UUID':
        return cls(value=uuid.uuid4())
 
    @classmethod
    def from_string(cls, raw: str) -> 'UUID':
        
        if not raw or not raw.strip():
            raise InvalidUUIDError(f"{cls.__name__}: o valor do ID não pode ser vazio")
        
        try:
            return cls(value=uuid.UUID(raw.strip()))
        except ValueError:
            raise InvalidUUIDError(f"{cls.__name__}: '{raw}' não é um UUID válido.")
 
    def __str__(self) -> str:
        return str(self.value)

    def __eq__(self, other: object) -> bool:

        if not isinstance(other, self.__class__):
            return False
        return self.value == other.value
    def __hash__(self) -> int:
        return hash((self.__class__, self.value))

class CategoryType(str, Enum):
    """
    Value Object — categoria semântica de um trecho do perfil profissional.
 
    Usado pelo agent-service para ponderar a relevância de cada chunk
    na análise de compatibilidade com os requisitos da vaga.
    """
    EXPERIENCE  = "experience"   # experiências profissionais
    SKILL       = "skill"        # habilidades técnicas e ferramentas
    ACHIEVEMENT = "achievement"  # conquistas e resultados mensuráveis
    EDUCATION   = "education"    # formação acadêmica e certificações
