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


class ChatSessionModel(Base):
    """
    ORM model da tabela chat_sessions.
 
    Persiste o AgentState entre mensagens do usuário.
 
    Campos:
        session_id:    identificador único da sessão — gerado pelo Gradio
        profile_id:    UUID do perfil atual — None se não cadastrado
        job_ids:       lista de UUIDs das vagas cadastradas nesta sessão (JSONB)
        last_analysis: última análise realizada — permite follow-up (JSONB)
        messages:      histórico completo da conversa [{role, content}] (JSONB)
 
    Sem FK para profiles ou jobs:
        - profile_id e job_ids são referências por valor
        - Sessão sobrevive à deleção do perfil/vaga
        - Histórico da conversa preservado para auditoria
    """
    __tablename__ = "chat_sessions"
 
    id            = Column(UUID(as_uuid=True), primary_key=True)
    session_id    = Column(String(255), unique=True, nullable=False, index=True)
    profile_id    = Column(UUID(as_uuid=True), nullable=True)
    job_ids       = Column(JSON, nullable=False, default=list)
    last_analysis = Column(JSON, nullable=True)
    messages      = Column(JSON, nullable=False, default=list)
    created_at    = Column(DateTime(timezone=True), nullable=False)
    updated_at    = Column(DateTime(timezone=True), nullable=False)