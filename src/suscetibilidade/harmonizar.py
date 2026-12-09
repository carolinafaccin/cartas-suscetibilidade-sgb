"""Reads the susceptibility layers of each zip and writes the harmonized dataset.

For each map: finds the susceptibility layers (shapefile, GeoPackage, .gdb geodatabase and .rar
inside the zip), classifies each one by its name, normalizes the class, reprojects to EPSG:4674
and repairs the geometry, without simplifying it. Then, by state, one map is kept per
municipality and theme (the most recent) and the published files are written:

    <saida_dir>/suscetibilidade_inundacao_<UF>.parquet   flood (inundação) and flash flood (enxurrada)
    <saida_dir>/suscetibilidade_massa_<UF>.parquet       mass movement, debris flow and basins
    <saida_dir>/camadas.csv                              each candidate layer and what happened to it
    docs/selecao.csv                                     map used per municipality and theme

Values written to the data (processes, classes, the `situacao` of each layer) are in Portuguese
and are documented in English in dicionario.py.
"""
import json
import re
import shutil
import subprocess
import warnings
import zipfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import geopandas as gpd
import pandas as pd
import pyogrio
import requests
import shapely

from .baixar import baixar_do_rigeo, caminho_zip, presente
from .coletar import filtrar_uf, ler_itens
from .config import Config
from .municipios import CRS, Municipios, ler_malha
from .util import conserta_encoding, gravar, md5, norm, pasta_handle

TEMAS = ("inundacao", "massa")

# ── Layers ────────────────────────────────────────────────────────────────────
# Type of each layer from its normalized name (see `tipo_camada`). The actual names
# vary a lot between maps: Inundacao_A, SuscetibilidadeInundacao, Inundaçao_A,
# Movimneto_de_massa_A, Corrida_massa_A, SuscetibilidadeCorridas, Enxurrada_A...
# Left out: line and editing layers, the field draft, the _UHT variant (it repeats the
# mass movement layer with another generalization), water bodies, hydrography and the
# registered risk areas, which are not susceptibility.
EXCLUIR_CAMINHO = re.compile(r"para_ir_ao_campo|macosx|areasderisco|areas_de_risco|hidrografia")
EXCLUIR_NOME = re.compile(
    r"(^|_)(l|p|linha)$|alinha$|linha|edicao|uht|agua|hid_|layout|relevo|ponto|cicatriz"
)
TIPO_CAMADA = {
    # type: (theme, process)
    "inundacao": ("inundacao", "inundacao"),
    "enxurrada": ("inundacao", "enxurrada"),
    "movimento_massa": ("massa", "movimento_massa"),
    "corrida_massa": ("massa", "corrida_massa"),
    "bacias": ("massa", "bacias_corrida_enxurrada"),
}
BACIAS = {"enxurrada", "corrida_massa", "bacias"}  # the unit is the drainage basin

PALAVRAS_SUSC = re.compile(r"suscet|inund|enxurr|corrida|movimento|desliz|bacia")

COLUNAS_CLASSE = ["classe", "classe_su", "class", "classific", "suscet", "suscetibil"]
CLASSE_NUM = {"muito_alta": 5, "alta": 4, "media": 3, "baixa": 2, "muito_baixa": 1}
BINARIAS = {"suscetivel", "nao_suscetivel"}

COLUNAS_SAIDA = [
    "cd_mun", "nm_mun", "sigla_uf", "handle", "data_carta", "tema", "processo",
    "esquema", "classe", "classe_num", "classe_orig", "processo_orig",
    "arquivo_zip", "camada", "geometry",
]


def nome_parquet(tema: str, uf: str) -> str:
    return f"suscetibilidade_{tema}_{uf}.parquet"


