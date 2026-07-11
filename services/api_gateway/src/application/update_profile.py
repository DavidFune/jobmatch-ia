"""
Application Service — Use Case: UpdateProfile

Responsabilidade:
- Orquestrar a criação ou atualização do Profile.
- Se não existe Profile, cria um novo via Profile.create().
- Se já existe, atualiza via Profile.update() — fluxo always fresh.
- Publicar ProfileUpdated para acionar o worker-perfil via SQS.

Decisão de design (upsert semântico):
- O use case resolve CREATE vs UPDATE internamente consultando o repositório.
- O caller (FastAPI router) sempre chama o mesmo endpoint POST /profile —
  não precisa saber se é criação ou atualização.
- Isso simplifica a interface e encapsula a decisão no Application Layer.
"""

from __future__ import annotations

from src.domain.profile import Profile
from src.domain.events import ProfileUpdated
from src.domain.ports.profile_repository import ProfileRepository
from src.domain.ports.event_publisher import EventPublisher
from src.application.dto.job_dto import UpdateProfileInput, UpdateProfileOutput

class UpdateProfileUseCase:
    """
    Orquestra a criação ou atualização do Profile (upsert semântico).

    Recebe dependências via construtor para permitir
    InMemoryRepository nos testes unitários.
    """

    def __init__(
        self,
        profile_repository: ProfileRepository,
        event_publisher: EventPublisher,
    ) -> None:
        self._profile_repository = profile_repository
        self._event_publisher    = event_publisher

    async def execute(self, input_data: UpdateProfileInput) -> UpdateProfileOutput:
        """
        Executa o upsert semântico do Profile.

        Fluxo para Profile NOVO:
            1. Profile.create() — valida texto e cria com status PENDING
            2. profile_repository.save() — persiste no banco
            3. event_publisher.publish_profile_updated() — aciona worker-perfil

        Fluxo para Profile EXISTENTE:
            1. profile_repository.find_current() — carrega Profile atual
            2. Profile.update() — substitui texto, transita para UPDATING
            3. profile_repository.save() — persiste atualização no banco
            4. event_publisher.publish_profile_updated() — aciona worker-perfil
               para fluxo always fresh (limpa chunks antigos + reindexar)

        Exceções propagadas:
            - EmptyProfileTextError: texto vazio (lançada em Profile.create/update)
            - Exceções de infraestrutura: propagadas sem captura
        """
        existing_profile = await self._profile_repository.find_current()
        is_new = existing_profile is None

        if is_new:
            # Criação — Profile nasce com status PENDING
            profile = Profile.create(text=input_data.text)
        else:
            # Atualização — always fresh, transita para UPDATING
            profile = existing_profile
            profile.update(new_text=input_data.text)

        # Persiste antes de publicar — consistência garantida
        await self._profile_repository.save(profile)

        # Publica Domain Event — aciona worker-perfil via SQS
        await self._event_publisher.publish_profile_updated(
            ProfileUpdated(
                profile_id=str(profile.id),
                profile_text=profile.current_text,
            )
        )

        return UpdateProfileOutput(
            profile_id=str(profile.id),
            status=profile.status.value,
            is_new_profile=is_new,
        )