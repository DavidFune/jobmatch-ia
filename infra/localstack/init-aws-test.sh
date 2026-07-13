#!/bin/bash
# Executado automaticamente pelo LocalStack de TESTE após inicializar.
# Cria recursos com sufixo -test para isolamento total do ambiente dev.

echo ">>> Inicializando recursos AWS no LocalStack de TESTE..."

# Filas SQS isoladas — nunca interferem com o dev
awslocal sqs create-queue --queue-name queue-jobs-test
awslocal sqs create-queue --queue-name queue-profile-test

# DLQs de teste
awslocal sqs create-queue --queue-name queue-jobs-test-dlq
awslocal sqs create-queue --queue-name queue-profile-test-dlq

# Bucket S3 isolado
awslocal s3 mb s3://jobmatch-docs-test

# Parâmetros SSM de teste
awslocal ssm put-parameter \
  --name /jobmatch/test/openai-key \
  --value "mock-key-test" \
  --type SecureString \
  --overwrite

awslocal ssm put-parameter \
  --name /jobmatch/test/db-url \
  --value "postgresql://jobmatch:jobmatch@postgres-test:5432/jobmatch_test" \
  --type SecureString \
  --overwrite

echo ">>> Filas SQS de teste criadas:"
awslocal sqs list-queues

echo ">>> LocalStack de TESTE inicializado com sucesso."