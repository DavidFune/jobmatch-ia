"""
Consumer SQS interno do api-gateway.

Consome eventos de conclusão publicados pelos workers e
delega para os use cases de atualização de status.

Filas consumidas:
    queue-jobs  → JobIndexed, JobChunksDeleted
    queu-profile → ProfileIndexed

Roda em background via asyncio.Task no lifespan do FastAPI.
Sessão criada por ciclo de poll — mesmo padrão dos workers.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from src.domain.events import (
    JobIndexed,
    JobChunksDeleted,
    ProfileIndexed,
    UnknownEventError,
    deserialize_event,
)
from src.application.mark_job_indexed import MarkJobIndexedUseCase
from src.application.mark_job_error import MarkJobErrorUseCase
from src.application.mark_profile_indexed import MarkProfileIndexedUseCase

logger = logging.getLogger(__name__)


class SQSConsumer:
    """
    Consumer SQS interno do api-gateway.

    Recebe os use cases via construtor — sessão injetada externamente
    pelo loop do main.py, garantindo sessão por ciclo de poll.
    """

    def __init__(
        self,
        mark_job_indexed:    MarkJobIndexedUseCase,
        mark_job_error:      MarkJobErrorUseCase,
        mark_profile_indexed: MarkProfileIndexedUseCase,
        queue_jobs_url:      str,
        queue_profile_url:   str,
        sqs_endpoint:        str | None = None,
        stop_event:          asyncio.Event | None = None,
    ) -> None:
        self._mark_job_indexed     = mark_job_indexed
        self._mark_job_error       = mark_job_error
        self._mark_profile_indexed = mark_profile_indexed
        self._queue_jobs_url       = queue_jobs_url
        self._queue_profile_url    = queue_profile_url
        self._stop_event           = stop_event

        self._client = boto3.client(
            "sqs",
            endpoint_url=sqs_endpoint or os.getenv("SQS_ENDPOINT"),
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

    async def poll(self) -> None:
        """Busca mensagens das duas filas em sequência."""
        if self._stop_event and self._stop_event.is_set():
            return

        await self._poll_queue(self._queue_jobs_url)
        await self._poll_queue(self._queue_profile_url)

    async def _poll_queue(self, queue_url: str) -> None:
        try:
            response = self._client.receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=5,
                AttributeNames=["ApproximateReceiveCount"],
            )
        except ClientError as e:
            logger.error("Erro ao buscar mensagens do SQS | queue=%s erro=%s", queue_url, e)
            return

        for message in response.get("Messages", []):
            await self._handle(message, queue_url)

    async def _handle(self, message: dict, queue_url: str) -> None:
        receipt_handle = message["ReceiptHandle"]

        try:
            body  = json.loads(message["Body"])
            event = deserialize_event(body)

            logger.info(
                "Evento recebido | type=%s event_id=%s",
                body.get("type"), body.get("event_id"),
            )

            print('EVENT: ', event)
            if isinstance(event, JobIndexed):
                await self._mark_job_indexed.execute(
                    job_id=event.job_id,
                    total_chunks=event.total_chunks,
                )

            elif isinstance(event, JobChunksDeleted):
                # Auditoria — confirma remoção dos chunks
                logger.info("Chunks removidos confirmado | job_id=%s", event.job_id)

            elif isinstance(event, ProfileIndexed):
                await self._mark_profile_indexed.execute(
                    profile_id=event.profile_id,
                    total_chunks=event.total_chunks,
                )

            else:
                logger.debug(
                    "Evento ignorado por este consumer: %s", type(event).__name__
                )

            self._delete_message(queue_url, receipt_handle)

        except UnknownEventError as e:
            # Evento desconhecido — descarta sem retry
            logger.warning("Evento desconhecido descartado: %s", e)
            self._delete_message(queue_url, receipt_handle)

        except Exception as e:
            # Falha real — não deleta, SQS faz retry
            logger.error("Falha ao processar evento: %s", e)

    def _delete_message(self, queue_url: str, receipt_handle: str) -> None:
        try:
            self._client.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=receipt_handle,
            )
        except ClientError as e:
            logger.error("Erro ao deletar mensagem do SQS: %s", e)