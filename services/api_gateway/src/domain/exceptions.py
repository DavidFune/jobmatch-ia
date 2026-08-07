# ---- Exceções de Domínio Job---------------------------------------------------

class JobError(Exception):
    """Base para todas as exceções do domínio de Job."""
 
 
class InvalidStatusTransitionError(JobError):
    """
    Levantada quando se tenta realizar uma transição de status
    não permitida pelo ciclo de vida da Job.
    """
 
 
class InvalidJobIdError(JobError):
    """Levantada quando um JobId é construído com valor inválido."""


# ── Exceções de Domínio Profile───────────────────────────────────────────────────────

class ProfileError(Exception):
    """Base para todas as exceções do domínio de Profile."""


class InvalidProfileStatusTransitionError(ProfileError):
    """
    Levantada quando se tenta realizar uma transição de status
    não permitida pelo ciclo de vida do Profile.
    """


class InvalidProfileIdError(ProfileError):
    """Levantada quando um ProfileId é construído com valor inválido."""


# ── Exceções de Domain Event ───────────────────────────────────────────────────────

class UnknownEventError(Exception):
    """
    Levantada quando um consumer recebe um tipo de evento
    que não está registrado no sistema.
    """

# ── Exceções de Domain User ───────────────────────────────────────────────────────

class EmailNotVerifiedError(Exception):
    """
    Levantada quando um email não pode ser verificado
    """
class InvalidPasswordError(Exception):
    """
    Levantada quando um senha é invalida
    """
class UserAlreadyVerifiedError(Exception):
    """
    Levantado quando o usuário tenta verificar novamente
    """

class UserAlreadyExistsError(Exception):
    """
    Levantado quando usuário já existe
    """

class UserNotFoundError(Exception):
    pass

class JobNotBelongError(Exception):
    pass