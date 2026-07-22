from enum import Enum
from src.domain.exceptions import (
    InvalidProfileStatusTransitionError
)


class ProfileStatus(str, Enum):
    """
    Ciclo de vida do Profile.

    queued   → perfil cadastrado ou atualizado, aguardando indexação
    indexed  → chunks gerados e persistidos no PGVector, pronto para análise
    error    → falha na indexação

    Transições válidas:
        queued  → indexed | error
        indexed → queued  (re-submissão pelo usuário)
        error   → queued  (re-submissão pelo usuário)
    """
    QUEUED  = "queued"
    INDEXED = "indexed"
    ERROR   = "error"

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
    ProfileStatus.QUEUED:   {ProfileStatus.INDEXED, ProfileStatus.ERROR},
    ProfileStatus.INDEXED:  {ProfileStatus.QUEUED},
    ProfileStatus.ERROR:    {ProfileStatus.QUEUED},
}
