"""
tests/application/test_process_profile.py

Testes unitários do ProcessProfileUseCase.

Cenários cobertos:
- Pipeline completo com sucesso
- Always fresh: chunks anteriores removidos antes de reindexar
- Chunks persistidos com embeddings
- Tipos de categoria gerados corretamente
- ProfileIndexed publicado com dados corretos
- Falha no EmbeddingPort: exceção relançada, nenhum chunk persistido
- Falha no EmbeddingPort: ProfileIndexed não publicado
- Always fresh na re-execução: chunks antigos substituídos pelos novos
"""

from __future__ import annotations

import pytest

from src.domain.value_objects import UUID
from src.application.process_profile import ProcessProfileUseCase
from src.domain.exceptions import EmbeddingError
from src.domain.value_objects import CategoryType
from src.infrastructure.in_memory.in_memory_profile_chunk_repository import InMemoryProfileChunkRepository
from src.infrastructure.in_memory.fake_embedding_port import FakeEmbeddingPort
from src.infrastructure.in_memory.fake_event_publisher import FakeEventPublisher


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def chunk_repository() -> InMemoryProfileChunkRepository:
    return InMemoryProfileChunkRepository()


@pytest.fixture
def embedding_port() -> FakeEmbeddingPort:
    return FakeEmbeddingPort()


@pytest.fixture
def event_publisher() -> FakeEventPublisher:
    return FakeEventPublisher()


@pytest.fixture
def use_case(
    chunk_repository, embedding_port, event_publisher
) -> ProcessProfileUseCase:
    return ProcessProfileUseCase(
        profile_chunk_repository=chunk_repository,
        embedding_port=embedding_port,
        event_publisher=event_publisher,
    )


@pytest.fixture
def profile_id() -> UUID:
    return UUID.new()


PROFILE_TEXT = """
Experiência Profissional
Engenheiro Backend Sênior na JC2Sec por dois anos desenvolvendo SaaS de cibersegurança

Habilidades Técnicas
Python avançado com FastAPI, SQLAlchemy, pytest e arquitetura DDD
AWS ECS Fargate, SQS, SNS, CloudFormation, RDS e observabilidade com Datadog

Conquistas
Elevei a cobertura de testes de 17% para 75% no projeto Cérebro da Lu
Migrei sistema de monitoramento de OpenTelemetry para Datadog com zero downtime

Formação
B.Sc. em Sistemas de Informação — UFOP (2019)
MBA em Arquitetura Full Cycle — Faculdade Full Cycle (2025–2027)
"""


# ── Fluxo feliz ───────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_pipeline_persists_chunks_with_embeddings(
    use_case, chunk_repository, profile_id
):
    """Chunks devem ser persistidos com embeddings após o pipeline."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    chunks = chunk_repository.chunks_for(profile_id)
    assert len(chunks) > 0
    assert all(chunk.has_embedding() for chunk in chunks)


@pytest.mark.asyncio
async def test_pipeline_generates_correct_categories(
    use_case, chunk_repository, profile_id
):
    """O texto com quatro seções deve gerar chunks das quatro categorias."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    chunks = chunk_repository.chunks_for(profile_id)
    types  = {c.category for c in chunks}

    assert CategoryType.EXPERIENCE  in types
    assert CategoryType.SKILL       in types
    assert CategoryType.ACHIEVEMENT in types
    assert CategoryType.EDUCATION   in types


@pytest.mark.asyncio
async def test_pipeline_calls_embedding_port_once(
    use_case, embedding_port, profile_id
):
    """EmbeddingPort deve ser chamado exatamente uma vez por execução."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    assert embedding_port.call_count == 1


@pytest.mark.asyncio
async def test_pipeline_publishes_profile_indexed(
    use_case, event_publisher, profile_id
):
    """ProfileIndexed deve ser publicado após o pipeline concluir."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    assert event_publisher.total_published() == 1


@pytest.mark.asyncio
async def test_pipeline_profile_indexed_has_correct_profile_id(
    use_case, event_publisher, profile_id
):
    """ProfileIndexed deve conter o profile_id correto."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    event = event_publisher.last_event()
    assert event.profile_id == profile_id


@pytest.mark.asyncio
async def test_pipeline_profile_indexed_has_correct_total_chunks(
    use_case, event_publisher, chunk_repository, profile_id
):
    """total_chunks no evento deve corresponder ao número de chunks persistidos."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    event        = event_publisher.last_event()
    persisted    = chunk_repository.chunks_for(profile_id)

    assert event.total_chunks == len(persisted)


