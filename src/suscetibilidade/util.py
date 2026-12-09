"""Shared helpers: text, MD5, HTTP requests and resumable downloads."""
import hashlib
import re
import time
import unicodedata
from pathlib import Path

import requests

SESSAO = requests.Session()
SESSAO.headers["User-Agent"] = "cartas-suscetibilidade-sgb (SGB open data)"
TENTATIVAS = 5


def norm(texto) -> str:
    """Lowercase, no accents, only letters and digits separated by single spaces."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def conserta_encoding(texto: str) -> str:
    """'MÃ©dia' (UTF-8 read as latin-1) -> 'Média'."""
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
            if not r.content:  # the SGB portal sometimes answers an empty 200
                raise requests.RequestException(f"empty response: {url}")
            return r
        except requests.RequestException:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def baixar_arquivo(url: str, destino: Path) -> None:
    """Downloads `url` to `destino` through a `.part` file, until the size matches the Content-Length."""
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
                raise IOError(f"size {parcial.stat().st_size} != {esperado}")
            parcial.replace(destino)
            return
        except (requests.RequestException, IOError) as e:
            if i == TENTATIVAS - 1:
                raise
            print(f"    retrying ({e}): {url}")
            time.sleep(5 * (i + 1))


def pasta_handle(handle: str) -> str:
    return handle.replace("/", "_")  # doc/22899 -> doc_22899


def gravar(caminho: Path, escrever) -> None:
    """Writes to a `.part` file and renames it at the end: a half-written file never gets the final name."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    parcial = caminho.with_name(caminho.name + ".part")
    escrever(parcial)
    parcial.replace(caminho)
