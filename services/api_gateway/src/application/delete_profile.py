"""
Application Service — Use Case: DeleteProfile

Responsabilidade:
- Orquestrar a remoção do Profile atual.
- Verificar existência antes de deletar.
- Não publica Domain Event porque a limpeza de chunks no PGVector
  é feita diretamente pelo worker-perfil ao receber o próximo
  ProfileUpdated — não existe fluxo de "deletar chunks sem reindexar".

Decisão de domínio:
- Deletar o Profile não invalida Analyses existentes.
  As Analyses têm ciclo de vida independente.
- Após deletar, o usuário precisa submeter um novo perfil antes
  de iniciar novas análises — GetProfileUseCase retornará
  ProfileNotFoundError até que um novo perfil seja cadastrado.
"""

from __future__ import annotations
from src.application.dto.delete_profile_dto import DeleteProfileOutput
from src.domain.ports.profile_repository import ProfileRepository
from src.application.get_profile import ProfileNotFoundError

class DeleteProfileUseCase:

    def __init__(self, profile_repository: ProfileRepository) -> None:
        self._profile_repository = profile_repository

    async def execute(self) -> DeleteProfileOutput:
        """
        Remove o Profile atual do sistema.

        Fluxo:
            1. Busca o Profile atual
            2. Lança ProfileNotFoundError se não existe
            3. Deleta do banco

        Não publica evento — chunks no PGVector permanecem até
        a próxima submissão de perfil, quando o worker-perfil
        executa o fluxo always fresh e os substitui.
        """
        profile = await self._profile_repository.find_current()

        if profile is None:
            raise ProfileNotFoundError(
                "Nenhum perfil cadastrado para remover."
            )

        await self._profile_repository.delete(profile.id)

        return DeleteProfileOutput(
            profile_id=str(profile.id),
            deleted=True,
        )