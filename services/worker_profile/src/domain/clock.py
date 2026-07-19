
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Retorna o datetime atual em UTC com timezone — padrão do sistema."""
    return datetime.now(timezone.utc)

def parse_utc(value: str) -> datetime:
    """
    Converte string ISO 8601 para datetime UTC com timezone.
    Mesmo formato retornado por utc_now().
    """
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)