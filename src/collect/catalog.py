"""Map catalog: the municipalities on the SGB portal and the RIGEO item of each map.

The portal (`produtos-por-estado-cartografia-de-suscetibilidade`) lists, by state, the
municipalities with a map and the link to the item in RIGEO, the SGB's DSpace repository. The
RIGEO API gives the title, date, authors, recommended citation, scale and zips of each item,
with their MD5. Output: docs/itens_rigeo.csv, one row per portal municipality.

The columns of itens_rigeo.csv and the keys of each zip in its `zips` column ("nome", "bytes",
"md5", "url") are in Portuguese, like the published data: several of them go straight into cartas.csv.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests
from bs4 import BeautifulSoup

from src.config import Config
from src.municipalities import Municipalities, ensure_boundaries, map_municipalities
from src.utils import get

PORTAL = "https://www.sgb.gov.br/produtos-por-estado-cartografia-de-suscetibilidade"
SGB = "https://www.sgb.gov.br"
RIGEO = "https://rigeo.sgb.gov.br"

# Which zips of each RIGEO item to use. Each item also has the map PDF, a digital
# elevation model, images and an orthophoto, which are not needed here.
ZIP_SUSC = re.compile(r"(^sig_|suscet|suscept)", re.I)
ZIP_SKIP = re.compile(r"(^mde_|^imagens_|ortofoto)", re.I)


def scale(text: str) -> str:
    """'1 mapa, color. Escala 1:80.000. SIG.' (dc.format) -> '1:80.000'."""
    m = re.search(r"1\s*:\s*([\d.\s]+\d)", text or "")
    return f"1:{m.group(1).replace(' ', '')}" if m else ""


def portal_rows(states: list[str] | None) -> list[dict]:
    soup = BeautifulSoup(get(PORTAL).text, "html.parser")
    rows = []
    for tr in soup.select("tr"):
        td = tr.select("td")
        a = td[0].find("a") if td else None
        m = re.match(r"(.+?)\s*\((\w{2})\)", td[0].get_text(strip=True)) if a else None
        if not m or (states and m.group(2) not in states):
            continue
        state_url = a["href"] if a["href"].startswith("http") else SGB + a["href"]
        page = BeautifulSoup(get(state_url).text, "html.parser")
        n = 0
        for tr2 in page.select("tr"):
            c = tr2.select("td")
            if len(c) < 2 or not c[0].get_text(strip=True):
                continue
            links = [x["href"] for x in c[1].select("a[href]") if "rigeo.sgb.gov.br" in x["href"]]
            rows.append({"sigla_uf": m.group(2), "nm_mun_portal": c[0].get_text(strip=True),
                         "url_rigeo": links[0] if links else ""})
            n += 1
        print(f"  {m.group(2)}: {n} municipalities on the portal (the portal says {td[1].get_text(strip=True)})")
    return rows


def rigeo_item(url_rigeo: str) -> dict:
    m = re.search(r"/(?:handle|bitstream)/(\w+/\d+)", url_rigeo)  # some links go straight to the PDF
    if not m:
        return {"status": "erro", "erro": f"handle not recognized: {url_rigeo}"}
    try:
        item = get(f"{RIGEO}/server/api/pid/find", params={"id": m.group(1)}).json()
        meta = item.get("metadata", {})
        val = lambda k: "; ".join(v["value"] for v in meta.get(k, []))  # noqa: E731
        bundles = get(f"{RIGEO}/server/api/core/items/{item['uuid']}/bundles",
                      params={"embed": "bitstreams"}).json()
    except (requests.RequestException, KeyError, ValueError) as e:
        return {"status": "erro", "erro": str(e)[:200]}
    zips, seen = [], set()
    for b in bundles.get("_embedded", {}).get("bundles", []):
        if b.get("name") != "ORIGINAL":
            continue
        for bs in b["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]:
            if bs["name"].lower().endswith(".zip") and bs["name"] not in seen:
                seen.add(bs["name"])
                zips.append({"nome": bs["name"], "bytes": bs.get("sizeBytes"),
                             "md5": (bs.get("checkSum") or {}).get("value", ""),
                             "url": f"{RIGEO}/server/api/core/bitstreams/{bs['uuid']}/content"})
    # The zips with "sig_"/"suscet" in the name; without them, all that are not images or DEM
    # (in some maps the susceptibility is in the base map zip, "bc_").
    chosen = [z for z in zips if ZIP_SUSC.search(z["nome"]) and not ZIP_SKIP.search(z["nome"])]
    chosen = chosen or [z for z in zips if not ZIP_SKIP.search(z["nome"])]
    fmt, citation = val("dc.format"), val("dc.identifier.citation")
    return {"handle": item.get("handle", m.group(1)), "uuid": item["uuid"],
            "titulo": val("dc.title"), "data": val("dc.date.issued"),
            "autores": val("dc.contributor.author"), "licenca": val("dc.rights"),
            "citacao": citation, "escala": scale(fmt) or scale(citation),
            "zips": json.dumps(chosen, ensure_ascii=False),
            "zips_descartados": "; ".join(z["nome"] for z in zips if z not in chosen),
            "status": "ok" if chosen else "sem_zip"}


def collect(cfg: Config, states: list[str] | None) -> None:
    ensure_boundaries(cfg.boundaries)
    print("SGB portal")
    rows = portal_rows(states)
    urls = sorted({r["url_rigeo"] for r in rows if r["url_rigeo"]})
    print(f"RIGEO items: {len(urls)}")
    items = {}
    with ThreadPoolExecutor(4) as ex:
        futures = {ex.submit(rigeo_item, u): u for u in urls}
        for n, f in enumerate(as_completed(futures), 1):
            items[futures[f]] = f.result()
            if n % 100 == 0:
                print(f"  {n}/{len(urls)}")
    muns = Municipalities(cfg.boundaries)
    fields = ["handle", "uuid", "titulo", "data", "autores", "licenca", "citacao", "escala"]
    out = []
    for r in rows:
        it = items.get(r["url_rigeo"], {"status": "sem_link"})
        cds, source = map_municipalities(muns, it.get("titulo", ""), r["sigla_uf"], r["nm_mun_portal"])
        out.append({**r, **{c: it.get(c, "") for c in fields},
                    "cd_mun": "|".join(cds),
                    "nm_mun": "|".join(muns.df.loc[c, "nm_mun"] for c in cds),
                    "municipio_por": source, "status": it["status"], "erro": it.get("erro", ""),
                    "zips": it.get("zips", "[]"), "zips_descartados": it.get("zips_descartados", "")})
    df = pd.DataFrame(out)
    if states and cfg.items.exists():  # partial run: keep the other states
        old = pd.read_csv(cfg.items, dtype=str, keep_default_na=False)
        df = pd.concat([old[~old["sigla_uf"].isin(states)], df])
    cfg.items.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values(["sigla_uf", "nm_mun_portal"]).to_csv(cfg.items, index=False)
    print(f"\n{len(df)} portal rows -> {cfg.items}")
    print(df["status"].value_counts().to_string())
    no_mun = df[(df["status"] == "ok") & (df["cd_mun"] == "")]
    if len(no_mun):
        print(f"[WARNING] {len(no_mun)} maps with no IBGE municipality:")
        print(no_mun[["sigla_uf", "nm_mun_portal", "titulo"]].to_string(index=False))


def read_items(cfg: Config) -> pd.DataFrame:
    if not cfg.items.exists():
        raise SystemExit(f"[ERROR] {cfg.items} does not exist: run `collect` first.")
    return pd.read_csv(cfg.items, dtype=str, keep_default_na=False)


def filter_states(df: pd.DataFrame, states: list[str] | None) -> pd.DataFrame:
    return df[df["sigla_uf"].isin(states)] if states else df


def map_zips(items: pd.DataFrame) -> list[tuple[str, dict]]:
    """(handle, zip) of each map with a zip."""
    items = items[items["status"] == "ok"].drop_duplicates("handle")
    return [(h, z) for h, zs in zip(items["handle"], items["zips"]) for z in json.loads(zs)]
