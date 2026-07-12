from enum import Enum
from src.domain.exceptions import (
    InvalidProfileStatusTransitionError
)


class ProfileStatus(str, Enum):
    """
    Value Object — ciclo de vida do Profile.

    pending    → perfil cadastrado, aguardando indexação pelo worker-perfil
    indexed    → chunks gerados e persistidos no PGVector, pronto para análise
    updating   → novo texto recebido, worker reindexando (chunks antigos ainda existem)
    error      → falha na indexação

    Transições válidas:
        pending    → indexed | error
        indexed    → updating
        updating   → indexed | error
        error      → pending  (permite retry via nova submissão)
    """
    PENDING  = "pending"
    INDEXED  = "indexed"
    UPDATING = "updating"
    ERROR    = "error"

    def can_transition_to(self, next_status: 'ProfileStatus') -> bool:
        return next_status in _VALID_TRANSITIONS.get(self, set())

    def transition_to(self, next_status: 'ProfileStatus') -> 'ProfileStatus':
        """
        Retorna o novo status se a transição for válida.
        Lança InvalidProfileStatusTransitionError caso contrário.
        """
        if not self.can_transition_to(next_status):
            raise InvalidProfileStatusTransitionError(
                f"Transição inválida: {self.value} → {next_status.value}. "
                f"Transições permitidas a partir de '{self.value}': "
                f"{[s.value for s in _VALID_TRANSITIONS.get(self, set())]}"
            )
        return next_status


_VALID_TRANSITIONS: dict[ProfileStatus, set[ProfileStatus]] = {
    ProfileStatus.PENDING:  {ProfileStatus.UPDATING, ProfileStatus.INDEXED, ProfileStatus.ERROR},
    ProfileStatus.INDEXED:  {ProfileStatus.UPDATING},
    ProfileStatus.UPDATING: {ProfileStatus.INDEXED, ProfileStatus.ERROR},
    ProfileStatus.ERROR:    {ProfileStatus.PENDING},
}
