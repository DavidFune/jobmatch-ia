"""
Modelos do SQLAlchemy — ORM's para o PGVector.

Responsabilidade:
- Prover uma interface de comunicação com o PGVector para interagir com as tabelas
"""

from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy import Column, String, Text, DateTime

from src.infrastructure.repositories.sqlalchemy.database import Base

class ProfileChunkModel(Base):
    """ORM model da tabela profile_chunks."""
    __tablename__ = "profile_chunks"

    id         = Column(UUID(as_uuid=True), primary_key=True)
    profile_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    category   = Column(String(50), nullable=False)
    content    = Column(Text, nullable=False)
    embedding  = Column(Vector(1024) if Vector else Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
