"""Tabelas de apoio publicadas junto com os GeoParquet: cartas, municípios, resumo por UF,
dicionário de dados e o LEIAME.md (a descrição do registro no Zenodo)."""
import json
import re

import pandas as pd
import pyarrow.parquet as pq

from . import dicionario
from .coletar import ler_itens
from .config import Config
from .harmonizar import TEMAS
from .util import gravar

# Cartas sem polígonos cuja causa foi conferida à mão na coleta de 2026-10-13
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


def parquets(cfg: Config) -> list:
    return sorted(p for t in TEMAS for p in cfg.saida.glob(f"suscetibilidade_{t}_*.parquet"))


def atributos(cfg: Config) -> pd.DataFrame:
    """Colunas sem geometria de todos os GeoParquet."""
    cols = ["cd_mun", "nm_mun", "sigla_uf", "handle", "data_carta", "tema", "processo", "esquema", "classe"]
    return pd.concat([pq.read_table(p, columns=cols).to_pandas() for p in parquets(cfg)], ignore_index=True)


def tabela_cartas(cfg: Config, attrs: pd.DataFrame) -> pd.DataFrame:
    itens = ler_itens(cfg)
    camadas = pd.read_csv(cfg.saida / "camadas.csv", dtype=str, keep_default_na=False)
    selecao = pd.read_csv(cfg.selecao, dtype=str, keep_default_na=False)
    substituidas = set(selecao.loc[selecao["situacao"] != "usada", "handle"]) - set(attrs["handle"])

    # Uma linha por item do RIGEO; os municípios do portal sem link ficam uma linha cada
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
            return "substituída por carta mais recente do mesmo município"
        if c["handle"] in MOTIVOS_CONHECIDOS:
            return MOTIVOS_CONHECIDOS[c["handle"]]
        if c["status"] in MOTIVO_STATUS:
            return MOTIVO_STATUS[c["status"]]
        sit = camadas.loc[(camadas["handle"] == c["handle"]) & ~camadas["situacao"].str.startswith("zip"), "situacao"]
        return "; ".join(dict.fromkeys(sit)) or "zip não disponível para download no RIGEO"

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


def leiame(cfg: Config) -> None:
    """LEIAME.md: o trecho de <saida_dir>/ZENODO.md entre os marcadores inicio-descricao e fim-descricao."""
    if not cfg.zenodo_md.exists():
        print(f"  [AVISO] {cfg.zenodo_md} não existe: LEIAME.md não foi gravado")
        return
    texto = cfg.zenodo_md.read_text(encoding="utf-8")
    m = re.search(r"<!-- inicio-descricao -->\n(.*)<!-- fim-descricao -->", texto, re.S)
    gravar(cfg.saida / "LEIAME.md", lambda p: p.write_text(m.group(1).strip() + "\n", encoding="utf-8"))


def tabelas(cfg: Config) -> None:
    attrs = atributos(cfg)
    for nome, df in [("cartas.csv", tabela_cartas(cfg, attrs)), ("municipios.csv", tabela_municipios(attrs)),
                     ("resumo_por_uf.csv", tabela_resumo(attrs)),
                     ("dicionario.csv", pd.DataFrame(dicionario.linhas()))]:
        gravar(cfg.saida / nome, lambda p, df=df: df.to_csv(p, index=False))
    leiame(cfg)
    print(f"  {attrs['cd_mun'].nunique()} municípios, {attrs['handle'].nunique()} cartas, {len(attrs):,} polígonos"
          f" -> {cfg.saida}")
