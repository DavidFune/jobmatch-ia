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

Pré-requisitos:
    docker-compose up -d postgres-test localstack-test ollama-test
    worker_jobs: PYTHONPATH=src uv run python3 src/main.py
    api-gateway: PYTHONPATH=src uv run uvicorn src.main:app --port 8000
"""

from __future__ import annotations

import pytest

from src.api.tests.e2e.conftest import b64, wait_until_status

JOB_PAYLOAD = {
    "company": "TechCorp AI",
    "title":   "Engenheiro Backend Python Sênior",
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
    POST /jobs → workers indexam → worker-gateway atualiza → status INDEXED.
    """
    # 1. Cria job
    response = await http_client.post("/jobs", json=JOB_PAYLOAD)
    assert response.status_code == 201
    job_id = response.json()["job_id"]
    assert response.json()["status"] == "queued"

    # 2. Aguarda indexação completa
    await wait_until_status(http_client, "job", job_id, "indexed")

    # 3. Verifica status final
    response = await http_client.get(f"/jobs/{job_id}/status")
    assert response.status_code == 200
    assert response.json()["status"] == "indexed"


# ── Múltiplas vagas ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_multiple_jobs_indexed_independently(http_client):
    """
    Múltiplas vagas devem ser indexadas independentemente.
    """
    import asyncio

    # 1. Cria duas vagas
    r1 = await http_client.post("/jobs", json=JOB_PAYLOAD)
    r2 = await http_client.post("/jobs", json={
        **JOB_PAYLOAD,
        "title": "Desenvolvedor Python Pleno",
    })
    job_id_1 = r1.json()["job_id"]
    job_id_2 = r2.json()["job_id"]

    # 2. Aguarda indexação das duas
    await asyncio.gather(
        wait_until_status(http_client, "job", job_id_1, "indexed"),
        wait_until_status(http_client, "job", job_id_2, "indexed"),
    )

    # 3. Verifica as duas indexadas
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
    # 1. Cria e aguarda indexação
    r1 = await http_client.post("/jobs", json=JOB_PAYLOAD)
    job_id = r1.json()["job_id"]
    await wait_until_status(http_client, "job", job_id, "indexed")

    # 2. Deleta
    r2 = await http_client.delete(f"/jobs/{job_id}")
    assert r2.status_code == 200
    assert r2.json()["deleted"] is True

    # 3. Verifica que não existe mais
    response = await http_client.get(f"/jobs/{job_id}/status")
    assert response.status_code == 404


# ── Fluxo completo: perfil + vaga → pronto para análise ──────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_profile_and_job_both_indexed(http_client):
    """
    Fluxo completo pré-análise:
    - Perfil indexado
    - Vaga indexada
    - Ambos com status INDEXED → sistema pronto para análise

    Este é o estado que o agent_service espera antes de chamar
    o AnalyzeJobUseCase.
    """
    import asyncio

    # 1. Cria perfil e vaga em paralelo
    rp, rj = await asyncio.gather(
        http_client.post("/profile", json={"text": b64(
            "Engenheiro Backend Sênior com Python, FastAPI, AWS e PostgreSQL"
        )}),
        http_client.post("/jobs", json=JOB_PAYLOAD),
    )
    assert rp.status_code == 200
    assert rj.status_code == 201

    job_id = rj.json()["job_id"]

    # 2. Aguarda indexação de ambos em paralelo
    await asyncio.gather(
        wait_until_status(http_client, "profile", None, "indexed"),
        wait_until_status(http_client, "job", job_id, "indexed"),
    )

    # 3. Verifica status final de ambos
    profile_response = await http_client.get("/profile")
    job_response     = await http_client.get(f"/jobs/{job_id}/status")

    assert profile_response.json()["status"] == "indexed"
    assert job_response.json()["status"]     == "indexed"