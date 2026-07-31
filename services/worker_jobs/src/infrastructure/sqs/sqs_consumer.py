"""
Consumer SQS — ponto de entrada do worker_jobs.

Responsabilidade:
- Consumir mensagens da fila queue-jobs em loop contínuo
- Deserializar o evento (JobCreated | JobDeleted)
- Delegar para o use case correto
- Gerenciar o ciclo de vida da mensagem SQS:
    - Sucesso → delete_message (remove da fila)
    - JobNotFoundError → delete_message (mensagem órfã, não reprocessar)
    - Qualquer outra exceção → NÃO deleta (visibility timeout → retry → DLQ)

Long polling:
- WaitTimeSeconds=20 reduz chamadas desnecessárias à API do SQS
- Mais eficiente e barato que polling curto em loop apertado
"""

from __future__ import annotations

import json
import logging
import os

import boto3
from botocore.exceptions import ClientError

from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.application.process_job import (
    JobNotFoundError,
    ProcessJobUseCase,
)
from src.domain.events import deserialize_event, JobCreated, JobDeleted
from src.domain.exceptions import OrphanJobError

logger = logging.getLogger(__name__)


class SQSConsumer:
    """
    Consumer SQS para a fila queue-jobs.

    Recebe os use cases via construtor — permite substituição
    por fakes nos testes sem precisar de SQS real rodando.
    """

    def __init__(
        self,
        process_job_use_case:       ProcessJobUseCase,
        delete_job_chunks_use_case: DeleteJobChunksUseCase,
        queue_url:                  str,
        sqs_endpoint:               str | None = None,
    ) -> None:
        self._process_use_case = process_job_use_case
        self._delete_use_case  = delete_job_chunks_use_case
        self._queue_url        = queue_url

        self._client = boto3.client(
            "sqs",
            endpoint_url=sqs_endpoint or os.getenv("SQS_ENDPOINT"),
            region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
            aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
            aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
        )

    async def run(self) -> None:
        """
        Loop principal de consumo — roda indefinidamente.
        Chamado pelo main.py na inicialização do worker.
        """
        logger.info("SQS Consumer iniciado | queue=%s", self._queue_url)

        while True:
            await self._poll()

    async def _poll(self) -> None:
        """
        Busca até 10 mensagens da fila com long polling de 20 segundos.
        Processa cada mensagem e decide se deleta ou deixa expirar.
        """
        try:
            response = self._client.receive_message(
                QueueUrl=self._queue_url,
                MaxNumberOfMessages=10,
                WaitTimeSeconds=20,   # long polling — reduz custo e latência
                AttributeNames=["ApproximateReceiveCount"],
            )
        except ClientError as e:
            logger.error("Erro ao buscar mensagens do SQS: %s", e)
            return

        messages = response.get("Messages", [])

        if not messages:
            return

        for message in messages:
            await self._handle(message)

    async def _handle(self, message: dict) -> None:
        """
        Processa uma mensagem SQS individual.

        Decide se deleta ou deixa expirar baseado no resultado:
        - Sucesso → deleta
        - JobNotFoundError → deleta (mensagem órfã)
        - Qualquer outra exceção → não deleta → SQS faz retry
        """
        receipt_handle   = message["ReceiptHandle"]
        receive_count    = int(
            message.get("Attributes", {}).get("ApproximateReceiveCount", 1)
        )

        try:
            body  = json.loads(message["Body"])
            event = deserialize_event(body)

            logger.info(
                "Mensagem recebida | type=%s event_id=%s attempt=%d",
                body.get("type"), body.get("event_id"), receive_count,
            )

            if isinstance(event, JobCreated):
                await self._process_use_case.execute(
                    job_id=event.job_id,
                    original_text=event.original_text,
                )

            elif isinstance(event, JobDeleted):
                """Remove todos os chunks associados à Job deletada."""
                await self._delete_use_case.execute(job_id=event.job_id)

            else:
                logger.warning(
                    "Tipo de evento não tratado por este consumer: %s",
                    type(event).__name__,
                )

            # Sucesso → remove da fila
            self._delete_message(receipt_handle)

        except JobNotFoundError as e:
            # Mensagem órfã — Job não existe no banco
            # Não tem sentido reprocessar — deleta e segue
            logger.warning("Job não encontrada, descartando mensagem: %s", e)
            self._delete_message(receipt_handle)
        
        except OrphanJobError as e:
            logger.warning("Job não existe no banco, descartando mensagem: %s", e)
            self._delete_message(receipt_handle)

        except Exception as e:
            # Falha real (Ollama fora, banco indisponível, etc)
            # NÃO deleta — visibility timeout expira e SQS reapresenta
            # Após maxReceiveCount tentativas → DLQ
            logger.error(
                "Falha ao processar mensagem | attempt=%d erro=%s",
                receive_count, e,
            )

    def _delete_message(self, receipt_handle: str) -> None:
        """Remove a mensagem da fila após processamento bem-sucedido."""
        try:
            self._client.delete_message(
                QueueUrl=self._queue_url,
                ReceiptHandle=receipt_handle,
            )
        except ClientError as e:
            # Log mas não propaga — a mensagem vai reaparecer após visibility timeout
            # mas isso é menos grave que deixar de processar outras mensagens
            logger.error("Erro ao deletar mensagem do SQS: %s", e)