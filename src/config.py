"""Folders, read from config/config.local.json.

- data_dir: intermediate files of the harmonization and the IBGE boundaries (local folder, outside git).
- zips_dir: the map zips, in <zips_dir>/<handle>/<original name>. Default: <data_dir>/zips.
- output_dir: the files published on Zenodo (GeoParquet and tables).
- boundaries: IBGE 2024 municipal boundaries (GeoPackage or IBGE's shapefile zip).
  Default: <data_dir>/ibge/BR_Municipios_2024.zip, downloaded by `collect`.
"""
import json
import sys
from pathlib import Path

# UTF-8 output on any system (Windows uses cp1252 when the output is redirected to a file or pipe)
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure") and (_s.encoding or "").lower() != "utf-8":
        _s.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"  # catalog, selection and manifest, versioned in git
DOCS_IMG = DOCS / "img"


class Config:
    def __init__(self):
        path = ROOT / "config" / "config.local.json"
        if not path.exists():
            raise SystemExit("config/config.local.json does not exist: copy the .example file and fill in the folders.")
        c = json.loads(path.read_text(encoding="utf-8"))
        self.data = Path(c["data_dir"]).expanduser()
        self.zips = Path(c.get("zips_dir") or self.data / "zips").expanduser()
        self.output = Path(c["output_dir"]).expanduser()
        self.boundaries = Path(c.get("boundaries") or self.data / "ibge" / "BR_Municipios_2024.zip").expanduser()
        # The three CSV files in docs/ keep their Portuguese names and columns, like the published data
        self.items = DOCS / "itens_rigeo.csv"            # map catalog (`collect`)
        self.manifest = DOCS / "manifesto_download.csv"  # url, path, bytes, download date (`download`)
        self.selection = DOCS / "selecao.csv"            # map used per municipality and theme (`harmonize`)
        self.by_map = self.data / "_by_map"              # one harmonized map per file
        self.tmp = self.data / "_tmp"
