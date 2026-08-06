"""
Application Service — Use Case: AppendProfileUseCase

Responsabilidade:
- Concatenar novo conteúdo ao texto existente do Profile.
- Reindexar o perfil completo (always fresh) via ProfileUpdated.

Diferença do UpdateProfileUseCase:
- UpdateProfile substitui o texto integralmente
- AppendProfile acumula — preserva o conteúdo anterior e adiciona o novo

Se não existir perfil, cria um novo com o texto fornecido.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from src.domain.profile import Profile, ProfileError, UserId
from src.domain.events import ProfileUpdated
from src.domain.ports.profile_repository import ProfileRepository
from src.domain.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


# ── Input / Output ────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class AppendProfileInput:
    """
    DTO de entrada.
    text: conteúdo novo a ser adicionado ao perfil existente.
    """
    user_id: str
    text: str


@dataclass(frozen=True)
class AppendProfileOutput:
    profile_id:    str
    status:        str
    is_new_profile: bool


# ── Use Case ──────────────────────────────────────────────────────────────────

class AppendProfileUseCase:

    def __init__(
        self,
        profile_repository: ProfileRepository,
        event_publisher:    EventPublisher,
    ) -> None:
        self._profile_repository = profile_repository
        self._event_publisher    = event_publisher

    async def execute(self, input_data: AppendProfileInput) -> AppendProfileOutput:
        """
        Concatena novo conteúdo ao perfil existente e reindexo.

        Fluxo:
            1. Busca perfil atual
            2. Se não existe → cria novo (mesmo comportamento do UpdateProfile)
            3. Se existe → concatena e atualiza
            4. Persiste
            5. Publica evento para worker_profile reindexar
        """
        user_id = UserId.from_string(input_data.user_id)
        if not input_data.text or not input_data.text.strip():
            raise ProfileError(
                "O texto a ser adicionado não pode ser vazio."
            )

        existing = await self._profile_repository.find_current(user_id)

        if existing is None:
            # Não existe perfil — cria novo
            logger.info("Nenhum perfil encontrado — criando novo via append.")
            profile = Profile.create(text=input_data.text)
            await self._profile_repository.save(profile)

            await self._event_publisher.publish_profile_updated(
                ProfileUpdated(
                    profile_id=str(profile.id),
                    profile_text=profile.current_text,
                )
            )

            return AppendProfileOutput(
                profile_id=str(profile.id),
                status=profile.status.value,
                is_new_profile=True,
            )

        # Existe — concatena novo conteúdo ao texto atual
        previous_text  = existing.current_text
        merged_text    = previous_text + "\n\n" + input_data.text.strip()

        existing.update(new_text=merged_text)
        await self._profile_repository.save(existing)

        # Publica ProfileUpdated — carrega texto completo para o worker

        await self._event_publisher.publish_profile_updated(
            ProfileUpdated(
                profile_id=str(existing.id),
                profile_text=merged_text,    # worker reindexo tudo
            )
        )

        logger.info(
            "Perfil incrementado | profile_id=%s chars_anteriores=%d chars_novos=%d",
            existing.id, len(previous_text), len(input_data.text),
        )

        return AppendProfileOutput(
            profile_id=str(existing.id),
            status=existing.status.value,
            is_new_profile=False,
        )