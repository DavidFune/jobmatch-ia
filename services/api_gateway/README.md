# api-gateway

Serviço central do JobMatch AI — expõe a API RESTful, autentica usuários via Keycloak e orquestra os eventos entre os workers.

## Responsabilidades

- Gerenciar o ciclo de vida de **Jobs** e **Profiles** via CRUD
- Validar tokens JWT do Keycloak (RS256 em prod, sem assinatura em dev)
- Publicar Domain Events no SQS (`fila-vagas`, `fila-perfil`)
- Consumir eventos de conclusão do SQS (`fila-gateway`) e atualizar status no banco

## Stack

| Componente | Tecnologia |
|---|---|
| Framework | FastAPI + Uvicorn |
| ORM | SQLAlchemy async + asyncpg |
| Banco | PostgreSQL + PGVector |
| Filas | AWS SQS (LocalStack em dev) |
| Auth | Keycloak JWT RS256 / HS256 dev |

## Arquitetura

```
src/
├── domain/
│   ├── job.py               # Aggregate Root — Job
│   ├── profile.py           # Aggregate Root — Profile
│   ├── events.py            # Domain Events (JobCreated, ProfileUpdated...)
│   └── ports/               # Interfaces dos repositórios e publishers
├── application/             # Use Cases
│   ├── create_job.py
│   ├── delete_job.py
│   ├── update_profile.py
│   ├── mark_job_indexed.py
│   └── mark_profile_indexed.py
├── infrastructure/
│   ├── repositories/        # SQLAlchemy (Job, Profile)
│   ├── publishers/          # SQSEventPublisher
│   └── consumers/           # SQSConsumer (aioboto3)
└── api/
    ├── routers/             # auth.py, jobs.py, profile.py
    ├── auth_middleware.py   # get_current_user → CurrentUser
    └── middleware.py        # SanitizeBodyMiddleware
```

## Endpoints

| Método | Rota | Descrição |
|---|---|---|
| `GET` | `/auth/me` | Dados do usuário autenticado |
| `DELETE` | `/auth/session` | Reseta sessão do agente |
| `POST` | `/jobs` | Cadastrar vaga (`original_text` em Base64) |
| `GET` | `/jobs` | Listar vagas do usuário |
| `GET` | `/jobs/{id}/status` | Status de indexação |
| `DELETE` | `/jobs/{id}` | Deletar vaga |
| `POST` | `/profile` | Criar/substituir perfil (`text` em Base64) |
| `POST` | `/profile/append` | Adicionar conteúdo ao perfil |
| `GET` | `/profile` | Consultar perfil atual |
| `DELETE` | `/profile` | Deletar perfil |
| `GET` | `/health` | Health check |

## Fluxo de eventos

```
POST /jobs
    ↓ Job salva com status queued
    ↓ JobCreated → fila-vagas
    ↓ worker_jobs indexa
    ↓ JobIndexed → fila-gateway
    ↓ SQSConsumer atualiza status → indexed
```

## Auth

- **Dev**: decode sem verificar assinatura — qualquer JWT válido funciona
- **Prod**: validação RS256 contra JWKS do Keycloak

`profiles.user_id` = `sub` do token. Sem tabela `users` — Keycloak gerencia autenticação.

## Rodando localmente

```bash
cd services/api-gateway
cp .env.example .env
uv sync
PYTHONPATH=src uv run uvicorn src.main:app --port 8000 --reload
```

## Testes

```bash
uv run pytest tests/unit/ -v
uv run pytest tests/integration/ -v -m integration   # requer postgres-test + localstack-test
uv run pytest tests/e2e/ -v -m e2e                   # requer todos os serviços rodando
```
