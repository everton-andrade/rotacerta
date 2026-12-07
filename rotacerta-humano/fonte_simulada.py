"""Dados determinísticos para demonstração local."""

from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal


from modelos import Entrega, Ocorrencia


INICIO = datetime(2026, 1, 12, 12, tzinfo=timezone.utc)
STATUS = ("Em trânsito", "Entregue", "Devolvida", "Cancelada")


def ocorrencia(status: str, data: datetime, local: str, descricao: str) -> Ocorrencia:
    """Crie uma ocorrência fictícia compatível com a persistência."""
    return {"tipo": status, "data": data.isoformat(), "local": local, "descricao": descricao}


def entrega(numero: int, atualizada: bool = False) -> Entrega:
    """Crie uma entrega e, se solicitado, acrescente seu evento final."""
    status = "Entregue" if atualizada else STATUS[(numero - 1) % len(STATUS)]
    origem = "Campinas / SP"
    destino = ("Curitiba / PR", "Santos / SP", "Belo Horizonte / MG")[numero % 3]
    registro = INICIO + timedelta(minutes=numero)
    mudanca = registro + timedelta(hours=1)
    if atualizada:
        mudanca += timedelta(days=1)
    historico = [ocorrencia("Registrada", registro, origem, "Entrega cadastrada")]
    if atualizada:
        historico.append(ocorrencia("Em trânsito", registro + timedelta(hours=1),
                                    origem, "Situação atualizada"))
    local = destino if status == "Entregue" else origem
    historico.append(ocorrencia(status, mudanca, local, "Situação atualizada"))
    return (
        f"RC{numero:010d}", f"{1000 + numero}", f"PED-{numero:04d}",
        f"Destinatário {numero:02d}", destino, origem, Decimal("12.50"), 2,
        Decimal("349.90"), Decimal("28.50"), status, date(2026, 1, 14),
        mudanca if status == "Entregue" else None, registro, mudanca, historico,
    )


def paginas(cursor: int) -> Iterator[tuple[int, list[Entrega]]]:
    """Produza as páginas ainda não confirmadas pelo coletor."""
    # Cada chamada representa um ciclo. A carga inicial tem três páginas.
    if cursor < 3:
        for pagina in range(cursor, 3):
            inicio = pagina * 8 + 1
            yield pagina + 1, [entrega(numero) for numero in range(inicio, inicio + 8)]
    elif cursor == 3:
        yield 4, [entrega(25)]
    elif cursor == 4:
        yield 5, [entrega(1, atualizada=True)]
