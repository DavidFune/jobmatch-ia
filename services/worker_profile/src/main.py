"""
Ponto de entrada do worker_profile.

Responsabilidades:
- Carregar variáveis de ambiente
- Inicializar dependências (sessão PGVector, embedding adapter, publisher, use case)
- Instanciar e rodar o SQSConsumer em loop contínuo

Diferença do worker_jobs:
- Stateless — sem acesso à tabela de entidades (profiles)
- Publica ProfileIndexed após cada indexação bem-sucedida
- Sessão usada apenas para profile_chunks (PGVector)
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal

from dotenv import load_dotenv

load_dotenv()

from src.infrastructure.repositories.sqlalchemy.database import get_session_factory
from src.infrastructure.repositories.sqlalchemy.pgvector_profile_chunk_repository import PGVectorProfileChunkRepository
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher
from src.application.process_profile import ProcessProfileUseCase
from src.application.delete_profile_chunks import DeleteProfileChunksUseCase
from src.infrastructure.repositories.sqs.sqs_consumer import SQSConsumer

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def run() -> None:
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("worker_profile iniciando | ambiente=%s", environment)

    # ── Session factory ───────────────────────────────────────────────────────
    session_factory = get_session_factory()

    # ── Embedding adapter ─────────────────────────────────────────────────────
    # Dev:  Ollama (bge-m3:567m)
    # Prod: descomenta OpenAIEmbeddingAdapter
    embedding_adapter = OllamaEmbeddingAdapter()
    # from infrastructure.embeddings.openai_embedding_adapter import OpenAIEmbeddingAdapter
    # embedding_adapter = OpenAIEmbeddingAdapter()

    # ── SQS ───────────────────────────────────────────────────────────────────
    import boto3
    sqs_endpoint = os.getenv("SQS_ENDPOINT")
    queue_name   = os.getenv("QUEUE_NAME", "fila-perfil")

    sqs_client = boto3.client(
        "sqs",
        endpoint_url=sqs_endpoint,
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )
    queue_url = sqs_client.get_queue_url(QueueName=queue_name)["QueueUrl"]
    logger.info("Fila SQS resolvida: %s", queue_url)

    # ── Graceful shutdown ─────────────────────────────────────────────────────
    loop      = asyncio.get_running_loop()
    stop      = asyncio.Event()

    def _shutdown(sig):
        logger.info("Sinal %s recebido — encerrando worker_profile...", sig.name)
        stop.set()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _shutdown, sig)

    logger.info("worker_profile pronto | fila=%s", queue_name)

    # ── Loop principal — sessão por ciclo de poll ─────────────────────────────
    while not stop.is_set():
        async with session_factory() as session:
            chunk_repository = PGVectorProfileChunkRepository(session)
            event_publisher  = SQSEventPublisher(
                sqs_endpoint=sqs_endpoint,
                queue_name=queue_name,
            )
            process_use_case = ProcessProfileUseCase(
                profile_chunk_repository=chunk_repository,
                embedding_port=embedding_adapter,
                event_publisher=event_publisher,
            )

            delete_chunks_use_case = DeleteProfileChunksUseCase(
                profile_chunk_repository=chunk_repository,
            )

            consumer = SQSConsumer(
                process_use_case=process_use_case,
                delete_chunks_use_case=delete_chunks_use_case,
                queue_url=queue_url,
                sqs_endpoint=sqs_endpoint,
                stop_event=stop,
            )

            try:
                await asyncio.wait_for(consumer._poll(), timeout=25.0)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                break


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()