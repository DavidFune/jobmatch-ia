"""
Aqui está centralizadas todas excessões relacionadas ao 
domínio Chunk
"""

class JobChunkError(Exception):
    """Base para todas as exceções do domínio de JobChunk."""


class InvalidJobChunkIdError(JobChunkError):
    """Levantada quando um JobChunkId é construído com valor inválido."""


class EmptyChunkContentError(JobChunkError):
    """Levantada quando o conteúdo do chunk é vazio."""