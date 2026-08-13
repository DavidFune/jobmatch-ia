# ── Stage 1: dependências e build ─────────────────────────────────────────────
FROM python:3.13-slim AS builder

# Otimizações nativas do uv para ambientes de container
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Instalação rápida do uv via binário oficial
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# 1. Copia obrigatoriamente pyproject.toml E uv.lock
COPY pyproject.toml uv.lock ./

# 2. Instala apenas dependências em cache (sem instalar o código da app ainda)
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --frozen --no-install-project

# 3. Copia o código-fonte e faz a sincronização final do projeto
COPY src/ ./src/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --no-dev --frozen

# ── Stage 2: imagem de execução (runtime) ──────────────────────────────────────
FROM python:3.13-slim AS runtime

WORKDIR /app

# Variáveis de ambiente mantidas e organizadas
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# 4. Criamos o usuário ANTES de copiar os arquivos
RUN useradd -m -u 1001 appuser

# 5. Copia com permissões aplicadas diretamente (evita duplicar layers)
COPY --chown=appuser:appuser --from=builder /app/.venv /app/.venv
COPY --chown=appuser:appuser src/ ./src/

USER appuser

# 6. Healthcheck funcional para workers assíncronos (Ex: Heartbeat)
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD test $(find /tmp/healthy -mmin -1 2>/dev/null) || exit 1

CMD ["python3", "-m", "src.main"]