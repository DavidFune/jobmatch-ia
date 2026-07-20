"""
Definição:
    Dicionário para identificação de poséveis palavras em um texto de de perfil
    o KEYWORDS serve para poupar o LLM na hora de gerar os chunks

    1. Tenta classificar por contexto/keyword
        → experience, skill, achievement, education e variações
        → chunk recebe o tipo do contexto mais próximo acima dele     

    2. Se o chunk não se encaixa em nenhum contexto conhecido
       → classifica como "requisito" por padrão (conservador)
       → ou manda pro LLM classificar (opcional, configurável)
"""

from src.domain.value_objects import CategoryType
import re

_KEYWORDS: dict[CategoryType, list[str]] = {
    CategoryType.EXPERIENCE: [
        "experiência", "experiencia",
        "histórico profissional", "historico profissional",
        "trajetória", "trajetoria",
        "atuação", "atuacao",
        "cargo", "função", "funcao",
        "empresa", "emprego",
        "trabalhei", "atuei",
    ],
    CategoryType.SKILL: [
        "habilidade", "habilidades",
        "skill", "skills",
        "tecnologia", "tecnologias",
        "ferramentas", "stack",
        "linguagem", "linguagens",
        "framework", "frameworks",
        "conhecimento técnico", "conhecimento tecnico",
        "domínio", "dominio",
    ],
    CategoryType.ACHIEVEMENT: [
        "conquista", "conquistas",
        "resultado", "resultados",
        "impacto", "contribuição", "contribuicao",
        "realizei", "implementei", "desenvolvi",
        "reduzi", "aumentei", "melhorei",
        "liderança", "lideranca",
    ],
    CategoryType.EDUCATION: [
        "formação", "formacao",
        "educação", "educacao",
        "graduação", "graduacao",
        "pós-graduação", "pos-graduacao",
        "mba", "mestrado", "doutorado",
        "certificação", "certificacao",
        "curso", "universidade", "faculdade",
        "bacharelado", "licenciatura",
    ],
}


def detect_category(line: str) -> CategoryType | None:
    """
    Tenta identificar a CategoryType de uma linha que pode ser um header.
    Retorna None se nenhum keyword for encontrado.
    """
    normalized = line.lower().strip().rstrip(":").rstrip(".")
    
    for category, keywords in _KEYWORDS.items():
        for keyword in keywords:
            # \b garante que "formação" não bate em "informação"
            if re.search(rf"\b{re.escape(keyword)}\b", normalized):
                return category
    
    return None
