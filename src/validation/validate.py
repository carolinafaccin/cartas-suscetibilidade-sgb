"""Checks the files in output_dir before the upload to Zenodo."""
import json

import pandas as pd
import pyarrow.parquet as pq

from src.config import Config
from src.harmonize.harmonize import CLASS_NUM
from src.tables import dictionary
from src.tables.tables import parquets

THEME_PROCESSES = {"inundacao": {"inundacao", "enxurrada"},
                   "massa": {"movimento_massa", "corrida_massa", "bacias_corrida_enxurrada"}}
OUTPUT_FILES = ["cartas.csv", "municipios.csv", "resumo_por_uf.csv", "camadas.csv", "dicionario.csv",
                "malha_municipal_ibge_2024.parquet", "previa.jpg"]


def validate(cfg: Config) -> bool:
    errors, n_total = [], 0
    files = parquets(cfg)
    if len(files) != 54:
        errors.append(f"{len(files)} GeoParquet files, expected 54 (27 states x 2 themes)")
    for p in files:
        _, theme, uf = p.stem.split("_")
        f = pq.ParquetFile(p)
        col = json.loads(f.schema_arrow.metadata[b"geo"])["columns"]["geometry"]
        if f.schema_arrow.names != dictionary.PARQUET_COLUMNS + ["bbox"]:
            errors.append(f"{p.name}: columns {f.schema_arrow.names}")
        if col.get("crs", {}).get("id", {}).get("code") != 4674:
            errors.append(f"{p.name}: CRS is not EPSG:4674")
        if "covering" not in col:
            errors.append(f"{p.name}: no bbox column (GeoParquet 1.1)")
        t = f.read(columns=["cd_mun", "sigla_uf", "tema", "processo", "classe", "classe_num"]).to_pandas()
        n_total += len(t)
        if t["cd_mun"].isna().any() or not t["cd_mun"].str.fullmatch(r"\d{7}").all():
            errors.append(f"{p.name}: cd_mun empty or malformed")
        if set(t["sigla_uf"]) != {uf} or set(t["tema"]) != {theme}:
            errors.append(f"{p.name}: state or theme do not match the file name")
        if not set(t["processo"]) <= THEME_PROCESSES[theme]:
            errors.append(f"{p.name}: processes {set(t['processo'])}")
        if not set(t["classe"].dropna()) <= set(dictionary.CLASSES):
            errors.append(f"{p.name}: classes {set(t['classe'])}")
        expected = t["classe"].map(CLASS_NUM)
        if not (expected.fillna(-1) == t["classe_num"].astype("float").fillna(-1)).all():
            errors.append(f"{p.name}: classe_num does not match classe")
    for name in OUTPUT_FILES:
        if not (cfg.output / name).exists():
            errors.append(f"{name}: missing")
    described = {name: {c for c, _, _ in cols} for name, cols in dictionary.FILES.items()}
    for name in ["cartas.csv", "municipios.csv", "resumo_por_uf.csv", "camadas.csv"]:
        if (cfg.output / name).exists():
            cols = set(pd.read_csv(cfg.output / name, nrows=0).columns)
            if cols != described[name]:
                errors.append(f"{name}: columns differ from the data dictionary {cols ^ described[name]}")
    if (cfg.output / "cartas.csv").exists():
        n_maps = pd.read_csv(cfg.output / "cartas.csv")["n_poligonos"].sum()
        if n_maps != n_total:
            errors.append(f"cartas.csv adds up to {n_maps:,} polygons, the GeoParquet files have {n_total:,}")
    for e in errors:
        print(f"  FAILED {e}")
    print(f"  {n_total:,} polygons checked; {'ok' if not errors else f'{len(errors)} failures'}")
    return not errors
