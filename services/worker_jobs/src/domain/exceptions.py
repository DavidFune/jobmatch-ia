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

class EmbeddingError(Exception):
    """
    Levantada quando a geração de embeddings falha.
    Capturada pelo use case para marcar a Job como error
    e relançada para acionar o retry via visibility timeout do SQS.
    """

class UnknownEventError(Exception):
    """Levantada quando o tipo do evento não é reconhecido por este worker."""

class OrphanJobError(Exception):
    """
    Levantada quando se tenta persistir chunks de uma Job
    que não existe no banco — FK violation.
    A mensagem SQS deve ser descartada sem retry.
    """