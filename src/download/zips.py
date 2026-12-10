"""Downloads the map zips from RIGEO to <zips_dir>/<handle>/<original name>, checked against their MD5.

A zip already there with the size reported by RIGEO is not downloaded again (its MD5 is checked
in `harmonize`). RIGEO serves about 150 KB/s per connection and accepts at most 6 connections:
the full download (about 350 GB) takes days.

The columns of docs/manifesto_download.csv stay in Portuguese, like the other CSV files in docs/.
"""
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path

from src.collect.catalog import filter_states, map_zips, read_items
from src.config import Config
from src.utils import download_file, handle_folder, md5

PARALLEL = 6


def zip_path(cfg: Config, handle: str, z: dict) -> Path:
    return cfg.zips / handle_folder(handle) / z["nome"]


def present(cfg: Config, handle: str, z: dict) -> bool:
    p = zip_path(cfg, handle, z)
    return p.exists() and p.stat().st_size == int(z["bytes"] or -1)


def download_from_rigeo(z: dict, dest: Path) -> None:
    for _ in range(3):
        download_file(z["url"], dest)
        if md5(dest) == z["md5"]:
            return
        dest.unlink()
    raise IOError(f"MD5 does not match after 3 attempts: {z['nome']}")


def update_manifest(cfg: Config) -> None:
    """url, path, bytes and download date of each zip present. The date of a zip that did not change is kept."""
    previous = {}
    if cfg.manifest.exists():
        with open(cfg.manifest, encoding="utf-8") as f:
            previous = {r["url"]: r for r in csv.DictReader(f)}
    rows = []
    for h, z in map_zips(read_items(cfg)):
        if not present(cfg, h, z):
            continue
        p, before = zip_path(cfg, h, z), previous.get(z["url"], {})
        rel = p.relative_to(cfg.zips).as_posix()
        same = before.get("caminho") == rel and before.get("bytes") == str(z["bytes"]) and before.get("baixado_em")
        rows.append({"url": z["url"], "caminho": rel, "bytes": z["bytes"],
                     "baixado_em": same or date.fromtimestamp(p.stat().st_mtime).isoformat()})
    cfg.manifest.parent.mkdir(parents=True, exist_ok=True)
    with open(cfg.manifest, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["url", "caminho", "bytes", "baixado_em"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["caminho"]))


def download(cfg: Config, states: list[str] | None) -> None:
    tasks = map_zips(filter_states(read_items(cfg), states))
    new = [(h, z) for h, z in tasks if not present(cfg, h, z)]
    gb = sum(int(z["bytes"] or 0) for _, z in new) / 1e9
    print(f"{len(tasks)} zips; {len(new)} to download from RIGEO ({gb:.1f} GB)")
    failures = []
    with ThreadPoolExecutor(PARALLEL) as ex:
        # smallest first: as many complete maps as early as possible
        order = sorted(new, key=lambda t: int(t[1]["bytes"] or 0))
        futures = {ex.submit(download_from_rigeo, z, zip_path(cfg, h, z)): z for h, z in order}
        for n, f in enumerate(as_completed(futures), 1):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                failures.append((futures[f]["nome"], str(e)[:200]))
            if n % 50 == 0 or n == len(new):
                print(f"  {n}/{len(new)} failures={len(failures)}", flush=True)
                update_manifest(cfg)
    update_manifest(cfg)
    for name, e in failures:
        print(f"  FAILED {name}: {e}")
