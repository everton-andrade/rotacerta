from datetime import datetime, timedelta


SOBREPOSICAO = timedelta(minutes=2)


def data_portal(valor):
    data = datetime.fromisoformat(valor)
    if data.utcoffset() is None:
        raise ValueError("Data do portal sem fuso horário")
    return data


def normalizar(dados):
    destinatario = dados["destinatario"]
    origem = dados["origem"]
    ocorrencias = [
        dict(tipo=evento["tipo"], descricao=evento["descricao"], local=evento["local"],
             data=data_portal(evento["ocorrido_em"]).isoformat())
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
    def __init__(self, sessao):
        self.sessao = sessao

    def sincronizar(self, banco):
        marco, ultima_carga = banco.progresso()
        agora = banco.agora()
        carga_completa = ultima_carga is None or agora - ultima_carga >= timedelta(hours=1)
        limite = None if carga_completa else marco - SOBREPOSICAO
        ordenar = "-criado_em" if carga_completa else "-atualizado_em"

        pagina = 1
        while True:
            resposta = self.sessao.listar(pagina, ordenar)
            if resposta["pagina"] != pagina:
                raise ValueError("Página devolvida pelo portal diverge da solicitada")
            itens = resposta["itens"]
            candidatos = [
                item for item in itens
                if limite is None or data_portal(item["atualizado_em"]) >= limite
            ]
            versoes = banco.versoes([item["codigo_rastreio"] for item in candidatos])
            entregas = []
            for item in candidatos:
                codigo = item["codigo_rastreio"]
                versao = data_portal(item["atualizado_em"])
                if codigo not in versoes or versoes[codigo] < versao:
                    detalhe = self.sessao.detalhe(codigo)
                    if detalhe["codigo_rastreio"] != codigo or data_portal(detalhe["atualizado_em"]) < versao:
                        raise ValueError("Detalhe inconsistente com a listagem")
                    entregas.append(normalizar(detalhe))
            banco.gravar(pagina, entregas)
            if len(candidatos) < len(itens) or pagina >= resposta["total_paginas"]:
                break
            pagina += 1
        banco.confirmar(agora, carga_completa)
