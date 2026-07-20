"""
Adapter de saída — publicação de eventos SQS pelo worker_profile.

Definição:
- Publica apenas ProfileIndexed — evento de conclusão de indexação.
- O api-gateway consome ProfileIndexed e atualiza o status do Profile.
"""

from __future__ import annotations

import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from src.domain.events import ProfileIndexed, serialize_profile_indexed
from src.domain.ports.event_publisher import EventPublisher

logger = logging.getLogger(__name__)


class SQSEventPublisher(EventPublisher):
    """
    Implementação concreta do EventPublisher usando boto3 + SQS.
    Publica ProfileIndexed na fila queue-profile.
    """

    def __init__(
        self,
        sqs_endpoint: str | None = None,
        queue_name:   str | None = None,
    ) -> None:
        endpoint = sqs_endpoint or os.getenv("SQS_ENDPOINT")

        self._client = boto3.client(
            "sqs",
            endpoint_url=endpoint,
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

        name = queue_name or os.getenv("QUEUE_NAME", "queue-profile")
        self._queue_url = self._resolve_queue_url(name)

    def _resolve_queue_url(self, queue_name: str) -> str:
        try:
            response = self._client.get_queue_url(QueueName=queue_name)
            url = response["QueueUrl"]
            logger.info("Fila SQS resolvida: %s → %s", queue_name, url)
            return url
        except ClientError as e:
            raise RuntimeError(
                f"Não foi possível resolver a URL da fila '{queue_name}': {e}"
            ) from e

    async def publish_profile_indexed(self, event: ProfileIndexed) -> None:
        """
        Publica ProfileIndexed na fila queue-profile.
        O api-gateway consome e atualiza status do Profile para INDEXED.
        """
        event_dict = serialize_profile_indexed(event)
        try:
            response = self._client.send_message(
                QueueUrl=self._queue_url,
                MessageBody=json.dumps(event_dict),
            )
            logger.info(
                "ProfileIndexed publicado | profile_id=%s MessageId=%s",
                event.profile_id, response.get("MessageId"),
            )
        except ClientError as e:
            logger.error("Falha ao publicar ProfileIndexed: %s", e)
            raise