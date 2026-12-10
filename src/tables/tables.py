"""Supporting files published with the GeoParquet files: maps, municipalities, summary by state,
data dictionary and the municipal boundaries used.

The file names, columns and values are the published ones and stay in Portuguese (see dictionary.py).
"""
import json

import pandas as pd
import pyarrow.parquet as pq

from src.collect.catalog import read_items
from src.config import Config
from src.harmonize.harmonize import THEMES
from src.municipalities import read_boundaries
from src.tables import dictionary
from src.utils import write_atomic

BOUNDARIES_PARQUET = "malha_municipal_ibge_2024.parquet"

# Maps without polygons whose cause was checked by hand in the 2026-10-13 collection.
# The reasons are values of the `motivo` column of cartas.csv and stay in Portuguese, like all
# values in the published data; REASON_EN has their English text for the coverage table.
KNOWN_REASONS = {
    "doc/15696": "o RIGEO responde erro 500 ao baixar o zip do SIG (sig_canelinha_sc.zip)",
    "doc/15119": "o RIGEO responde erro 500 ao baixar o zip do SIG (bc_corupa_sc.zip)",
    "doc/15207": "o RIGEO responde erro 500 ao baixar o zip do SIG (sig_registro_sp_suscet.zip)",
    "doc/14988": "o item do RIGEO traz o zip de outro município",
    "doc/14997": "o item do RIGEO traz o zip de outro município",
    "doc/20668": "o item do RIGEO traz o zip de outro município",
    "doc/21213": "o item do RIGEO traz o zip de outro município",
    "doc/14897": "o item só tem base cartográfica e MDE, sem vetor de suscetibilidade",
    "doc/15210": "o item só tem base cartográfica e MDE, sem vetor de suscetibilidade",
    "doc/21473": "a suscetibilidade está em Personal Geodatabase (.mdb), formato não lido",
    "doc/21474": "a suscetibilidade está em Personal Geodatabase (.mdb), formato não lido",
    "doc/21475": "a suscetibilidade está em Personal Geodatabase (.mdb), formato não lido",
}
STATUS_REASON = {
    "sem_zip": "o item do RIGEO não tem zip com o SIG",
    "sem_link": "o portal do SGB lista o município, mas sem link para o RIGEO",
}
REPLACED = "substituída por carta mais recente do mesmo município"
NO_RIGEO_ZIP = "zip não disponível para download no RIGEO"
REASON_EN = {
    "o RIGEO responde erro 500 ao baixar o zip do SIG": "RIGEO returns error 500 when downloading the GIS zip",
    "o item do RIGEO traz o zip de outro município": "The RIGEO item holds the zip of another municipality",
    "o item só tem base cartográfica e MDE, sem vetor de suscetibilidade":
        "The item only has the base map and DEM, no susceptibility vectors",
    "a suscetibilidade está em Personal Geodatabase (.mdb), formato não lido":
        "Susceptibility is in a Personal Geodatabase (.mdb), a format not read",
    STATUS_REASON["sem_zip"]: "The RIGEO item has no zip with the GIS",
    STATUS_REASON["sem_link"]: "The SGB portal lists the municipality, but with no link to RIGEO",
    REPLACED: "Replaced by a more recent map of the same municipality",
    NO_RIGEO_ZIP: "Zip not available for download from RIGEO",
}


def parquets(cfg: Config) -> list:
    return sorted(p for t in THEMES for p in cfg.output.glob(f"suscetibilidade_{t}_*.parquet"))


def attributes(cfg: Config) -> pd.DataFrame:
    """Non-geometry columns of all GeoParquet files."""
    cols = ["cd_mun", "nm_mun", "sigla_uf", "handle", "data_carta", "tema", "processo", "esquema", "classe"]
    return pd.concat([pq.read_table(p, columns=cols).to_pandas() for p in parquets(cfg)], ignore_index=True)


