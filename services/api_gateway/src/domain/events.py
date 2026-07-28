"""

Domain Events do Catalog Context e Profile Context.

Princípios aplicados:
- Carregam apenas o payload necessário para os consumers agirem
  sem precisar consultar o banco novamente.
- event_id garante idempotência no consumer: se a mesma mensagem
  for entregue duas vezes pelo SQS (at-least-once delivery),
  o consumer pode verificar se já processou aquele event_id.
- occurred_at registra quando o fato aconteceu no domínio,
  não quando foi publicado na fila (que pode ser diferente).

Fluxo de publicação:
    Domain Event (aqui) → Application Layer serializa → SQS publica
    Worker consome SQS → deserializa → processa
"""

from __future__ import annotations
from dataclasses import dataclass
from src._common.domain.events import DomainEvent
from src._common.domain.value_objects import UUID
from src.domain.exceptions import UnknownEventError
from datetime import datetime

# ---- Catalog Context Events -----------------------------------------------------------------

@dataclass(frozen=True)

class JobCreated(DomainEvent):

    """
    Publicado quando uma nova Job é cadastrada com sucesso.
 
    Consumer: worker-jobs
    Ação esperada: fazer chunking semântico do original_text,
                   gerar embeddings e persistir no PGVector,
                   atualizar status da Job para INDEXED.
 
    Payload mínimo necessário para o worker agir sem consultar o banco:
    - job_id: para atualizar o status ao final do processamento
    - company + title: para contexto no chunking semântico
    - original_text: conteúdo a ser indexado
    """
    job_id:        str = ""
    company:       str = ""
    title:         str = ""
    original_text: str = ""

@dataclass(frozen=True)
class JobDeleted(DomainEvent):
    """
    Publicado quando uma Job é removida pelo usuário.
 
    Consumer: worker-jobs (limpeza de chunks no PGVector)
    Ação esperada: remover todos os chunks associados a este job_id.
 
    Nota: as Analyses associadas NÃO são removidas automaticamente —
    elas têm ciclo de vida independente e só são deletadas por ação
    explícita do usuário. O Matching Context ignora este evento.
    """
    job_id: str = ""


@dataclass(frozen=True)
class ProfileUpdated(DomainEvent):
    """
    Publicado quando o Profile é criado ou atualizado com novo texto.
 
    Consumer: worker-profile
    Ação esperada (always fresh):
        1. Remover TODOS os chunks anteriores do PGVector
        2. Fazer chunking do novo texto por categoria
        3. Gerar embeddings para cada chunk
        4. Persistir novos chunks no PGVector
        5. Notificar conclusão via ProfileIndexed
 
    O profile_id permite ao worker atualizar o status ao final.
    O profile_text é o conteúdo completo — o worker não precisa
    buscar no banco, o payload é autossuficiente.
    """
    profile_id:   str = ""
    profile_text: str = ""

@dataclass(frozen=True)
class ProfileAppended(DomainEvent):
    """
    Worker_profile executa always fresh com texto completo (anterior + novo).
    Usado quando o usuário incrementa o perfil sem substituir tudo.
 
    profile_text:  texto COMPLETO (anterior + novo) — worker reindexo tudo
    appended_text: só o trecho novo — para auditoria e display no Gradio
    """
    profile_id:    str = ""
    profile_text:  str = ""  # texto completo para o worker
    appended_text: str = ""  # só o incremento para auditoria

@dataclass(frozen=True)
class ProfileDeleted(DomainEvent):
    """
    Worker_profile remove todos os chunks do perfil do PGVector.
    Publicado quando o usuário apaga o perfil — evita chunks órfãos.
    """
    profile_id: str = ""

@dataclass(frozen=True)
class ProfileIndexed(DomainEvent):
    """
    Publicado pelo worker-profile após concluir a indexação com sucesso.
 
    Consumer: api-gateway (atualiza status do Profile para INDEXED)
 
    total_chunks permite ao domínio registrar quantos fragmentos
    foram gerados — informação útil para diagnóstico e para o
    Matching Context saber o volume de contexto disponível.
    """
    profile_id:   str = ""
    total_chunks: int = 0

@dataclass(frozen=True)
class JobIndexed(DomainEvent):
    """
    Publicado pelo worker-jobs após concluir a indexação com sucesso.
 
    Consumer: api-gateway (atualiza status do Job para INDEXED)
 
    total_chunks permite ao domínio registrar quantos fragmentos
    foram gerados — informação útil para diagnóstico e para o
    Matching Context saber o volume de contexto disponível.
    """
    job_id:       str = ""
    total_chunks: int = 0

@dataclass(frozen=True)
class JobChunksDeleted(DomainEvent):
    """
    Publicado pelo api-gateway após deletar o Job com sucesso.
 
    Publisher: api-gateway (envia para fila queue-jobs)
    
    job_id permite identificar qual job os chunks estava relacionados
    """
    job_id: str = ""
# ---- Serialização ---------------------------------------------------------------------

def serialize_event(event: DomainEvent) -> dict:
    """
    Serializa um Domain Event para dict — pronto para publicação no SQS.
 
    O campo 'type' permite ao consumer deserializar para a classe correta
    sem inspecionar o payload, mantendo o contrato explícito.
 
    Formato da mensagem SQS:
    {
        "type": "JobCreated",
        "event_id": "uuid",
        "occurred_at": "2025-01-01T00:00:00",
        "payload": { ...atributos específicos do evento... }
    }
    """
    payload = {
        k: v
        for k,v in event.__dict__.items()
        if k not in ("event_id", "occurred_at")
    }

    return {
        "type": event.event_name(),
        "event_id": str(event.event_id),
        "occurred_at": event.occurred_at.isoformat(),
        "payload": {
            k: str(v) if isinstance(v, UUID) else v
            for k, v in payload.items()
        }
    }

_REGISTRY: dict[str, type[DomainEvent]] = {
    #Publisher
    "JobCreated":       JobCreated,
    "JobDeleted":       JobDeleted,
    "ProfileUpdated":   ProfileUpdated,
    "ProfileAppended": ProfileAppended,
    "ProfileDeleted":  ProfileDeleted,
    #Consumer
    "ProfileIndexed":   ProfileIndexed,
    "JobIndexed":       JobIndexed,
    "JobChunksDeleted": JobChunksDeleted
}

def deserialize_event(data: dict) -> ProfileIndexed | JobIndexed | JobChunksDeleted:
    """
    Deserializa o dict recebido do SQS para o evento correto.

    Lança UnknownEventError para tipos não registrados —
    o consumer descarta a mensagem em vez de travar em loop de retry.
    """
    event_type  = data.get("type")
    event_class = _REGISTRY.get(event_type)

    if event_class is None:
        raise UnknownEventError(
            f"Tipo de evento não reconhecido por este worker: '{event_type}'"
            f"Tipos registrados: {list(_REGISTRY.keys())}"
        )

    payload = data.get("payload", {})

    return event_class(
        **{
            k: UUID(v) if k in ("job_id", "event_id", "profile_id") else v
            for k, v in payload.items()
            if k in event_class.__dataclass_fields__
        },
        event_id=UUID(data["event_id"]),
        occurred_at=datetime.fromisoformat(data["occurred_at"]),
    )
 