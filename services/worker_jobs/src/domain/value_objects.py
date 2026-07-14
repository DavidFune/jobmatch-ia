"""
Value Objects relacionados aoa domínio Chunk
"""


from enum import Enum

from dataclasses import dataclass
import uuid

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
    
class InvalidUUIDError(Exception):
    """Levantada quando um JobId é construído com valor inválido."""
    
class ChunkType(str, Enum):
    """
    Value Object — classificação semântica de um trecho da vaga.
 
    Usado pelo agent-service para ponderar a relevância de cada chunk
    na análise de compatibilidade com o perfil do candidato.
    """
    REQUIREMENT    = "requirement"     # requisitos obrigatórios da vaga
    DIFFERENTIAL   = "differential"    # diferenciais / nice to have
    RESPONSIBILITY = "responsibility"  # o que o candidato vai fazer