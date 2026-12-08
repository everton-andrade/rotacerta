"""Verifica o conteúdo preparado no Git. Exibe apenas caminhos e regras."""

import re
import subprocess
import sys
from pathlib import Path, PurePosixPath


EXTENSOES = {".har", ".dump", ".backup", ".bundle", ".zip", ".gz", ".pem", ".key", ".p12", ".pfx"}
VARIAVEIS = "ROTA_LOGIN|ROTA_SENHA|POSTGRES_PASSWORD"
ATRIBUICAO = re.compile(rf"^[ \t]*(?:export[ \t]+)?({VARIAVEIS})[ \t]*=[ \t]*(.*?)[ \t]*$", re.M)
REGRAS = {
    "JWT": re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    "cabeçalho ou campo de autenticação": re.compile(
        r'''(?im)^\s*["']?(?:authorization|cookie|set-cookie|access_token|refresh_token)["']?\s*:\s*["']?(?:bearer\s+)?[\w%./+=-]{4,}'''
    ),
    "cookie em formato de cabeçalho": re.compile(r"(?im)^\s*(?:set-)?cookie\s*:\s*\S+=\S"),
    "token Bearer": re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{20,}"),
    "chave privada": re.compile(r"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"),
}


def git(*args):
    return subprocess.check_output(["git", *args], stderr=subprocess.DEVNULL)


def atribuicoes(texto):
    return [(nome, valor.strip().strip("'\"")) for nome, valor in ATRIBUICAO.findall(texto)]


def arquivo_sensivel(caminho):
    nome = caminho.name.casefold()
    return (
        (nome != ".env.example" and (nome.startswith(".env.") or nome == ".env"))
        or caminho.suffix.casefold() in EXTENSOES
        or bool({"attachments", ".codex-attachments"} & set(caminho.parts))
    )


def verificar():
    pastas = (Path("."), Path("rotacerta-ia"), Path("rotacerta-humano"))
    segredos = {
        valor
        for pasta in pastas
        if (ambiente := pasta / ".env").is_file()
        for _, valor in atribuicoes(ambiente.read_text(encoding="utf-8"))
        if len(valor) >= 6 and valor != "troque-esta-senha-local"
    }

    problemas = False
    for bruto in git("ls-files", "--stage", "-z").split(b"\0"):
        if not bruto:
            continue
        metadados, nome = bruto.split(b"\t", 1)
        modo, objeto, _ = metadados.split()
        if modo == b"160000":
            continue
        caminho = PurePosixPath(nome.decode(errors="surrogateescape"))
        if arquivo_sensivel(caminho):
            print(f"{str(caminho)!r}: arquivo sensível", file=sys.stderr)
            problemas = True
            continue
        conteudo = git("cat-file", "blob", objeto.decode()).decode(errors="replace")
        motivos = [regra for regra, padrao in REGRAS.items() if padrao.search(conteudo)]
        for chave, valor in atribuicoes(conteudo):
            if valor and (caminho.name, chave, valor) != (
                ".env.example", "POSTGRES_PASSWORD", "troque-esta-senha-local",
            ):
                motivos.append(f"{chave} preenchida")
        if any(valor in conteudo for valor in segredos):
            motivos.append("valor presente no .env local")
        if motivos:
            print(f"{str(caminho)!r}: {', '.join(dict.fromkeys(motivos))}", file=sys.stderr)
            problemas = True

    if problemas:
        print("Commit bloqueado. Remova os dados sensíveis e prepare os arquivos novamente.",
              file=sys.stderr)
    return problemas


if __name__ == "__main__":
    try:
        sys.exit(1 if verificar() else 0)
    except (OSError, UnicodeError, subprocess.CalledProcessError):
        sys.exit("Não foi possível verificar os arquivos preparados. Commit bloqueado.")
