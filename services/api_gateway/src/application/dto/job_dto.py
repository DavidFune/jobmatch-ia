from dataclasses import dataclass

# --- Inpu/Output --------------------------------------------------------

@dataclass(frozen=True)
class CreateJobInput:
    """
    DTO de entrada do use case create_job

    Strings brutas — a validação de negócio (campos obrigatórios,
    texto não vazio) acontece em Job.create(), não aqui.
    O Application Layer não duplica validações de domínio.
    """

    company: str
    title: str
    original_text: str

@dataclass(frozen=True)
class CreateJobOutput:
    """
    DTO de saída do use case job_create.
 
    Retorna apenas job_id e status — o cliente usa o job_id
    para fazer polling em GET /jobs/{id}/status e acompanhar
    a indexação assíncrona. O objeto Job completo não é retornado
    porque seria payload desnecessário numa operação fire-and-forget.
    """
    job_id:  str
    status:  str

@dataclass(frozen=True)
class DeleteJobInput:
    job_id: str


@dataclass(frozen=True)
class DeleteJobOutput:
    """
    Confirma a remoção com o job_id deletado.
    Permite ao caller (Gradio) atualizar a lista sem nova requisição.
    """
    job_id:  str
    deleted: bool


@dataclass(frozen=True)
class UpdateProfileInput:
    """
    DTO de entrada.
    text é o conteúdo profissional completo — sempre substituição integral.
    """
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