"""Funções comuns: texto, MD5, requisições HTTP e download retomável."""
import hashlib
import re
import time
import unicodedata
from pathlib import Path

import requests

SESSAO = requests.Session()
SESSAO.headers["User-Agent"] = "cartas-suscetibilidade-sgb (dados publicos do SGB)"
TENTATIVAS = 5


def norm(texto) -> str:
    """Minúsculas, sem acento, só letras e dígitos separados por espaço."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def conserta_encoding(texto: str) -> str:
    """'MÃ©dia' (UTF-8 lido como latin-1) -> 'Média'."""
    if "Ã" in texto or "Â" in texto:
        try:
            return texto.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return texto


def md5(caminho: Path) -> str:
    h = hashlib.md5()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def get(url: str, **kw) -> requests.Response:
    for i in range(4):
        try:
            r = SESSAO.get(url, timeout=60, **kw)
            r.raise_for_status()
            if not r.content:  # o portal do SGB às vezes responde 200 vazio
                raise requests.RequestException(f"resposta vazia: {url}")
            return r
        except requests.RequestException:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def baixar_arquivo(url: str, destino: Path) -> None:
    """Baixa `url` em `destino`, passando por um `.part` até o tamanho conferir com o Content-Length."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    parcial = destino.with_name(destino.name + ".part")
    for i in range(TENTATIVAS):
        try:
            with SESSAO.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                esperado = int(r.headers.get("Content-Length", 0))
                with open(parcial, "wb") as f:
                    for bloco in r.iter_content(1 << 20):
                        f.write(bloco)
            if esperado and parcial.stat().st_size != esperado:
                raise IOError(f"tamanho {parcial.stat().st_size} != {esperado}")
            parcial.replace(destino)
            return
        except (requests.RequestException, IOError) as e:
            if i == TENTATIVAS - 1:
                raise
            print(f"    nova tentativa ({e}): {url}")
            time.sleep(5 * (i + 1))


def pasta_handle(handle: str) -> str:
    return handle.replace("/", "_")  # doc/22899 -> doc_22899


def gravar(caminho: Path, escrever) -> None:
    """Grava num `.part` e renomeia no fim: um arquivo pela metade nunca fica com o nome final."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    parcial = caminho.with_name(caminho.name + ".part")
    escrever(parcial)
    parcial.replace(caminho)
