"""Contratos compartilhados entre o portal, o coletor e a persistência."""

from datetime import date, datetime
from decimal import Decimal
from typing import TypedDict


class Resumo(TypedDict):
    """Campos da listagem usados para decidir se um detalhe mudou."""

    codigo_rastreio: str
    atualizado_em: str


class Pagina(TypedDict):
    """Página da listagem autenticada."""

    pagina: int
    total_paginas: int
    itens: list[Resumo]


class Cidade(TypedDict):
    """Local identificado pela cidade e pela unidade federativa."""

    cidade: str
    uf: str


class Destinatario(Cidade):
    """Destino da entrega e nome de quem a recebe."""

    nome: str


class EventoPortal(TypedDict):
    """Ocorrência no formato recebido do portal."""

    tipo: str
    descricao: str
    local: str
    ocorrido_em: str


class Detalhe(Resumo):
    """Campos do detalhe usados pelo coletor."""

    nota_fiscal: str
    pedido_cliente: str
    destinatario: Destinatario
    origem: Cidade
    peso_kg: Decimal
    volumes: int
    valor_mercadoria: Decimal
    valor_frete: Decimal
    status: str
    previsao_entrega: str | None
    entregue_em: str | None
    criado_em: str
    ocorrencias: list[EventoPortal]


class Credencial(TypedDict):
    """Token de acesso e sua expiração informada pelo portal."""

    expira_em: str
    access_token: str


class Ocorrencia(TypedDict):
    """Ocorrência normalizada para persistência e exibição."""

    tipo: str
    descricao: str
    local: str
    data: str


type Entrega = tuple[
    str, str, str, str, str, str, Decimal, int, Decimal, Decimal, str,
    date | str | None, datetime | str | None, datetime | str, datetime | str, list[Ocorrencia],
]
