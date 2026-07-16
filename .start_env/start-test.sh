#!/bin/bash

echo "🧪 [TESTE] Iniciando Infraestrutura básica (Docker)..."

# Iniciando Postgres, Localstack, Ollama
docker compose -f docker-compose.yml -f docker-compose.test.yml up -d postgres-test localstack-test ollama-test

echo "⏳ A aguardar 3 segundos para os serviços estarem prontos..."
sleep 3

echo "======================================================="
echo "✅ Ambiente de Teste Online!"
echo "======================================================="