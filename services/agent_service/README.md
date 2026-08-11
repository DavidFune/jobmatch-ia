# agent_service

Serviço de análise e conversação do JobMatch AI — orquestra o agente LangGraph e executa análises de compatibilidade via RAG.

## Responsabilidades

- Processar mensagens em linguagem natural via agente LangGraph
- Classificar intenções e rotear para nós de ação (perfil, vaga, análise, status)
- Executar análise de compatibilidade via busca vetorial + LLM
- Persistir e restaurar estado da sessão por `profile_id`
- Chamar o api-gateway autenticado com JWT para operações de CRUD

## Stack

| Componente | Tecnologia |
|---|---|
| Framework | FastAPI + Uvicorn |
| Agente | LangGraph |
| LLM | Ollama gemma3:4b (dev) / OpenAI gpt-4o-mini (prod) |
| Embeddings | Ollama bge-m3:567m (dev) / OpenAI text-embedding-3-small (prod) |
| Busca vetorial | PGVector (cosine similarity) |
| ORM | SQLAlchemy async + asyncpg |
| Auth | Keycloak JWT RS256 / HS256 dev |

## Arquitetura

```
src/
├── domain/
│   ├── session.py           # AgentState (TypedDict) — estado do LangGraph
│   ├── analysis.py          # Aggregate Root — Analysis
│   └── ports/               # SessionRepository, AnalysisRepository
├── application/
│   ├── chat.py              # ChatUseCase — orquestra sessão + grafo
│   ├── analyze_job.py       # AnalyzeJobUseCase — RAG + LLM
│   ├── agent_graph.py       # build_agent_graph() — compila o grafo LangGraph
│   └── nodes/
│       ├── profile_nodes.py # add_profile, append_profile, delete_profile
│       ├── job_nodes.py     # add_job, node_status
│       ├── analyze_nodes.py # node_analyze
│       └── prompts.py       # Prompts separados dos nós
├── infrastructure/
│   ├── repositories/        # SQLAlchemy (Analysis, ChatSession, Profile read-only)
│   ├── vector_search/       # PGVectorSearchAdapter
│   ├── embeddings/          # OllamaEmbeddingAdapter / OpenAIEmbeddingAdapter
│   ├── llm/                 # OllamaLLMAdapter / OpenAILLMAdapter
│   └── api_clients/         # HTTP client para o api-gateway
└── api/
    ├── routers/
    │   ├── chat.py          # POST /agent/chat, GET /agent/session
    │   └── analyze.py       # POST /analyze
    ├── auth_middleware.py   # get_current_user → CurrentUser (com token JWT)
    └── middleware.py        # SanitizeBodyMiddleware
```

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| `POST` | `/agent/chat` | Mensagem em Base64 → resposta do agente |
| `GET` | `/agent/session` | Estado da sessão para o sidebar do Gradio |
| `POST` | `/analyze` | Análise direta job × perfil (profile_id via JWT) |
| `GET` | `/health` | Health check |

## Grafo LangGraph

```
START
  ↓
classify_intent          — classifica intenção da mensagem (LLM)
  ↓
route_intent             — roteador condicional
  ├── add_profile    → node_add_profile
  ├── append_profile → node_append_profile
  ├── delete_profile → node_delete_profile
  ├── add_job        → node_add_job
  ├── status         → node_status
  ├── analyze        → node_analyze
  └── unknown        → format_response
                          ↓ (todos convergem)
                     format_response  — gera resposta em português (LLM)
                          ↓
                         END
```

## AgentState

```python
class AgentState(TypedDict):
    profile_id:    str | None   # chave da sessão
    user_id:       str | None   # sub do JWT (UUID)
    token:         str | None   # JWT completo — Bearer token para o api-gateway
    job_ids:       list[str]    # vagas cadastradas na sessão
    last_analysis: dict | None  # última análise — permite follow-up
    messages:      list[dict]   # histórico da conversa
    intent:        str | None   # transiente — não persiste
    action_result: dict | None  # transiente — não persiste
    error:         str | None   # transiente — não persiste
```

## Pipeline RAG

```
POST /analyze
    ↓
Busca vetorial — job_chunks × query de requisitos   (PGVector cosine)
Busca vetorial — profile_chunks × query de skills   (PGVector cosine)
    ↓
Contexto montado com top-K chunks de cada lado
    ↓
LLM analisa compatibilidade → score (0-100) + gaps + recommendation
    ↓
Analysis persistida no PostgreSQL
```

## Thresholds de recomendação

| Score | Recomendação |
|---|---|
| ≥ 80 | `prioritize` — priorizar candidatura |
| 74–79 | `apply` — aplicar |
| < 74 | `do_not_apply` — não aplicar |

## Rodando localmente

```bash
cd services/agent_service
cp .env.example .env
uv sync
PYTHONPATH=src uv run uvicorn src.main:app --port 8001 --reload
```

## Testes

```bash
uv run pytest tests/unit/ -v
uv run pytest tests/integration/ -v -m integration   # requer postgres-test + ollama-test
uv run pytest tests/e2e/ -v -m e2e                   # requer todos os serviços + deepeval
```
