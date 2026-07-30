"""
services/worker_jobs/src/main.py

Ponto de entrada do worker_jobs.

Responsabilidades:
- Carregar variáveis de ambiente
- Inicializar dependências (sessão, repositórios, adapters, use cases)
- Instanciar e rodar o SQSConsumer em loop contínuo

O worker roda indefinidamente até receber SIGTERM/SIGINT.
O SQS garante que mensagens não processadas retornam à fila
via visibility timeout.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal

from dotenv import load_dotenv

load_dotenv()

from src.infrastructure.repositories.sqlalchemy.database import get_session_factory
from src.infrastructure.repositories.sqlalchemy.pgvector_job_chunk_repository import PGVectorJobChunkRepository
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.embeddings.openai_embedding_adapter import OpenAIEmbeddingAdapter
from src.application.process_job import ProcessJobUseCase
from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.infrastructure.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.sqs.sqs_publisher import SQSPublisher
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _resolve_queue_url(sqs_client, queue_name: str) -> str:
    """Resolve a URL da fila SQS pelo nome."""
    return sqs_client.get_queue_url(QueueName=queue_name)["QueueUrl"]


async def run() -> None:
    """
    Inicializa todas as dependências e roda o consumer em loop.
    """
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("worker_jobs iniciando | ambiente=%s", environment)

    # ── Sessão do banco ───────────────────────────────────────────────────────
    session_factory = get_session_factory()

    # ── Embedding adapter ─────────────────────────────────────────────────────
    # Dev:  Ollama (bge-m3:567m)
    # Prod: OpenAI
    if environment == "prod":
        embedding_adapter = OpenAIEmbeddingAdapter()
    else:
        embedding_adapter = OllamaEmbeddingAdapter()


    # ── Fila SQS ──────────────────────────────────────────────────────────────
    sqs_endpoint = os.getenv("SQS_ENDPOINT")
    queue_name   = os.getenv("QUEUE_NAME", "queue-jobs")

    import boto3
    sqs_client = boto3.client(
        "sqs",
        endpoint_url=sqs_endpoint,
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )
    queue_url = _resolve_queue_url(sqs_client, queue_name)
    logger.info("Fila SQS resolvida: %s", queue_url)

    # ── Consumer com sessão por poll ──────────────────────────────────────────
    # A sessão é criada por ciclo de poll para evitar transações longas
    # e garantir que cada mensagem tem sua própria unidade de trabalho.
    async def run_consumer() -> None:
        while True:
            async with session_factory() as session:
                chunk_repository = PGVectorJobChunkRepository(session)

                publisher = SQSPublisher(
                    sqs_endpoint=sqs_endpoint,   
                )

                process_use_case = ProcessJobUseCase(
                    job_chunk_repository=chunk_repository,
                    embedding_port=embedding_adapter,
                    event_publisher=publisher
                )
                delete_use_case = DeleteJobChunksUseCase(
                    job_chunk_repository=chunk_repository,
                    event_publisher=publisher
                )

                consumer = SQSConsumer(
                    process_job_use_case=process_use_case,
                    delete_job_chunks_use_case=delete_use_case,
                    queue_url=queue_url,
                    sqs_endpoint=sqs_endpoint,
                )

                await consumer._poll()

    # ── Graceful shutdown ─────────────────────────────────────────────────────
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()

    def _shutdown(sig):
        logger.info("Sinal %s recebido — encerrando worker_jobs...", sig.name)
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _shutdown, sig)

    logger.info("worker_jobs pronto | fila=%s", queue_name)

    # Roda o consumer até receber sinal de parada
    while not stop.is_set():
        await run_consumer()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()