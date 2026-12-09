"""Map catalog: the municipalities on the SGB portal and the RIGEO item of each map.

The portal (`produtos-por-estado-cartografia-de-suscetibilidade`) lists, by state, the
municipalities with a map and the link to the item in RIGEO, the SGB's DSpace repository. The
RIGEO API gives the title, date, authors, recommended citation, scale and zips of each item,
with their MD5. Output: docs/itens_rigeo.csv, one row per portal municipality.
"""
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests
from bs4 import BeautifulSoup

from .config import Config
from .municipios import Municipios, garantir_malha, municipios_da_carta
from .util import get

PORTAL = "https://www.sgb.gov.br/produtos-por-estado-cartografia-de-suscetibilidade"
SGB = "https://www.sgb.gov.br"
RIGEO = "https://rigeo.sgb.gov.br"

# Which zips of each RIGEO item to use. Each item also has the map PDF, a digital
# elevation model, images and an orthophoto, which are not needed here.
ZIP_SUSC = re.compile(r"(^sig_|suscet|suscept)", re.I)
ZIP_FORA = re.compile(r"(^mde_|^imagens_|ortofoto)", re.I)


def escala(texto: str) -> str:
    """'1 mapa, color. Escala 1:80.000. SIG.' (dc.format) -> '1:80.000'."""
    m = re.search(r"1\s*:\s*([\d.\s]+\d)", texto or "")
    return f"1:{m.group(1).replace(' ', '')}" if m else ""


def linhas_portal(ufs: list[str] | None) -> list[dict]:
    sopa = BeautifulSoup(get(PORTAL).text, "html.parser")
    linhas = []
    for tr in sopa.select("tr"):
        td = tr.select("td")
        a = td[0].find("a") if td else None
        m = re.match(r"(.+?)\s*\((\w{2})\)", td[0].get_text(strip=True)) if a else None
        if not m or (ufs and m.group(2) not in ufs):
            continue
        url_uf = a["href"] if a["href"].startswith("http") else SGB + a["href"]
        pagina = BeautifulSoup(get(url_uf).text, "html.parser")
        n = 0
        for tr2 in pagina.select("tr"):
            c = tr2.select("td")
            if len(c) < 2 or not c[0].get_text(strip=True):
                continue
            links = [x["href"] for x in c[1].select("a[href]") if "rigeo.sgb.gov.br" in x["href"]]
            linhas.append({"sigla_uf": m.group(2), "nm_mun_portal": c[0].get_text(strip=True),
                           "url_rigeo": links[0] if links else ""})
            n += 1
        print(f"  {m.group(2)}: {n} municipalities on the portal (the portal says {td[1].get_text(strip=True)})")
    return linhas


def item_rigeo(url_rigeo: str) -> dict:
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
    zips, vistos = [], set()
    for b in bundles.get("_embedded", {}).get("bundles", []):
        if b.get("name") != "ORIGINAL":
            continue
        for bs in b["_embedded"]["bitstreams"]["_embedded"]["bitstreams"]:
            if bs["name"].lower().endswith(".zip") and bs["name"] not in vistos:
                vistos.add(bs["name"])
                zips.append({"nome": bs["name"], "bytes": bs.get("sizeBytes"),
                             "md5": (bs.get("checkSum") or {}).get("value", ""),
                             "url": f"{RIGEO}/server/api/core/bitstreams/{bs['uuid']}/content"})
    # The zips with "sig_"/"suscet" in the name; without them, all that are not images or DEM
    # (in some maps the susceptibility is in the base map zip, "bc_").
    escolhidos = [z for z in zips if ZIP_SUSC.search(z["nome"]) and not ZIP_FORA.search(z["nome"])]
    escolhidos = escolhidos or [z for z in zips if not ZIP_FORA.search(z["nome"])]
    formato, citacao = val("dc.format"), val("dc.identifier.citation")
    return {"handle": item.get("handle", m.group(1)), "uuid": item["uuid"],
            "titulo": val("dc.title"), "data": val("dc.date.issued"),
            "autores": val("dc.contributor.author"), "licenca": val("dc.rights"),
            "citacao": citacao, "escala": escala(formato) or escala(citacao),
            "zips": json.dumps(escolhidos, ensure_ascii=False),
            "zips_descartados": "; ".join(z["nome"] for z in zips if z not in escolhidos),
            "status": "ok" if escolhidos else "sem_zip"}


def coletar(cfg: Config, ufs: list[str] | None) -> None:
    garantir_malha(cfg.malha)
    print("SGB portal")
    linhas = linhas_portal(ufs)
    urls = sorted({l["url_rigeo"] for l in linhas if l["url_rigeo"]})
    print(f"RIGEO items: {len(urls)}")
    itens = {}
    with ThreadPoolExecutor(4) as ex:
        futuros = {ex.submit(item_rigeo, u): u for u in urls}
        for n, f in enumerate(as_completed(futuros), 1):
            itens[futuros[f]] = f.result()
            if n % 100 == 0:
                print(f"  {n}/{len(urls)}")
    muns = Municipios(cfg.malha)
    campos = ["handle", "uuid", "titulo", "data", "autores", "licenca", "citacao", "escala"]
    saida = []
    for l in linhas:
        it = itens.get(l["url_rigeo"], {"status": "sem_link"})
        cds, por = municipios_da_carta(muns, it.get("titulo", ""), l["sigla_uf"], l["nm_mun_portal"])
        saida.append({**l, **{c: it.get(c, "") for c in campos},
                      "cd_mun": "|".join(cds),
                      "nm_mun": "|".join(muns.df.loc[c, "nm_mun"] for c in cds),
                      "municipio_por": por, "status": it["status"], "erro": it.get("erro", ""),
                      "zips": it.get("zips", "[]"), "zips_descartados": it.get("zips_descartados", "")})
    df = pd.DataFrame(saida)
    if ufs and cfg.itens.exists():  # partial run: keep the other states
        antigo = pd.read_csv(cfg.itens, dtype=str, keep_default_na=False)
        df = pd.concat([antigo[~antigo["sigla_uf"].isin(ufs)], df])
    cfg.itens.parent.mkdir(parents=True, exist_ok=True)
    df.sort_values(["sigla_uf", "nm_mun_portal"]).to_csv(cfg.itens, index=False)
    print(f"\n{len(df)} portal rows -> {cfg.itens}")
    print(df["status"].value_counts().to_string())
    sem_mun = df[(df["status"] == "ok") & (df["cd_mun"] == "")]
    if len(sem_mun):
        print(f"[WARNING] {len(sem_mun)} maps with no IBGE municipality:")
        print(sem_mun[["sigla_uf", "nm_mun_portal", "titulo"]].to_string(index=False))


def ler_itens(cfg: Config) -> pd.DataFrame:
    if not cfg.itens.exists():
        raise SystemExit(f"[ERROR] {cfg.itens} does not exist: run `coletar` first.")
    return pd.read_csv(cfg.itens, dtype=str, keep_default_na=False)


def filtrar_uf(df: pd.DataFrame, ufs: list[str] | None) -> pd.DataFrame:
    return df[df["sigla_uf"].isin(ufs)] if ufs else df


def zips_das_cartas(itens: pd.DataFrame) -> list[tuple[str, dict]]:
    """(handle, zip) of each map with a zip."""
    itens = itens[itens["status"] == "ok"].drop_duplicates("handle")
    return [(h, z) for h, zs in zip(itens["handle"], itens["zips"]) for z in json.loads(zs)]
