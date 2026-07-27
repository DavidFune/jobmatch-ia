"""
ORM Models do agent_service — tabela analyses.
"""

from __future__ import annotations

from sqlalchemy import Column, Float, DateTime, String, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class AnalysisModel(Base):
    """
    ORM model da tabela analyses.

    job_id não tem FK CASCADE — Analysis tem ciclo de vida independente.
    gaps e details armazenados como JSONB para flexibilidade.
    """
    __tablename__ = "analyses"

    id             = Column(UUID(as_uuid=True), primary_key=True)
    job_id         = Column(UUID(as_uuid=True), nullable=False, index=True)
    profile_id     = Column(UUID(as_uuid=True), nullable=False, index=True)
    score          = Column(Float, nullable=False)
    recommendation = Column(String(50), nullable=False)
    gaps           = Column(JSON, nullable=False, default=list)
    details        = Column(JSON, nullable=False, default=dict)
    created_at     = Column(DateTime(timezone=True), nullable=False)
