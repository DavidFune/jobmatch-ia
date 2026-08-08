"""
Adapter de saída — implementação concreta do EventPublisher usando AWS SQS.

Em desenvolvimento: aponta para LocalStack via SQS_ENDPOINT
Em testes:         aponta para LocalStack de teste via parâmetro no construtor
Em produção:       SQS_ENDPOINT ausente → boto3 usa endpoint real da AWS
"""

from __future__ import annotations

import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from src.domain.events import (
    JobCreated,
    JobDeleted,
    ProfileUpdated,
    ProfileDeleted,
    serialize_event,
)
from src.domain.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


class SQSEventPublisher(EventPublisher):
    """
    Implementação concreta do EventPublisher usando boto3 + SQS.

    Aceita parâmetros explícitos no construtor para permitir
    injeção do endpoint e nomes de fila nos testes de integração.
    Se não fornecidos, lê das variáveis de ambiente.
    """
    def __init__(
        self,
        sqs_endpoint: str | None = None,
        queue_jobs_url: str | None = None,
        queue_profile_url: str | None = None,
    ) -> None:
        endpoint = sqs_endpoint or os.getenv("SQS_ENDPOINT")
        self._queue_jobs_url = queue_jobs_url
        self._queue_profile_url = queue_profile_url

        self._client = boto3.client(
            "sqs",
            endpoint_url=endpoint,  # None em produção → endpoint real da AWS
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

    def _publish(self, queue_url: str, event_dict: dict) -> None:
        try:
            response = self._client.send_message(
                QueueUrl=queue_url,
                MessageBody=json.dumps(event_dict),
            )
            logger.info(
                "Evento publicado | type=%s event_id=%s MessageId=%s",
                event_dict.get("type"),
                event_dict.get("event_id"),
                response.get("MessageId"),
            )
        except ClientError as e:
            logger.error(
                "Falha ao publicar evento | type=%s erro=%s",
                event_dict.get("type"),
                str(e),
            )
            raise

    # ── Catalog Context ───────────────────────────────────────────────────────
    async def publish_job_created(self, event: JobCreated) -> None:
        serialize_job = serialize_event(event)

        logger.info(f"URL{self._queue_jobs_url} \n Evento: {event} serialize_job: {serialize_job}")

        self._publish(self._queue_jobs_url, serialize_job)

    async def publish_job_deleted(self, event: JobDeleted) -> None:
        self._publish(self._queue_jobs_url, serialize_event(event))

    # ── Profile Context ───────────────────────────────────────────────────────

    async def publish_profile_updated(self, event: ProfileUpdated) -> None:
        """Substituição completa do perfil — always fresh total."""
        self._publish(self._queue_profile_url, serialize_event(event))

    async def publish_profile_deleted(self, event: ProfileDeleted) -> None:
        """Deleção do perfil — worker_profile limpa PGVector."""
        self._publish(self._queue_profile_url, serialize_event(event))