"""
Prompts do LangGraph — operações dos Agents - Nodes.

"""
# ── Prompt para extração de texto do perfil (profile)───────────────────────────────────

_EXTRACT_PROFILE_TEXT_PROMPT = """Você é um assistente especializado em carreiras.
O usuário enviou uma mensagem querendo cadastrar ou atualizar seu perfil profissional.

Mensagem do usuário:
{message}

Extraia APENAS o conteúdo profissional que deve ser salvo no perfil.
- Se o usuário enviou o texto completo do perfil, retorne esse texto.
- Se o usuário descreveu uma nova experiência ou curso, retorne essa descrição.
- Remova frases introdutórias como "quero adicionar", "cadastre meu perfil", etc.
- Retorne APENAS o texto do perfil, sem explicações adicionais.

Texto do perfil:"""

_EXTRACT_APPEND_TEXT_PROMPT = """Você é um assistente especializado em carreiras.
O usuário quer adicionar novas informações ao seu perfil existente.

Mensagem do usuário:
{message}

Extraia APENAS o novo conteúdo a ser adicionado ao perfil.
- Pode ser um curso, certificação, nova experiência, habilidade, etc.
- Remova frases introdutórias como "acabei de terminar", "quero adicionar", etc.
- Retorne APENAS o novo conteúdo, sem explicações adicionais.

Novo conteúdo:"""