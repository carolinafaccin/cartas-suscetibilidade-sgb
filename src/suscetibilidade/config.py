"""Pastas a partir de config/config.local.json.

- dados_dir: intermediários da harmonização e a fonte das figuras (pasta local, fora do git).
- zips_dir: os zips das cartas, em <zips_dir>/<handle>/<nome original>. Padrão: <dados_dir>/zips.
- saida_dir: os arquivos publicados no Zenodo (GeoParquet e tabelas).
- malha_municipal: malha municipal do IBGE 2024 (GeoPackage ou o zip do shapefile do IBGE).
  Padrão: <dados_dir>/ibge/BR_Municipios_2024.zip, baixado pelo `coletar`.
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DOCS = RAIZ / "docs"  # catálogo, seleção e manifesto, versionados no git
DOCS_IMG = DOCS / "img"


class Config:
    def __init__(self):
        arq = RAIZ / "config" / "config.local.json"
        if not arq.exists():
            raise SystemExit("config/config.local.json não existe: copie o .example e preencha as pastas.")
        c = json.loads(arq.read_text(encoding="utf-8"))
        self.dados = Path(c["dados_dir"])
        self.zips = Path(c.get("zips_dir") or self.dados / "zips")
        self.saida = Path(c["saida_dir"])
        self.zenodo_md = self.saida / "ZENODO.md"  # campos e descrição do registro; não vai no upload
        self.malha = Path(c.get("malha_municipal") or self.dados / "ibge" / "BR_Municipios_2024.zip")
        self.itens = DOCS / "itens_rigeo.csv"                # catálogo das cartas (`coletar`)
        self.manifesto = DOCS / "manifesto_download.csv"     # url, caminho, bytes, baixado_em (`baixar`)
        self.selecao = DOCS / "selecao.csv"                  # carta usada por município e tema (`harmonizar`)
        self.por_carta = self.dados / "_por_carta"        # uma carta harmonizada por arquivo
        self.tmp = self.dados / "_tmp"
