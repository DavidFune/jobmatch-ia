#!/usr/bin/env bash
# Executado automaticamente pelo LocalStack de DEV após inicializar.

set -euo pipefail

echo ">>> Inicializando recursos AWS no LocalStack de DEV..."

# ── Filas SQS ─────────────────────────────────────────────────────────────────

awslocal sqs create-queue --queue-name queue-jobs
awslocal sqs create-queue --queue-name queue-profile
awslocal sqs create-queue --queue-name queue-gateway
awslocal sqs create-queue --queue-name queue-jobs-dlq
awslocal sqs create-queue --queue-name queue-profile-dlq
awslocal sqs create-queue --queue-name queue-gateway-dlq

# ── Bucket S3 ─────────────────────────────────────────────────────────────────

awslocal s3 mb s3://jobmatch-docs

# ── Parâmetros SSM ────────────────────────────────────────────────────────────

OLLAMA_URL="${LOCALSTACK_OLLAMA_URL:-http://ollama:11434}"

awslocal ssm put-parameter \
  --name /jobmatch/dev/openai-key \
  --value "${OPENAI_API_KEY:-mock-key-dev}" \
  --type SecureString \
  --overwrite

awslocal ssm put-parameter \
  --name /jobmatch/dev/db-url \
  --value "postgresql://jobmatch:jobmatch@postgres:5432/jobmatch" \
  --type SecureString \
  --overwrite

awslocal ssm put-parameter --cli-input-json "{
  \"Name\": \"/jobmatch/dev/ollama-url\",
  \"Value\": \"$OLLAMA_URL\",
  \"Type\": \"String\",
  \"Overwrite\": true
}"

# ── Verificação ───────────────────────────────────────────────────────────────

echo ">>> Filas SQS criadas:"
awslocal sqs list-queues

echo ">>> Bucket S3 criado:"
awslocal s3 ls

echo ">>> LocalStack de DEV inicializado com sucesso."