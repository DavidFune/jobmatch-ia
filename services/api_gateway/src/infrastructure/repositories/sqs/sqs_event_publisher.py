"""
services/api-gateway/src/infrastructure/publishers/sqs_event_publisher.py

Adapter de saída — implementação concreta do EventPublisher usando AWS SQS.

Em desenvolvimento: aponta para LocalStack (http://localstack:4566)
Em produção: aponta para AWS SQS real (sem código diferente — só variável de ambiente)

Decisões de implementação:
- Cada tipo de evento tem sua fila dedicada — routing explícito no adapter,
  não no domínio. O domínio publica um evento; o adapter decide para qual fila.
- serialize_event() do domínio gera o payload JSON — o adapter apenas
  envolve em MessageBody e envia. Serialização é responsabilidade do domínio.
- MessageGroupId e MessageDeduplicationId são configurados para suportar
  FIFO queues no futuro sem mudança de interface.
"""

from __future__ import annotations

import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from domain.events import (
    JobCreated,
    JobDeleted,
    ProfileIndexed,
    ProfileUpdated,
    serialize_event,
)
from domain.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


class SQSEventPublisher(EventPublisher):
    """
    Implementação concreta do EventPublisher usando boto3 + SQS.

    Aponta para LocalStack em desenvolvimento via SQS_ENDPOINT.
    Em produção, SQS_ENDPOINT não é definido e boto3 usa o endpoint
    padrão da AWS — sem nenhuma mudança de código.
    """

    def __init__(self) -> None:
        self._client = boto3.client(
            "sqs",
            endpoint_url=os.getenv("SQS_ENDPOINT"),  # None em produção → AWS real
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )
        # URLs das filas — resolvidas em runtime para suportar múltiplos ambientes
        self._queue_jobs_url    = self._resolve_queue_url("fila-vagas")
        self._queue_profile_url = self._resolve_queue_url("fila-perfil")

    def _resolve_queue_url(self, queue_name: str) -> str:
        """
        Resolve a URL da fila SQS pelo nome.
        Chamado uma vez na inicialização — não a cada publicação.
        Lança exceção na inicialização se a fila não existir,
        evitando falhas silenciosas em runtime.
        """
        try:
            response = self._client.get_queue_url(QueueName=queue_name)
            url = response["QueueUrl"]
            logger.info("Fila SQS resolvida: %s → %s", queue_name, url)
            return url
        except ClientError as e:
            raise RuntimeError(
                f"Não foi possível resolver a URL da fila '{queue_name}'. "
                f"Verifique se o LocalStack está rodando e as filas foram criadas. "
                f"Erro: {e}"
            ) from e

    def _publish(self, queue_url: str, event_dict: dict) -> None:
        """
        Método interno de publicação — envolve o payload em MessageBody
        e envia para a fila SQS.

        Loga o event_id para rastreabilidade — permite correlacionar
        a publicação com o consumo no worker via logs do CloudWatch/Datadog.
        """
        message_body = json.dumps(event_dict)

        try:
            response = self._client.send_message(
                QueueUrl=queue_url,
                MessageBody=message_body,
            )
            logger.info(
                "Evento publicado | type=%s event_id=%s MessageId=%s",
                event_dict.get("type"),
                event_dict.get("event_id"),
                response.get("MessageId"),
            )
        except ClientError as e:
            logger.error(
                "Falha ao publicar evento | type=%s event_id=%s erro=%s",
                event_dict.get("type"),
                event_dict.get("event_id"),
                str(e),
            )
            raise

    # ── Catalog Context ───────────────────────────────────────────────────────

    async def publish_job_created(self, event: JobCreated) -> None:
        """
        Publica JobCreated na fila fila-vagas.
        O worker-vagas consome e inicia o processo de indexação.
        """
        self._publish(self._queue_jobs_url, serialize_event(event))

    async def publish_job_deleted(self, event: JobDeleted) -> None:
        """
        Publica JobDeleted na fila fila-vagas.
        O worker-vagas consome e remove os chunks do PGVector.
        """
        self._publish(self._queue_jobs_url, serialize_event(event))

    # ── Profile Context ───────────────────────────────────────────────────────

    async def publish_profile_updated(self, event: ProfileUpdated) -> None:
        """
        Publica ProfileUpdated na fila fila-perfil.
        O worker-perfil consome e executa o fluxo always fresh de reindexação.
        """
        self._publish(self._queue_profile_url, serialize_event(event))

    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        """
        Publica ProfileIndexed na fila fila-perfil.
        O api-gateway consome para atualizar o status do Profile para INDEXED.
        """
        self._publish(self._queue_profile_url, serialize_event(event))