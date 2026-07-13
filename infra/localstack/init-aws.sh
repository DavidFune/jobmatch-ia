#!/usr/bin/env bash
# infra/localstack/init-aws.sh
# Executado automaticamente pelo LocalStack de DEV após inicializar.

set -euo pipefail

echo ">>> Inicializando recursos AWS no LocalStack de DEV..."

# ── Filas SQS ─────────────────────────────────────────────────────────────────

awslocal sqs create-queue --queue-name queue-jobs
awslocal sqs create-queue --queue-name queue-profile
awslocal sqs create-queue --queue-name queue-jobs-dlq
awslocal sqs create-queue --queue-name queue-profile-dlq

# ── Bucket S3 ─────────────────────────────────────────────────────────────────

awslocal s3 mb s3://jobmatch-docs

# ── Parâmetros SSM ────────────────────────────────────────────────────────────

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

awslocal ssm put-parameter \
  --name /jobmatch/dev/ollama-url \
  --value "http://ollama:11434" \
  --type String \
  --overwrite

# ── Verificação ───────────────────────────────────────────────────────────────

echo ">>> Filas SQS criadas:"
awslocal sqs list-queues

echo ">>> Bucket S3 criado:"
awslocal s3 ls

echo ">>> LocalStack de DEV inicializado com sucesso."