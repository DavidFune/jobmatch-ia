"""
Prompts do LangGraph — operações dos Agents - Nodes.

"""
# ── Prompt para extração de texto do perfil (profile nodes) ───────────────────────────────────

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


# ── Prompts de extração - (jobs nodes) ───────────────────────────────────────────────────────

_EXTRACT_JOB_PROMPT = """Você é um assistente especializado em carreiras.
O usuário quer cadastrar uma vaga de emprego para análise de compatibilidade.

Mensagem do usuário:
{message}

Extraia as informações da vaga e retorne APENAS um JSON válido no formato:
{{
  "company": "nome da empresa (use 'Não informado' se não mencionado)",
  "title":   "título da vaga (use 'Não informado' se não mencionado)",
  "text":    "descrição completa da vaga"
}}

Não inclua explicações, apenas o JSON.

JSON:"""


_EXTRACT_JOB_INDEX_PROMPT = """O usuário quer saber o status de uma vaga específica.
Ele tem as seguintes vagas cadastradas nesta sessão:
{job_list}

Mensagem do usuário: {message}

Identifique qual vaga o usuário está se referindo e retorne APENAS o índice (0, 1, 2...)
da vaga na lista acima. Se não for possível identificar, retorne -1.

Índice:"""


# ── Prompt de seleção de vaga (analyze nodes)─────────────────────────────────────────────────

_SELECT_JOB_PROMPT = """O usuário quer analisar uma vaga específica.
Vagas cadastradas nesta sessão:
{job_list}

Mensagem do usuário: {message}

Retorne APENAS o índice (0, 1, 2...) da vaga que o usuário quer analisar.
Se não for possível identificar, retorne 0 (primeira vaga).

Índice:"""