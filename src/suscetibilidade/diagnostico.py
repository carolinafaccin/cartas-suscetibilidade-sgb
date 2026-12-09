"""Coverage table, in Markdown, for the README and the Zenodo description: how many municipalities
the SGB lists, how many made it into the dataset and why the others were left out.

The unit is the municipality on the SGB portal. One portal row can hold more than one municipality
("Corumbá e Ladário").
"""
import re

import pandas as pd

from .coletar import ler_itens
from .config import Config
from .tabelas import MOTIVO_EN, MOTIVO_STATUS


def _lista(df: pd.DataFrame) -> str:
    return ", ".join(f"{n} ({u})" for n, u in zip(df["nm"], df["sigla_uf"]))


def diagnostico(cfg: Config) -> str:
    itens = ler_itens(cfg)
    cartas = pd.read_csv(cfg.saida / "cartas.csv", dtype=str, keep_default_na=False).set_index("handle", drop=False)
    municipios = pd.read_csv(cfg.saida / "municipios.csv", dtype=str)
    incluidos = set(municipios["cd_mun"])

    linhas = []
    for it in itens.itertuples():
        cds = it.cd_mun.split("|") if it.cd_mun else [""]
        nomes = it.nm_mun.split("|") if it.nm_mun else [it.nm_mun_portal]
        # the portal links the municipality to a RIGEO item that is the map of another municipality
        outro = len(cds) == 1 and nomes[0].lower() != it.nm_mun_portal.lower() and \
            (itens["handle"] == it.handle).sum() > 1
        for cd, nm in zip(cds, nomes):
            if outro:
                nm, sit = it.nm_mun_portal, f"The SGB portal links the municipality to the map of {nomes[0]}"
            elif cd in incluidos:
                sit = "incluido"
            elif it.status in MOTIVO_STATUS:
                sit = MOTIVO_EN[MOTIVO_STATUS[it.status]]
            else:  # the reason in cartas.csv is in Portuguese; without the zip name
                sit = re.sub(r" \(.*\)$", "", cartas.loc[it.handle, "motivo"])
                sit = MOTIVO_EN.get(sit, sit)
            linhas.append({"cd_mun": cd, "nm": nm, "sigla_uf": it.sigla_uf, "situacao": sit})
    d = pd.DataFrame(linhas)

    n_itens = itens.loc[itens["handle"] != "", "handle"].nunique()
    inc, fora = d[d["situacao"] == "incluido"], d[d["situacao"] != "incluido"]
    so_massa = municipios[municipios["handle_inundacao"].isna()].rename(columns={"nm_mun": "nm"})
    so_inund = municipios[municipios["handle_massa"].isna()].rename(columns={"nm_mun": "nm"})
    detalhe = f"{len(inc) - len(so_massa) - len(so_inund)} with both themes"
    if len(so_massa):
        detalhe += f"; mass movement only (the map has no flood layer): {_lista(so_massa)}"
    if len(so_inund):
        detalhe += f"; flood only: {_lista(so_inund)}"

    md = ["| Status | N | Details |", "|---|---:|---|",
          f"| Listed on the SGB portal | {len(d)} | {len(itens)} portal rows, {n_itens} maps in RIGEO |",
          f"| **Included in the dataset** | **{len(inc)}** | {detalhe} |",
          f"| **Not included** | **{len(fora)}** | |"]
    for sit in fora.groupby("situacao").size().sort_values(ascending=False).index:
        g = fora[fora["situacao"] == sit]
        md.append(f"| {sit} | {len(g)} | {_lista(g)} |")
    return "\n".join(md)
