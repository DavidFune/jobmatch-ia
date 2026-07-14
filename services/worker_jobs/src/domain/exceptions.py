"""
Aqui está centralizadas todas excessões relacionadas ao 
domínio Chunk
"""

class InvalidUUIDError(Exception):
    """Levantada quando um Id é construído com valor inválido."""

class JobChunkError(Exception):
    """Base para todas as exceções do domínio de JobChunk."""


class EmptyChunkContentError(JobChunkError):
    """Levantada quando o conteúdo do chunk é vazio."""