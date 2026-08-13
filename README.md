# JobMatch AI

Sistema inteligente de análise de compatibilidade entre perfis profissionais e vagas de emprego, construído com RAG (Retrieval-Augmented Generation) e agente conversacional via LangGraph.

## O que faz

O usuário descreve seu perfil profissional e vagas de interesse em linguagem natural. O sistema indexa os dados no PGVector, executa busca vetorial cruzada e usa um LLM para calcular score de compatibilidade (0–100) com recomendação de candidatura.

| Score | Recomendação |
|---|---|
| ≥ 80 | Priorizar candidatura |
| 74–79 | Aplicar |
| < 74 | Não aplicar |

## Arquitetura

```
┌─────────────────────────────────────────────────────────────────────┐
│                          gradio_ui :7860                            │
│         FastAPI + AuthMiddleware + Gradio 6 (interface chat)        │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ JWT + Base64
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│                        agent_service :8001                          │
│         LangGraph + RAG + PGVector (análise + chat)                 │
└──────────────────────────────┬──────────────────────────────────────┘
                               │ JWT + Base64
                               ▼
┌─────────────────────────────────────────────────────────────────────┐
│                         api-gateway :8000                           │
│         FastAPI + SQLAlchemy + SQS (CRUD + eventos)                 │
└──────────┬──────────────────────────────────────┬───────────────────┘
           │ fila-vagas                            │ fila-perfil
           ▼                                       ▼
┌─────────────────────┐              ┌─────────────────────────┐
│    worker_jobs      │              │     worker_profile      │
│ Chunking + PGVector │              │  Chunking + PGVector    │
└─────────────────────┘              └─────────────────────────┘
           │ fila-gateway                          │ fila-gateway
           └──────────────────┬────────────────────┘
                              ▼
                    api-gateway (SQSConsumer)
                    atualiza status no banco

┌─────────────────────────────────────────────────────────────────────┐
│                           Keycloak :8080                            │
│         Autenticação + Verificação de email + JWT RS256             │
└─────────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────────┐
│                          PostgreSQL :5432                           │
│         profiles · jobs · job_chunks · profile_chunks               │
│         chat_sessions · analyses + PGVector (vector 1024)           │
└─────────────────────────────────────────────────────────────────────┘
```

## Serviços

| Serviço | Porta | Descrição |
|---|---|---|
| [api-gateway](services/api-gateway/README.md) | 8000 | API RESTful — CRUD de jobs e perfis, eventos SQS |
| [worker_jobs](services/worker_jobs/README.md) | — | Worker stateless — indexação de vagas no PGVector |
| [worker_profile](services/worker_profile/README.md) | — | Worker stateless — indexação de perfis no PGVector |
| [agent_service](services/agent_service/README.md) | 8001 | Agente LangGraph + análise RAG |
| [gradio_ui](services/gradio_ui/README.md) | 7860 | Interface conversacional Gradio |

## Stack tecnológica

### Backend
- **Python 3.12** — linguagem principal
- **FastAPI** — framework HTTP assíncrono
- **SQLAlchemy async** + **asyncpg** — ORM assíncrono
- **PostgreSQL 16** + **PGVector** — banco relacional + busca vetorial

### AI / ML
- **LangGraph** — orquestração do agente conversacional
- **Ollama** (dev) / **OpenAI** (prod) — LLM e embeddings
- **bge-m3:567m** (dev) / **text-embedding-3-small** (prod) — embeddings 1024 dims
- **gemma3:4b** (dev) / **gpt-4o-mini** (prod) — LLM do agente

### Infraestrutura
- **AWS SQS** — mensageria assíncrona (LocalStack em dev)
- **Keycloak 26.7.1** — autenticação e autorização
- **Docker** — containerização de todos os serviços

### Arquitetura
- **DDD** (Domain-Driven Design) com Bounded Contexts
- **Hexagonal Architecture** (Ports & Adapters)
- **Event-Driven** — workers stateless consumindo eventos SQS

