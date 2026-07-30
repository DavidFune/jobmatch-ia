"""
Worker app — consumindo filas queue-jobs.

Lifespan:
- Startup: inicia consumer SQS em background para receber
  eventos dos workers (JobIndexed, ProfileIndexed, JobChunksDeleted)
- Shutdown: sinaliza parada e cancela a task do consumer
"""
import asyncio
import logging
import os
import boto3

from src.infrastructure.repositories.sqlalchemy.database import get_session_factory
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_job_repository import SQLAlchemyJobRepository
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_profile_repository import SQLAlchemyProfileRepository
from src.infrastructure.repositories.sqs.sqs_consumer import SQSConsumer
from src.application.mark_job_indexed import MarkJobIndexedUseCase
from src.application.mark_job_error import MarkJobErrorUseCase
from src.application.mark_profile_indexed import MarkProfileIndexedUseCase

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

async def run_event_consumer(stop: asyncio.Event) -> None:
    """
    Loop do consumer SQS em background.
 
    O SQSConsumer cria e gerencia o client boto3 internamente.
    Aqui só precisamos das URLs das filas e da session factory.
    Sessão criada por ciclo de poll — mesmo padrão dos workers.
    """
    sqs_endpoint      = os.getenv("SQS_ENDPOINT")
 
    # Se as URLs não estão no env, resolve pelo nome da fila
    sqs_client = boto3.client(
        "sqs",
        endpoint_url=sqs_endpoint,
        region_name=os.getenv("AWS_DEFAULT_REGION", "us-east-1"),
        aws_access_key_id=os.getenv("AWS_ACCESS_KEY_ID"),
        aws_secret_access_key=os.getenv("AWS_SECRET_ACCESS_KEY"),
    )

    queue_jobs_url = sqs_client.get_queue_url(QueueName=os.getenv("QUEUE_JOBS"))["QueueUrl"]
    queue_profile_url = sqs_client.get_queue_url(QueueName=os.getenv("QUEUE_PROFILE"))["QueueUrl"]

    logger.info("Fila SQS resolvida: %s", queue_jobs_url)
    logger.info("Fila SQS resolvida: %s", queue_profile_url)

 
    logger.info(
        "Event consumer iniciado | jobs=%s profile=%s",
        queue_jobs_url, queue_profile_url,
    )
 
    session_factory = get_session_factory()
 
    while not stop.is_set():
        async with session_factory() as session:
            consumer = SQSConsumer(
                mark_job_indexed=MarkJobIndexedUseCase(SQLAlchemyJobRepository(session)),
                mark_job_error=MarkJobErrorUseCase(SQLAlchemyJobRepository(session)),
                mark_profile_indexed=MarkProfileIndexedUseCase(SQLAlchemyProfileRepository(session)),
                queue_jobs_url=queue_jobs_url,
                queue_profile_url=queue_profile_url,
                sqs_endpoint=sqs_endpoint,
                stop_event=stop,
            )
 
            try:
                await asyncio.wait_for(consumer.poll(), timeout=15.0)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Erro no event consumer: %s", e)
 
def main() -> None:
    asyncio.run(run_event_consumer())


if __name__ == "__main__":
    main()