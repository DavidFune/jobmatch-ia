"""
Consumer SQS — ponto de entrada do worker_profile.

Consome: ProfileUpdated (api-gateway publica)
Delega:  ProcessProfileUseCase

Ciclo de vida da mensagem:
- Sucesso            → delete_message
- UnknownEventError  → delete_message (evento não reconhecido — não reprocessar)
- Qualquer outra     → NÃO deleta → visibility timeout → retry → DLQ
"""

from __future__ import annotations

import asyncio
import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from src.application.process_profile import ProcessProfileUseCase
from src.application.delete_profile_chunks import DeleteProfileChunksUseCase
from src.domain.events import (
    ProfileUpdated,
    ProfileDeleted,
    UnknownEventError,
    deserialize_event
)

logger = logging.getLogger(__name__)


class SQSConsumer:

    def __init__(
        self,
        process_use_case:      ProcessProfileUseCase,
        delete_chunks_use_case: DeleteProfileChunksUseCase,
        queue_url:             str,
        sqs_endpoint:          str | None = None,
        stop_event:            asyncio.Event | None = None,
    ) -> None:
        self._process_use_case       = process_use_case
        self._delete_chunks_use_case = delete_chunks_use_case
        self._queue_url              = queue_url
        self._stop_event             = stop_event

        self._client = boto3.client(
            "sqs",
            endpoint_url=sqs_endpoint or os.getenv("SQS_ENDPOINT"),
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

    async def _poll(self) -> None:
        """Busca e processa mensagens da fila com long polling."""
        if self._stop_event and self._stop_event.is_set():
            return

        try:
            response = self._client.receive_message(
                QueueUrl=self._queue_url,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=5,
                AttributeNames=["ApproximateReceiveCount"],
            )
        except ClientError as e:
            logger.error("Erro ao buscar mensagens do SQS: %s", e)
            return

        for message in response.get("Messages", []):
            await self._handle(message)

    async def _handle(self, message: dict) -> None:
        receipt_handle = message["ReceiptHandle"]
        receive_count  = int(
            message.get("Attributes", {}).get("ApproximateReceiveCount", 1)
        )

        try:
            body  = json.loads(message["Body"])
            event = deserialize_event(body)

            logger.info(
                "Mensagem recebida | type=%s event_id=%s attempt=%d",
                body.get("type"), body.get("event_id"), receive_count,
            )

            if isinstance(event, ProfileUpdated):
                await self._process_use_case.execute(
                    profile_id=event.profile_id,
                    profile_text=event.profile_text,
                )

            elif isinstance(event, ProfileDeleted):
                # Remove todos os chunks do PGVector — evita órfãos
                await self._delete_chunks_use_case.execute(
                    profile_id=event.profile_id,
                )

            self._delete_message(receipt_handle)

        except UnknownEventError as e:
            logger.warning("Evento desconhecido, descartando: %s", e)
            self._delete_message(receipt_handle)

        except Exception as e:
            logger.error(
                "Falha ao processar mensagem | attempt=%d erro=%s",
                receive_count, e,
            )
            # Não deleta — SQS faz retry via visibility timeout

    def _delete_message(self, receipt_handle: str) -> None:
        try:
            self._client.delete_message(
                QueueUrl=self._queue_url,
                ReceiptHandle=receipt_handle,
            )
        except ClientError as e:
            logger.error("Erro ao deletar mensagem do SQS: %s", e)