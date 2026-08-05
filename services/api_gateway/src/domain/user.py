"""
Bounded Context: Auth Context
Aggregate Root: User

Decisões de domínio:
- User centraliza profile_id e session_id — um usuário, uma sessão, um perfil
- password_hash nunca exposto fora do domínio
- email_verified controla acesso ao sistema
- Transições de estado: unverified → verified
"""

from __future__ import annotations

from src._common.domain.value_objects import UUID
from dataclasses import dataclass
from datetime import datetime

from src.domain.clock import utc_now
from src.domain.exceptions import (
    EmailNotVerifiedError,
    InvalidPasswordError,
    UserAlreadyVerifiedError,
)


class UserId(UUID):
    pass

@dataclass
class User:
    """
    Aggregate Root do Auth Context.

    Invariantes:
    - email é único no sistema
    - password_hash nunca é plaintext
    - email_verified deve ser True para acessar o sistema
    - profile_id e session_id são opcionais — preenchidos após uso
    """

    id:             UserId
    email:          str
    email_verified: bool
    password_hash:  str
    profile_id:     UUID | None
    session_id:     UUID | None
    created_at:     datetime
    updated_at:     datetime

    @classmethod
    def create(cls, email: str, password_hash: str) -> User:
        """Cria novo usuário não verificado."""
        now = utc_now()
        return cls(
            id=UserId.new(),
            email=email.lower().strip(),
            email_verified=False,
            password_hash=password_hash,
            profile_id=None,
            session_id=None,
            created_at=now,
            updated_at=now,
        )

    def verify_email(self) -> None:
        """Marca o email como verificado."""
        if self.email_verified:
            raise UserAlreadyVerifiedError(
                f"Email '{self.email}' já está verificado."
            )
        self.email_verified = True
        self.updated_at = utc_now()

    def ensure_verified(self) -> None:
        """Lança exceção se email não verificado."""
        if not self.email_verified:
            raise EmailNotVerifiedError(
                f"Email '{self.email}' não verificado. "
                f"Verifique sua caixa de entrada."
            )

    def link_profile(self, profile_id: UUID) -> None:
        """Vincula o perfil ao usuário."""
        self.profile_id = profile_id
        self.updated_at = utc_now()

    def link_session(self, session_id: UUID) -> None:
        """Vincula a sessão do agente ao usuário."""
        self.session_id = session_id
        self.updated_at = utc_now()

    def reset_session(self) -> None:
        """Remove a sessão — usuário começa conversa do zero."""
        self.session_id = None
        self.updated_at = utc_now()