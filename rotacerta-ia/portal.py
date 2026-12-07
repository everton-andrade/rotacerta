import json
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from http.cookiejar import CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    Request,
    build_opener,
)


MAX_RESPOSTA_BYTES = 4 * 1024 * 1024


class SemRedirecionamento(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def espera_limite(headers):
    valor = headers.get("Retry-After")
    if valor:
        try:
            return max(0, int(valor))
        except ValueError:
            try:
                return max(0, (parsedate_to_datetime(valor) - datetime.now(timezone.utc)).total_seconds())
            except (TypeError, ValueError, OverflowError):
                pass
    valor = headers.get("X-RateLimit-Reset", "")
    if valor.isdecimal():
        segundos = int(valor)
        return max(0, segundos - time.time()) if segundos >= 1_000_000_000 else segundos
    return 0


class SessaoPortal:
    def __init__(self, login, senha, *, origem="https://rotacerta.solucoesterceirizadas.com.br"):
        self.base = origem.rstrip("/") + "/api/_"
        self.credenciais = {"login": login, "senha": senha}
        self.http = build_opener(HTTPCookieProcessor(CookieJar()), SemRedirecionamento())
        self.token = None
        self.expira_em = None
        self.proxima_requisicao = 0

    def _request(self, caminho, metodo, *, corpo=None, token=None):
        headers = {"Accept": "application/json", "X-RC-Client": "portal-web/3.4.1"}
        dados = None
        if corpo is not None:
            headers["Content-Type"] = "application/json"
            dados = json.dumps(corpo).encode()
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        req = Request(self.base + caminho, dados, headers, method=metodo)
        for tentativa in range(3):
            atraso = self.proxima_requisicao - time.monotonic()
            if atraso > 0:
                time.sleep(atraso)
            self.proxima_requisicao = time.monotonic() + 0.15
            try:
                with self.http.open(req, timeout=10) as resposta:
                    headers = getattr(resposta, "headers", {})
                    if headers.get("X-RateLimit-Remaining") == "0":
                        self.proxima_requisicao = time.monotonic() + max(1, espera_limite(headers))
                    corpo_resposta = resposta.read(MAX_RESPOSTA_BYTES + 1)
                    if len(corpo_resposta) > MAX_RESPOSTA_BYTES:
                        raise ValueError("Resposta do portal excede o limite de tamanho")
                    return json.loads(corpo_resposta, parse_float=Decimal)
            except HTTPError as erro:
                if erro.code == 429:
                    self.proxima_requisicao = time.monotonic() + max(2 ** tentativa, espera_limite(erro.headers or {}))
                if erro.code not in (429, 500, 502, 503, 504) or tentativa == 2:
                    raise
            except (URLError, TimeoutError):
                if tentativa == 2:
                    raise
            self.proxima_requisicao = max(self.proxima_requisicao, time.monotonic() + 2 ** tentativa)

    def _atualizar_sessao(self):
        if self.token is None:
            dados = self._request("/auth/sessao", "POST", corpo=self.credenciais)
        else:
            try:
                dados = self._request("/auth/renovar", "POST")
            except HTTPError as erro:
                if erro.code != 401:
                    raise
                self.token = None
                dados = self._request("/auth/sessao", "POST", corpo=self.credenciais)
        self.expira_em = datetime.fromisoformat(dados["expira_em"])
        self.token = dados["access_token"]

    def _consultar(self, caminho):
        if self.token is None or self.expira_em <= datetime.now(timezone.utc) + timedelta(seconds=15):
            self._atualizar_sessao()
        try:
            return self._request(caminho, "GET", token=self.token)
        except HTTPError as erro:
            if erro.code != 401:
                raise
            self._atualizar_sessao()
        return self._request(caminho, "GET", token=self.token)

    def listar(self, pagina, ordenar="-atualizado_em"):
        parametros = urlencode(dict(pagina=pagina, por_pagina=20, ordenar=ordenar))
        return self._consultar(f"/v2/entregas?{parametros}")

    def detalhe(self, codigo):
        return self._consultar(f"/v2/entregas/{quote(codigo, safe='')}")