def tipo_camada(caminho: str, camada: str) -> str | None:
    """Layer type (a key of TIPO_CAMADA), or None if it is not a susceptibility layer."""
    caminho_n = norm(caminho).replace(" ", "_")
    nome = norm(camada).replace(" ", "_")
    if EXCLUIR_CAMINHO.search(caminho_n) or Path(caminho).name.startswith("._"):
        return None
    if EXCLUIR_NOME.search(nome):
        return None

    def por_nome(n: str) -> str | None:
        if "corrida" in n and "enxurr" in n or "bacia" in n:
            return "bacias"
        if "corrida" in n:
            return "corrida_massa"
        if "enxurr" in n:
            return "enxurrada"
        if re.search(r"inund|inud", n):  # "Inudacao_A"
            return "inundacao"
        if re.search(r"movim|mov_massa|escorreg|desliz", n):
            return "movimento_massa"
        return None

    tipo = por_nome(nome)
    if tipo is None and re.search(r"suscet|sucet", nome):  # "Deslizamento/Suscetibilidade.shp"
        pastas = norm(str(Path(caminho.split("::")[0]).parent)).replace(" ", "_")
        if not EXCLUIR_NOME.search(pastas):
            tipo = por_nome(pastas)
    return tipo


def normaliza_classe(valor) -> str | None:
    if valor is None or pd.isna(valor):
        return None
    if str(valor).lstrip().startswith("<"):  # "<!DOCTYPE": some SGB shapefiles have HTML inside
        return None
    n = norm(conserta_encoding(str(valor)))
    if not n or n in ("none", "nan", "null"):
        return None
    if re.search(r"\b(nao|sem) suscet", n):
        return "nao_suscetivel"
    if re.match(r"muito alt", n):
        return "muito_alta"
    if re.match(r"muito baix", n):
        return "muito_baixa"
    if re.fullmatch(r"alt[ao]", n):
        return "alta"
    if re.fullmatch(r"(baix[ao] ?)+", n):
        return "baixa"
    if re.fullmatch(r"m.{0,2}di[ao]?|moderad[ao]", n):
        return "media"
    if re.search(r"suscet|susce|sucet", n) or n in ("enxurrada", "enxurradas", "corrida de massa"):
        return "suscetivel"
    return "desconhecida"


def esquema(classes: set) -> str:
    c = {x for x in classes if x}
    if not c:
        return "sem_classe"
    if c <= set(CLASSE_NUM):
        return "ordinal"
    if c <= BINARIAS:
        return "binario"
    return "misto"


def utm_sirgas(lon: float) -> str:
    """SIRGAS 2000 UTM zone, southern hemisphere, from the longitude (zone 22S -> EPSG:31982)."""
    return f"EPSG:{31960 + int((lon + 180) // 6) + 1}"


def confere_posicao(gdf: gpd.GeoDataFrame, caixa: tuple) -> bool:
    """The layer (already in EPSG:4674) falls within the municipality's bounding box, with ~20 km of slack."""
    x0, y0, x1, y1 = gdf.total_bounds
    return not (x1 < caixa[0] - 0.2 or x0 > caixa[2] + 0.2 or y1 < caixa[1] - 0.2 or y0 > caixa[3] + 0.2)


