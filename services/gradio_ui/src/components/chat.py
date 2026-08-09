"""
Componente principal de chat — gr.Blocks com ChatInterface.
Compatível com Gradio 6.x.
"""

from __future__ import annotations

import logging

import gradio as gr

from src.api.agent_client import send_message
from src.auth.jwt_helper import generate_token
from src.components.sidebar import build_sidebar, update_sidebar

logger = logging.getLogger(__name__)


def build_chat() -> gr.Blocks:
    """
    Constrói a interface completa do JobMatch AI.

    Layout:
    ┌─────────────────────────────────────────────────────┐
    │  🎯 JobMatch AI                                     │
    ├──────────────┬──────────────────────────────────────┤
    │ Sessão       │  Chat                                │
    │              │  [histórico de mensagens]            │
    │ Perfil: ✅   │                                      │
    │ Vagas: 2     │  ──────────────────────────────────  │
    │ Análise: ✅  │  [ Digite sua mensagem...      ] ▶  │
    └──────────────┴──────────────────────────────────────┘
    """
    with gr.Blocks() as demo:

        gr.Markdown("# 🎯 JobMatch AI\nSeu assistente inteligente de carreira")

        # ── Estado da sessão ──────────────────────────────────────────────────
        state_token        = gr.State(value=None)
        state_profile_id   = gr.State(value=None)
        state_job_count    = gr.State(value=0)
        state_has_analysis = gr.State(value=False)

        with gr.Row():
            # ── Sidebar ───────────────────────────────────────────────────────
            with gr.Column(scale=1):
                gr.Markdown("### 📊 Sessão Atual")
                status_perfil, status_vagas, status_analise = build_sidebar()

                gr.Markdown("---")
                gr.Markdown(
                    "**Como usar:**\n"
                    "- Cadastre seu perfil profissional\n"
                    "- Adicione vagas de interesse\n"
                    "- Peça análise de compatibilidade\n"
                )

            # ── Chat ──────────────────────────────────────────────────────────
            with gr.Column(scale=4):
                chatbot = gr.Chatbot(
                    label="JobMatch AI",
                    height=500,
                    show_label=False,
                    placeholder="Olá! Sou o JobMatch AI. Cadastre seu perfil profissional para começar.",
                )

                with gr.Row():
                    msg_input = gr.Textbox(
                        placeholder="Digite sua mensagem...",
                        show_label=False,
                        scale=9,
                        lines=2,
                        max_lines=6,
                    )
                    send_btn = gr.Button("▶", scale=1, variant="primary")

        # ── Handlers ──────────────────────────────────────────────────────────

        async def on_load() -> str:
            """Gera token JWT no carregamento da página."""
            user_id="720468ed-f7ec-4a98-8bc7-f5e528dc8af9"
            token = generate_token(user_id)
            logger.info(f"Sessão iniciada | token gerado - Usuário: {user_id}")
            return token

        async def on_submit(
            message:      str,
            history:      list,
            token:        str | None,
            profile_id:   str | None,
            job_count:    int,
            has_analysis: bool,
        ) -> tuple:
            """Processa mensagem do usuário e atualiza a interface."""
            if not message.strip():
                return (
                    history, "",
                    token, profile_id, job_count, has_analysis,
                    *update_sidebar(profile_id, job_count, has_analysis),
                )

            if not token:
                token = generate_token()

            # Adiciona mensagem do usuário ao histórico
            history = history + [[message, None]]

            try:
                result = await send_message(message=message, token=token)

                agent_response = result.get("response", "Erro ao processar mensagem.")
                profile_id     = result.get("profile_id") or profile_id
                job_count      = result.get("job_count",    job_count)
                has_analysis   = result.get("has_analysis", has_analysis)

            except Exception as e:
                logger.error("Erro ao chamar agent_service: %s", e)
                agent_response = (
                    "Desculpe, ocorreu um erro ao processar sua mensagem. "
                    "Verifique se o serviço está disponível e tente novamente."
                )

            # Preenche resposta do assistente
            history[-1][1] = agent_response

            return (
                history,
                "",
                token,
                profile_id,
                job_count,
                has_analysis,
                *update_sidebar(profile_id, job_count, has_analysis),
            )

        # ── Bindings ──────────────────────────────────────────────────────────

        demo.load(fn=on_load, outputs=[state_token])

        send_btn.click(
            fn=on_submit,
            inputs=[
                msg_input, chatbot,
                state_token, state_profile_id, state_job_count, state_has_analysis,
            ],
            outputs=[
                chatbot, msg_input,
                state_token, state_profile_id, state_job_count, state_has_analysis,
                status_perfil, status_vagas, status_analise,
            ],
        )

        msg_input.submit(
            fn=on_submit,
            inputs=[
                msg_input, chatbot,
                state_token, state_profile_id, state_job_count, state_has_analysis,
            ],
            outputs=[
                chatbot, msg_input,
                state_token, state_profile_id, state_job_count, state_has_analysis,
                status_perfil, status_vagas, status_analise,
            ],
        )

    return demo