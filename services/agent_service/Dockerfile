# ── Stage 1: Builder ──────────────────────────────────────────────────────────
FROM python:3.12-slim AS builder

WORKDIR /app

# Configurações do uv para máxima performance de build
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# Copia o executável do uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# 1. Copia os manifestos de dependência (incluindo o lockfile)
COPY pyproject.toml uv.lock ./

# 2. Instala dependências usando Cache Mount (evita downloads repetidos)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --frozen --no-install-project

# ── Stage 2: Runtime ──────────────────────────────────────────────────────────
FROM python:3.12-slim AS runtime

WORKDIR /app

# Variáveis de ambiente essenciais para produção
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Cria usuário/grupo de sistema seguro (sem shell interativo / non-login)
RUN groupadd -g 1001 appgroup && \
    useradd -r -u 1001 -g appgroup -s /sbin/nologin appuser

# Copia dependências e código-fonte definindo a posse direto na instrução COPY
COPY --from=builder --chown=appuser:appgroup /app/.venv /app/.venv
COPY --chown=appuser:appgroup src/ ./src/

# Troca para usuário não-root
USER appuser

EXPOSE 8001

# Healthcheck zero-dependency ajustado para a porta 8001
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8001/health')"

# Execução na porta 8001 com suporte a Load Balancers e Proxies
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8001", "--proxy-headers", "--forwarded-allow-ips=*"]