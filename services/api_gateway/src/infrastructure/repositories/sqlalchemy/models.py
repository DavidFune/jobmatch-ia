from sqlalchemy import Column, DateTime, Integer, String, Text, Boolean
from sqlalchemy.dialects.postgresql import UUID

from src.infrastructure.repositories.sqlalchemy.database import Base


class UserModel(Base):
    __tablename__ = "users"

    id              = Column(UUID(as_uuid=True), primary_key=True)
    email           = Column(String(255), unique=True, nullable=False)
    email_verified  = Column(Boolean, nullable=False, default=False)
    password_hash   = Column(String(255), nullable=False)
    profile_id      = Column(UUID(as_uuid=True), nullable=True)
    session_id      = Column(UUID(as_uuid=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
class JobModel(Base):
    """
    ORM model da tabela jobs — pertence exclusivamente à infraestrutura.
    O domínio nunca importa esta classe.

    Mantém apenas dados relacionais — sem embedding, sem chunks.
    A coluna status usa String para compatibilidade com o Enum do domínio.
    """
    __tablename__ = "jobs"

    id            = Column(UUID(as_uuid=True), primary_key=True)
    user_id       = Column(UUID(as_uuid=True), nullable=True, index=True)
    company       = Column(String(255), nullable=False)
    title         = Column(String(255), nullable=False)
    original_text = Column(Text, nullable=False)
    status        = Column(String(50), nullable=False, default="queued")
    error_reason  = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)

class ProfileModel(Base):
    """
    ORM model da tabela profiles — pertence exclusivamente à infraestrutura.
    O domínio nunca importa esta classe.

    total_chunks é nullable — só tem valor após indexação bem-sucedida.
    current_text é armazenado para permitir reprocessamento sem resubmissão.
    """
    __tablename__ = "profiles"

    id            = Column(UUID(as_uuid=True), primary_key=True)
    user_id       = Column(UUID(as_uuid=True), nullable=True, index=True)
    current_text  = Column(Text, nullable=False)
    status        = Column(String(50), nullable=False, default="queued")
    total_chunks  = Column(Integer, nullable=True)
    error_reason  = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)
