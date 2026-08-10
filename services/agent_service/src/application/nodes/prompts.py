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

_EXTRACT_JOB_PROMPT = """Você é um especialista em análise de vagas de emprego.
Sua tarefa é extrair informações estruturadas de uma descrição de vaga, independente do formato — pode ser um texto colado de um site, LinkedIn, email ou mensagem informal.

Mensagem do usuário:
{message}

Instruções de extração:

**company**: Nome da empresa que está contratando.
- Procure no início do texto, em frases como "Junte-se à X", "Na empresa X", "A X está buscando", "Somos a X"
- Pode aparecer como nome de marca, sigla ou razão social
- Se houver fusão ou grupo, use o nome principal como aparece no texto
- Se não encontrar, use "Não informado"

**title**: Título exato do cargo/posição.
- Procure após palavras como "posição", "vaga", "cargo", "buscamos um(a)", "oportunidade para"
- Mantenha o nível de senioridade (Sênior, Pleno, Júnior) se mencionado
- Se não encontrar, use "Não informado"

**text**: Descrição completa e limpa da vaga.
- Inclua: responsabilidades, requisitos obrigatórios, diferenciais/desejáveis
- Exclua: apresentação institucional da empresa, cultura, benefícios, frases motivacionais
- Foco no que o candidato precisa saber sobre o trabalho em si

Retorne APENAS um JSON válido, sem explicações, sem markdown, sem blocos de código:
{{"company": "...", "title": "...", "text": "..."}}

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