"""
Porta de saída — persistência de User.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.user import User, UserId


class UserRepository(ABC):

    @abstractmethod
    async def save(self, user: User) -> None:
        """Persiste um User novo ou atualiza existente."""
        ...

    @abstractmethod
    async def find_by_id(self, user_id: UserId) -> User | None:
        """Busca por ID — usado para restaurar contexto via JWT."""
        ...

    @abstractmethod
    async def find_by_email(self, email: str) -> User | None:
        """Busca por email — usado no login e registro."""
        ...