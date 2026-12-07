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


COLUNAS = (
    "nota_fiscal pedido destinatario destino origem peso volumes mercadoria frete status "
    "previsao entregue_em registrada_em atualizada_em ocorrencias"
).split()
UPSERT = f"""
INSERT INTO entregas (codigo, {', '.join(COLUNAS)})
VALUES ({', '.join(['%s'] * (len(COLUNAS) + 1))})
ON CONFLICT (codigo) DO UPDATE SET
    {', '.join(f'{coluna} = EXCLUDED.{coluna}' for coluna in COLUNAS)}
WHERE entregas.atualizada_em <= EXCLUDED.atualizada_em
"""


def sincronizar():
    with psycopg.connect(autocommit=True) as banco:
        cursor = banco.execute(
            "SELECT cursor FROM sincronizacao WHERE fonte = 'simulada'"
        ).fetchone()[0]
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


def sincronizar_portal(fonte, conta):
    with psycopg.connect(autocommit=True) as banco:
        if not banco.execute("SELECT pg_try_advisory_lock(846101)").fetchone()[0]:
            return
        repositorio = BancoPortal(banco, UPSERT)
        repositorio.vincular(conta)
        fonte.sincronizar(repositorio)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    intervalo = max(1, int(os.getenv("SYNC_INTERVAL", "15")))
    modo = os.getenv("ROTA_FONTE", "simulada")
    if modo not in ("simulada", "portal"):
        raise SystemExit("ROTA_FONTE deve ser simulada ou portal")
    fonte = None
    volume = "dados-portal" if modo == "portal" else "dados"
    if os.getenv("ROTA_VOLUME", "dados") != volume:
        raise SystemExit(f"Para ROTA_FONTE={modo}, use ROTA_VOLUME={volume}")
    if modo == "portal":
        login, senha = os.getenv("ROTA_LOGIN"), os.getenv("ROTA_SENHA")
        if not login or not senha:
            raise SystemExit("Preencha ROTA_LOGIN e ROTA_SENHA no .env")
        fonte = FontePortal(SessaoPortal(login, senha))
        conta = sha256(login.encode()).hexdigest()
    while True:
        try:
            if fonte is None:
                sincronizar()
            else:
                sincronizar_portal(fonte, conta)
        except HTTPError as erro:
            logging.warning("Portal respondeu HTTP %s. Nova tentativa no próximo ciclo.", erro.code)
        except (URLError, TimeoutError, KeyError, ValueError, TypeError, psycopg.Error) as erro:
            logging.warning("Sincronização interrompida (%s). Nova tentativa no próximo ciclo.",
                            type(erro).__name__)
        time.sleep(intervalo)


if __name__ == "__main__":
    main()
