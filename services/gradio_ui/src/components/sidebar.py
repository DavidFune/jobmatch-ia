"""
Componente sidebar — exibe o estado atual da sessão do usuário.
"""

from __future__ import annotations

import gradio as gr


def build_sidebar() -> tuple[gr.Markdown, gr.Markdown, gr.Markdown]:
    """
    Constrói os componentes de status da sidebar.

    Returns:
        Tupla com (status_perfil, status_vagas, status_analise)
    """
    status_perfil  = gr.Markdown("**Perfil:** Não cadastrado", elem_id="status-perfil", min_height=10)
    status_vagas   = gr.Markdown("**Vagas:** 0 cadastradas",   elem_id="status-vagas")
    status_analise = gr.Markdown("**Análise:** Nenhuma",       elem_id="status-analise")

    return status_perfil, status_vagas, status_analise


def update_sidebar(
    profile_id:   str | None,
    job_count:    int,
    has_analysis: bool,
) -> tuple[str, str, str]:
    """
    Atualiza os textos do sidebar com o estado atual da sessão.
    Chamado após cada resposta do agente.
    """
    perfil  = f"**Perfil:** {'✅ Indexado' if profile_id else '❌ Não cadastrado'}"
    vagas   = f"**Vagas:** {job_count} cadastrada{'s' if job_count != 1 else ''}"
    analise = f"**Análise:** {'✅ Disponível' if has_analysis else '—'}"

    return perfil, vagas, analise