from abc import ABC, abstractmethod

from src.domain.events import JobIndexed, JobChunksDeleted

class EventPublisher(ABC):
    @abstractmethod
    async def publish_job_indexed(self, event: JobIndexed) -> None: ...

    @abstractmethod
    async def publish_job_chunks_deleted(self, event: JobChunksDeleted) -> None: ...