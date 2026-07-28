"""
Porta de saída (driven port) — abstração de publicação de Domain Events.

Princípios aplicados:
- Método explícito por evento: o type checker garante que o payload
  correto é passado em tempo de compilação, não em runtime.
- A interface pertence ao domínio — não conhece SQS, filas ou boto3.
- A implementação (SQSEventPublisher) vive na infraestrutura.

Decisão de nomenclatura:
- Métodos no formato publish_{event_name} espelham os nomes dos
  Domain Events — deixa explícito no Application Layer qual evento
  está sendo publicado em cada ponto do fluxo.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.events import (
    JobCreated,
    JobDeleted,
    ProfileUpdated,
    ProfileIndexed,
    ProfileAppended,
    ProfileDeleted
)


class EventPublisher(ABC):
    """
    Porta de saída para publicação de Domain Events.

    O domínio define o contrato — a infraestrutura implementa.
    O Application Layer injeta a implementação concreta via
    dependency injection e chama os métodos após cada operação
    de domínio que gera um evento.

    Ordem correta no Application Layer:
        1. Executar a operação de domínio (job.create(), profile.update(), etc)
        2. Persistir via Repository
        3. Publicar o Domain Event via EventPublisher

    A publicação ocorre APÓS a persistência para garantir que
    o estado do domínio está salvo antes de acionar os consumers.
    Se a publicação falhar, o estado está consistente no banco
    e pode ser reenfileirado. Se invertêssemos a ordem,
    o consumer poderia processar uma Job que ainda não foi salva.
    """

    # ---- Catalog Context ----------------------------------------------------------

    @abstractmethod
    async def publish_job_created(self, event: JobCreated) -> None:
        """
        Publica o evento JobCreated na fila SQS queue-jobs.

        Acionado após o cadastro bem-sucedido de uma nova Job.
        O worker-vagas consome este evento para iniciar o processo
        de chunking semântico e geração de embeddings.
        """

    @abstractmethod
    async def publish_job_deleted(self, event: JobDeleted) -> None:
        """
        Publica o evento JobDeleted na fila SQS queue-jobs.

        Acionado após a remoção de uma Job pelo usuário.
        O worker-vagas consome este evento para limpar os chunks
        associados no PGVector.
        """

    # ---- Profile Context ----------------------------------------------------------

    @abstractmethod
    async def publish_profile_updated(self, event: ProfileUpdated) -> None:
        """
        Publica o evento ProfileUpdated na fila SQS queue-profile.

        Acionado após criação ou atualização do perfil pelo usuário.
        O worker-perfil consome este evento para executar o fluxo
        always fresh: limpar chunks anteriores e reindexar o novo texto.
        """

    @abstractmethod
    async def publish_profile_appended(self, event: ProfileAppended) -> None:
        """
        Publica ProfileAppended → queue-profile.
        Worker_profile reindexo com texto completo (anterior + novo).
        """
 
    @abstractmethod
    async def publish_profile_deleted(self, event: ProfileDeleted) -> None:
        """
        Publica ProfileDeleted → queue-profile.
        Worker_profile remove chunks do PGVector — evita órfãos.
        """

    @abstractmethod
    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        """
        Publica o evento ProfileIndexed.

        Acionado pelo worker-perfil após concluir a indexação com sucesso.
        O api-gateway consome este evento para atualizar o status
        do Profile para INDEXED e registrar o total_chunks.

        Nota: este método existe aqui para que o worker-perfil
        possa usar o mesmo contrato de publisher. Em uma arquitetura
        maior, o worker teria seu próprio EventPublisher — mas no
        escopo atual isso seria over-engineering.
        """