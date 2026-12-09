"""Checks the files in saida_dir before the upload to Zenodo."""
import json

import pandas as pd
import pyarrow.parquet as pq

from . import dicionario
from .config import Config
from .harmonizar import CLASSE_NUM
from .tabelas import parquets

TEMA_PROCESSOS = {"inundacao": {"inundacao", "enxurrada"},
                  "massa": {"movimento_massa", "corrida_massa", "bacias_corrida_enxurrada"}}
CSVS = ["cartas.csv", "municipios.csv", "resumo_por_uf.csv", "camadas.csv", "dicionario.csv",
        "malha_municipal_ibge_2024.parquet", "previa.jpg"]


def validar(cfg: Config) -> bool:
    erros, n_total = [], 0
    arquivos = parquets(cfg)
    if len(arquivos) != 54:
        erros.append(f"{len(arquivos)} GeoParquet files, expected 54 (27 states x 2 themes)")
    for p in arquivos:
        _, tema, uf = p.stem.split("_")
        f = pq.ParquetFile(p)
        col = json.loads(f.schema_arrow.metadata[b"geo"])["columns"]["geometry"]
        if f.schema_arrow.names != dicionario.COLUNAS_PARQUET + ["bbox"]:
            erros.append(f"{p.name}: columns {f.schema_arrow.names}")
        if col.get("crs", {}).get("id", {}).get("code") != 4674:
            erros.append(f"{p.name}: CRS is not EPSG:4674")
        if "covering" not in col:
            erros.append(f"{p.name}: no bbox column (GeoParquet 1.1)")
        t = f.read(columns=["cd_mun", "sigla_uf", "tema", "processo", "classe", "classe_num"]).to_pandas()
        n_total += len(t)
        if t["cd_mun"].isna().any() or not t["cd_mun"].str.fullmatch(r"\d{7}").all():
            erros.append(f"{p.name}: cd_mun empty or malformed")
        if set(t["sigla_uf"]) != {uf} or set(t["tema"]) != {tema}:
            erros.append(f"{p.name}: state or theme do not match the file name")
        if not set(t["processo"]) <= TEMA_PROCESSOS[tema]:
            erros.append(f"{p.name}: processes {set(t['processo'])}")
        if not set(t["classe"].dropna()) <= set(dicionario.CLASSES):
            erros.append(f"{p.name}: classes {set(t['classe'])}")
        esperado = t["classe"].map(CLASSE_NUM)
        if not (esperado.fillna(-1) == t["classe_num"].astype("float").fillna(-1)).all():
            erros.append(f"{p.name}: classe_num does not match classe")
    for csv in CSVS:
        if not (cfg.saida / csv).exists():
            erros.append(f"{csv}: missing")
    descritas = {a: {c for c, _, _ in cols} for a, cols in dicionario.ARQUIVOS.items()}
    for csv in ["cartas.csv", "municipios.csv", "resumo_por_uf.csv", "camadas.csv"]:
        if (cfg.saida / csv).exists():
            cols = set(pd.read_csv(cfg.saida / csv, nrows=0).columns)
            if cols != descritas[csv]:
                erros.append(f"{csv}: columns differ from the data dictionary {cols ^ descritas[csv]}")
    if (cfg.saida / "cartas.csv").exists():
        n_cartas = pd.read_csv(cfg.saida / "cartas.csv")["n_poligonos"].sum()
        if n_cartas != n_total:
            erros.append(f"cartas.csv adds up to {n_cartas:,} polygons, the GeoParquet files have {n_total:,}")
    for e in erros:
        print(f"  FAILED {e}")
    print(f"  {n_total:,} polygons checked; {'ok' if not erros else f'{len(erros)} failures'}")
    return not erros