def ler_bruto(caminho_gdal: str, camada: str | None) -> gpd.GeoDataFrame:
    """pyogrio, handling two defects of SGB shapefiles: attributes in cp1252 with no .cpg
    ("Inundaçao" raises UnicodeDecodeError in UTF-8) and unclosed rings, which GEOS rejects,
    failing the whole layer. In the second case the features with unclosed rings are dropped."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for encoding in (None, "cp1252"):
            try:
                try:
                    return pyogrio.read_dataframe(caminho_gdal, layer=camada, encoding=encoding)
                except shapely.errors.GEOSException:
                    meta, _, geom, campos = pyogrio.raw.read(caminho_gdal, layer=camada, encoding=encoding)
                    return gpd.GeoDataFrame(dict(zip(meta["fields"], campos)), crs=meta["crs"],
                                            geometry=shapely.from_wkb(geom, on_invalid="ignore"))
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError("utf-8", b"", 0, 1, f"neither utf-8 nor cp1252: {caminho_gdal}")


def ler_camada(caminho_gdal: str, camada: str, caixa: tuple) -> tuple[gpd.GeoDataFrame | None, str, str]:
    """Reads the layer and fixes CRS and geometry. Returns (gdf in EPSG:4674 or None, original crs, reason).
    The reasons are values of `situacao` in camadas.csv and stay in Portuguese."""
    gdf = ler_bruto(caminho_gdal, camada)
    crs_orig = gdf.crs.to_string() if gdf.crs else ""
    if gdf.empty:
        return None, crs_orig, "vazia"
    gdf = gdf[gdf.geometry.notna()]
    tipos = set(gdf.geom_type.unique())
    if not tipos & {"Polygon", "MultiPolygon"}:
        return None, crs_orig, f"geometria {'/'.join(sorted(map(str, tipos)))}"
    if gdf.crs is None:  # no .prj: geographic if the coordinates fit, otherwise UTM from the municipality
        x0, y0, x1, y1 = gdf.total_bounds
        geografico = -80 < x0 and x1 < -25 and -40 < y0 and y1 < 10
        gdf = gdf.set_crs(CRS if geografico else utm_sirgas((caixa[0] + caixa[2]) / 2))
        crs_orig = "sem crs, assumido " + gdf.crs.to_string()
    gdf = gdf.to_crs(CRS)
    if not confere_posicao(gdf, caixa):
        return None, crs_orig, "fora do município (crs errado?)"
    geom = shapely.make_valid(shapely.force_2d(gdf.geometry.values))
    # make_valid may return a GeometryCollection with lines and points: keep only the polygonal part
    geom = [g if g.geom_type in ("Polygon", "MultiPolygon")
            else shapely.MultiPolygon([p for p in getattr(g, "geoms", [])
                                       if p.geom_type == "Polygon"]
                                      + [q for p in getattr(g, "geoms", []) if p.geom_type == "MultiPolygon"
                                         for q in p.geoms])
            for g in geom]
    gdf = gdf.set_geometry(gpd.GeoSeries(geom, index=gdf.index, crs=CRS))
    gdf = gdf[~gdf.geometry.is_empty]
    if gdf.empty:
        return None, crs_orig, "sem geometria válida"
    gdf.geometry = [g if g.geom_type == "MultiPolygon" else shapely.MultiPolygon([g]) for g in gdf.geometry]
    return gdf, crs_orig, ""


def camadas_do_zip(caminho_zip: Path, extrair_em: Path) -> list[tuple[str, str, str]]:
    """(path inside the zip, layer, GDAL path) of each shapefile, GeoPackage and geodatabase
    (.gdb), including in nested zips. A .rar inside the zip is extracted to `extrair_em`."""
    saida = []

    def camadas_gpkg_gdb(nome: str, gdal: str):
        try:
            for camada, _ in pyogrio.list_layers(gdal):
                saida.append((f"{nome}::{camada}", camada, gdal))
        except Exception:  # noqa: BLE001
            saida.append((nome, "", gdal))

    def varre(prefixo_gdal: str, nomes: list[str]):
        gdbs = set()
        for nome in nomes:
            baixo = nome.lower()
            gdal = f"{prefixo_gdal}/{nome}"
            if ".gdb/" in baixo + "/":  # the geodatabase is the folder; the files inside it do not count
                raiz = nome[:baixo.index(".gdb") + 4]
                if raiz not in gdbs:
                    gdbs.add(raiz)
                    camadas_gpkg_gdb(raiz, f"{prefixo_gdal}/{raiz}")
            elif baixo.endswith(".zip"):  # only one level of nesting
                try:
                    with zipfile.ZipFile(caminho_zip) as z, z.open(nome) as interno:
                        varre(f"/vsizip/{{{gdal}}}", zipfile.ZipFile(interno).namelist())
                except (zipfile.BadZipFile, KeyError, NotImplementedError):
                    pass
            elif baixo.endswith(".rar"):
                destino = extrair_em / "rar"
                (destino / "conteudo").mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(caminho_zip) as z:
                    z.extract(nome, destino)
                # bsdtar (ships with macOS and with libarchive) opens the .rar; 7zz fails with "Unsupported Method"
                membros = subprocess.run(["bsdtar", "-tf", str(destino / nome)], capture_output=True,
                                         text=True, check=True).stdout.splitlines()
                vetor = [m for m in membros if m.lower().endswith((".shp", ".shx", ".dbf", ".prj", ".cpg"))
                         and PALAVRAS_SUSC.search(norm(m))]
                if vetor:
                    subprocess.run(["bsdtar", "-xf", str(destino / nome), "-C", str(destino / "conteudo"), *vetor],
                                   check=True, capture_output=True)
                for f in sorted((destino / "conteudo").rglob("*")):
                    rel = f.relative_to(destino / "conteudo").as_posix()
                    if f.suffix.lower() == ".shp":
                        saida.append((rel, f.stem, str(f)))
                    elif f.suffix.lower() == ".gpkg":
                        camadas_gpkg_gdb(rel, str(f))
                    elif f.suffix.lower() == ".gdb" and f.is_dir():
                        camadas_gpkg_gdb(rel, str(f))
            elif baixo.endswith(".shp"):
                saida.append((nome, Path(nome).stem, gdal))
            elif baixo.endswith(".gpkg"):
                camadas_gpkg_gdb(nome, gdal)

    with zipfile.ZipFile(caminho_zip) as z:
        varre(f"/vsizip/{{{caminho_zip}}}", z.namelist())
    return saida


def sem_caminho(erro) -> str:
    """Error message without the local path of the zip ('/vsizip/{/tmp/.../x.zip}/camada' -> 'camada')."""
    return re.sub(r"/vsizip/\{[^}]*\}/", "", str(erro))


def zip_para_leitura(origem: Path, z: dict, temporaria: Path) -> Path:
    """Local copy of the zip, checked against its MD5 (the zip folder may be on a network drive).
    If the MD5 does not match, the zip is downloaded again from RIGEO."""
    temporaria.mkdir(parents=True, exist_ok=True)
    copia = temporaria / z["nome"]
    shutil.copyfile(origem, copia)
    if md5(copia) != z["md5"]:
        copia.unlink()
        baixar_do_rigeo(z, origem)
        shutil.copyfile(origem, copia)
    return copia


def harmonizar_carta(tarefa: dict) -> list[dict]:
    """Reads all susceptibility layers of one map and writes _por_carta/<handle>.parquet.
    Returns the rows of the layer log (camadas.csv)."""
    handle, cds, caixas = tarefa["handle"], tarefa["cd_mun"], tarefa["caixas"]
    por_carta, temporaria = Path(tarefa["por_carta"]), Path(tarefa["tmp"]) / pasta_handle(handle)
    caixa = tuple(pd.DataFrame(caixas).agg({0: "min", 1: "min", 2: "max", 3: "max"}))
    log, partes, assinaturas = [], [], []
    for z, origem in zip(tarefa["zips"], tarefa["origens"]):
        try:
            caminho_zip = zip_para_leitura(Path(origem), z, temporaria)
            camadas = camadas_do_zip(caminho_zip, temporaria)
        except (zipfile.BadZipFile, IOError, requests.RequestException, subprocess.CalledProcessError) as e:
            log.append({"handle": handle, "arquivo_zip": z["nome"], "camada": "", "situacao": f"erro: {sem_caminho(e)}"})
            continue
        log.append({"handle": handle, "arquivo_zip": z["nome"], "camada": "", "situacao": "zip: md5 ok"})
        for caminho, camada, gdal in camadas:
            tipo = tipo_camada(caminho, camada)
            if tipo is None:
                if PALAVRAS_SUSC.search(norm(camada)):  # log what was left out by its name
                    log.append({"handle": handle, "arquivo_zip": caminho_zip.name, "camada": caminho,
                                "situacao": "excluida pelo nome"})
                continue
            linha = {"handle": handle, "arquivo_zip": caminho_zip.name, "camada": caminho, "tipo": tipo}
            try:
                gdf, crs_orig, motivo = ler_camada(gdal, camada or None, caixa)
            except Exception as e:  # noqa: BLE001
                log.append({**linha, "situacao": f"erro: {sem_caminho(e)[:150]}"})
                continue
            linha["crs_orig"] = crs_orig
            if gdf is None:
                log.append({**linha, "situacao": f"descartada: {motivo}"})
                continue
            # The same layer often comes twice (shapefile and GeoPackage, or sig_ and bc_ zips)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # area in degrees: only good for comparing layers
                area = float(gdf.geometry.area.sum())
            igual = next((c for t, n, a, c in assinaturas
                          if t == tipo and n == len(gdf) and abs(a - area) <= 1e-4 * area), None)
            if igual:
                log.append({**linha, "n": len(gdf), "situacao": f"duplicada de {igual}"})
                continue
            assinaturas.append((tipo, len(gdf), area, caminho))
            col = next((c for cand in COLUNAS_CLASSE for c in gdf.columns if c.lower() == cand), None)
            orig = gdf[col].astype("string").map(lambda v: conserta_encoding(v) if isinstance(v, str) else v) \
                if col else pd.Series(pd.NA, index=gdf.index, dtype="string")
            classe = orig.map(normaliza_classe)
            if tipo in BACIAS and classe.isna().all():
                classe = pd.Series("suscetivel", index=gdf.index)  # layer with only the susceptible basins
            esq = esquema(set(classe.dropna()))
            col_proc = next((c for c in gdf.columns if c.lower() == "processo"), None)
            tema, processo = TIPO_CAMADA[tipo]
            out = gpd.GeoDataFrame({
                "handle": handle, "tema": tema, "processo": processo, "esquema": esq,
                "classe": classe.astype("string"),
                "classe_num": classe.map(CLASSE_NUM).astype("Int8"),
                "classe_orig": orig,
                "processo_orig": gdf[col_proc].astype("string") if col_proc
                else pd.Series(pd.NA, index=gdf.index, dtype="string"),
                "arquivo_zip": caminho_zip.name, "camada": caminho,
            }, geometry=gdf.geometry, crs=CRS)
            partes.append(out)
            log.append({**linha, "n": len(gdf), "esquema": esq, "situacao": "usada",
                        "classes": "|".join(sorted(orig.dropna().unique())) if col else "",
                        "coluna_classe": col or ""})
    shutil.rmtree(temporaria, ignore_errors=True)
    if not partes:
        log.append({"handle": handle, "arquivo_zip": "", "camada": "", "situacao": "carta sem camada de suscetibilidade"})
        return log
    gdf = pd.concat(partes, ignore_index=True)
    if len(cds) == 1:
        gdf["cd_mun"] = cds[0]
    else:  # map of more than one municipality ("Corumbá e Ladário"): by the interior point of each polygon
        muns = ler_malha(Path(tarefa["malha"]))
        muns = muns[muns["cd_mun"].isin(cds)][["cd_mun", "geometry"]]
        pts = gpd.GeoDataFrame(geometry=gdf.geometry.representative_point(), crs=CRS)
        junta = gpd.sjoin_nearest(pts, muns, how="left")
        gdf["cd_mun"] = junta[~junta.index.duplicated()]["cd_mun"].values
    gdf.to_parquet(por_carta / f"{pasta_handle(handle)}.parquet", compression="zstd")
    return log


def juntar_csv(novo: pd.DataFrame, caminho: Path, handles) -> None:
    """Writes `novo`, replacing only the rows of the maps in this run (runs by state)."""
    if caminho.exists():
        antigo = pd.read_csv(caminho, dtype=str, keep_default_na=False)
        novo = pd.concat([antigo[~antigo["handle"].isin(set(handles))], novo.fillna("").astype(str)])
    gravar(caminho, lambda p: novo.to_csv(p, index=False))


def harmonizar(cfg: Config, ufs: list[str] | None, refazer: bool, processos: int) -> None:
    itens = filtrar_uf(ler_itens(cfg), ufs)
    itens = itens[(itens["status"] == "ok") & (itens["cd_mun"] != "")]
    cartas = itens.drop_duplicates("handle").copy()
    muns = Municipios(cfg.malha, com_geometria=True)
    caixas = muns.df.geometry.bounds
    cfg.por_carta.mkdir(parents=True, exist_ok=True)

    tarefas = []
    for c in cartas.itertuples():
        zips = json.loads(c.zips)
        if not all(presente(cfg, c.handle, z) for z in zips):
            print(f"  [WARNING] {c.handle} ({c.nm_mun}): zip not downloaded yet, run `baixar`")
            continue
        if (cfg.por_carta / f"{pasta_handle(c.handle)}.json").exists() and not refazer:
            continue
        cds = c.cd_mun.split("|")
        tarefas.append({"handle": c.handle, "zips": zips, "cd_mun": cds,
                        "origens": [str(caminho_zip(cfg, c.handle, z)) for z in zips],
                        "caixas": caixas.loc[cds].values.tolist(), "malha": str(cfg.malha),
                        "por_carta": str(cfg.por_carta), "tmp": str(cfg.tmp)})
    print(f"{len(cartas)} maps, {len(tarefas)} to process")
    with ProcessPoolExecutor(processos) as ex:
        futuros = {ex.submit(harmonizar_carta, t): t for t in tarefas}
        for n, f in enumerate(as_completed(futuros), 1):
            t = futuros[f]
            try:
                log = f.result()
            except Exception as e:  # noqa: BLE001
                log = [{"handle": t["handle"], "situacao": f"erro: {str(e)[:200]}"}]
            (cfg.por_carta / f"{pasta_handle(t['handle'])}.json").write_text(
                json.dumps(log, ensure_ascii=False, default=str), encoding="utf-8")
            if n % 25 == 0 or n == len(tarefas):
                print(f"  {n}/{len(tarefas)}", flush=True)

    # Layer log of all maps (including those from previous runs)
    log = []
    for h in cartas["handle"]:
        arq = cfg.por_carta / f"{pasta_handle(h)}.json"
        if arq.exists():
            log += json.loads(arq.read_text(encoding="utf-8"))
    camadas = pd.DataFrame(log)
    juntar_csv(camadas, cfg.saida / "camadas.csv", cartas["handle"])

    # One map per municipality and theme: the most recent one with that theme
    data = dict(zip(cartas["handle"], cartas["data"]))
    selecao = []
    for uf, grupo in cartas.groupby("sigla_uf"):
        arqs = [cfg.por_carta / f"{pasta_handle(h)}.parquet" for h in grupo["handle"]]
        arqs = [a for a in arqs if a.exists()]
        if not arqs:
            continue
        gdf = pd.concat([gpd.read_parquet(a) for a in arqs], ignore_index=True)
        gdf["data_carta"] = gdf["handle"].map(data)
        num = gdf["handle"].str.extract(r"(\d+)$")[0].astype(int)
        ordem = (gdf.assign(_n=num).groupby(["cd_mun", "tema", "handle"], as_index=False)
                 .agg(data_carta=("data_carta", "first"), _n=("_n", "first"), n_poligonos=("handle", "size"),
                      esquemas=("esquema", lambda s: "|".join(sorted(set(s)))),
                      processos=("processo", lambda s: "|".join(sorted(set(s)))))
                 .sort_values(["cd_mun", "tema", "data_carta", "_n"], ascending=[True, True, False, False]))
        ordem["situacao"] = "usada"
        ordem.loc[ordem.duplicated(["cd_mun", "tema"]), "situacao"] = "substituida por carta mais recente"
        selecao.append(ordem.drop(columns="_n"))
        usadas = ordem[ordem["situacao"] == "usada"][["cd_mun", "tema", "handle"]]
        gdf = gdf.merge(usadas, on=["cd_mun", "tema", "handle"])
        gdf["nm_mun"] = gdf["cd_mun"].map(muns.df["nm_mun"])
        gdf["sigla_uf"] = gdf["cd_mun"].map(muns.df["sigla_uf"])
        for tema in TEMAS:
            p = gdf[gdf["tema"] == tema]
            if p.empty:
                continue
            p = gpd.GeoDataFrame(p.sort_values(["cd_mun", "processo"])[COLUNAS_SAIDA], crs=CRS)
            gravar(cfg.saida / nome_parquet(tema, uf),
                   lambda d: p.to_parquet(d, compression="zstd", write_covering_bbox=True, index=False))
        print(f"  {uf}: " + ", ".join(f"{t} {int((gdf['tema'] == t).sum()):,} polygons" for t in TEMAS))
    if selecao:
        juntar_csv(pd.concat(selecao).merge(muns.df[["nm_mun", "sigla_uf"]], left_on="cd_mun", right_index=True),
                   cfg.selecao, cartas["handle"])
    situacoes = camadas["situacao"].fillna("").str.split(":").str[0].value_counts() if len(camadas) else {}
    print("Layers:", dict(situacoes))
