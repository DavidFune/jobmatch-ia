import os
import logging

from src.domain.ports.embedding_port import EmbeddingPort
from src.infrastructure.embeddings.openai_embedding_adapter import OpenAIEmbeddingAdapter

logger = logging.getLogger(__name__)

try:
    from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
    _OLLAMA_AVAILABLE = True
except ImportError:
    _OLLAMA_AVAILABLE = False


def create_embedding_adapter() -> EmbeddingPort:
    """
    Retorna o adapter correto baseado no ambiente.
    Dev → Ollama | Prod → OpenAI
    """
    environment = os.getenv("ENVIRONMENT", "dev")

    if environment == "prod":
        logger.info("OpenAI Embedding Carregado")
        return OpenAIEmbeddingAdapter()

    if not _OLLAMA_AVAILABLE:
        logger.warning(
            "Ollama não disponível — usando OpenAI como fallback. "
            "Instale langchain-ollama para usar Ollama em dev."
        )
        return OpenAIEmbeddingAdapter()

    logger.info("Ollama Embedding Carregado")
    return OllamaEmbeddingAdapter()