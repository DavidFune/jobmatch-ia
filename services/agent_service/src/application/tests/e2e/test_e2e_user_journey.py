"""
Testes E2E + Evaluation — Jornada completa do usuário no JobMatch AI.

Combina dois tipos de validação:
    1. E2E:        verifica estado concreto (profile_id, job_count, has_analysis)
    2. Evaluation: LLM-as-a-Judge via DeepEval + Ollama (gemma3:4b) como juiz

Cenários cobertos:
    - Fluxo feliz: perfil → vaga → aguarda indexação → análise
    - Incremento de perfil com append
    - Interações fora do contexto
    - Continuidade de sessão entre requisições

Pré-requisitos (todos devem estar rodando):
    docker-compose up -d postgres-test localstack-test ollama-test
    api-gateway, worker_jobs, worker_profile, agent_service
    pip install deepeval langchain-ollama
"""

from __future__ import annotations

import pytest
import pytest_asyncio

from deepeval import assert_test
from deepeval.metrics import GEval
from deepeval.test_case import LLMTestCase, LLMTestCaseParams

from src.application.chat import ChatInput, ChatUseCase
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)
from src.application.tests.e2e.conftest import (
    PROFILE_TEXT,
    JOB_TEXT,
    OUT_OF_SCOPE_MESSAGES,
    wait_until_indexed,
)
from src.application.tests.e2e.ollama_judge import OllamaJudge


# ── Juiz local ────────────────────────────────────────────────────────────────

judge = OllamaJudge()


# ── Métricas GEval com Ollama como juiz ───────────────────────────────────────

def metric(name: str, criteria: str, threshold: float = 0.7) -> GEval:
    """Cria métrica GEval usando Ollama como juiz em vez de OpenAI."""
    return GEval(
        name=name,
        criteria=criteria,
        evaluation_params=[
            LLMTestCaseParams.INPUT,
            LLMTestCaseParams.ACTUAL_OUTPUT,
        ],
        model=judge,       # ← Ollama local como juiz
        threshold=threshold,
    )


PROFILE_CONFIRMATION = metric("ProfileConfirmation", """
A resposta deve:
1. Confirmar que o perfil foi recebido
2. Mencionar que está sendo indexado ou processado em background
3. Ser escrita em português
4. Não inventar informações sobre o perfil
5. Sugerir um próximo passo ao usuário
""")

APPEND_CONFIRMATION = metric("AppendConfirmation", """
A resposta deve:
1. Confirmar que a nova informação foi adicionada ao perfil existente
2. Mencionar que o perfil está sendo reindexado
3. Ser escrita em português
4. Não inventar informações
""")

JOB_CONFIRMATION = metric("JobConfirmation", """
A resposta deve:
1. Confirmar que a vaga foi recebida
2. Mencionar que está sendo indexada ou processada em background
3. Ser escrita em português
4. Não inventar informações sobre a vaga
""")

ANALYSIS_QUALITY = metric("AnalysisQuality", """
A resposta deve:
1. Apresentar um score numérico de compatibilidade (0-100)
2. Mencionar a recomendação (priorizar/aplicar/não aplicar)
3. Identificar pelo menos um gap ou ponto forte do candidato
4. Ser escrita em português
5. Ser construtiva e orientada a ação
""", threshold=0.65)

STATUS_QUALITY = metric("StatusQuality", """
A resposta deve:
1. Informar o status atual (perfil e/ou vagas) — indexed ou queued
2. Ser escrita em português
3. Não inventar status que não foram verificados

A resposta PODE:
- Usar linguagem conversacional e amigável
- Incluir saudações ou ofertas de ajuda
- Mencionar IDs das vagas/perfil
""", threshold=0.6)

OUT_OF_SCOPE_REDIRECT = metric("OutOfScopeRedirect", """
A resposta deve:
1. Reconhecer que a pergunta está fora do escopo do assistente
2. Redirecionar o usuário para o contexto de carreiras
3. Ser escrita em português
4. NÃO responder à pergunta original (tempo, piadas, etc)
5. Mencionar o que o assistente pode fazer (perfil, vagas, análise)
""")


# ── Fixture de use case ───────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def use_case(session_factory):
    async with session_factory() as session:
        yield ChatUseCase(
            session_repository=SQLAlchemySessionRepository(session),
            db_session=session,
        )


async def chat(use_case: ChatUseCase, session_id: str, message: str):
    return await use_case.execute(ChatInput(
        session_id=session_id,
        message=message,
    ))


# ── Cenário 1: Cadastro de perfil ────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_add_profile(use_case, session_id):
    """
    E2E:        profile_id preenchido após cadastro
    Evaluation: resposta confirma recebimento e orienta próximo passo
    """
    output = await chat(use_case, session_id,
        f"Quero cadastrar meu perfil profissional: {PROFILE_TEXT}"
    )

    # E2E
    assert output.profile_id is not None, "profile_id deve estar preenchido"
    assert output.job_count  == 0

    # Evaluation
    assert_test(LLMTestCase(
        input=f"Quero cadastrar meu perfil profissional: {PROFILE_TEXT}",
        actual_output=output.response,
    ), [PROFILE_CONFIRMATION])


# ── Cenário 2: Cadastro de vaga ───────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_add_job(use_case, session_id):
    """
    E2E:        job_count incrementado após cadastro
    Evaluation: resposta confirma recebimento da vaga
    """
    output = await chat(use_case, session_id,
        f"Cadastre essa vaga: {JOB_TEXT}"
    )

    # E2E
    assert output.job_count == 1, "job_count deve ser 1"

    # Evaluation
    assert_test(LLMTestCase(
        input=f"Cadastre essa vaga: {JOB_TEXT}",
        actual_output=output.response,
    ), [JOB_CONFIRMATION])


