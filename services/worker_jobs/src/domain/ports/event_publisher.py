from abc import ABC, abstractmethod

from src.domain.events import JobIndexed

class EventPublisher(ABC):
    @abstractmethod
    async def publish_job_indexed(self, event: JobIndexed) -> None: ...