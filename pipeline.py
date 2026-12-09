"""Harmonized national dataset of the SGB susceptibility maps, from the catalog to the Zenodo package.

    python pipeline.py coletar [--uf AC,ES]        collect: SGB portal + RIGEO -> map catalog
    python pipeline.py baixar [--uf AC,ES]         download: map zips, checked against their MD5
    python pipeline.py harmonizar [--uf AC,ES]     harmonize: GeoParquet per theme and state + camadas.csv
    python pipeline.py tabelas                     tables: maps, municipalities, summary, dictionary, boundaries
    python pipeline.py validar                     validate: check the output before uploading
    python pipeline.py figuras                     figures: README figures and previa.jpg
    python pipeline.py diagnostico                 diagnostics: coverage table in Markdown

Step names are in Portuguese, like the module names. Folders are set in config/config.local.json
(see src/suscetibilidade/config.py).
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from suscetibilidade import baixar, coletar, diagnostico, figuras, harmonizar, tabelas, validar  # noqa: E402
from suscetibilidade.config import Config  # noqa: E402

ETAPAS = ["coletar", "baixar", "harmonizar", "tabelas", "validar", "figuras", "diagnostico"]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("etapa", choices=ETAPAS, help="pipeline step")
    ap.add_argument("--uf", help="only these states (UF codes), comma-separated (coletar, baixar, harmonizar)")
    ap.add_argument("--refazer", action="store_true", help="harmonizar: reprocess maps already harmonized")
    ap.add_argument("--processos", type=int, default=max(1, (os.cpu_count() or 2) - 2),
                    help="harmonizar: number of worker processes (default: CPUs minus 2)")
    a = ap.parse_args()
    cfg = Config()
    ufs = [u.strip().upper() for u in a.uf.split(",")] if a.uf else None
    if a.etapa == "coletar":
        coletar.coletar(cfg, ufs)
    elif a.etapa == "baixar":
        baixar.baixar(cfg, ufs)
    elif a.etapa == "harmonizar":
        harmonizar.harmonizar(cfg, ufs, a.refazer, a.processos)
    elif a.etapa == "tabelas":
        tabelas.tabelas(cfg)
    elif a.etapa == "validar":
        sys.exit(0 if validar.validar(cfg) else 1)
    elif a.etapa == "figuras":
        figuras.figuras(cfg)
    else:
        print(diagnostico.diagnostico(cfg))


if __name__ == "__main__":
    main()
