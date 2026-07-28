"""
Exceções de domínio do agent_service.
"""

from __future__ import annotations


class InvalidUUIDError(Exception):
    """Levantada quando um UUID é construído com valor inválido."""

class AnalysisError(Exception):
    """Levantando quando uns dos requisito de Analysis não é cumprido"""
    pass

class InvalidScoreError(AnalysisError):
    """Levantada quando o score está fora do intervalo válido (0-100)."""

class JobNotIndexedError(Exception):
    """Levantado quando um Job não foi Indexado"""
class ProfileNotReadyError(Exception):
    """Levantado quando um Profile não foi lido corretamente"""