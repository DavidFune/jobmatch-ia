
from dataclasses import dataclass

@dataclass(frozen=True)
class GetJobStatusOutput:
    """
    Retorna apenas os dados necessários para o Gradio atualizar a UI.
    O Gradio exibe o status — error_reason é exibido apenas quando ERROR.
    """
    job_id:       str
    status:       str
    error_reason: str | None