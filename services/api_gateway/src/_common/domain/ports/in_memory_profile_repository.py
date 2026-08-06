"""
Implementação in-memory do ProfileRepository para testes unitários.
"""

from __future__ import annotations

from src.domain.profile import Profile, ProfileId, UserId
from src.domain.ports.profile_repository import ProfileRepository


class InMemoryProfileRepository(ProfileRepository):
    """
    Repositório in-memory para testes unitários.
    Armazena Profiles em um dict indexado por ProfileId.
    """

    def __init__(self) -> None:
        self._store: dict[str, Profile] = {}

    async def save(self, profile: Profile) -> None:
        self._store[str(profile.id)] = profile

    async def find_current(self, user_id: UserId) -> Profile | None:
        """
        Retorna o Profile mais recente.
        No escopo de testes, geralmente há apenas um — retorna o primeiro encontrado.
        """
        profile =  next((
            profile for profile in self._store.values()
            if profile.user_id.__eq__(user_id)
        ), None)
        return profile

    async def find_by_user_id(
        self,
        user_id: ProfileId,
    ) -> list[Profile]:
        profiles = [
            profile for profile in self._store.values()
            if profile.user_id.__eq__(user_id)
        ]
        return profiles

    async def find_by_id(self, profile_id: ProfileId) -> Profile | None:
        return self._store.get(str(profile_id))

    async def delete(self, profile_id: ProfileId) -> None:
        self._store.pop(str(profile_id), None)

    async def exists(self) -> bool:
        return len(self._store) > 0

    # ── Helpers de teste ──────────────────────────────────────────────────────

    def count(self) -> int:
        """Retorna o total de Profiles armazenados."""
        return len(self._store)

    def clear(self) -> None:
        """Limpa o repositório entre testes."""
        self._store.clear()