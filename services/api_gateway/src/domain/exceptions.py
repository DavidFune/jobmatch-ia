# ---- Exceções de Domínio ---------------------------------------------------

class JobError(Exception):
    """Base para todas as exceções do domínio de Job."""
 
 
class InvalidStatusTransitionError(JobError):
    """
    Levantada quando se tenta realizar uma transição de status
    não permitida pelo ciclo de vida da Job.
    """
 
 
class InvalidJobIdError(JobError):
    """Levantada quando um JobId é construído com valor inválido."""