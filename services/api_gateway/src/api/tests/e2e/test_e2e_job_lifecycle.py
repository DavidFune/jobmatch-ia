"""
Testes E2E — Ciclo de vida completo da Job.

Fluxo testado:
    POST /jobs
        ↓ api-gateway salva Job (queued) + publica JobCreated → fila-vagas
        ↓ worker_jobs consome → chunking + embeddings (Ollama) + PGVector
        ↓ worker_jobs publica JobIndexed → fila-gateway
        ↓ worker-gateway consome → atualiza status INDEXED
        ↓ GET /jobs/{id}/status → status: indexed ✅

    DELETE /jobs/{id}
        ↓ api-gateway deleta Job + publica JobDeleted → fila-vagas
        ↓ worker_jobs consome → remove chunks do PGVector
        ↓ GET /jobs/{id}/status → 404 ✅

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    worker_jobs: PYTHONPATH=src uv run python3 src/main.py
    api-gateway: ENVIRONMENT=dev PYTHONPATH=src uv run uvicorn src.main:app --port 8000

Auth:
    JWT gerado localmente via make_jwt() — sem Keycloak em dev.
    O api-gateway em ENVIRONMENT=dev decodifica sem validar assinatura.
"""

from __future__ import annotations

import asyncio

import pytest
from httpx import AsyncClient

from src.api.tests.e2e.conftest import API_GATEWAY_URL, b64, make_jwt, wait_until_status

JOB_PAYLOAD = {
    "company":       "TechCorp AI",
    "title":         "Engenheiro Backend Python Sênior",
    "original_text": b64("""
Responsabilidades:
Desenvolver APIs REST escaláveis com Python e FastAPI.
Participar de decisões de arquitetura do time.

Requisitos:
Python avançado com FastAPI, SQLAlchemy e pytest.
Experiência com AWS Lambda, SQS, ECS Fargate e PostgreSQL.

Diferenciais:
Experiência com LangChain, LangGraph ou PGVector.
"""),
}


# ── Fluxo feliz: criação → indexação ─────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_job_created_then_indexed(http_client):
    """
    POST /profile → POST /jobs → workers indexam → status INDEXED.
    Jobs exigem perfil cadastrado (profile_id FK).
    """
    # 1. Cria perfil (obrigatório — jobs vinculadas ao profile)
    rp = await http_client.post("/profile", json={"text": b64(
        "Engenheiro Backend Sênior com Python, FastAPI, AWS e PostgreSQL"
    )})
    assert rp.status_code == 200

    # 2. Cria job
    rj = await http_client.post("/jobs", json=JOB_PAYLOAD)
    assert rj.status_code == 201
    job_id = rj.json()["job_id"]
    assert rj.json()["status"] == "queued"

    # 3. Aguarda indexação completa
    await wait_until_status(http_client, "job", job_id, "indexed")

    # 4. Verifica status final
    response = await http_client.get(f"/jobs/{job_id}/status")
    assert response.status_code == 200
    assert response.json()["status"] == "indexed"


# ── Múltiplas vagas ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_multiple_jobs_indexed_independently(http_client):
    """Múltiplas vagas do mesmo perfil são indexadas independentemente."""
    # 1. Cria perfil
    await http_client.post("/profile", json={"text": b64(
        "Engenheiro Backend Sênior com Python, FastAPI, AWS e PostgreSQL"
    )})

    # 2. Cria duas vagas
    r1 = await http_client.post("/jobs", json=JOB_PAYLOAD)
    r2 = await http_client.post("/jobs", json={
        **JOB_PAYLOAD,
        "title": "Desenvolvedor Python Pleno",
    })
    assert r1.status_code == 201
    assert r2.status_code == 201

    job_id_1 = r1.json()["job_id"]
    job_id_2 = r2.json()["job_id"]

    # 3. Aguarda indexação das duas em paralelo
    await asyncio.gather(
        wait_until_status(http_client, "job", job_id_1, "indexed"),
        wait_until_status(http_client, "job", job_id_2, "indexed"),
    )

    # 4. Verifica as duas indexadas
    s1 = await http_client.get(f"/jobs/{job_id_1}/status")
    s2 = await http_client.get(f"/jobs/{job_id_2}/status")

    assert s1.json()["status"] == "indexed"
    assert s2.json()["status"] == "indexed"


# ── Fluxo: criação → deleção ──────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_job_created_then_deleted(http_client):
    """
    POST /jobs → INDEXED → DELETE /jobs/{id} → 404.
    Worker_jobs remove chunks do PGVector ao receber JobDeleted.
    """
    # 1. Cria perfil e job
    await http_client.post("/profile", json={"text": b64(
        "Engenheiro Backend Sênior com Python, FastAPI, AWS e PostgreSQL"
    )})
    r1 = await http_client.post("/jobs", json=JOB_PAYLOAD)
    job_id = r1.json()["job_id"]

    # 2. Aguarda indexação
    await wait_until_status(http_client, "job", job_id, "indexed")

    # 3. Deleta
    r2 = await http_client.delete(f"/jobs/{job_id}")
    assert r2.status_code == 200
    assert r2.json()["deleted"] is True

    # 4. Verifica que não existe mais
    response = await http_client.get(f"/jobs/{job_id}/status")
    assert response.status_code == 404


# ── Isolamento multi-tenant ───────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_job_isolated_per_user():
    """
    Usuário A não deve ver a job do Usuário B.
    Isolamento garantido via profile_id — cada usuário tem seu próprio profile.
    """
    token_a = make_jwt(email="user_a@jobmatch.ai")
    token_b = make_jwt(email="user_b@jobmatch.ai")

    async with AsyncClient(
        base_url=API_GATEWAY_URL,
        headers={"Authorization": f"Bearer {token_a}"},
    ) as client_a:
        # Usuário A cria perfil e job
        await client_a.post("/profile", json={"text": b64("Perfil do usuário A")})
        rj = await client_a.post("/jobs", json=JOB_PAYLOAD)
        job_id_a = rj.json()["job_id"]

    async with AsyncClient(
        base_url=API_GATEWAY_URL,
        headers={"Authorization": f"Bearer {token_b}"},
    ) as client_b:
        # Usuário B tenta acessar job do A — deve retornar 404
        response = await client_b.get(f"/jobs/{job_id_a}/status")
        assert response.status_code == 404


# ── Fluxo completo: perfil + vaga → pronto para análise ──────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_and_job_both_indexed(http_client):
    """
    Fluxo completo pré-análise:
    - Perfil indexado
    - Vaga indexada
    - Ambos INDEXED → sistema pronto para análise no agent_service
    """
    # 1. Cria perfil e vaga
    rp = await http_client.post("/profile", json={"text": b64(
        "Engenheiro Backend Sênior com Python, FastAPI, AWS e PostgreSQL"
    )})
    rj = await http_client.post("/jobs", json=JOB_PAYLOAD)

    assert rp.status_code == 200
    assert rj.status_code == 201
    job_id = rj.json()["job_id"]

    # 2. Aguarda indexação de ambos em paralelo
    await asyncio.gather(
        wait_until_status(http_client, "profile", None, "indexed"),
        wait_until_status(http_client, "job", job_id, "indexed"),
    )

    # 3. Verifica status final de ambos
    rp2 = await http_client.get("/profile")
    rj2 = await http_client.get(f"/jobs/{job_id}/status")

    assert rp2.json()["status"] == "indexed"
    assert rj2.json()["status"] == "indexed"