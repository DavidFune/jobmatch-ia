#!/bin/bash

echo " [DEV] Iniciando Infraestrutura básica (Docker)..."

# Iniciando Postgres, Localstack, Ollama
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d postgres localstack # ollama

echo "⏳ A aguardar 3 segundos para os serviços estarem prontos..."
sleep 3

echo "======================================================="
echo "✅ Ambiente de Teste Online!"
echo "======================================================="