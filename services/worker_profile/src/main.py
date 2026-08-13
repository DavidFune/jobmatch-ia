"""
Ponto de entrada do worker_profile otimizado para AWS ECS Fargate.

Responsabilidades:
- Manter o heartbeat (/tmp/healthy) ativo para o Docker Healthcheck
- Gerenciar o ciclo de vida da sessão SQLAlchemy por iteração
- Capturar sinais de shutdown (SIGTERM/SIGINT) para liberação graciosa
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src.application.delete_profile_chunks import DeleteProfileChunksUseCase
from src.application.process_profile import ProcessProfileUseCase
from src.infrastructure.embeddings.embedding_factory import create_embedding_adapter
from src.infrastructure.repositories.sqlalchemy.database import get_session_factory
from src.infrastructure.repositories.sqlalchemy.pgvector_profile_chunk_repository import (
    PGVectorProfileChunkRepository,
)
from src.infrastructure.repositories.sqs.sqs_consumer import SQSConsumer
from src.infrastructure.repositories.sqs.sqs_event_publisher import SQSEventPublisher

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
    logger.info("worker_profile iniciando | ambiente=%s", environment)

    # 1. Heartbeat inicial no startup do container
    touch_heartbeat()

    # ── Session factory & Adapters de Vida Longa (Singletons) ──────────────────
    session_factory = get_session_factory()
    embedding_adapter = create_embedding_adapter()

    # ── Configurações de SQS ──────────────────────────────────────────────────
    sqs_endpoint = os.getenv("SQS_ENDPOINT")
    queue_profile_url = os.getenv("QUEUE_PROFILE_URL")
    queue_gateway_url = os.getenv("QUEUE_APIGATEWAY_URL")

    logger.info("Filas SQS: profile=%s api-gateway=%s", queue_profile_url, queue_gateway_url)

    # Instanciado fora do loop para reaproveitar o Connection Pool HTTP do boto3
    event_publisher = SQSEventPublisher(
        sqs_endpoint=sqs_endpoint,
        queue_url=queue_gateway_url,
    )

    # ── Signal Handling para Graceful Shutdown no ECS ─────────────────────────
    loop = asyncio.get_running_loop()
    stop = asyncio.Event()
    current_poll_task: asyncio.Task | None = None

    def _shutdown(sig: signal.Signals) -> None:
        logger.info("Sinal %s recebido — iniciando graceful shutdown...", sig.name)
        stop.set()
        # Cancela o poll que estiver bloqueado aguardando mensagens SQS
        if current_poll_task and not current_poll_task.done():
            current_poll_task.cancel()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _shutdown, sig)

    logger.info("worker_profile pronto para processar mensagens SQS.")

    # ── Loop Principal — contexto de sessão renovado por poll ─────────────────
    while not stop.is_set():
        async with session_factory() as session:
            chunk_repository = PGVectorProfileChunkRepository(session)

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
                queue_url=queue_profile_url,
                sqs_endpoint=sqs_endpoint,
                stop_event=stop,
            )

            try:
                current_poll_task = asyncio.create_task(consumer._poll())
                await asyncio.wait_for(asyncio.shield(current_poll_task), timeout=25.0)
            except asyncio.TimeoutError:
                # Normal quando não há mensagens na fila durante o timeout de 25s
                pass
            except asyncio.CancelledError:
                logger.info("Polling cancelado para encerramento do worker_profile.")
                break
            except Exception as exc:
                logger.error("Erro não tratado no worker_profile: %s", exc, exc_info=True)
            finally:
                # Atualiza o arquivo de heartbeat a cada iteração do loop
                touch_heartbeat()

    logger.info("worker_profile encerrado com sucesso.")


def main() -> None:
    try:
        asyncio.run(run())
    finally:
        # Garante a remoção do arquivo no shutdown para evitar falsos positivos
        if HEALTHCHECK_FILE.exists():
            HEALTHCHECK_FILE.unlink(missing_ok=True)


if __name__ == "__main__":
    main()