"""

Ponto de entrada do worker_jobs otimizado para AWS ECS Fargate.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src.application.delete_job_chunks import DeleteJobChunksUseCase
from src.application.process_job import ProcessJobUseCase
from src.infrastructure.embeddings.embedding_factory import create_embedding_adapter
from src.infrastructure.repositories.sqlalchemy.database import get_session_factory
from src.infrastructure.repositories.sqlalchemy.pgvector_job_chunk_repository import (
    PGVectorJobChunkRepository,
)
from src.infrastructure.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.sqs.sqs_publisher import SQSPublisher

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# Arquivo monitorado pelo HEALTHCHECK do Docker/ECS
HEALTHCHECK_FILE = Path("/tmp/healthy")


def touch_heartbeat() -> None:
    """Atualiza o timestamp do arquivo de heartbeat para o Healthcheck do Docker."""
    try:
        HEALTHCHECK_FILE.touch(exist_ok=True)
    except Exception as exc:
        logger.warning("Falha ao atualizar arquivo de heartbeat: %s", exc)


async def run() -> None:
    """
    Inicializa dependências e executa o consumer SQS com suporte a Graceful Shutdown.
    """
    environment = os.getenv("ENVIRONMENT", "dev")
    logger.info("worker_jobs iniciando | ambiente=%s", environment)

    # 1. Cria o heartbeat inicial no startup
    touch_heartbeat()

    # ── Dependências Globais & Connection Pools ────────────────────────────────
    session_factory = get_session_factory()
    sqs_endpoint = os.getenv("SQS_ENDPOINT")
    queue_api_gateway_url = os.getenv("QUEUE_APIGATEWAY_URL", "queue-gateway")
    queue_jobs_url = os.getenv("QUEUE_JOBS_URL", "queue-jobs")

    logger.info("Fila Inbound (Jobs): %s", queue_jobs_url)
    logger.info("Fila Outbound (Gateway): %s", queue_api_gateway_url)

    embedding_adapter = create_embedding_adapter()

    # Reutilização do Publisher de SQS para reuso de conexões HTTP
    publisher = SQSPublisher(
        sqs_endpoint=sqs_endpoint, queue_url=queue_api_gateway_url
    )

    # ── Signal Handling para Graceful Shutdown no ECS ─────────────────────────
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    current_poll_task: asyncio.Task | None = None

    def _shutdown(sig: signal.Signals) -> None:
        logger.info("Sinal %s recebido — iniciando graceful shutdown...", sig.name)
        stop.set()
        # Cancela o poll que estiver aguardando na fila SQS
        if current_poll_task and not current_poll_task.done():
            current_poll_task.cancel()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _shutdown, sig)

    # ── Loop Principal de Processamento ───────────────────────────────────────
    while not stop.is_set():
        async with session_factory() as session:
            chunk_repository = PGVectorJobChunkRepository(session)

            process_use_case = ProcessJobUseCase(
                job_chunk_repository=chunk_repository,
                embedding_port=embedding_adapter,
                event_publisher=publisher,
            )
            delete_use_case = DeleteJobChunksUseCase(
                job_chunk_repository=chunk_repository,
                event_publisher=publisher,
            )

            consumer = SQSConsumer(
                process_job_use_case=process_use_case,
                delete_job_chunks_use_case=delete_use_case,
                queue_url=queue_jobs_url,
                sqs_endpoint=sqs_endpoint,
            )

            try:
                # Executa o poll registrando a task corrente para cancelamento gracioso
                current_poll_task = asyncio.create_task(consumer._poll())
                await asyncio.wait_for(asyncio.shield(current_poll_task), timeout=25.0)
            except asyncio.TimeoutError:
                # Normal quando não há mensagens na fila durante o timeout
                pass
            except asyncio.CancelledError:
                logger.info("Polling cancelado para encerramento do worker.")
                break
            except Exception as exc:
                logger.error("Erro não tratado durante o poll: %s", exc, exc_info=True)
            finally:
                # Garante atualização do heartbeat a cada iteração do loop
                touch_heartbeat()

    logger.info("worker_jobs encerrado com sucesso.")


def main() -> None:
    try:
        asyncio.run(run())
    finally:
        # Remove o arquivo de heartbeat ao desligar para evitar falsos saudáveis
        if HEALTHCHECK_FILE.exists():
            HEALTHCHECK_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()