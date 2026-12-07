"""Conte tokens de código das duas variantes com o vocabulário o200k_base."""

from pathlib import Path

import tiktoken


encoding = tiktoken.get_encoding("o200k_base")
root = Path(__file__).resolve().parent
for nome in ("rotacerta-ia", "rotacerta-humano"):
    pasta = root / nome
    codigo = [p for p in pasta.glob("*.py") if not p.name.startswith("test_")]
    codigo.extend(pasta / p for p in (
        "schema.sql", "Dockerfile", "compose.yaml", "requirements.txt",
        ".githooks/pre-commit", ".githooks/verificar_segredos.py",
    ))
    codigo.extend(pasta.glob("templates/*.html"))
    testes = list(pasta.glob("test_*.py"))
    contagens = [
        sum(len(encoding.encode_ordinary(p.read_text(encoding="utf-8"))) for p in grupo)
        for grupo in (codigo, testes)
    ]
    print(nome, *contagens)
