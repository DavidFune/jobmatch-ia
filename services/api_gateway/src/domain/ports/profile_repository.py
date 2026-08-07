"""
Porta de saída (driven port) — abstração de persistência para o aggregate Profile.

Decisão de domínio:
- Profile é tratado como singleton no escopo atual (um candidato, um perfil).
  Por isso find_current() retorna o perfil ativo sem precisar de ID.
- A estrutura com ProfileId está preparada para evolução multi-usuário —
  quando chegar esse requisito, find_by_id() entra sem quebrar o contrato.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from src.domain.profile import Profile, ProfileId, UserId


class ProfileRepository(ABC):
    """
    Porta de saída do Profile Context para persistência de Profile.

    Segue o mesmo princípio do JobRepository:
    - interface no domínio, implementação na infraestrutura
    - recebe e retorna objetos de domínio
    - nunca expõe SQLAlchemy, SQL ou schema de banco
    """

    @abstractmethod
    async def save(self, profile: Profile) -> None:
        """
        Persiste um Profile novo ou atualiza o existente.

        Usado em dois momentos:
        - Criação: Application Layer chama após Profile.create()
        - Atualização: Application Layer chama após Profile.update()
          e após mark_as_indexed() / mark_as_error() vindos do worker

        Upsert por profile.id.
        """
        ...

    @abstractmethod
    async def find_current(self, user_id: UserId) -> Profile | None:
        """
        Retorna o Profile ativo do sistema.

        Retorna None se nenhum perfil foi cadastrado ainda.
        O Application Layer decide o comportamento quando não existe
        (ex: orientar o usuário a cadastrar o perfil antes de analisar).

        No escopo atual (single user), retorna o único perfil existente.
        Em evolução multi-usuário, este método receberia um user_id.
        """
        ...

    @abstractmethod
    async def find_by_id(self, profile_id: ProfileId) -> Profile | None:
        """
        Busca um Profile pelo seu identificador.

        Preparado para evolução multi-usuário.
        Retorna None se não encontrado.
        """
        ...
    @abstractmethod
    async def find_by_user_id(self, user_id: UserId, profile_id: ProfileId) -> Profile | None:
        """
        Busca um Profile pelo user_id, usuário dono do perfil.

        Preparado para evolução multi-usuário.
        Retorna None se não encontrado.
        """
        ...
    @abstractmethod
    async def delete(self, user_id: UserId, profile_id: ProfileId) -> None:
        """
        Remove um Profile pelo seu identificador.

        Chunks associados são removidos pelo worker-perfil —
        o repositório apenas deleta o registro do Profile.
        """
        ...

    @abstractmethod
    async def exists(self, user_id: UserId) -> bool:
        """
        Verifica se existe algum Profile cadastrado no sistema.

        Usado pelo Application Layer antes de iniciar uma análise —
        não faz sentido analisar vagas sem perfil cadastrado.
        Mais eficiente que find_current() quando só precisamos
        confirmar existência.
        """
        ...