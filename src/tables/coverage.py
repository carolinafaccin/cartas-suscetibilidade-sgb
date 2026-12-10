"""Coverage table, in Markdown, for the README and the Zenodo description: how many municipalities
the SGB lists, how many made it into the dataset and why the others were left out.

The unit is the municipality on the SGB portal. One portal row can hold more than one municipality
("Corumbá e Ladário").
"""
import re

import pandas as pd

from src.collect.catalog import read_items
from src.config import Config
from src.tables.tables import REASON_EN, STATUS_REASON

INCLUDED = "included"


def _names(df: pd.DataFrame) -> str:
    return ", ".join(f"{n} ({u})" for n, u in zip(df["nm"], df["sigla_uf"]))


def coverage(cfg: Config) -> str:
    items = read_items(cfg)
    maps = pd.read_csv(cfg.output / "cartas.csv", dtype=str, keep_default_na=False).set_index("handle", drop=False)
    municipalities = pd.read_csv(cfg.output / "municipios.csv", dtype=str)
    included = set(municipalities["cd_mun"])

    rows = []
    for it in items.itertuples():
        cds = it.cd_mun.split("|") if it.cd_mun else [""]
        names = it.nm_mun.split("|") if it.nm_mun else [it.nm_mun_portal]
        # the portal links the municipality to a RIGEO item that is the map of another municipality
        other = len(cds) == 1 and names[0].lower() != it.nm_mun_portal.lower() and \
            (items["handle"] == it.handle).sum() > 1
        for cd, nm in zip(cds, names):
            if other:
                nm, status = it.nm_mun_portal, f"The SGB portal links the municipality to the map of {names[0]}"
            elif cd in included:
                status = INCLUDED
            elif it.status in STATUS_REASON:
                status = REASON_EN[STATUS_REASON[it.status]]
            else:  # the reason in cartas.csv is in Portuguese; without the zip name
                status = re.sub(r" \(.*\)$", "", maps.loc[it.handle, "motivo"])
                status = REASON_EN.get(status, status)
            rows.append({"cd_mun": cd, "nm": nm, "sigla_uf": it.sigla_uf, "status": status})
    d = pd.DataFrame(rows)

    n_items = items.loc[items["handle"] != "", "handle"].nunique()
    inc, out = d[d["status"] == INCLUDED], d[d["status"] != INCLUDED]
    mass_only = municipalities[municipalities["handle_inundacao"].isna()].rename(columns={"nm_mun": "nm"})
    flood_only = municipalities[municipalities["handle_massa"].isna()].rename(columns={"nm_mun": "nm"})
    detail = f"{len(inc) - len(mass_only) - len(flood_only)} with both themes"
    if len(mass_only):
        detail += f"; mass movement only (the map has no flood layer): {_names(mass_only)}"
    if len(flood_only):
        detail += f"; flood only: {_names(flood_only)}"

    md = ["| Status | N | Details |", "|---|---:|---|",
          f"| Listed on the SGB portal | {len(d)} | {len(items)} portal rows, {n_items} maps in RIGEO |",
          f"| **Included in the dataset** | **{len(inc)}** | {detail} |",
          f"| **Not included** | **{len(out)}** | |"]
    for status in out.groupby("status").size().sort_values(ascending=False).index:
        g = out[out["status"] == status]
        md.append(f"| {status} | {len(g)} | {_names(g)} |")
    return "\n".join(md)
