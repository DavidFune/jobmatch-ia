"""
Exceções de domínio do worker_profile.
"""

from __future__ import annotations


class InvalidUUIDError(Exception):
    """Levantada quando um UUID é construído com valor inválido."""


class ProfileChunkError(Exception):
    """Base para todas as exceções do domínio de ProfileChunk."""


class EmptyChunkContentError(ProfileChunkError):
    """Levantada quando o conteúdo do chunk é vazio."""

class EmbeddingError(Exception):
    """Levantada quando a geração de embeddings falha."""

class UnknownEventError(Exception):
    """Evento não reconhecido por este worker."""