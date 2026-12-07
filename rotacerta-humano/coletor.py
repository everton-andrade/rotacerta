"""Ponto de entrada do coletor simulado e do coletor do portal."""

import logging
import os
import time
from hashlib import sha256
from urllib.error import HTTPError, URLError

import psycopg

from banco_portal import BancoPortal, gravar
from fonte_portal import FontePortal
from fonte_simulada import paginas
from portal import SessaoPortal


UPSERT = """
INSERT INTO entregas (
    codigo, nota_fiscal, pedido, destinatario, destino, origem,
    peso, volumes, mercadoria, frete, status, previsao, entregue_em,
    registrada_em, atualizada_em, ocorrencias
)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (codigo) DO UPDATE SET
    (nota_fiscal, pedido, destinatario, destino, origem, peso, volumes, mercadoria, frete,
     status, previsao, entregue_em, registrada_em, atualizada_em, ocorrencias) =
    (EXCLUDED.nota_fiscal, EXCLUDED.pedido, EXCLUDED.destinatario, EXCLUDED.destino,
     EXCLUDED.origem, EXCLUDED.peso, EXCLUDED.volumes, EXCLUDED.mercadoria, EXCLUDED.frete,
     EXCLUDED.status, EXCLUDED.previsao, EXCLUDED.entregue_em, EXCLUDED.registrada_em,
     EXCLUDED.atualizada_em, EXCLUDED.ocorrencias)
WHERE entregas.atualizada_em <= EXCLUDED.atualizada_em
"""


def sincronizar() -> None:
    """Grave as páginas simuladas e o cursor em transações conjuntas."""
    with psycopg.connect(autocommit=True) as banco:
        linha = banco.execute(
            "SELECT cursor FROM sincronizacao WHERE fonte = 'simulada'"
        ).fetchone()
        if linha is None:
            raise ValueError("Cursor simulado ausente")
        cursor = int(linha[0])
        for proximo, entregas in paginas(cursor):
            with banco.transaction(), banco.cursor() as consulta:
                consulta.execute(
                    """UPDATE sincronizacao SET cursor = %s
                       WHERE fonte = 'simulada' AND cursor = %s""",
                    (proximo, cursor),
                )
                if consulta.rowcount != 1:
                    return
                gravar(consulta, UPSERT, entregas)
            logging.info("Página %s confirmada (%s entregas)", proximo, len(entregas))
            cursor = proximo


def sincronizar_portal(fonte: FontePortal, conta: str) -> None:
    """Execute um ciclo com exclusão mútua por banco."""
    with psycopg.connect(autocommit=True) as banco:
        trava = banco.execute("SELECT pg_try_advisory_lock(846101)").fetchone()
        if trava is None or not trava[0]:
            return
        repositorio = BancoPortal(banco, UPSERT)
        repositorio.vincular(conta)
        fonte.sincronizar(repositorio)


def _configurar_coleta() -> tuple[FontePortal | None, str]:
    """Verifique a combinação de fonte e volume antes de sincronizar."""
    modo = os.getenv("ROTA_FONTE", "simulada")
    volumes = {"simulada": "dados", "portal": "dados-portal"}
    if modo not in volumes:
        raise SystemExit("ROTA_FONTE deve ser simulada ou portal")
    if os.getenv("ROTA_VOLUME", "dados") != volumes[modo]:
        raise SystemExit(f"Para ROTA_FONTE={modo}, use ROTA_VOLUME={volumes[modo]}")
    if modo == "simulada":
        return None, ""
    return _configurar_portal()


def _configurar_portal() -> tuple[FontePortal, str]:
    """Configure uma sessão usando as credenciais do ambiente."""
    login, senha = os.getenv("ROTA_LOGIN"), os.getenv("ROTA_SENHA")
    if not login or not senha:
        raise SystemExit("Preencha ROTA_LOGIN e ROTA_SENHA no .env")
    return FontePortal(SessaoPortal(login, senha)), sha256(login.encode()).hexdigest()


def _ciclo(fonte: FontePortal | None, conta: str) -> None:
    """Execute um ciclo e registre falhas recuperáveis sem expor dados."""
    try:
        if fonte is None:
            sincronizar()
        else:
            sincronizar_portal(fonte, conta)
    except HTTPError as erro:
        logging.warning("Portal respondeu HTTP %s. Nova tentativa no próximo ciclo.", erro.code)
    except (URLError, TimeoutError, KeyError, ValueError, TypeError, psycopg.Error) as erro:
        logging.warning(
            "Sincronização interrompida (%s). Nova tentativa no próximo ciclo.",
            type(erro).__name__,
        )


def main() -> None:
    """Execute o coletor até receber um sinal de encerramento."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    intervalo = max(1, int(os.getenv("SYNC_INTERVAL", "15")))
    fonte, conta = _configurar_coleta()
    while True:
        _ciclo(fonte, conta)
        time.sleep(intervalo)


if __name__ == "__main__":
    main()
