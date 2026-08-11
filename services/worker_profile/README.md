# worker_profile

Worker stateless responsável pela indexação de perfis profissionais no PGVector.

## Responsabilidades

- Consumir eventos `ProfileUpdated` e `ProfileDeleted` da `fila-perfil`
- Executar pipeline always fresh: remove chunks anteriores → chunking → embeddings → PGVector
- Publicar `ProfileIndexed` na `fila-gateway` após indexação bem-sucedida
- Retry automático via SQS visibility timeout — DLQ após `maxReceiveCount`

## Stack

| Componente | Tecnologia |
|---|---|
| Filas | AWS SQS (LocalStack em dev) |
| Embeddings | Ollama bge-m3:567m (dev) / OpenAI text-embedding-3-small (prod) |
| Banco vetorial | PostgreSQL + PGVector |
| ORM | SQLAlchemy async + asyncpg |

## Pipeline always fresh

```
ProfileUpdated recebido
    ↓
DeleteProfileChunks()           — remove todos os chunks anteriores do PGVector
    ↓
ProfileChunker.chunk()          — chunking semântico por categoria
    ↓                             (experience / skill / achievement / education)
EmbeddingPort.embed_batch()     — embeddings via Ollama ou OpenAI
    ↓
ProfileChunkRepository.save_batch() — persiste no PGVector
    ↓
ProfileIndexed publicado → fila-gateway
```

## Categorias de chunk

| Categoria | Exemplos de conteúdo |
|---|---|
| `experience` | Histórico profissional, cargos anteriores |
| `skill` | Tecnologias, frameworks, linguagens |
| `achievement` | Resultados, métricas, conquistas |
| `education` | Graduação, pós-graduação, certificações |

## Stateless

O worker não acessa a tabela `profiles` diretamente. Recebe `profile_id` + `profile_text` pelo evento e publica `ProfileIndexed` de volta ao api-gateway para atualizar o status.

## Rodando localmente

```bash
cd services/worker_profile
cp .env.example .env
uv sync
PYTHONPATH=src uv run python src/main.py
```

## Testes

```bash
uv run pytest tests/unit/ -v
uv run pytest tests/integration/ -v -m integration   # requer postgres-test + ollama-test
```
