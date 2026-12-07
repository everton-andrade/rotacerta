"""Transformação dos dados e sincronização das páginas do portal."""

from datetime import datetime, timedelta


from banco_portal import BancoPortal
from modelos import Detalhe, Entrega, Ocorrencia, Resumo
from portal import SessaoPortal


SOBREPOSICAO = timedelta(minutes=2)


def data_portal(valor: str) -> datetime:
    """Interprete uma data com fuso explícito."""
    data = datetime.fromisoformat(valor)
    if data.utcoffset() is None:
        raise ValueError("Data do portal sem fuso horário")
    return data


def normalizar(dados: Detalhe) -> Entrega:
    """Selecione os campos do desafio e descarte propriedades novas."""
    destinatario = dados["destinatario"]
    origem = dados["origem"]
    ocorrencias: list[Ocorrencia] = [
        {
            "tipo": evento["tipo"],
            "descricao": evento["descricao"],
            "local": evento["local"],
            "data": data_portal(evento["ocorrido_em"]).isoformat(),
        }
        for evento in dados["ocorrencias"]
    ]
    return (
        dados["codigo_rastreio"], dados["nota_fiscal"], dados["pedido_cliente"],
        destinatario["nome"], f'{destinatario["cidade"]}/{destinatario["uf"]}',
        f'{origem["cidade"]}/{origem["uf"]}', dados["peso_kg"], dados["volumes"],
        dados["valor_mercadoria"], dados["valor_frete"], dados["status"],
        dados.get("previsao_entrega"), dados.get("entregue_em"), dados["criado_em"],
        dados["atualizado_em"], ocorrencias,
    )


class FontePortal:
    """Coordene a descoberta e gravação de entregas novas ou alteradas."""

    def __init__(self, sessao: SessaoPortal) -> None:
        """Receba uma sessão autenticável e reutilizável."""
        self.sessao = sessao

    def sincronizar(self, banco: BancoPortal) -> None:
        """Grave cada página e confirme o marco após percorrer o ciclo."""
        marco, ultima_carga = banco.progresso()
        agora = banco.agora()
        carga_completa = ultima_carga is None or agora - ultima_carga >= timedelta(hours=1)
        limite = None if carga_completa or marco is None else marco - SOBREPOSICAO
        self._percorrer(banco, limite)
        banco.confirmar(agora, carga_completa)

    def _percorrer(self, banco: BancoPortal, limite: datetime | None) -> None:
        """Percorra as páginas até encontrar registros anteriores ao marco."""
        ordenar = "-criado_em" if limite is None else "-atualizado_em"
        pagina = 1
        while True:
            resposta = self.sessao.listar(pagina, ordenar)
            if resposta["pagina"] != pagina:
                raise ValueError("Página devolvida pelo portal diverge da solicitada")
            itens = resposta["itens"]
            candidatos = self._candidatos(itens, limite)
            banco.gravar(pagina, self._detalhes(banco, candidatos))
            if len(candidatos) < len(itens) or pagina >= resposta["total_paginas"]:
                return
            pagina += 1

    @staticmethod
    def _candidatos(itens: list[Resumo], limite: datetime | None) -> list[Resumo]:
        """Selecione itens dentro da janela de atualização."""
        if limite is None:
            return itens
        return [item for item in itens if data_portal(item["atualizado_em"]) >= limite]

    def _detalhes(self, banco: BancoPortal, itens: list[Resumo]) -> list[Entrega]:
        """Consulte o histórico apenas de entregas novas ou mais recentes."""
        versoes = banco.versoes([item["codigo_rastreio"] for item in itens])
        entregas = []
        for item in itens:
            codigo = item["codigo_rastreio"]
            versao = data_portal(item["atualizado_em"])
            if codigo not in versoes or versoes[codigo] < versao:
                detalhe = self.sessao.detalhe(codigo)
                self._validar_detalhe(detalhe, codigo, versao)
                entregas.append(normalizar(detalhe))
        return entregas

    @staticmethod
    def _validar_detalhe(detalhe: Detalhe, codigo: str, versao: datetime) -> None:
        """Recuse detalhes de outro código ou mais antigos que o resumo."""
        if detalhe["codigo_rastreio"] != codigo or data_portal(detalhe["atualizado_em"]) < versao:
            raise ValueError("Detalhe inconsistente com a listagem")
