"""
Testes de integração HTTP — rotas de Profile.

Cenários cobertos:
    POST   /profile        → criação, evento ProfileUpdated publicado
    POST   /profile/append → incremento, mesmo evento ProfileUpdated publicado
    GET    /profile        → consulta status atual
    DELETE /profile        → deleção, evento ProfileDeleted publicado

Pré-requisito:
    docker-compose up -d postgres-test localstack-test
"""

from __future__ import annotations

import json

import pytest

from src.api.tests.integration.http.conftest import b64, receive_messages


PROFILE_TEXT = "Engenheiro Backend Sênior com 6 anos de experiência em Python e AWS"
APPEND_TEXT  = "Certificação AWS Solutions Architect Associate concluída em 2026"


# ── POST /profile ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_profile_returns_200(http_client):
    """POST /profile deve retornar 200 com profile_id e status queued."""
    response = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})

    assert response.status_code == 200
    data = response.json()
    assert "profile_id" in data
    assert data["status"]         == "queued"
    assert data["is_new_profile"] is True


@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_profile_publishes_profile_updated_event(
    http_client, sqs_client, queue_urls
):
    """POST /profile deve publicar ProfileUpdated na fila-perfil."""
    await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})

    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1

    event = json.loads(messages[0]["Body"])
    assert event["type"] == "ProfileUpdated"
    assert event["payload"]["profile_text"] == PROFILE_TEXT


@pytest.mark.asyncio
@pytest.mark.integration
async def test_update_profile_replaces_existing(http_client):
    """Segunda chamada a POST /profile deve substituir o perfil existente."""
    r1 = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    r2 = await http_client.post("/profile", json={"text": b64("Novo perfil completo")})

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json()["profile_id"] == r2.json()["profile_id"]
    assert r2.json()["is_new_profile"] is False


@pytest.mark.asyncio
@pytest.mark.integration
async def test_create_profile_validates_empty_text(http_client):
    """POST /profile com texto vazio deve retornar 422."""
    response = await http_client.post("/profile", json={"text": b64("")})
    assert response.status_code == 422


# ── POST /profile/append ──────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_append_profile_returns_200(http_client):
    """POST /profile/append deve retornar 200 com mesmo profile_id."""
    create = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    pid    = create.json()["profile_id"]

    response = await http_client.post("/profile/append", json={"text": b64(APPEND_TEXT)})

    assert response.status_code == 200
    data = response.json()
    assert data["profile_id"]    == pid
    assert data["is_new_profile"] is False


@pytest.mark.asyncio
@pytest.mark.integration
async def test_append_profile_publishes_profile_updated_event(
    http_client, sqs_client, queue_urls
):
    """
    POST /profile/append deve publicar ProfileUpdated (não ProfileAppended)
    com texto completo (anterior + novo) na fila-perfil.
    """
    await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    await http_client.post("/profile/append", json={"text": b64(APPEND_TEXT)})

    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1

    event = json.loads(messages[0]["Body"])
    assert event["type"] == "ProfileUpdated"

    # Texto completo deve conter tanto o original quanto o append
    profile_text = event["payload"]["profile_text"]
    assert PROFILE_TEXT in profile_text
    assert APPEND_TEXT  in profile_text


@pytest.mark.asyncio
@pytest.mark.integration
async def test_append_without_profile_creates_new(http_client):
    """
    POST /profile/append sem perfil existente deve criar um novo.
    """
    response = await http_client.post("/profile/append", json={"text": b64(APPEND_TEXT)})

    assert response.status_code == 200
    assert response.json()["is_new_profile"] is True


# ── GET /profile ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_profile_returns_404_when_not_exists(http_client):
    """GET /profile sem perfil cadastrado deve retornar 404."""
    response = await http_client.get("/profile")
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.integration
async def test_get_profile_returns_queued_after_create(http_client):
    """Status inicial do perfil deve ser queued."""
    create = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    pid    = create.json()["profile_id"]

    response = await http_client.get("/profile")

    assert response.status_code == 200
    data = response.json()
    assert data["profile_id"] == pid
    assert data["status"]     == "queued"


# ── DELETE /profile ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_profile_returns_200(http_client):
    """DELETE /profile deve retornar 200 com deleted: true."""
    create = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    pid    = create.json()["profile_id"]

    response = await http_client.delete("/profile")

    assert response.status_code == 200
    data = response.json()
    assert data["profile_id"] == pid
    assert data["deleted"]    is True


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_profile_publishes_profile_deleted_event(
    http_client, sqs_client, queue_urls
):
    """DELETE /profile deve publicar ProfileDeleted na fila-perfil."""
    create = await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    pid    = create.json()["profile_id"]
    sqs_client.purge_queue(QueueUrl=queue_urls["profile"])

    await http_client.delete("/profile")

    messages = receive_messages(sqs_client, queue_urls["profile"])
    assert len(messages) == 1

    event = json.loads(messages[0]["Body"])
    assert event["type"]               == "ProfileDeleted"
    assert event["payload"]["profile_id"] == pid


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_profile_makes_get_return_404(http_client):
    """Após deleção, GET /profile deve retornar 404."""
    await http_client.post("/profile", json={"text": b64(PROFILE_TEXT)})
    await http_client.delete("/profile")

    response = await http_client.get("/profile")
    assert response.status_code == 404


@pytest.mark.asyncio
@pytest.mark.integration
async def test_delete_nonexistent_profile_returns_404(http_client):
    """DELETE /profile sem perfil cadastrado deve retornar 404."""
    response = await http_client.delete("/profile")
    assert response.status_code == 404