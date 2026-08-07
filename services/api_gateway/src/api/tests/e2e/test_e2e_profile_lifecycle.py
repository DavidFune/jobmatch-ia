"""
Testes E2E — Ciclo de vida completo do Profile.

Fluxo testado:
    POST /profile
        ↓ api-gateway salva Profile (queued) + publica ProfileUpdated → fila-perfil
        ↓ worker_profile consome → chunking + embeddings (Ollama) + PGVector
        ↓ worker_profile publica ProfileIndexed → fila-gateway
        ↓ worker-gateway consome → atualiza status INDEXED
        ↓ GET /profile → status: indexed ✅

    POST /profile/append
        ↓ api-gateway concatena texto + publica ProfileUpdated → fila-perfil
        ↓ worker_profile reindexo (always fresh) → PGVector atualizado
        ↓ worker_profile publica ProfileIndexed → fila-gateway
        ↓ worker-gateway consome → status INDEXED
        ↓ GET /profile → status: indexed ✅

    DELETE /profile
        ↓ api-gateway deleta Profile + publica ProfileDeleted → fila-perfil
        ↓ worker_profile consome → remove chunks do PGVector
        ↓ GET /profile → 404 ✅

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    worker_profile: PYTHONPATH=src uv run python3 src/main.py
    api-gateway:    ENVIRONMENT=dev PYTHONPATH=src uv run uvicorn src.main:app --port 8000

Auth:
    JWT gerado localmente via make_jwt() — sem Keycloak em dev.
    http_client fixture já inclui o header Authorization automaticamente.
"""

from __future__ import annotations

import pytest

from src.api.tests.e2e.conftest import b64, wait_until_status

PROFILE_TEXT = """
Engenheiro Backend Sênior com 6 anos de experiência em Python, FastAPI,
SQLAlchemy, AWS ECS Fargate, SQS e PostgreSQL. Conhecimento em LangGraph
e desenvolvimento de agentes de IA.
"""

APPEND_TEXT = """
Certificação AWS Solutions Architect Associate concluída em 2026.
Bootcamp de LangChain e LangGraph com foco em agentes de IA.
"""


# ── Fluxo feliz: criação → indexação ─────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_created_then_indexed(http_client):
    """
    POST /profile → workers indexam → worker-gateway atualiza → status INDEXED.
    """
    # 1. Cria perfil
    response = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    assert response.status_code == 200
    data = response.json()
    assert data["status"]         == "queued"
    assert data["is_new_profile"] is True
    profile_id = data["profile_id"]

    # 2. Aguarda indexação completa
    await wait_until_status(http_client, "profile", None, "indexed")

    # 3. Verifica status final
    response = await http_client.get("/profile")
    assert response.status_code == 200
    data = response.json()
    assert data["profile_id"]   == profile_id
    assert data["status"]       == "indexed"
    assert data["total_chunks"] is not None
    assert data["total_chunks"] > 0


# ── Fluxo: append → reindexação ──────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_append_then_reindexed(http_client):
    """
    POST /profile → INDEXED → POST /profile/append → reindexado → INDEXED.
    profile_id deve ser o mesmo após o append.
    """
    # 1. Cria perfil e aguarda indexação
    r1 = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    assert r1.status_code == 200
    profile_id = r1.json()["profile_id"]

    await wait_until_status(http_client, "profile", None, "indexed")

    # 2. Append
    r2 = await http_client.post("/profile/append", json={"text": b64(APPEND_TEXT)})
    assert r2.status_code == 200
    assert r2.json()["profile_id"]    == profile_id
    assert r2.json()["is_new_profile"] is False

    # Status volta para queued durante reindexação
    response = await http_client.get("/profile")
    assert response.json()["status"] in ("queued", "indexed")

    # 3. Aguarda reindexação
    await wait_until_status(http_client, "profile", None, "indexed")

    # 4. Verifica mesmo profile_id após reindexação
    response = await http_client.get("/profile")
    assert response.json()["profile_id"] == profile_id
    assert response.json()["status"]     == "indexed"


# ── Fluxo: criação → deleção ──────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_created_then_deleted(http_client):
    """
    POST /profile → INDEXED → DELETE /profile → 404.
    Worker_profile remove chunks do PGVector ao receber ProfileDeleted.
    """
    # 1. Cria e aguarda indexação
    r1 = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    assert r1.status_code == 200
    await wait_until_status(http_client, "profile", None, "indexed")

    # 2. Deleta
    r2 = await http_client.delete("/profile")
    assert r2.status_code == 200
    assert r2.json()["deleted"] is True

    # 3. Verifica que não existe mais
    response = await http_client.get("/profile")
    assert response.status_code == 404


# ── Fluxo: deleção → novo perfil ──────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_delete_and_recreate_profile(http_client):
    """
    Fluxo real do usuário: apaga perfil e cadastra um novo.
    Novo profile_id deve ser diferente do anterior — novo UUID gerado.
    """
    # 1. Cria perfil inicial e aguarda indexação
    r1 = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    profile_id_1 = r1.json()["profile_id"]
    await wait_until_status(http_client, "profile", None, "indexed")

    # 2. Deleta
    await http_client.delete("/profile")
    response = await http_client.get("/profile")
    assert response.status_code == 404

    # 3. Cria novo perfil
    r2 = await http_client.post("/profile", json={"text": b64("Novo perfil completo")})
    assert r2.status_code == 200
    profile_id_2 = r2.json()["profile_id"]
    assert r2.json()["is_new_profile"] is True
    assert profile_id_2 != profile_id_1

    # 4. Aguarda novo perfil ser indexado
    await wait_until_status(http_client, "profile", None, "indexed")

    response = await http_client.get("/profile")
    assert response.json()["profile_id"] == profile_id_2
    assert response.json()["status"]     == "indexed"


# ── Isolamento multi-tenant ───────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_isolated_per_user():
    """
    Usuário A não deve ver o perfil do Usuário B.
    Isolamento garantido via profiles.user_id = sub do JWT.
    """
    from httpx import AsyncClient
    from src.api.tests.e2e.conftest import API_GATEWAY_URL, make_jwt

    token_a = make_jwt(email="user_a@jobmatch.ai")
    token_b = make_jwt(email="user_b@jobmatch.ai")

    # Usuário A cria perfil
    async with AsyncClient(
        base_url=API_GATEWAY_URL,
        headers={"Authorization": f"Bearer {token_a}"},
    ) as client_a:
        r = await client_a.post("/profile", json={"text": b64(PROFILE_TEXT)})
        assert r.status_code == 200

    # Usuário B não vê o perfil do A
    async with AsyncClient(
        base_url=API_GATEWAY_URL,
        headers={"Authorization": f"Bearer {token_b}"},
    ) as client_b:
        response = await client_b.get("/profile")
        assert response.status_code == 404