def maps_table(cfg: Config, attrs: pd.DataFrame) -> pd.DataFrame:
    """cartas.csv: one row per map."""
    items = read_items(cfg)
    layers = pd.read_csv(cfg.output / "camadas.csv", dtype=str, keep_default_na=False)
    selection = pd.read_csv(cfg.selection, dtype=str, keep_default_na=False)
    replaced = set(selection.loc[selection["situacao"] != "usada", "handle"]) - set(attrs["handle"])

    # One row per RIGEO item; portal municipalities with no link get one row each
    linked = items[items["handle"] != ""].groupby("handle", as_index=False).agg(
        {**{c: "first" for c in items.columns if c not in ("handle", "nm_mun_portal")},
         "nm_mun_portal": lambda s: "|".join(dict.fromkeys(s))})
    maps = pd.concat([linked, items[items["handle"] == ""]], ignore_index=True)

    per_map = attrs.groupby("handle").agg(
        temas=("tema", lambda s: "|".join(sorted(set(s)))),
        processos=("processo", lambda s: "|".join(sorted(set(s)))),
        n_poligonos=("tema", "size"))
    maps = maps.merge(per_map, left_on="handle", right_index=True, how="left")
    maps["incluida"] = maps["n_poligonos"].notna().map({True: "sim", False: "nao"})
    maps["n_poligonos"] = maps["n_poligonos"].astype("Int64")

    def reason(c) -> str:
        if c["incluida"] == "sim":
            return ""
        if c["handle"] in replaced:
            return REPLACED
        if c["handle"] in KNOWN_REASONS:
            return KNOWN_REASONS[c["handle"]]
        if c["status"] in STATUS_REASON:
            return STATUS_REASON[c["status"]]
        sit = layers.loc[(layers["handle"] == c["handle"]) & ~layers["situacao"].str.startswith("zip"), "situacao"]
        return "; ".join(dict.fromkeys(sit)) or NO_RIGEO_ZIP

    maps["motivo"] = maps.apply(reason, axis=1)
    maps["zips"] = maps["zips"].map(lambda z: "|".join(x["nome"] for x in json.loads(z or "[]")))
    maps["url_rigeo"] = maps["handle"].map(lambda h: f"https://rigeo.sgb.gov.br/handle/{h}" if h else "")
    maps = maps.rename(columns={"data": "data_carta", "licenca": "licenca_rigeo"})
    cols = [c for c, _, _ in dictionary.FILES["cartas.csv"]]
    return maps[cols].sort_values(["sigla_uf", "nm_mun_portal"])


def municipalities_table(attrs: pd.DataFrame) -> pd.DataFrame:
    """municipios.csv: one row per municipality in the dataset."""
    base = attrs.groupby("cd_mun").agg(nm_mun=("nm_mun", "first"), sigla_uf=("sigla_uf", "first"))
    for theme in THEMES:
        t = attrs[attrs["tema"] == theme].groupby("cd_mun").agg(h=("handle", "first"), d=("data_carta", "first"))
        base[f"handle_{theme}"], base[f"data_{theme}"] = t["h"], t["d"]
    for p in dictionary.PROCESSES:
        g = attrs[attrs["processo"] == p].groupby("cd_mun")
        base[f"{p}_esquema"] = g["esquema"].agg(lambda s: "|".join(sorted(set(s))))
        base[f"{p}_poligonos"] = g.size().astype("Int64")
    return base.reset_index().sort_values(["sigla_uf", "nm_mun"])


def summary_table(attrs: pd.DataFrame) -> pd.DataFrame:
    """resumo_por_uf.csv: municipalities and polygons by state, theme, process and class."""
    return (attrs.groupby(["sigla_uf", "tema", "processo", "classe"], dropna=False)
            .agg(municipios=("cd_mun", "nunique"), poligonos=("cd_mun", "size")).reset_index())


def boundaries(cfg: Config) -> None:
    """The IBGE 2024 municipal boundaries used for the municipality codes, in GeoParquet, with
    IBGE's columns in lowercase."""
    m = read_boundaries(cfg.boundaries, all_columns=True)
    write_atomic(cfg.output / BOUNDARIES_PARQUET,
                 lambda p: m.to_parquet(p, compression="zstd", write_covering_bbox=True, index=False))


def tables(cfg: Config) -> None:
    attrs = attributes(cfg)
    for name, df in [("cartas.csv", maps_table(cfg, attrs)), ("municipios.csv", municipalities_table(attrs)),
                     ("resumo_por_uf.csv", summary_table(attrs)),
                     ("dicionario.csv", pd.DataFrame(dictionary.rows()))]:
        write_atomic(cfg.output / name, lambda p, df=df: df.to_csv(p, index=False))
    boundaries(cfg)
    print(f"  {attrs['cd_mun'].nunique()} municipalities, {attrs['handle'].nunique()} maps, {len(attrs):,} polygons"
          f" -> {cfg.output}")
