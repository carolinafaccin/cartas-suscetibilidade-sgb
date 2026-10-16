"""Confere os arquivos de saida_dir antes do upload no Zenodo."""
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
        erros.append(f"{len(arquivos)} GeoParquet, esperados 54 (27 UFs x 2 temas)")
    for p in arquivos:
        _, tema, uf = p.stem.split("_")
        f = pq.ParquetFile(p)
        col = json.loads(f.schema_arrow.metadata[b"geo"])["columns"]["geometry"]
        if f.schema_arrow.names != dicionario.COLUNAS_PARQUET + ["bbox"]:
            erros.append(f"{p.name}: colunas {f.schema_arrow.names}")
        if col.get("crs", {}).get("id", {}).get("code") != 4674:
            erros.append(f"{p.name}: CRS não é EPSG:4674")
        if "covering" not in col:
            erros.append(f"{p.name}: sem coluna de bbox (GeoParquet 1.1)")
        t = f.read(columns=["cd_mun", "sigla_uf", "tema", "processo", "classe", "classe_num"]).to_pandas()
        n_total += len(t)
        if t["cd_mun"].isna().any() or not t["cd_mun"].str.fullmatch(r"\d{7}").all():
            erros.append(f"{p.name}: cd_mun vazio ou fora do padrão")
        if set(t["sigla_uf"]) != {uf} or set(t["tema"]) != {tema}:
            erros.append(f"{p.name}: UF ou tema não batem com o nome do arquivo")
        if not set(t["processo"]) <= TEMA_PROCESSOS[tema]:
            erros.append(f"{p.name}: processos {set(t['processo'])}")
        if not set(t["classe"].dropna()) <= set(dicionario.CLASSES):
            erros.append(f"{p.name}: classes {set(t['classe'])}")
        esperado = t["classe"].map(CLASSE_NUM)
        if not (esperado.fillna(-1) == t["classe_num"].astype("float").fillna(-1)).all():
            erros.append(f"{p.name}: classe_num não corresponde a classe")
    for csv in CSVS:
        if not (cfg.saida / csv).exists():
            erros.append(f"{csv}: não existe")
    descritas = {a: {c for c, _, _ in cols} for a, cols in dicionario.ARQUIVOS.items()}
    for csv in ["cartas.csv", "municipios.csv", "resumo_por_uf.csv", "camadas.csv"]:
        if (cfg.saida / csv).exists():
            cols = set(pd.read_csv(cfg.saida / csv, nrows=0).columns)
            if cols != descritas[csv]:
                erros.append(f"{csv}: colunas fora do dicionário {cols ^ descritas[csv]}")
    if (cfg.saida / "cartas.csv").exists():
        n_cartas = pd.read_csv(cfg.saida / "cartas.csv")["n_poligonos"].sum()
        if n_cartas != n_total:
            erros.append(f"cartas.csv soma {n_cartas:,} polígonos, os GeoParquet têm {n_total:,}")
    for e in erros:
        print(f"  FALHA {e}")
    print(f"  {n_total:,} polígonos conferidos; {'ok' if not erros else f'{len(erros)} falhas'}")
    return not erros
