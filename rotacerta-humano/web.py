"""Consultas do painel local e renderização das páginas."""

import os
from datetime import date, datetime
from pathlib import Path
from typing import LiteralString
from zoneinfo import ZoneInfo

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.templating import Jinja2Templates
from psycopg.rows import dict_row
from starlette.responses import Response


app = FastAPI(title="RotaCerta · Portal do Embarcador")
templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))
FUSO = ZoneInfo("America/Sao_Paulo")
POR_PAGINA = 20


def data_br(valor: date | str | None) -> str:
    """Converta uma data de entrega no fuso de Brasília."""
    if valor is None:
        return "—"
    if isinstance(valor, str):
        valor = datetime.fromisoformat(valor)
    if isinstance(valor, datetime):
        return valor.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")
    return valor.strftime("%d/%m/%Y")


templates.env.globals["dados_simulados"] = os.getenv("ROTA_FONTE", "simulada") == "simulada"
templates.env.filters["data_br"] = data_br


def _filtros(status: str, busca: str) -> tuple[LiteralString, list[str]]:
    """Monte condições fixas e mantenha os dados do usuário como parâmetros."""
    condicoes: list[LiteralString] = []
    parametros = []
    if status:
        condicoes.append("status = %s")
        parametros.append(status)
    if busca:
        condicoes.append(
            "(strpos(lower(codigo), lower(%s)) > 0"
            " OR strpos(lower(nota_fiscal), lower(%s)) > 0"
            " OR strpos(lower(destinatario), lower(%s)) > 0)"
        )
        parametros.extend([busca, busca, busca])
    return (" WHERE " + " AND ".join(condicoes) if condicoes else ""), parametros


@app.get("/")
def lista(
    request: Request,
    status: str = "",
    pagina: int = Query(1, ge=1),
    busca: str = Query("", max_length=120),
) -> Response:
    """Mostre uma página de entregas com os filtros solicitados."""
    busca = busca.strip()
    filtro, parametros = _filtros(status, busca)
    with psycopg.connect(row_factory=dict_row) as banco:
        banco.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        estados = banco.execute("SELECT DISTINCT status FROM entregas ORDER BY status").fetchall()
        contagem = banco.execute(
            "SELECT count(*) AS n FROM entregas" + filtro, parametros,
        ).fetchone()
        if contagem is None:
            raise HTTPException(500, "Contagem de entregas indisponível")
        total = int(contagem["n"])
        paginas = max(1, (total + POR_PAGINA - 1) // POR_PAGINA)
        pagina = min(pagina, paginas)
        entregas = banco.execute(
            "SELECT codigo, nota_fiscal, destinatario, destino, status, previsao FROM entregas"
            + filtro + " ORDER BY codigo LIMIT %s OFFSET %s",
            (*parametros, POR_PAGINA, (pagina - 1) * POR_PAGINA),
        ).fetchall()
    return templates.TemplateResponse(request, "lista.html", dict(
        entregas=entregas, estados=estados, status=status, pagina=pagina,
        paginas=paginas, total=total, busca=busca,
    ))


@app.get("/entregas/{codigo}")
def detalhe(request: Request, codigo: str) -> Response:
    """Mostre o detalhe e o histórico cronológico de uma entrega."""
    with psycopg.connect(row_factory=dict_row) as banco:
        entrega = banco.execute("SELECT * FROM entregas WHERE codigo = %s", (codigo,)).fetchone()
    if entrega is None:
        raise HTTPException(404, "Entrega não encontrada")
    entrega["ocorrencias"].sort(key=lambda evento: datetime.fromisoformat(evento["data"]))
    return templates.TemplateResponse(request, "detalhe.html", {"entrega": entrega})
