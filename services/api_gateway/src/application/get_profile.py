"""
Application Service — Use Case: GetProfile

Responsabilidade:
- Retornar o estado atual do Profile.
- Usado pelo Gradio na aba Perfil para exibir o status de indexação
  e confirmar se o perfil está pronto para análise.

Use case de leitura pura — não modifica estado, não publica eventos.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.domain.ports.profile_repository import ProfileRepository, UserId


# ── Exceções de Application ───────────────────────────────────────────────────

class ProfileNotFoundError(Exception):
    """
    Levantada quando nenhum Profile foi cadastrado ainda.
    Mapeada para HTTP 404 pelo FastAPI router.
    O Gradio usa isso para exibir a mensagem "Nenhum perfil cadastrado ainda."
    """


# ── Output ────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class GetProfileOutput:
    """
    Retorna os dados necessários para o Gradio renderizar a aba Perfil.

    total_chunks é exibido quando indexado — dá visibilidade ao usuário
    sobre o volume de contexto disponível para as análises.
    error_reason é exibido apenas quando status é ERROR.
    """
    profile_id:   str
    status:       str
    total_chunks: int | None
    error_reason: str | None


# ── Use Case ──────────────────────────────────────────────────────────────────

class GetProfileUseCase:

    def __init__(self, profile_repository: ProfileRepository) -> None:
        self._profile_repository = profile_repository

    async def execute(self, user_id: str) -> GetProfileOutput:
        """
        Retorna o estado atual do Profile.

        Lança ProfileNotFoundError se nenhum perfil foi cadastrado —
        mapeado para HTTP 404 pelo FastAPI router.
        """
        user_id = UserId.from_string(user_id)
        profile = await self._profile_repository.find_current(user_id)

        if profile is None:
            raise ProfileNotFoundError(
                "Nenhum perfil cadastrado. "
                "Submeta o perfil profissional antes de analisar vagas."
            )

        return GetProfileOutput(
            profile_id=str(profile.id),
            status=profile.status.value,
            total_chunks=profile.total_chunks,
            error_reason=profile.error_reason,
        )