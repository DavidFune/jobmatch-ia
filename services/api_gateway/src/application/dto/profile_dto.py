from dataclasses import dataclass

@dataclass(frozen=True)
class UpdateProfileInput:
    """
    DTO de entrada.
    text é o conteúdo profissional completo — sempre substituição integral.
    """
    user_id: str
    text: str


@dataclass(frozen=True)
class UpdateProfileOutput:
    """
    DTO de saída.

    Retorna profile_id, status e se foi criação ou atualização.
    O Gradio exibe apenas o status — is_new_profile é informação
    de diagnóstico útil para logs e debugging.
    """
    profile_id:     str
    status:         str
    is_new_profile: bool