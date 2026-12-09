"""Folders, read from config/config.local.json.

- dados_dir: intermediate files of the harmonization and the font files of the figures (local folder, outside git).
- zips_dir: the map zips, in <zips_dir>/<handle>/<original name>. Default: <dados_dir>/zips.
- saida_dir: the files published on Zenodo (GeoParquet and tables).
- malha_municipal: IBGE 2024 municipal boundaries (GeoPackage or IBGE's shapefile zip).
  Default: <dados_dir>/ibge/BR_Municipios_2024.zip, downloaded by `coletar`.
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DOCS = RAIZ / "docs"  # catalog, selection and manifest, versioned in git
DOCS_IMG = DOCS / "img"


class Config:
    def __init__(self):
        arq = RAIZ / "config" / "config.local.json"
        if not arq.exists():
            raise SystemExit("config/config.local.json does not exist: copy the .example file and fill in the folders.")
        c = json.loads(arq.read_text(encoding="utf-8"))
        self.dados = Path(c["dados_dir"])
        self.zips = Path(c.get("zips_dir") or self.dados / "zips")
        self.saida = Path(c["saida_dir"])
        self.malha = Path(c.get("malha_municipal") or self.dados / "ibge" / "BR_Municipios_2024.zip")
        self.itens = DOCS / "itens_rigeo.csv"                # map catalog (`coletar`)
        self.manifesto = DOCS / "manifesto_download.csv"     # url, path, bytes, download date (`baixar`)
        self.selecao = DOCS / "selecao.csv"                  # map used per municipality and theme (`harmonizar`)
        self.por_carta = self.dados / "_por_carta"        # one harmonized map per file
        self.tmp = self.dados / "_tmp"
