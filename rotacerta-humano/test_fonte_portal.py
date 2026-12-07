"""Testes de sincronização com páginas e banco simulados."""

import unittest
from datetime import datetime, timedelta, timezone
from typing import cast
from unittest.mock import Mock

from fonte_portal import FontePortal, normalizar
from modelos import Detalhe


AGORA = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)


def item(codigo: str, minutos: int) -> dict[str, str]:
    """Crie um item fictício da listagem."""
    return {
        "codigo_rastreio": codigo,
        "atualizado_em": (AGORA - timedelta(minutes=minutos)).isoformat(),
    }


def detalhe(resumo: dict[str, str]) -> dict[str, object]:
    """Complete um item com campos de detalhe fictícios."""
    return dict(
        resumo, nota_fiscal="001", pedido_cliente="P1",
        destinatario=dict(nome="Cliente fictício", cidade="Santos", uf="SP"),
        origem=dict(cidade="Curitiba", uf="PR"), peso_kg=10, volumes=1,
        valor_mercadoria=150, valor_frete=20, status="devolvida",
        criado_em=AGORA.isoformat(), ocorrencias=[
            dict(tipo="registro", descricao="Registrada", local="Curitiba/PR",
                 ocorrido_em=AGORA.isoformat()),
        ], campo_novo="ignorado",
    )


class TestFontePortal(unittest.TestCase):
    """Verifique as regras de carga inicial e incremental."""

    def setUp(self) -> None:
        """Prepare as dependências simuladas do teste."""
        self.sessao = Mock()
        self.banco = Mock()
        self.banco.agora.return_value = AGORA
        self.banco.versoes.return_value = {}
        self.sessao.detalhe.side_effect = {"A": detalhe(item("A", 1))}.__getitem__
        self.fonte = FontePortal(self.sessao)

    def test_carga_completa_percorre_as_paginas(self) -> None:
        """Verifique a leitura de todas as páginas da carga inicial."""
        self.banco.progresso.return_value = (None, None)
        self.sessao.listar.side_effect = [
            dict(pagina=1, total_paginas=2, itens=[item("A", 1)]),
            dict(pagina=2, total_paginas=2, itens=[]),
        ]
        self.fonte.sincronizar(self.banco)
        self.assertEqual([c.args for c in self.sessao.listar.call_args_list],
                         [(1, "-criado_em"), (2, "-criado_em")])
        entrega = self.banco.gravar.call_args_list[0].args[1][0]
        self.assertEqual(entrega[10], "devolvida")
        self.assertEqual(entrega[-1][0]["data"], AGORA.isoformat())
        self.banco.confirmar.assert_called_once_with(AGORA, True)

    def test_incremental_reconsulta_apenas_detalhe_que_mudou(self) -> None:
        """Verifique que detalhes inalterados são reaproveitados."""
        self.banco.progresso.return_value = (AGORA - timedelta(minutes=1), AGORA)
        self.banco.versoes.return_value = {"B": AGORA - timedelta(minutes=2)}
        self.sessao.listar.return_value = dict(
            pagina=1, total_paginas=99, itens=[item("A", 1), item("B", 2), item("C", 10)],
        )
        self.fonte.sincronizar(self.banco)
        self.sessao.listar.assert_called_once_with(1, "-atualizado_em")
        self.sessao.detalhe.assert_called_once_with("A")
        self.banco.confirmar.assert_called_once_with(AGORA, False)

    def test_campos_novos_na_lista_no_detalhe_e_em_objetos_aninhados(self) -> None:
        """Verifique a compatibilidade com propriedades extras."""
        resumo = item("A", 1)
        original = detalhe(resumo)
        self.banco.progresso.return_value = (None, None)
        self.sessao.listar.return_value = dict(
            pagina=1, total_paginas=1, itens=[dict(resumo, extra=True)], metadados={},
        )
        ampliado = dict(original, prioridade="normal")
        destinatario = cast(dict[str, str], original["destinatario"])
        ampliado["destinatario"] = dict(destinatario, novo_campo=123)
        ampliado["origem"] = dict(cast(dict[str, str], original["origem"]), unidade="nova")
        ocorrencias = cast(list[dict[str, str]], original["ocorrencias"])
        ampliado["ocorrencias"] = [dict(evento, geolocalizacao={}) for evento in ocorrencias]
        self.sessao.detalhe.side_effect = None
        self.sessao.detalhe.return_value = ampliado

        self.fonte.sincronizar(self.banco)

        self.banco.gravar.assert_called_once_with(1, [normalizar(cast(Detalhe, original))])
        self.banco.confirmar.assert_called_once_with(AGORA, True)

    def test_falha_preserva_paginas_anteriores_e_nao_avanca_marco(self) -> None:
        """Verifique que uma falha preserva os dados e o marco anterior."""
        self.banco.progresso.return_value = (None, None)
        self.sessao.listar.side_effect = [
            dict(pagina=1, total_paginas=2, itens=[item("A", 1)]),
            TimeoutError(),
        ]
        with self.assertRaises(TimeoutError):
            self.fonte.sincronizar(self.banco)
        self.banco.gravar.assert_called_once()
        self.banco.confirmar.assert_not_called()
