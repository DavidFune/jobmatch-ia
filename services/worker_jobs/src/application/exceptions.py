class JobNotFoundError(Exception):
    """
    Levantada quando a Job do evento não existe no banco.
    Pode indicar race condition ou mensagem órfã na fila.
    Não deve ser reprocessada — vai para DLQ após maxReceiveCount.
    """
