from enum import Enum
from src.domain.exceptions import InvalidStatusTransitionError

class JobStatus(str, Enum):
    """
    Value Object — encapsula o ciclo de vida de uma Job.
 
    A transição é unidirecional e estrita:
        queued → indexed
                → error
 
    O domínio é responsável por validar a transição — não o banco,
    não o ORM, não a API. A regra vive aqui.
    """
    QUEUED  = "queued"
    INDEXED = "indexed"
    ERROR   = "error"
    
    def can_transition_to(self, next_status: 'JobStatus') -> bool:
        return next_status in _VALID_TRANSITIONS.get(self, set())
    
    def transition_to(self, next_status: 'JobStatus') -> 'JobStatus':
        if not self.can_transition_to(next_status):
            raise InvalidStatusTransitionError(f"Invalid transition from {self.value} to {next_status.value}")
        return next_status

_VALID_TRANSITIONS: dict[JobStatus, set[JobStatus]] = {
    JobStatus.QUEUED:   {JobStatus.INDEXED, JobStatus.ERROR},
    JobStatus.INDEXED:  set(),  # estado terminal
    JobStatus.ERROR:    set(),  # estado terminal
}