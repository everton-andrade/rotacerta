"""Sessão HTTP do portal com renovação e respeito à cadência de consultas."""

import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from http.cookiejar import CookieJar
from typing import IO, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    Request,
    build_opener,
)


from modelos import Credencial, Detalhe, Pagina


MAX_RESPOSTA_BYTES = 4 * 1024 * 1024


class Cabecalhos(Protocol):
    """Interface necessária para interpretar os limites do servidor."""

    def get(self, chave: str, padrao: str = ...) -> str | None:
        """Leia um cabeçalho pelo nome."""


class SemRedirecionamento(HTTPRedirectHandler):
    """Impeça que o cliente encaminhe credenciais a outro endereço."""

    def redirect_request(
        self, req: Request, fp: IO[bytes], code: int,
        msg: str, headers: object, newurl: str,
    ) -> None:
        """Recuse o redirecionamento recebido."""
        return None


def _espera_retry_after(valor: str) -> float | None:
    """Interprete segundos ou a data HTTP da próxima tentativa."""
    try:
        return max(0, int(valor))
    except ValueError:
        try:
            data = parsedate_to_datetime(valor)
            return max(0, (data - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def espera_limite(headers: Cabecalhos) -> float:
    """Converta o limite HTTP anunciado em segundos de espera."""
    espera = _espera_retry_after(headers.get("Retry-After") or "")
    if espera is not None:
        return espera
    valor = headers.get("X-RateLimit-Reset") or ""
    if not valor.isdecimal():
        return 0
    segundos = int(valor)
    return max(0, segundos - time.time()) if segundos >= 1_000_000_000 else segundos


class SessaoPortal:
    """Mantenha a autenticação e limite as tentativas por requisição."""

    def __init__(
        self, login: str, senha: str, *,
        origem: str = "https://rotacerta.solucoesterceirizadas.com.br",
    ) -> None:
        """Configure o cliente e mantenha os cookies em memória."""
        self.base = origem.rstrip("/") + "/api/_"
        self.credenciais = {"login": login, "senha": senha}
        self.http = build_opener(HTTPCookieProcessor(CookieJar()), SemRedirecionamento())
        self.token: str | None = None
        self.expira_em: datetime | None = None
        self.proxima_requisicao = 0.0

    def _request(
        self, caminho: str, metodo: str, *,
        corpo: dict[str, str] | None = None, token: str | None = None,
    ) -> object:
        """Monte e execute uma chamada HTTP sujeita a retentativas."""
        req = self._montar_requisicao(caminho, metodo, corpo, token)
        return self._repetir(req)

    def _montar_requisicao(
        self, caminho: str, metodo: str, corpo: dict[str, str] | None, token: str | None,
    ) -> Request:
        """Acrescente credenciais somente às requisições que as exigem."""
        headers = {"Accept": "application/json", "X-RC-Client": "portal-web/3.4.1"}
        dados = None
        if corpo is not None:
            headers["Content-Type"] = "application/json"
            dados = json.dumps(corpo).encode()
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        return Request(self.base + caminho, dados, headers, method=metodo)

    def _repetir(self, req: Request) -> object:
        """Aplique espera crescente às falhas transitórias."""
        for tentativa in range(2):
            try:
                return self._enviar(req)
            except HTTPError as erro:
                self._tratar_http(erro, tentativa)
            except (URLError, TimeoutError):
                pass
            self.proxima_requisicao = max(
                self.proxima_requisicao, time.monotonic() + 2 ** tentativa,
            )
        return self._ultima_tentativa(req)

    def _ultima_tentativa(self, req: Request) -> object:
        """Execute a tentativa final e propague a falha ao coletor."""
        try:
            return self._enviar(req)
        except HTTPError as erro:
            self._registrar_limite_http(erro, 2)
            raise

    def _enviar(self, req: Request) -> object:
        """Respeite a cadência e leia a resposta até o limite de bytes."""
        atraso = self.proxima_requisicao - time.monotonic()
        if atraso > 0:
            time.sleep(atraso)
        self.proxima_requisicao = time.monotonic() + 0.15
        with self.http.open(req, timeout=10) as resposta:
            headers = cast(Cabecalhos, getattr(resposta, "headers", {}))
            if headers.get("X-RateLimit-Remaining") == "0":
                self.proxima_requisicao = time.monotonic() + max(1, espera_limite(headers))
            corpo_resposta = resposta.read(MAX_RESPOSTA_BYTES + 1)
        if len(corpo_resposta) > MAX_RESPOSTA_BYTES:
            raise ValueError("Resposta do portal excede o limite de tamanho")
        return json.loads(corpo_resposta, parse_float=Decimal)

    def _tratar_http(self, erro: HTTPError, tentativa: int) -> None:
        """Propague imediatamente erros HTTP que não admitem retentativa."""
        self._registrar_limite_http(erro, tentativa)
        if erro.code not in (429, 500, 502, 503, 504):
            raise erro

    def _registrar_limite_http(self, erro: HTTPError, tentativa: int) -> None:
        """Adie a próxima requisição quando o portal responder 429."""
        if erro.code == 429:
            headers = cast(Cabecalhos, erro.headers or {})
            espera = max(2 ** tentativa, espera_limite(headers))
            self.proxima_requisicao = time.monotonic() + espera

    def _atualizar_sessao(self) -> None:
        """Troque o token atual pelo token e pela expiração recebidos."""
        dados = cast(Credencial, self._obter_sessao())
        self.expira_em = datetime.fromisoformat(dados["expira_em"])
        self.token = dados["access_token"]

    def _obter_sessao(self) -> object:
        """Renove a sessão existente ou faça novo login quando necessário."""
        if self.token is not None:
            try:
                return self._request("/auth/renovar", "POST")
            except HTTPError as erro:
                if erro.code != 401:
                    raise
                self.token = None
        return self._request("/auth/sessao", "POST", corpo=self.credenciais)

    def _sessao_expirada(self) -> bool:
        """Reserve uma margem de tempo para renovar antes de expirar."""
        margem = datetime.now(timezone.utc) + timedelta(seconds=15)
        return self.token is None or self.expira_em is None or self.expira_em <= margem

    def _consultar(self, caminho: str) -> object:
        """Consulte um recurso e trate uma expiração da sessão durante a chamada."""
        if self._sessao_expirada():
            self._atualizar_sessao()
        try:
            return self._request(caminho, "GET", token=self.token)
        except HTTPError as erro:
            if erro.code != 401:
                raise
            self._atualizar_sessao()
        return self._request(caminho, "GET", token=self.token)

    def listar(self, pagina: int, ordenar: str = "-atualizado_em") -> Pagina:
        """Obtenha a página solicitada com a ordenação do ciclo."""
        parametros = urlencode(dict(pagina=pagina, por_pagina=20, ordenar=ordenar))
        return cast(Pagina, self._consultar(f"/v2/entregas?{parametros}"))

    def detalhe(self, codigo: str) -> Detalhe:
        """Obtenha os campos e o histórico completo da entrega."""
        return cast(Detalhe, self._consultar(f"/v2/entregas/{quote(codigo, safe='')}"))
