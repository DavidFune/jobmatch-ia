
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Retorna o datetime atual em UTC com timezone — padrão do sistema."""
    return datetime.now(timezone.utc)