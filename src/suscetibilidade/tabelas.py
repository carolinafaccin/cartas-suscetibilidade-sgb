"""Supporting files published with the GeoParquet files: maps, municipalities, summary by state,
data dictionary and the municipal boundaries used."""
import json

import pandas as pd
import pyarrow.parquet as pq

from . import dicionario
from .coletar import ler_itens
from .config import Config
from .harmonizar import TEMAS
from .municipios import CRS, ler_malha
from .util import gravar

MALHA_PARQUET = "malha_municipal_ibge_2024.parquet"

# Maps without polygons whose cause was checked by hand in the 2026-10-13 collection.
# The reasons are values of the `motivo` column of cartas.csv and stay in Portuguese, like all
# values in the published data; MOTIVO_EN has their English text for the coverage table.
MOTIVOS_CONHECIDOS = {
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
MOTIVO_STATUS = {
    "sem_zip": "o item do RIGEO não tem zip com o SIG",
    "sem_link": "o portal do SGB lista o município, mas sem link para o RIGEO",
}
SUBSTITUIDA = "substituída por carta mais recente do mesmo município"
SEM_ZIP_RIGEO = "zip não disponível para download no RIGEO"
MOTIVO_EN = {
    "o RIGEO responde erro 500 ao baixar o zip do SIG": "RIGEO returns error 500 when downloading the GIS zip",
    "o item do RIGEO traz o zip de outro município": "The RIGEO item holds the zip of another municipality",
    "o item só tem base cartográfica e MDE, sem vetor de suscetibilidade":
        "The item only has the base map and DEM, no susceptibility vectors",
    "a suscetibilidade está em Personal Geodatabase (.mdb), formato não lido":
        "Susceptibility is in a Personal Geodatabase (.mdb), a format not read",
    MOTIVO_STATUS["sem_zip"]: "The RIGEO item has no zip with the GIS",
    MOTIVO_STATUS["sem_link"]: "The SGB portal lists the municipality, but with no link to RIGEO",
    SUBSTITUIDA: "Replaced by a more recent map of the same municipality",
    SEM_ZIP_RIGEO: "Zip not available for download from RIGEO",
}


def parquets(cfg: Config) -> list:
    return sorted(p for t in TEMAS for p in cfg.saida.glob(f"suscetibilidade_{t}_*.parquet"))


def atributos(cfg: Config) -> pd.DataFrame:
    """Non-geometry columns of all GeoParquet files."""
    cols = ["cd_mun", "nm_mun", "sigla_uf", "handle", "data_carta", "tema", "processo", "esquema", "classe"]
    return pd.concat([pq.read_table(p, columns=cols).to_pandas() for p in parquets(cfg)], ignore_index=True)


def tabela_cartas(cfg: Config, attrs: pd.DataFrame) -> pd.DataFrame:
    itens = ler_itens(cfg)
    camadas = pd.read_csv(cfg.saida / "camadas.csv", dtype=str, keep_default_na=False)
    selecao = pd.read_csv(cfg.selecao, dtype=str, keep_default_na=False)
    substituidas = set(selecao.loc[selecao["situacao"] != "usada", "handle"]) - set(attrs["handle"])

    # One row per RIGEO item; portal municipalities with no link get one row each
    com = itens[itens["handle"] != ""].groupby("handle", as_index=False).agg(
        {**{c: "first" for c in itens.columns if c not in ("handle", "nm_mun_portal")},
         "nm_mun_portal": lambda s: "|".join(dict.fromkeys(s))})
    cartas = pd.concat([com, itens[itens["handle"] == ""]], ignore_index=True)

    por_carta = attrs.groupby("handle").agg(
        temas=("tema", lambda s: "|".join(sorted(set(s)))),
        processos=("processo", lambda s: "|".join(sorted(set(s)))),
        n_poligonos=("tema", "size"))
    cartas = cartas.merge(por_carta, left_on="handle", right_index=True, how="left")
    cartas["incluida"] = cartas["n_poligonos"].notna().map({True: "sim", False: "nao"})
    cartas["n_poligonos"] = cartas["n_poligonos"].astype("Int64")

    def motivo(c) -> str:
        if c["incluida"] == "sim":
            return ""
        if c["handle"] in substituidas:
            return SUBSTITUIDA
        if c["handle"] in MOTIVOS_CONHECIDOS:
            return MOTIVOS_CONHECIDOS[c["handle"]]
        if c["status"] in MOTIVO_STATUS:
            return MOTIVO_STATUS[c["status"]]
        sit = camadas.loc[(camadas["handle"] == c["handle"]) & ~camadas["situacao"].str.startswith("zip"), "situacao"]
        return "; ".join(dict.fromkeys(sit)) or SEM_ZIP_RIGEO

    cartas["motivo"] = cartas.apply(motivo, axis=1)
    cartas["zips"] = cartas["zips"].map(lambda z: "|".join(x["nome"] for x in json.loads(z or "[]")))
    cartas["url_rigeo"] = cartas["handle"].map(lambda h: f"https://rigeo.sgb.gov.br/handle/{h}" if h else "")
    cartas = cartas.rename(columns={"data": "data_carta", "licenca": "licenca_rigeo"})
    cols = [c for c, _, _ in dicionario.ARQUIVOS["cartas.csv"]]
    return cartas[cols].sort_values(["sigla_uf", "nm_mun_portal"])


def tabela_municipios(attrs: pd.DataFrame) -> pd.DataFrame:
    base = attrs.groupby("cd_mun").agg(nm_mun=("nm_mun", "first"), sigla_uf=("sigla_uf", "first"))
    for tema in TEMAS:
        t = attrs[attrs["tema"] == tema].groupby("cd_mun").agg(h=("handle", "first"), d=("data_carta", "first"))
        base[f"handle_{tema}"], base[f"data_{tema}"] = t["h"], t["d"]
    for p in dicionario.PROCESSOS:
        g = attrs[attrs["processo"] == p].groupby("cd_mun")
        base[f"{p}_esquema"] = g["esquema"].agg(lambda s: "|".join(sorted(set(s))))
        base[f"{p}_poligonos"] = g.size().astype("Int64")
    return base.reset_index().sort_values(["sigla_uf", "nm_mun"])


def tabela_resumo(attrs: pd.DataFrame) -> pd.DataFrame:
    return (attrs.groupby(["sigla_uf", "tema", "processo", "classe"], dropna=False)
            .agg(municipios=("cd_mun", "nunique"), poligonos=("cd_mun", "size")).reset_index())


def malha(cfg: Config) -> None:
    """The IBGE 2024 municipal boundaries used for the municipality codes, in GeoParquet, with
    IBGE's columns in lowercase."""
    m = ler_malha(cfg.malha, todas_colunas=True)
    gravar(cfg.saida / MALHA_PARQUET,
           lambda p: m.to_parquet(p, compression="zstd", write_covering_bbox=True, index=False))


def tabelas(cfg: Config) -> None:
    attrs = atributos(cfg)
    for nome, df in [("cartas.csv", tabela_cartas(cfg, attrs)), ("municipios.csv", tabela_municipios(attrs)),
                     ("resumo_por_uf.csv", tabela_resumo(attrs)),
                     ("dicionario.csv", pd.DataFrame(dicionario.linhas()))]:
        gravar(cfg.saida / nome, lambda p, df=df: df.to_csv(p, index=False))
    malha(cfg)
    print(f"  {attrs['cd_mun'].nunique()} municipalities, {attrs['handle'].nunique()} maps, {len(attrs):,} polygons"
          f" -> {cfg.saida}")