## Arquitetura de filas

```
api-gateway → fila-vagas   → worker_jobs    → fila-gateway → api-gateway
api-gateway → fila-perfil  → worker_profile → fila-gateway → api-gateway
```

## Decisões arquiteturais

**Workers stateless** — workers não acessam as tabelas `jobs`/`profiles` diretamente. Recebem dados pelo evento e publicam resultado de volta ao api-gateway, que atualiza o banco. Isso permite escalar workers independentemente.

**RAG com busca vetorial cruzada** — a análise de compatibilidade busca os chunks mais relevantes da vaga (requisitos, responsabilidades, diferenciais) contra os chunks do perfil (experiência, skills, conquistas, educação) usando similaridade cosseno no PGVector.

**Chunking heurístico nos workers** — chunks classificados por keywords sem LLM (zero custo, determinístico). LLM só é chamado no `agent_service` para análise e conversação.

**Sem tabela `users`** — Keycloak gerencia autenticação. `profiles.user_id` = `sub` do JWT (referência por valor, sem FK). Isso elimina sincronização entre banco e Keycloak.

**Base64 nos campos de texto** — textos longos de vagas e perfis são enviados em Base64 para evitar erros de parsing com caracteres de controle.

## Rodando localmente

### Pré-requisitos

- Docker + Docker Compose
- Python 3.12+
- [uv](https://github.com/astral-sh/uv)
- Ollama com modelos `bge-m3:567m` e `gemma3:4b`

### Subindo a infraestrutura

```bash
# PostgreSQL + LocalStack (SQS)
docker-compose up -d postgres localstack

# Keycloak + Mailpit (email dev)
docker-compose -f infra/keycloak/docker-compose.keycloak.yml --env-file infra/keycloak/.env up -d
```

### Subindo os serviços

```bash
# Em terminais separados:

# 1. api-gateway
cd services/api-gateway && PYTHONPATH=src uv run uvicorn src.main:app --port 8000 --reload

# 2. worker_jobs
cd services/worker_jobs && PYTHONPATH=src uv run python src/main.py

# 3. worker_profile
cd services/worker_profile && PYTHONPATH=src uv run python src/main.py

# 4. agent_service
cd services/agent_service && PYTHONPATH=src uv run uvicorn src.main:app --port 8001 --reload

# 5. gradio_ui
cd services/gradio_ui && PYTHONPATH=src uv run python src/main.py
```

### Acessando

| Interface | URL |
|---|---|
| Gradio UI | http://localhost:7860/app |
| Keycloak Admin | http://localhost:8080 |
| Mailpit (emails dev) | http://localhost:8025 |
| api-gateway Swagger | http://localhost:8000/docs |
| agent_service Swagger | http://localhost:8001/docs |

## Schema do banco

```
profiles        — perfis dos usuários (user_id = sub do Keycloak)
jobs            — vagas cadastradas (profile_id FK → profiles)
job_chunks      — chunks vetorizados das vagas (embedding vector 1024)
profile_chunks  — chunks vetorizados dos perfis (embedding vector 1024)
chat_sessions   — estado do agente por usuário (profile_id UNIQUE)
analyses        — histórico de análises (job_id + profile_id por valor)
```

## Status do projeto

| Item | Status |
|---|---|
| api-gateway | ✅ Completo |
| worker_jobs | ✅ Completo |
| worker_profile | ✅ Completo |
| agent_service | ✅ Completo |
| gradio_ui | ✅ Completo |
| Keycloak | ✅ Configurado |
| Dockerfiles | 🔄 Pendente |
| CI/CD GitHub Actions | 🔄 Pendente |
| Deploy AWS ECS | 🔄 Pendente |

## Autor

**David Fune (DavDev)** — Senior Backend Engineer & Software Architect  
MBA em Arquitetura Full Cycle — Faculdade Full Cycle (2025–2027)  
[LinkedIn](https://www.linkedin.com/in/david-fune-463b99aa/) · [GitHub](https://github.com/DavidFune)
