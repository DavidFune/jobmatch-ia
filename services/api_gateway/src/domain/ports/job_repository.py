"""
Porta de saída (driven port) — abstração de persistência para o aggregate Job.

Princípios aplicados:
- A implementação pertence à infraestrutura (SQLAlchemyJobRepository).
- Existe um Repository por Aggregate Root — nunca por entidade filha.
  JobChunk é acessado pelo seu próprio repositório no Indexing Context.
- O domínio não conhece SQLAlchemy, PostgreSQL ou qualquer detalhe
  de persistência. Essa ignorância é intencional e protegida.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.job import Job, JobId, JobStatus, ProfileId


class JobRepository(ABC):
    """
    Porta de saída do Catalog Context para persistência de Jobs.

    Cada método fala a linguagem do domínio:
    - recebe e retorna objetos de domínio (Job, JobId, JobStatus)
    - nunca expõe detalhes de ORM, SQL ou schema de banco

    A implementação concreta (SQLAlchemyJobRepository) vive em
    infrastructure/repositories/ e é injetada via dependency injection
    no Application Layer — o domínio nunca instancia o repositório.
    """

    @abstractmethod
    async def save(self, job: Job) -> None:
        """
        Persiste uma Job nova ou atualiza uma existente.

        Usado em dois momentos:
        - Criação: Application Layer chama após Job.create()
        - Atualização de status: worker chama após mark_as_indexed() ou mark_as_error()

        Upsert por job.id — se já existe, atualiza; se não existe, insere.
        """

    @abstractmethod
    async def find_by_id(self, profile_id: ProfileId, job_id: JobId) -> Job | None:
        """
        Busca uma Job pelo seu identificador.

        Retorna None se não encontrada — não lança exceção.
        O Application Layer é responsável por decidir o que fazer
        quando a Job não existe (lançar exceção de domínio, retornar 404, etc).
        """

    @abstractmethod
    async def find_by_profile_id(
        self, profile_id: ProfileId, status_filter: JobStatus
    ) -> list[Job]:
        """
        Retorna todas as Jobs cadastradas por usuário, com filtro de status.

        Usado pela interface Gradio para exibir a lista completa
        de vagas cadastradas com seus status atuais.
        """

    @abstractmethod
    async def find_all(self) -> list[Job]:
        """
        Retorna todas as Jobs cadastradas, sem filtro de status.

        Usado pela interface Gradio para exibir a lista completa
        de vagas cadastradas com seus status atuais.
        """

    @abstractmethod
    async def find_indexed(self, profile_id: ProfileId) -> list[Job]:
        """
        Retorna apenas as Jobs com status INDEXED.

        Usado pelo Matching Context antes de iniciar a análise —
        só vagas indexadas participam da comparação com o perfil.
        Encapsula a regra de filtro no repositório para não vazar
        lógica de status para o Application Layer.
        """

    @abstractmethod
    async def delete(self, profile_id: ProfileId, job_id: JobId) -> None:
        """
        Remove uma Job pelo seu identificador.

        O Application Layer é responsável por publicar o Domain Event
        JobDeleted após a remoção — o repositório apenas deleta o registro.
        Chunks associados são removidos pelo worker-vagas ao consumir
        o evento JobDeleted da fila SQS.
        """

    @abstractmethod
    async def exists(self, profile_id: ProfileId, job_id: JobId) -> bool:
        """
        Verifica se uma Job existe sem carregar o objeto completo.

        Mais eficiente que find_by_id quando só precisamos confirmar
        existência sem usar os dados da Job (ex: validação antes de análise).
        """