# infrastructure/embeddings/embedding_factory.py

import os
from domain.ports.embedding_port import EmbeddingPort
from src.infrastructure.embeddings.ollama_embedding_adapter import OllamaEmbeddingAdapter
from src.infrastructure.embeddings.openai_embedding_adapter import OpenAIEmbeddingAdapter


def create_embedding_adapter() -> EmbeddingPort:
    """
    Retorna o adapter correto baseado no ambiente.
    Dev → Ollama | Prod → OpenAI
    """
    environment = os.getenv("ENVIRONMENT", "dev")

    if environment == "prod":
        # Descomenta quando OpenAIEmbeddingAdapter for ativado
        return OpenAIEmbeddingAdapter()

    return OllamaEmbeddingAdapter()