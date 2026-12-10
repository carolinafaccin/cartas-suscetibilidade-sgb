"""Shared helpers: text, MD5, HTTP requests and resumable downloads."""
import hashlib
import re
import time
import unicodedata
from pathlib import Path

import requests

SESSION = requests.Session()
SESSION.headers["User-Agent"] = "sgb-susceptibility-br (SGB open data)"
ATTEMPTS = 5


def norm(text) -> str:
    """Lowercase, no accents, only letters and digits separated by single spaces."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def fix_encoding(text: str) -> str:
    """'MÃ©dia' (UTF-8 read as latin-1) -> 'Média'."""
    if "Ã" in text or "Â" in text:
        try:
            return text.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return text


def md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def get(url: str, **kw) -> requests.Response:
    for i in range(4):
        try:
            r = SESSION.get(url, timeout=60, **kw)
            r.raise_for_status()
            if not r.content:  # the SGB portal sometimes answers an empty 200
                raise requests.RequestException(f"empty response: {url}")
            return r
        except requests.RequestException:
            if i == 3:
                raise
            time.sleep(5 * (i + 1))


def download_file(url: str, dest: Path) -> None:
    """Downloads `url` to `dest` through a `.part` file, until the size matches the Content-Length."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    partial = dest.with_name(dest.name + ".part")
    for i in range(ATTEMPTS):
        try:
            with SESSION.get(url, stream=True, timeout=300) as r:
                r.raise_for_status()
                expected = int(r.headers.get("Content-Length", 0))
                with open(partial, "wb") as f:
                    for block in r.iter_content(1 << 20):
                        f.write(block)
            if expected and partial.stat().st_size != expected:
                raise IOError(f"size {partial.stat().st_size} != {expected}")
            partial.replace(dest)
            return
        except (requests.RequestException, IOError) as e:
            if i == ATTEMPTS - 1:
                raise
            print(f"    retrying ({e}): {url}")
            time.sleep(5 * (i + 1))


def handle_folder(handle: str) -> str:
    return handle.replace("/", "_")  # doc/22899 -> doc_22899


def write_atomic(path: Path, write) -> None:
    """Writes to a `.part` file and renames it at the end: a half-written file never gets the final name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".part")
    write(partial)
    partial.replace(path)
