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
    profile_id: str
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
    profile_id: str
    job_id: str


@dataclass(frozen=True)
class DeleteJobOutput:
    """
    Confirma a remoção com o job_id deletado.
    Permite ao caller (Gradio) atualizar a lista sem nova requisição.
    """
    job_id:  str
    deleted: bool