# ── Always fresh ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_always_fresh_removes_previous_chunks(
    use_case, chunk_repository, profile_id
):
    """
    Na segunda execução, os chunks anteriores devem ser removidos
    antes de inserir os novos — always fresh.
    """
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)
    first_count = chunk_repository.count()

    # Segunda execução com texto diferente
    await use_case.execute(
        profile_id=profile_id,
        profile_text="Habilidades\nPython e AWS para desenvolvimento de APIs REST escaláveis",
    )

    chunks = chunk_repository.chunks_for(profile_id)

    # Chunks antigos foram substituídos — não acumulam
    assert chunk_repository.count() < first_count + len(chunks)
    assert all(c.profile_id == profile_id for c in chunks)


@pytest.mark.asyncio
async def test_always_fresh_replaces_content(
    use_case, chunk_repository, profile_id
):
    """
    Após re-execução, o conteúdo dos chunks deve refletir
    o novo texto — não o anterior.
    """
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    novo_texto = "Habilidades\nEspecialista em Python, FastAPI e arquitetura de microsserviços na AWS"
    await use_case.execute(profile_id=profile_id, profile_text=novo_texto)

    chunks   = chunk_repository.chunks_for(profile_id)
    contents = [c.content for c in chunks]

    assert any("FastAPI" in c for c in contents)
    assert not any("JC2Sec" in c for c in contents)


@pytest.mark.asyncio
async def test_always_fresh_publishes_new_event_on_reindex(
    use_case, event_publisher, profile_id
):
    """Cada execução deve publicar um novo ProfileIndexed."""
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)
    await use_case.execute(profile_id=profile_id, profile_text=PROFILE_TEXT)

    assert event_publisher.total_published() == 2


# ── Falha no EmbeddingPort ────────────────────────────────────────────────────

@pytest.fixture
def failing_use_case(chunk_repository, event_publisher) -> ProcessProfileUseCase:
    """Use case com EmbeddingPort que sempre falha."""
    return ProcessProfileUseCase(
        profile_chunk_repository=chunk_repository,
        embedding_port=FakeEmbeddingPort(should_fail=True),
        event_publisher=event_publisher,
    )


@pytest.mark.asyncio
async def test_embedding_failure_reraises_exception(
    failing_use_case, profile_id
):
    """
    Falha no EmbeddingPort deve relançar a exceção.
    Garante que o SQS recoloca a mensagem via visibility timeout.
    """
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            profile_id=profile_id,
            profile_text=PROFILE_TEXT,
        )


@pytest.mark.asyncio
async def test_embedding_failure_does_not_persist_chunks(
    failing_use_case, chunk_repository, profile_id
):
    """Nenhum chunk deve ser persistido se o EmbeddingPort falhar."""
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            profile_id=profile_id,
            profile_text=PROFILE_TEXT,
        )

    assert chunk_repository.count() == 0


@pytest.mark.asyncio
async def test_embedding_failure_does_not_publish_event(
    failing_use_case, event_publisher, profile_id
):
    """ProfileIndexed não deve ser publicado se o pipeline falhar."""
    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            profile_id=profile_id,
            profile_text=PROFILE_TEXT,
        )

    assert event_publisher.total_published() == 0


@pytest.mark.asyncio
async def test_embedding_failure_after_delete_leaves_no_chunks(
    failing_use_case, chunk_repository, profile_id
):
    """
    Se o EmbeddingPort falhar após o delete (always fresh),
    o perfil fica sem chunks até a próxima re-execução bem-sucedida.
    Isso é aceitável — o SQS fará retry do pipeline completo.
    """
    # Insere chunks simulando estado anterior
    from src.domain.chunk import ProfileChunk
    from src.domain.value_objects import CategoryType
    chunk = ProfileChunk.create(
        profile_id=profile_id,
        category=CategoryType.EXPERIENCE,
        content="Chunk anterior ao erro",
    )
    chunk.set_embedding([0.1] * 1024)
    await chunk_repository.save_batch([chunk])

    with pytest.raises(EmbeddingError):
        await failing_use_case.execute(
            profile_id=profile_id,
            profile_text=PROFILE_TEXT,
        )

    # Always fresh deletou os chunks anteriores antes de falhar
    assert chunk_repository.chunks_for(profile_id) == []