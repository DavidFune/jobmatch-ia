from __future__ import annotations
from abc import ABC, abstractmethod

class AggregateRoot(ABC):
    
    @abstractmethod
    def create(self) -> None:
        raise NotImplementedError()
    @abstractmethod
    def mark_as_indexed(self, total_chunks: int) -> None:
        raise NotImplementedError()
    @abstractmethod    
    def mark_as_error(self, reason: str) -> None:
        raise NotImplementedError()
    @abstractmethod    
    def is_ready_for_analysis(self) -> bool:
        raise NotImplementedError()
    @abstractmethod    
    def _validate_required(value: str, field_name: str) -> None:
        raise NotImplementedError()
