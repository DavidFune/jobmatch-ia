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
from src.domain.value_objects.profile_status import ProfileStatus
from src.domain.ports.profile_repository import ProfileRepository
from src.domain.ports.event_publisher import EventPublisher
from src.application.dto.profile_dto import UpdateProfileInput, UpdateProfileOutput

class UpdateProfileUseCase:
 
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
 
        Decide qual operação de domínio chamar com base no status atual:
        - Não existe ou ERROR → Profile.create() → status: QUEUE
        - QUEUE, INDEXED → Profile.update() → status: QUEUE
        """
        existing = await self._profile_repository.find_current(input_data.user_id)
        is_new  = existing is None

        profile = self._resolve_profile(existing, input_data)
 
        # Persiste antes de publicar — estado consistente no banco primeiro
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
 
    @staticmethod
    def _resolve_profile(
        existing: Profile | None,
        input_data: UpdateProfileInput,
    ) -> Profile:
        """
        Retorna o Profile correto para persistência.
 
        Separado em método estático para facilitar leitura do execute()
        e tornar a lógica de decisão testável de forma isolada se necessário.
        """
        if existing is None:
            return Profile.create(user_id=input_data.user_id, text=input_data.text)
 
        existing.update(new_text=input_data.text)
        return existing