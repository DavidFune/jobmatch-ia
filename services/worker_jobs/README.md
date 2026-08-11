# worker_jobs

Worker stateless responsável pela indexação de vagas no PGVector.

## Responsabilidades

- Consumir eventos `JobCreated` e `JobDeleted` da `fila-vagas`
- Executar pipeline de indexação: chunking semântico → embeddings → PGVector
- Publicar `JobIndexed` na `fila-gateway` após indexação bem-sucedida
- Retry automático via SQS visibility timeout — DLQ após `maxReceiveCount`

## Stack

| Componente | Tecnologia |
|---|---|
| Filas | AWS SQS (LocalStack em dev) |
| Embeddings | Ollama bge-m3:567m (dev) / OpenAI text-embedding-3-small (prod) |
| Banco vetorial | PostgreSQL + PGVector |
| ORM | SQLAlchemy async + asyncpg |

## Pipeline de indexação

```
JobCreated recebido
    ↓
JobChunker.chunk()          — chunking semântico por heurística de headers
    ↓                         (requirement / responsibility / differential)
EmbeddingPort.embed_batch() — embeddings via Ollama ou OpenAI
    ↓
JobChunkRepository.save_batch() — persiste no PGVector
    ↓
JobIndexed publicado → fila-gateway
```

## Chunking semântico

O `JobChunker` usa detecção de keywords para classificar blocos de texto sem chamar o LLM — zero custo, determinístico:

- **requirement** — "requisitos", "qualificações", "o que buscamos"
- **responsibility** — "responsabilidades", "atividades", "o que você vai fazer"
- **differential** — "diferenciais", "nice to have", "desejável"

Linhas com formato `"Header: conteúdo inline"` têm o conteúdo extraído automaticamente.

## Stateless

O worker não acessa a tabela `jobs` diretamente. Recebe `job_id` + `original_text` pelo evento e publica `JobIndexed` de volta ao api-gateway para atualizar o status.

## Rodando localmente

```bash
cd services/worker_jobs
cp .env.example .env
uv sync
PYTHONPATH=src uv run python src/main.py
```

## Testes

```bash
uv run pytest tests/unit/ -v
uv run pytest tests/integration/ -v -m integration   # requer postgres-test + ollama-test
```
