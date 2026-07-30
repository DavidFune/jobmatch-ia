"""
Router FastAPI — endpoint conversacional do agente LangGraph.

POST /agent/chat
    Recebe mensagem em linguagem natural
    Executa o grafo LangGraph completo (classify → route → ação → format)
    Retorna resposta do agente + estado da sessão

O Gradio chama este endpoint a cada mensagem do usuário,
mantendo o session_id fixo durante toda a conversa.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.schemas import ChatRequest, ChatResponse
from src.application.chat import ChatInput, ChatUseCase
from src.infrastructure.repositories.sqlalchemy.database import get_session
from src.infrastructure.repositories.sqlalchemy.sqlalchemy_session_repository import (
    SQLAlchemySessionRepository,
)

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post(
    "/chat",
    response_model=ChatResponse,
    status_code=200,
    summary="Enviar mensagem ao agente JobMatch AI",
    description="""
Processa uma mensagem em linguagem natural e retorna a resposta do agente.

O agente mantém o contexto da conversa via `session_id` — o Gradio
deve gerar um UUID único por conversa e reutilizá-lo em todas
as mensagens da mesma sessão.

**Intenções suportadas:**
- Cadastrar perfil profissional
- Adicionar informações ao perfil (cursos, certificações, experiências)
- Deletar perfil
- Cadastrar vagas para análise
- Analisar compatibilidade com vagas
- Consultar status do perfil e vagas
    """,
    responses={
        200: {"description": "Resposta do agente processada com sucesso"},
        503: {"description": "LLM ou serviço de embedding indisponível"},
    },
)
async def chat(
    body:    ChatRequest,
    session: AsyncSession = Depends(get_session),
) -> ChatResponse:
    """
    Exemplos de mensagens suportadas:

    - "Quero cadastrar meu perfil profissional: [texto do perfil]"
    - "Acabei de terminar um bootcamp de AWS, quero adicionar ao meu perfil"
    - "Cadastre essa vaga: [descrição da vaga]"
    - "Analise minha compatibilidade com a última vaga"
    - "Qual o status do meu perfil?"
    - "Apague meu perfil"
    """
    use_case = ChatUseCase(
        session_repository=SQLAlchemySessionRepository(session),
        db_session=session,
    )

    output = await use_case.execute(ChatInput(
        session_id=body.session_id,
        message=body.message,
    ))

    return ChatResponse(
        session_id=output.session_id,
        response=output.response,
        intent=output.intent,
        profile_id=output.profile_id,
        job_count=output.job_count,
        has_analysis=output.has_analysis,
    )