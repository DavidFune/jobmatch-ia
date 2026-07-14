"""
Definição:
    Dicionário para identificação de poséveis palavras em um texto de de vaga
    o KEYWORDS serve para poupar o LLM na hora de gerar os chunks
    
    1. Tenta classificar por header/keyword
        → "responsabilidades", "requisitos", "diferenciais" e variações
        → chunk recebe o tipo do header mais próximo acima dele     

    2. Se o chunk não se encaixa em nenhum header conhecido
       → classifica como "requisito" por padrão (conservador)
       → ou manda pro LLM classificar (opcional, configurável)
"""

from src.domain.value_objects import ChunkType

_KEYWORDS: dict[ChunkType, list[str]] = {
    ChunkType.RESPONSIBILITY: [
        "responsabilidade",
        "responsabilidades",
        "o que você vai fazer",
        "o que voce vai fazer",
        "suas atividades",
        "principais atividades",
        "atribuições",
        "atribuicoes",
        "atividades",
    ],
    ChunkType.REQUIREMENT: [
        "requisito",
        "requisitos",
        "o que buscamos",
        "qualificações",
        "qualificacoes",
        "habilidades necessárias",
        "habilidades necessarias",
        "obrigatório",
        "obrigatorio",
        "experiência necessária",
        "experiencia necessaria",
        "o que esperamos",
        "requisitos e qualificações",
        "requisitos técnicos",
        "requisitos tecnicos",
    ],
    ChunkType.DIFFERENTIAL: [
        "diferencial",
        "diferenciais",
        "será um diferencial",
        "sera um diferencial",
        "nice to have",
        "desejável",
        "desejavel",
        "plus",
        "conhecimento desejado",
        "habilidades desejadas",
    ],
}


def detect_chunk_type(line: str) -> ChunkType | None:
    """
    Tenta identificar o ChunkType de uma linha que pode ser um header.
    Retorna None se a linha não corresponder a nenhum keyword conhecido.
    """
    normalized = line.lower().strip().rstrip(":").rstrip(".")

    for chunk_type, keywords in _KEYWORDS.items():
        for keyword in keywords:
            if keyword in normalized:
                return chunk_type

    return None