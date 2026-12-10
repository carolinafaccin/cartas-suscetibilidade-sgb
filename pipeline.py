"""Harmonized national dataset of the SGB susceptibility maps, from the catalog to the Zenodo package.

    python pipeline.py collect [--states AC,ES]     SGB portal + RIGEO -> map catalog
    python pipeline.py download [--states AC,ES]    map zips, checked against their MD5
    python pipeline.py harmonize [--states AC,ES]   GeoParquet per theme and state + camadas.csv
    python pipeline.py tables                       maps, municipalities, summary, dictionary, boundaries
    python pipeline.py validate                     check the output before uploading
    python pipeline.py figures                      README figures and previa.jpg
    python pipeline.py coverage                     coverage table in Markdown

Folders are set in config/config.local.json (see src/config.py).
"""
import argparse
import os
import sys

from src.collect import catalog
from src.config import Config
from src.download import zips
from src.figures import figures
from src.harmonize import harmonize
from src.tables import coverage, tables
from src.validation import validate

STEPS = ["collect", "download", "harmonize", "tables", "validate", "figures", "coverage"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=STEPS, help="pipeline step")
    ap.add_argument("--states", help="only these states (UF codes), comma-separated (collect, download, harmonize)")
    ap.add_argument("--redo", action="store_true", help="harmonize: reprocess maps already harmonized")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 2),
                    help="harmonize: number of worker processes (default: CPUs minus 2)")
    a = ap.parse_args()
    cfg = Config()
    states = [u.strip().upper() for u in a.states.split(",")] if a.states else None
    if a.step == "collect":
        catalog.collect(cfg, states)
    elif a.step == "download":
        zips.download(cfg, states)
    elif a.step == "harmonize":
        harmonize.harmonize(cfg, states, a.redo, a.workers)
    elif a.step == "tables":
        tables.tables(cfg)
    elif a.step == "validate":
        sys.exit(0 if validate.validate(cfg) else 1)
    elif a.step == "figures":
        figures.figures(cfg)
    else:
        print(coverage.coverage(cfg))


if __name__ == "__main__":
    main()
