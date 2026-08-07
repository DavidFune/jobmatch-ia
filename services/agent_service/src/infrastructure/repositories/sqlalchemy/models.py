"""
ORM Models do agent_service — tabelas analyses e chat_sessions.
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

    job_id e profile_id sem FK CASCADE — Analysis tem ciclo de vida independente.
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
    updated_at     = Column(DateTime(timezone=True), nullable=False)


class ChatSessionModel(Base):
    """
    ORM model da tabela chat_sessions.

    Persiste o AgentState entre mensagens do usuário.

    profile_id é a chave da sessão (UNIQUE) — uma sessão por usuário.
    Sessão identificada pelo profile_id extraído do JWT via user_id.

    Campos:
        profile_id:    FK para profiles (UNIQUE) — chave da sessão
        job_ids:       vagas cadastradas nesta sessão (JSONB)
        last_analysis: última análise — permite follow-up (JSONB)
        messages:      histórico completo da conversa [{role, content}] (JSONB)

    Sem FK explícita para profiles — referência por valor.
    Sessão sobrevive à deleção do perfil (histórico preservado para auditoria).
    user_id não é persistido — vem do JWT a cada request.
    """
    __tablename__ = "chat_sessions"

    id            = Column(UUID(as_uuid=True), primary_key=True)
    profile_id    = Column(UUID(as_uuid=True), unique=True, nullable=False, index=True)
    job_ids       = Column(JSON, nullable=False, default=list)
    last_analysis = Column(JSON, nullable=True)
    messages      = Column(JSON, nullable=False, default=list)
    created_at    = Column(DateTime(timezone=True), nullable=False)
    updated_at    = Column(DateTime(timezone=True), nullable=False)

class ProfileModel(Base):
    """
    ORM model read-only da tabela profiles.
    Usado exclusivamente pelo auth_middleware para resolver
    user_id → profile_id via JWT.
    """
    __tablename__ = "profiles"
 
    id      = Column(UUID(as_uuid=True), primary_key=True)
    user_id = Column(UUID(as_uuid=True), nullable=True)