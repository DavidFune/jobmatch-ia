"""
Application Service — Use Case: CreateJob

Responsabilidade:
- Orquestrar a criação de uma Job sem conter lógica de negócio.
- A lógica de negócio (validações, invariantes, status inicial) vive em Job.create().
- A orquestração segue a ordem correta:
    1. Criar o objeto de domínio (validações acontecem aqui)
    2. Persistir via JobRepository
    3. Publicar o Domain Event via EventPublisher

A ordem importa: persistir antes de publicar garante que o worker-vagas
nunca processa uma Job que ainda não existe no banco.
"""

from __future__ import annotations
from src.domain.job import Job, ProfileId
from src.domain.events import JobCreated
from src.domain.ports.job_repository import JobRepository
from src.domain.ports.event_publisher import EventPublisher
from src.application.dto.job_dto import CreateJobInput, CreateJobOutput


class CreateJobUseCase:

    """
    Orquestra o cadastro de uma nova Job.
 
    Recebe as dependências via construtor — nunca as instancia internamente.
    Isso permite injetar InMemoryRepository nos testes unitários
    e SQLAlchemyJobRepository em produção sem alterar o use case.
    """

    def __init__(
            self,
            job_repository: JobRepository,
            event_publisher: EventPublisher
    ):
        self._job_repository = job_repository
        self._event_publisher = event_publisher

    async def execute(self, input_data: CreateJobInput):
        """
        Executa o cadastro de uma nova Job.
 
        Fluxo:
            1. Job.create() — valida campos e cria o objeto de domínio
               com status QUEUED. Qualquer campo inválido lança JobError aqui.
            2. job_repository.save() — persiste no banco. Se falhar,
               o Domain Event não é publicado (consistência garantida).
            3. event_publisher.publish_job_created() — aciona o worker-vagas
               via SQS para iniciar o processo de indexação assíncrona.
            4. Retorna job_id e status para o caller (FastAPI router).
 
        Exceções propagadas:
            - JobError: campos inválidos (company, title ou original_text vazios)
            - Qualquer exceção de infraestrutura (banco, SQS) é propagada
              sem captura — o caller decide como tratar (ex: retornar 500).
        """

        # 1. Criar objeto de domínio — validações acontecem aqui
        job = Job.create(
            profile_id=ProfileId.from_string(input_data.profile_id),
            company=input_data.company,
            title=input_data.title,
            original_text=input_data.original_text
        )

        # 2. Persistir antes de publicar — estado consistente no banco primeiro
        await self._job_repository.save(job)

        # 3. Publicar Domain Event — aciona worker-vagas via SQS
        await self._event_publisher.publish_job_created(
            JobCreated(
                job_id=job.id.__str__(),
                company=job.company,
                title=job.title,
                original_text=job.original_text
            )
        )

        # 4. Retornar apenas o necessário — job_id para polling + status atual
        return CreateJobOutput(
            job_id=job.id.__str__(),
            status=job.status.value,
        )