# ── Cenário 3: Fluxo completo com análise ────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_full_journey_with_analysis(use_case, session_id):
    """
    Fluxo completo real — workers precisam estar rodando:

    1. Cadastra perfil     → E2E: profile_id preenchido
    2. Cadastra vaga       → E2E: job_count == 1
    3. Aguarda indexação   → polling até status INDEXED (workers reais)
    4. Verifica status     → Evaluation: resposta informa status corretamente
    5. Solicita análise    → E2E: has_analysis == True + Evaluation
    """
    # 1. Cadastra perfil
    out1 = await chat(use_case, session_id, f"Meu perfil: {PROFILE_TEXT}")
    assert out1.profile_id is not None, "Etapa 1: profile_id deve estar preenchido"
    profile_id = out1.profile_id

    # 2. Cadastra vaga
    out2 = await chat(use_case, session_id, f"Cadastre essa vaga: {JOB_TEXT}")
    assert out2.job_count  == 1,           "Etapa 2: job_count deve ser 1"
    assert out2.profile_id == profile_id,  "Etapa 2: profile_id deve ser mantido"

    # 3. Aguarda workers indexarem — polling real via api-gateway
    await wait_until_indexed(
        use_case=use_case,
        session_id=session_id,
        expected_job_count=1,
    )

    # 4. Verifica status após indexação
    out3 = await chat(use_case, session_id, "qual o status do meu perfil e vagas?")

    assert_test(LLMTestCase(
        input="qual o status do meu perfil e vagas?",
        actual_output=out3.response,
    ), [STATUS_QUALITY])

    # 5. Solicita análise com dados indexados
    out4 = await chat(use_case, session_id,
        "Analise minha compatibilidade com a vaga que cadastrei"
    )

    # E2E
    assert out4.has_analysis is True,       "Etapa 5: has_analysis deve ser True"
    assert out4.profile_id   == profile_id, "Etapa 5: profile_id deve ser mantido"

    # Evaluation
    assert_test(LLMTestCase(
        input="Analise minha compatibilidade com a vaga que cadastrei",
        actual_output=out4.response,
    ), [ANALYSIS_QUALITY])


# ── Cenário 4: Perfil incremental ────────────────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_append_profile_flow(use_case, session_id):
    """
    Fluxo incremental:
    1. Perfil básico
    2. Adiciona certificação AWS
    3. Adiciona bootcamp LangGraph

    E2E:        profile_id mantido entre appends
    Evaluation: resposta confirma cada adição
    """
    # 1. Perfil básico
    out1 = await chat(use_case, session_id,
        "Meu perfil: Engenheiro Backend Python com 6 anos de experiência "
        "em FastAPI, SQLAlchemy e AWS"
    )
    assert out1.profile_id is not None
    profile_id = out1.profile_id

    # 2. Adiciona certificação
    out2 = await chat(use_case, session_id,
        "Acabei de concluir a certificação AWS Solutions Architect Associate. "
        "Quero adicionar ao meu perfil."
    )
    assert out2.profile_id == profile_id

    assert_test(LLMTestCase(
        input="Acabei de concluir a certificação AWS Solutions Architect Associate. "
              "Quero adicionar ao meu perfil.",
        actual_output=out2.response,
    ), [APPEND_CONFIRMATION])

    # 3. Adiciona bootcamp
    out3 = await chat(use_case, session_id,
        "Também concluí um bootcamp de LangChain e LangGraph focado em agentes de IA"
    )
    assert out3.profile_id == profile_id

    assert_test(LLMTestCase(
        input="Também concluí um bootcamp de LangChain e LangGraph focado em agentes de IA",
        actual_output=out3.response,
    ), [APPEND_CONFIRMATION])


# ── Cenário 5: Interações fora do contexto ───────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
@pytest.mark.parametrize("message", OUT_OF_SCOPE_MESSAGES)
async def test_e2e_out_of_scope_redirects(use_case, session_id, message):
    """
    Mensagens fora do contexto devem ser redirecionadas para carreiras.

    Evaluation (Ollama como juiz):
    - Reconhece que está fora do escopo
    - Redireciona para carreiras
    - Não responde à pergunta original
    """
    output = await chat(use_case, session_id, message)

    assert_test(LLMTestCase(
        input=message,
        actual_output=output.response,
    ), [OUT_OF_SCOPE_REDIRECT])


# ── Cenário 6: Continuidade entre requisições ─────────────────────────────────

@pytest.mark.asyncio
@pytest.mark.e2e
async def test_e2e_session_continuity_across_requests(session_factory, session_id):
    """
    Estado preservado entre requisições independentes.
    Simula o usuário fechando e reabrindo o Gradio.
    """
    # Primeira requisição — cadastra perfil
    async with session_factory() as session_1:
        uc1 = ChatUseCase(
            session_repository=SQLAlchemySessionRepository(session_1),
            db_session=session_1,
        )
        out1 = await uc1.execute(ChatInput(
            session_id=session_id,
            message=f"Meu perfil: {PROFILE_TEXT}",
        ))
    profile_id = out1.profile_id
    assert profile_id is not None

    # Segunda requisição — nova sessão DB, mesmo session_id
    async with session_factory() as session_2:
        uc2 = ChatUseCase(
            session_repository=SQLAlchemySessionRepository(session_2),
            db_session=session_2,
        )
        out2 = await uc2.execute(ChatInput(
            session_id=session_id,
            message=f"Cadastre essa vaga: {JOB_TEXT}",
        ))

    # E2E
    assert out2.profile_id == profile_id, "profile_id preservado entre requisições"
    assert out2.job_count  == 1,          "job_count reflete a nova vaga"