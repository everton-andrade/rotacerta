"""Persistência das páginas e do marco de sincronização."""

import logging
from datetime import datetime
from typing import LiteralString, cast

from psycopg import Connection, Cursor

from psycopg.types.json import Jsonb


from modelos import Entrega


def gravar(
    consulta: Cursor[tuple[object, ...]], upsert: LiteralString, entregas: list[Entrega],
) -> None:
    """Execute uma gravação em lote com o histórico serializado em JSONB."""
    consulta.executemany(upsert, [(*item[:-1], Jsonb(item[-1])) for item in entregas])


class BancoPortal:
    """Acesse o estado persistido do modo portal."""

    def __init__(self, banco: Connection[tuple[object, ...]], upsert: LiteralString) -> None:
        """Receba uma conexão e a instrução de gravação compartilhada."""
        self.banco = banco
        self.upsert = upsert

    def vincular(self, conta: str) -> None:
        """Associe o banco a uma conta e recuse uma conta diferente."""
        # A coluna também é criada em volumes inicializados por versões anteriores.
        with self.banco.transaction():
            existe, simulada = self._linha("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = current_schema()
                      AND table_name = 'progresso_portal' AND column_name = 'conta'
                ), EXISTS (SELECT 1 FROM sincronizacao WHERE fonte = 'simulada' AND cursor > 0)
            """)
            if simulada:
                raise SystemExit("A base contém dados simulados. Use um volume separado.")
            if not existe:
                self.banco.execute("ALTER TABLE progresso_portal ADD COLUMN conta text")
            vinculada, = self._linha("SELECT conta FROM progresso_portal")
            if vinculada is None:
                self.banco.execute("UPDATE progresso_portal SET conta = %s", (conta,))
            elif vinculada != conta:
                raise SystemExit("A base pertence a outro login. Use outro projeto Compose.")

    def _linha(self, sql: LiteralString) -> tuple[object, ...]:
        """Leia uma linha obrigatória do estado de sincronização."""
        linha = self.banco.execute(sql).fetchone()
        if linha is None:
            raise ValueError("Estado de sincronização ausente")
        return linha

    def progresso(self) -> tuple[datetime | None, datetime | None]:
        """Leia o marco e o horário da última conferência completa."""
        return cast(
            tuple[datetime | None, datetime | None],
            self._linha("SELECT marco, ultima_carga FROM progresso_portal"),
        )

    def agora(self) -> datetime:
        """Leia a hora atual da conexão com o PostgreSQL."""
        return cast(datetime, self._linha("SELECT now()")[0])

    def versoes(self, codigos: list[str]) -> dict[str, datetime]:
        """Consulte as versões gravadas para os códigos da página."""
        linhas = self.banco.execute(
            "SELECT codigo, atualizada_em FROM entregas WHERE codigo = ANY(%s)", (codigos,),
        ).fetchall()
        return dict(cast(list[tuple[str, datetime]], linhas))

    def gravar(self, pagina: int, entregas: list[Entrega]) -> None:
        """Grave todos os detalhes de uma página em uma transação."""
        if entregas:
            with self.banco.transaction(), self.banco.cursor() as consulta:
                gravar(consulta, self.upsert, entregas)
            logging.info("Página %s confirmada (%s entregas)", pagina, len(entregas))

    def confirmar(self, marco: datetime, carga_completa: bool) -> None:
        """Avance o marco após um ciclo bem-sucedido."""
        self.banco.execute(
            """UPDATE progresso_portal SET marco = %s,
               ultima_carga = CASE WHEN %s THEN %s ELSE ultima_carga END""",
            (marco, carga_completa, marco),
        )
