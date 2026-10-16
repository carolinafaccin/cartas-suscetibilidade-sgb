"""Base nacional harmonizada das cartas de suscetibilidade do SGB, do catálogo ao pacote do Zenodo.

    python pipeline.py coletar [--uf AC,ES]        portal do SGB + RIGEO -> catálogo das cartas
    python pipeline.py baixar [--uf AC,ES]         zips das cartas, conferidos pelo MD5
    python pipeline.py harmonizar [--uf AC,ES]     GeoParquet por tema e UF + camadas.csv
    python pipeline.py tabelas                     cartas, municípios, resumo, dicionário, LEIAME.md
    python pipeline.py validar                     confere a saída antes do upload
    python pipeline.py figuras                     figuras do README e previa.jpg
    python pipeline.py diagnostico                 tabela de cobertura em Markdown

Pastas em config/config.local.json (ver src/suscetibilidade/config.py).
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
    ap.add_argument("etapa", choices=ETAPAS)
    ap.add_argument("--uf", help="só estas UFs, separadas por vírgula (coletar, baixar, harmonizar)")
    ap.add_argument("--refazer", action="store_true", help="harmonizar: refaz cartas já processadas")
    ap.add_argument("--processos", type=int, default=max(1, (os.cpu_count() or 2) - 2))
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
