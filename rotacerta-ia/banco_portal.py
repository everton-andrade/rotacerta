import logging

from psycopg.types.json import Jsonb


def gravar(consulta, upsert, entregas):
    consulta.executemany(upsert, [(*item[:-1], Jsonb(item[-1])) for item in entregas])


class BancoPortal:
    def __init__(self, banco, upsert):
        self.banco = banco
        self.upsert = upsert

    def vincular(self, conta):
        # A coluna também é criada em volumes inicializados por versões anteriores.
        with self.banco.transaction():
            existe, simulada = self.banco.execute("""
                SELECT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_schema = current_schema()
                      AND table_name = 'progresso_portal' AND column_name = 'conta'
                ), EXISTS (SELECT 1 FROM sincronizacao WHERE fonte = 'simulada' AND cursor > 0)
            """).fetchone()
            if simulada:
                raise SystemExit("A base contém dados simulados. Use um volume separado.")
            if not existe:
                self.banco.execute("ALTER TABLE progresso_portal ADD COLUMN conta text")
            vinculada, = self.banco.execute("SELECT conta FROM progresso_portal").fetchone()
            if vinculada is None:
                self.banco.execute("UPDATE progresso_portal SET conta = %s", (conta,))
            elif vinculada != conta:
                raise SystemExit("A base pertence a outro login. Use outro projeto Compose.")

    def progresso(self):
        return self.banco.execute("SELECT marco, ultima_carga FROM progresso_portal").fetchone()

    def agora(self):
        return self.banco.execute("SELECT now()").fetchone()[0]

    def versoes(self, codigos):
        return dict(self.banco.execute(
            "SELECT codigo, atualizada_em FROM entregas WHERE codigo = ANY(%s)", (codigos,),
        ).fetchall())

    def gravar(self, pagina, entregas):
        if entregas:
            with self.banco.transaction(), self.banco.cursor() as consulta:
                gravar(consulta, self.upsert, entregas)
            logging.info("Página %s confirmada (%s entregas)", pagina, len(entregas))

    def confirmar(self, marco, carga_completa):
        self.banco.execute(
            """UPDATE progresso_portal SET marco = %s,
               ultima_carga = CASE WHEN %s THEN %s ELSE ultima_carga END""",
            (marco, carga_completa, marco),
        )
