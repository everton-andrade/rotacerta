"""Testes do cliente HTTP com credenciais e servidores simulados."""

import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from urllib.error import HTTPError
from urllib.request import BaseHandler, Request, build_opener
from urllib.response import addinfourl
from unittest.mock import Mock, patch

from portal import SessaoPortal


def resposta(token: str) -> dict[str, str]:
    """Forneça uma resposta de autenticação fictícia."""
    expira = datetime.now(timezone.utc) + timedelta(minutes=3)
    return {"access_token": token, "expira_em": expira.isoformat()}


def json_http(dados: object) -> io.BytesIO:
    """Empacote uma resposta JSON simulada."""
    return io.BytesIO(json.dumps(dados).encode())


def erro_http(status: int) -> HTTPError:
    """Crie um erro HTTP para testar a reação do cliente."""
    return HTTPError("https://portal.invalid", status, "Erro simulado", Message(), None)


class TestSessaoPortal(unittest.TestCase):
    """Teste renovação, transporte e validação das respostas."""

    def setUp(self) -> None:
        """Prepare as dependências simuladas do teste."""
        self.portal = SessaoPortal("teste", "senha-ficticia", origem="https://portal.invalid")

    @patch("portal.build_opener")
    def test_login_e_renovacao_perto_do_vencimento(self, build_opener: Mock) -> None:
        """Verifique autenticação e renovação antes do vencimento."""
        portal = SessaoPortal("teste", "senha-ficticia", origem="https://portal.invalid")
        abrir = build_opener.return_value.open
        abrir.side_effect = [
            json_http(resposta("primeiro")), json_http({"itens": []}),
            json_http(resposta("segundo")), json_http({"ocorrencias": []}),
        ]
        self.assertEqual(portal.listar(1), {"itens": []})
        portal.expira_em = datetime.now(timezone.utc)
        self.assertEqual(portal.detalhe("RCEXEMPLO"), {"ocorrencias": []})
        login, lista, renovar, detalhe = [chamada.args[0] for chamada in abrir.call_args_list]
        self.assertEqual(login.get_method(), "POST")
        self.assertTrue(login.full_url.endswith("/auth/sessao"))
        self.assertEqual(json.loads(login.data), {"login": "teste", "senha": "senha-ficticia"})
        self.assertEqual(lista.get_header("Authorization"), "Bearer primeiro")
        self.assertIn("ordenar=-atualizado_em", lista.full_url)
        self.assertEqual(renovar.get_method(), "POST")
        self.assertTrue(renovar.full_url.endswith("/auth/renovar"))
        self.assertIsNone(renovar.data)
        self.assertEqual(detalhe.get_header("Authorization"), "Bearer segundo")

    def test_cookie_automatico_no_mesmo_cliente(self) -> None:
        """Verifique que o cliente reaproveita o cookie de sessão."""
        retorno = [resposta("primeiro"), {"itens": []}, resposta("segundo"), {"itens": []}]
        cookies: list[str | None] = []

        class ServidorSimulado(BaseHandler):
            """Substitua o transporte pelo servidor em memória."""

            handler_order = 400

            def https_open(self, req: Request) -> addinfourl:
                """Responda localmente e registre o cookie enviado."""
                cookies.append(req.get_header("Cookie"))
                cabecalhos = Message()
                if req.full_url.endswith("/auth/sessao"):
                    cabecalhos["Set-Cookie"] = "sessao=ficticia; Secure; Path=/api/_/auth"
                resultado = addinfourl(json_http(retorno.pop(0)), cabecalhos, req.full_url, 200)
                setattr(resultado, "msg", "OK")
                return resultado

        with patch(
            "portal.build_opener", side_effect=lambda *h: build_opener(*h, ServidorSimulado()),
        ):
            portal = SessaoPortal("teste", "senha-ficticia", origem="https://portal.invalid")
        portal.listar(1)
        portal.expira_em = datetime.now(timezone.utc)
        portal.listar(1)
        self.assertEqual(cookies, [None, None, "sessao=ficticia", None])

    def test_401_renova_e_repete_a_consulta_uma_vez(self) -> None:
        """Limite a repetição após uma resposta de sessão expirada."""
        with patch.object(self.portal, "_request", side_effect=[
            resposta("primeiro"), erro_http(401), resposta("segundo"), erro_http(401),
        ]) as requisitar:
            with self.assertRaises(HTTPError):
                self.portal.listar(1)
        self.assertEqual(requisitar.call_count, 4)
        self.assertEqual(requisitar.call_args_list[-1].kwargs["token"], "segundo")

    def test_cookie_recusado_faz_novo_login(self) -> None:
        """Verifique o novo login após a recusa da renovação."""
        with patch.object(self.portal, "_request", side_effect=[
            resposta("primeiro"), erro_http(401), erro_http(401),
            resposta("segundo"), {"itens": []},
        ]) as requisitar:
            self.assertEqual(self.portal.listar(1), {"itens": []})
        self.assertEqual(requisitar.call_args_list[3].args, ("/auth/sessao", "POST"))

    @patch("portal.MAX_RESPOSTA_BYTES", 64)
    def test_resposta_grande_e_rejeitada(self) -> None:
        """Recuse respostas que estouram o limite antes de interpretar o JSON."""
        conteudo = io.BytesIO(b'{"dados":"' + b'x' * 100 + b'"}')
        with patch.object(self.portal.http, "open", return_value=conteudo):
            with self.assertRaisesRegex(ValueError, "limite de tamanho"):
                self.portal.listar(1)

    def test_503_nao_dispara_renovacao(self) -> None:
        """Preserve a sessão diante de indisponibilidade temporária."""
        with patch.object(self.portal, "_request", side_effect=[
            resposta("primeiro"), erro_http(503),
        ]) as requisitar:
            with self.assertRaises(HTTPError) as erro:
                self.portal.listar(1)
        self.assertEqual(erro.exception.code, 503)
        self.assertEqual(requisitar.call_count, 2)
