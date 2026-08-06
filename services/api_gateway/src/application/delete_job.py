"""
Application Service — Use Case: DeleteJob

Responsabilidade:
- Orquestrar a remoção de uma Job existente.
- Verificar existência antes de deletar — retornar erro claro se não encontrada.
- Publicar JobDeleted para que o worker-vagas limpe os chunks no PGVector.

Nota sobre Analyses:
- Analyses associadas à Job removida NÃO são removidas automaticamente.
- Elas têm ciclo de vida independente (Aggregate Root separado).
- Só são deletadas por ação explícita do usuário via DeleteAnalysis use case.
"""

from __future__ import annotations
from src.domain.job import JobId, ProfileId
from src.domain.events import JobDeleted
from src.domain.ports.job_repository import JobRepository
from src.domain.ports.event_publisher import EventPublisher
from src.application.dto.job_dto import DeleteJobInput, DeleteJobOutput

# -- Exceções de Application ---------------------------------------------------------------------

class JobNotFoundError(Exception):
    """
    Levantada quando o use case tenta operar sobre uma Job inexistente.
    Mapeada para HTTP 404 pelo FastAPI router.
    """


# -- Use Case ---------------------------------------------------------------------

class DeleteJobUseCase:

    def __init__(
        self,
        job_repository: JobRepository,
        event_publisher: EventPublisher,
    ) -> None:
        self._job_repository  = job_repository
        self._event_publisher = event_publisher

    async def execute(self, input_data: DeleteJobInput) -> DeleteJobOutput:
        """
        Executa a remoção de uma Job.

        Fluxo:
            1. Valida e constrói o JobId
            2. Verifica existência — lança JobNotFoundError se não encontrada
            3. Deleta do banco
            4. Publica JobDeleted — worker-vagas remove chunks do PGVector
        """
        job_id = JobId.from_string(input_data.job_id)
        profile_id = ProfileId.from_string(input_data.profile_id)

        # Verifica existência antes de deletar
        if not await self._job_repository.exists(profile_id, job_id):
            raise JobNotFoundError(
                f"Job não encontrada: '{input_data.job_id}'"
            )

        # Deleta do banco — persistência antes da publicação
        await self._job_repository.delete(profile_id, job_id)

        # Publica evento — worker-vagas limpa chunks no PGVector
        await self._event_publisher.publish_job_deleted(
            JobDeleted(job_id=input_data.job_id)
        )

        return DeleteJobOutput(job_id=input_data.job_id, deleted=True)