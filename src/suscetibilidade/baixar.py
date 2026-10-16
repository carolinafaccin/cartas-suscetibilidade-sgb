"""Baixa os zips das cartas do RIGEO para <zips_dir>/<handle>/<nome original>, conferidos pelo MD5.

Um zip que já está lá com o tamanho informado pelo RIGEO não é baixado de novo (o MD5 dele é
conferido no `harmonizar`). O RIGEO entrega cerca de 150 KB/s por conexão e aceita no máximo
6 conexões: a coleta completa (cerca de 350 GB) leva dias.
"""
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

from .coletar import filtrar_uf, ler_itens, zips_das_cartas
from .config import Config
from .util import baixar_arquivo, md5, pasta_handle

PARALELO = 6


def caminho_zip(cfg: Config, handle: str, z: dict) -> Path:
    return cfg.zips / pasta_handle(handle) / z["nome"]


def presente(cfg: Config, handle: str, z: dict) -> bool:
    p = caminho_zip(cfg, handle, z)
    return p.exists() and p.stat().st_size == int(z["bytes"] or -1)


def baixar_do_rigeo(z: dict, destino: Path) -> None:
    for _ in range(3):
        baixar_arquivo(z["url"], destino)
        if md5(destino) == z["md5"]:
            return
        destino.unlink()
    raise IOError(f"MD5 não confere depois de 3 tentativas: {z['nome']}")


def atualizar_manifesto(cfg: Config) -> None:
    """url, caminho, bytes e data de download de cada zip presente. A data de um zip que não mudou é mantida."""
    anteriores = {}
    if cfg.manifesto.exists():
        with open(cfg.manifesto, encoding="utf-8") as f:
            anteriores = {r["url"]: r for r in csv.DictReader(f)}
    linhas = []
    for h, z in zips_das_cartas(ler_itens(cfg)):
        if not presente(cfg, h, z):
            continue
        p, antes = caminho_zip(cfg, h, z), anteriores.get(z["url"], {})
        caminho = p.relative_to(cfg.zips).as_posix()
        mesmo = antes.get("caminho") == caminho and antes.get("bytes") == str(z["bytes"]) and antes.get("baixado_em")
        linhas.append({"url": z["url"], "caminho": caminho, "bytes": z["bytes"],
                       "baixado_em": mesmo or date.fromtimestamp(p.stat().st_mtime).isoformat()})
    cfg.manifesto.parent.mkdir(parents=True, exist_ok=True)
    with open(cfg.manifesto, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["url", "caminho", "bytes", "baixado_em"])
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda r: r["caminho"]))


def baixar(cfg: Config, ufs: list[str] | None) -> None:
    tarefas = zips_das_cartas(filtrar_uf(ler_itens(cfg), ufs))
    novos = [(h, z) for h, z in tarefas if not presente(cfg, h, z)]
    gb = sum(int(z["bytes"] or 0) for _, z in novos) / 1e9
    print(f"{len(tarefas)} zips; {len(novos)} a baixar do RIGEO ({gb:.1f} GB)")
    falhas = []
    with ThreadPoolExecutor(PARALELO) as ex:
        # os menores primeiro: o máximo de cartas prontas o quanto antes
        ordem = sorted(novos, key=lambda t: int(t[1]["bytes"] or 0))
        futuros = {ex.submit(baixar_do_rigeo, z, caminho_zip(cfg, h, z)): z for h, z in ordem}
        for n, f in enumerate(as_completed(futuros), 1):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                falhas.append((futuros[f]["nome"], str(e)[:200]))
            if n % 50 == 0 or n == len(novos):
                print(f"  {n}/{len(novos)} falhas={len(falhas)}", flush=True)
                atualizar_manifesto(cfg)
    atualizar_manifesto(cfg)
    for nome, e in falhas:
        print(f"  FALHA {nome}: {e}")
