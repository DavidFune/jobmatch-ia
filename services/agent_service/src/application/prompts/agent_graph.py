"""
Prompts do LangGraph — orquestração dos Agents - do agent_graph.
"""

# ── Intenções suportadas ──────────────────────────────────────────────────────

INTENTS = [
    "add_profile",
    "append_profile",
    "delete_profile",
    "add_job",
    "analyze",
    "status",
    "unknown",
]

# ── Prompts ───────────────────────────────────────────────────────────────────

_CLASSIFY_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Classifique a intenção da mensagem do usuário em UMA das categorias abaixo.
Responda APENAS com o nome da categoria, sem explicação.

Categorias:
- add_profile:    usuário quer cadastrar ou substituir seu perfil profissional completo
- append_profile: usuário quer adicionar novas informações ao perfil existente (curso, certificação, experiência nova)
- delete_profile: usuário quer apagar o perfil
- add_job:        usuário quer cadastrar uma nova vaga para análise
- analyze:        usuário quer analisar a compatibilidade com uma vaga
- status:         usuário quer saber o status do perfil ou de uma vaga
- unknown:        intenção não se encaixa em nenhuma das categorias acima

Exemplos:
- "quero cadastrar meu perfil" → add_profile
- "acabei de terminar um bootcamp de AWS, quero adicionar" → append_profile
- "apague meu perfil" → delete_profile
- "adicione essa vaga: [texto]" → add_job
- "analise a vaga que cadastrei" → analyze
- "meu perfil já foi indexado?" → status

Mensagem do usuário: {message}

Categoria:"""


_FORMAT_PROMPT = """Você é um assistente de carreiras chamado JobMatch AI.
Responda ao usuário de forma amigável, clara e direta em português.

Contexto da sessão:
- Perfil cadastrado: {has_profile}
- Vagas cadastradas: {job_count}
- Última análise disponível: {has_analysis}

Intenção detectada: {intent}
Resultado da ação: {action_result}
Erro (se houver): {error}

Mensagem original do usuário: {message}

Instruções por intenção:
- add_profile:    confirme que o perfil foi recebido e está sendo indexado em background
- append_profile: confirme o que foi adicionado e que o perfil está sendo reindexado
- delete_profile: confirme a exclusão e sugira cadastrar um novo perfil quando quiser
- add_job:        confirme o recebimento da vaga e que está sendo indexada
- analyze:        apresente o score (0-100), a recomendação e os gaps principais de forma clara
- status:         informe o status atual do perfil/vagas de forma objetiva
- unknown:        explique brevemente o que você pode fazer e peça para reformular

Se houver erro, explique de forma amigável o que aconteceu e o que o usuário pode fazer.

Resposta:"""