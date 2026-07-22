
from sqlalchemy import Column, String, Text, DateTime
from sqlalchemy.dialects.postgresql import UUID
from pgvector.sqlalchemy import Vector

from src.infrastructure.repositories.sqlalchemy.database import Base
    
class JobChunkModel(Base):
    """
    ORM model da tabela job_chunks — pertence exclusivamente à infraestrutura.
    """
    __tablename__ = "job_chunks"

    id         = Column(UUID(as_uuid=True), primary_key=True)
    job_id     = Column(UUID(as_uuid=True), nullable=False, index=True)
    chunk_type = Column(String(50), nullable=False)
    content    = Column(Text, nullable=False)
    embedding  = Column(Vector(1024) if Vector else Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)