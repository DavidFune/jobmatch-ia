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
        try:
            return cls(value=uuid.UUID(raw))
        except ValueError:
            raise InvalidUUIDError(f"'{raw}' não é um UUID válido.")
 
    def __str__(self) -> str:
        return str(self.value)
    
class InvalidUUIDError(Exception):
    """Levantada quando um JobId é construído com valor inválido."""