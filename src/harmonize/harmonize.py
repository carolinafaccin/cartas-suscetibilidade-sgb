"""Reads the susceptibility layers of each zip and writes the harmonized dataset.

For each map: finds the susceptibility layers (shapefile, GeoPackage, .gdb geodatabase and .rar
inside the zip), classifies each one by its name, normalizes the class, reprojects to EPSG:4674
and repairs the geometry, without simplifying it. Then, by state, one map is kept per
municipality and theme (the most recent) and the published files are written:

    <output_dir>/suscetibilidade_inundacao_<UF>.parquet  flood (inundação) and flash flood (enxurrada)
    <output_dir>/suscetibilidade_massa_<UF>.parquet      mass movement, debris flow and basins
    <output_dir>/camadas.csv                             each candidate layer and what happened to it
    docs/selecao.csv                                     map used per municipality and theme

File names, column names and the values written to the data (processes, classes, the `situacao`
of each layer) are in Portuguese and are documented in English in src/tables/dictionary.py.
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

from src.collect.catalog import filter_states, read_items
from src.config import Config
from src.download.zips import download_from_rigeo, present, zip_path
from src.municipalities import CRS, Municipalities, read_boundaries
from src.utils import fix_encoding, handle_folder, md5, norm, write_atomic

THEMES = ("inundacao", "massa")  # flood, mass movement

# ── Layers ────────────────────────────────────────────────────────────────────
# Type of each layer from its normalized name (see `layer_type`). The actual names
# vary a lot between maps: Inundacao_A, SuscetibilidadeInundacao, Inundaçao_A,
# Movimneto_de_massa_A, Corrida_massa_A, SuscetibilidadeCorridas, Enxurrada_A...
# Left out: line and editing layers, the field draft, the _UHT variant (it repeats the
# mass movement layer with another generalization), water bodies, hydrography and the
# registered risk areas, which are not susceptibility.
EXCLUDE_PATH = re.compile(r"para_ir_ao_campo|macosx|areasderisco|areas_de_risco|hidrografia")
EXCLUDE_NAME = re.compile(
    r"(^|_)(l|p|linha)$|alinha$|linha|edicao|uht|agua|hid_|layout|relevo|ponto|cicatriz"
)
LAYER_TYPE = {
    # type: (theme, process)
    "inundacao": ("inundacao", "inundacao"),
    "enxurrada": ("inundacao", "enxurrada"),
    "movimento_massa": ("massa", "movimento_massa"),
    "corrida_massa": ("massa", "corrida_massa"),
    "bacias": ("massa", "bacias_corrida_enxurrada"),
}
BASIN_TYPES = {"enxurrada", "corrida_massa", "bacias"}  # the unit is the drainage basin

SUSC_WORDS = re.compile(r"suscet|inund|enxurr|corrida|movimento|desliz|bacia")

CLASS_COLUMNS = ["classe", "classe_su", "class", "classific", "suscet", "suscetibil"]
CLASS_NUM = {"muito_alta": 5, "alta": 4, "media": 3, "baixa": 2, "muito_baixa": 1}
BINARY = {"suscetivel", "nao_suscetivel"}

OUTPUT_COLUMNS = [
    "cd_mun", "nm_mun", "sigla_uf", "handle", "data_carta", "tema", "processo",
    "esquema", "classe", "classe_num", "classe_orig", "processo_orig",
    "arquivo_zip", "camada", "geometry",
]


def parquet_name(theme: str, uf: str) -> str:
    return f"suscetibilidade_{theme}_{uf}.parquet"


def layer_type(path: str, layer: str) -> str | None:
    """Layer type (a key of LAYER_TYPE), or None if it is not a susceptibility layer."""
    path_n = norm(path).replace(" ", "_")
    name = norm(layer).replace(" ", "_")
    if EXCLUDE_PATH.search(path_n) or Path(path).name.startswith("._"):
        return None
    if EXCLUDE_NAME.search(name):
        return None

    def by_name(n: str) -> str | None:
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

    kind = by_name(name)
    if kind is None and re.search(r"suscet|sucet", name):  # "Deslizamento/Suscetibilidade.shp"
        folders = norm(str(Path(path.split("::")[0]).parent)).replace(" ", "_")
        if not EXCLUDE_NAME.search(folders):
            kind = by_name(folders)
    return kind


def normalize_class(value) -> str | None:
    if value is None or pd.isna(value):
        return None
    if str(value).lstrip().startswith("<"):  # "<!DOCTYPE": some SGB shapefiles have HTML inside
        return None
    n = norm(fix_encoding(str(value)))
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


def scheme(classes: set) -> str:
    c = {x for x in classes if x}
    if not c:
        return "sem_classe"
    if c <= set(CLASS_NUM):
        return "ordinal"
    if c <= BINARY:
        return "binario"
    return "misto"


def utm_sirgas(lon: float) -> str:
    """SIRGAS 2000 UTM zone, southern hemisphere, from the longitude (zone 22S -> EPSG:31982)."""
    return f"EPSG:{31960 + int((lon + 180) // 6) + 1}"


def check_position(gdf: gpd.GeoDataFrame, box: tuple) -> bool:
    """The layer (already in EPSG:4674) falls within the municipality's bounding box, with ~20 km of slack."""
    x0, y0, x1, y1 = gdf.total_bounds
    return not (x1 < box[0] - 0.2 or x0 > box[2] + 0.2 or y1 < box[1] - 0.2 or y0 > box[3] + 0.2)


def read_raw(gdal_path: str, layer: str | None) -> gpd.GeoDataFrame:
    """pyogrio, handling two defects of SGB shapefiles: attributes in cp1252 with no .cpg
    ("Inundaçao" raises UnicodeDecodeError in UTF-8) and unclosed rings, which GEOS rejects,
    failing the whole layer. In the second case the features with unclosed rings are dropped."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for encoding in (None, "cp1252"):
            try:
                try:
                    return pyogrio.read_dataframe(gdal_path, layer=layer, encoding=encoding)
                except shapely.errors.GEOSException:
                    meta, _, geom, fields = pyogrio.raw.read(gdal_path, layer=layer, encoding=encoding)
                    return gpd.GeoDataFrame(dict(zip(meta["fields"], fields)), crs=meta["crs"],
                                            geometry=shapely.from_wkb(geom, on_invalid="ignore"))
            except UnicodeDecodeError:
                continue
        raise UnicodeDecodeError("utf-8", b"", 0, 1, f"neither utf-8 nor cp1252: {gdal_path}")


def read_layer(gdal_path: str, layer: str, box: tuple) -> tuple[gpd.GeoDataFrame | None, str, str]:
    """Reads the layer and fixes CRS and geometry. Returns (gdf in EPSG:4674 or None, original crs, reason).
    The reasons are values of `situacao` in camadas.csv and stay in Portuguese."""
    gdf = read_raw(gdal_path, layer)
    crs_orig = gdf.crs.to_string() if gdf.crs else ""
    if gdf.empty:
        return None, crs_orig, "vazia"
    gdf = gdf[gdf.geometry.notna()]
    types = set(gdf.geom_type.unique())
    if not types & {"Polygon", "MultiPolygon"}:
        return None, crs_orig, f"geometria {'/'.join(sorted(map(str, types)))}"
    if gdf.crs is None:  # no .prj: geographic if the coordinates fit, otherwise UTM from the municipality
        x0, y0, x1, y1 = gdf.total_bounds
        geographic = -80 < x0 and x1 < -25 and -40 < y0 and y1 < 10
        gdf = gdf.set_crs(CRS if geographic else utm_sirgas((box[0] + box[2]) / 2))
        crs_orig = "sem crs, assumido " + gdf.crs.to_string()
    gdf = gdf.to_crs(CRS)
    if not check_position(gdf, box):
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


def zip_layers(zip_file: Path, extract_to: Path) -> list[tuple[str, str, str]]:
    """(path inside the zip, layer, GDAL path) of each shapefile, GeoPackage and geodatabase
    (.gdb), including in nested zips. A .rar inside the zip is extracted to `extract_to`."""
    out = []

    def gpkg_gdb_layers(name: str, gdal: str):
        try:
            for layer, _ in pyogrio.list_layers(gdal):
                out.append((f"{name}::{layer}", layer, gdal))
        except Exception:  # noqa: BLE001
            out.append((name, "", gdal))

    def scan(gdal_prefix: str, names: list[str]):
        gdbs = set()
        for name in names:
            lower = name.lower()
            gdal = f"{gdal_prefix}/{name}"
            if ".gdb/" in lower + "/":  # the geodatabase is the folder; the files inside it do not count
                root = name[:lower.index(".gdb") + 4]
                if root not in gdbs:
                    gdbs.add(root)
                    gpkg_gdb_layers(root, f"{gdal_prefix}/{root}")
            elif lower.endswith(".zip"):  # only one level of nesting
                try:
                    with zipfile.ZipFile(zip_file) as z, z.open(name) as inner:
                        scan(f"/vsizip/{{{gdal}}}", zipfile.ZipFile(inner).namelist())
                except (zipfile.BadZipFile, KeyError, NotImplementedError):
                    pass
            elif lower.endswith(".rar"):
                dest = extract_to / "rar"
                (dest / "content").mkdir(parents=True, exist_ok=True)
                with zipfile.ZipFile(zip_file) as z:
                    z.extract(name, dest)
                # bsdtar (ships with macOS and with libarchive) opens the .rar; 7zz fails with "Unsupported Method"
                members = subprocess.run(["bsdtar", "-tf", str(dest / name)], capture_output=True,
                                         text=True, encoding="utf-8", check=True).stdout.splitlines()
                vector = [m for m in members if m.lower().endswith((".shp", ".shx", ".dbf", ".prj", ".cpg"))
                          and SUSC_WORDS.search(norm(m))]
                if vector:
                    subprocess.run(["bsdtar", "-xf", str(dest / name), "-C", str(dest / "content"), *vector],
                                   check=True, capture_output=True)
                for f in sorted((dest / "content").rglob("*")):
                    rel = f.relative_to(dest / "content").as_posix()
                    if f.suffix.lower() == ".shp":
                        out.append((rel, f.stem, str(f)))
                    elif f.suffix.lower() == ".gpkg":
                        gpkg_gdb_layers(rel, str(f))
                    elif f.suffix.lower() == ".gdb" and f.is_dir():
                        gpkg_gdb_layers(rel, str(f))
            elif lower.endswith(".shp"):
                out.append((name, Path(name).stem, gdal))
            elif lower.endswith(".gpkg"):
                gpkg_gdb_layers(name, gdal)

    with zipfile.ZipFile(zip_file) as z:
        scan(f"/vsizip/{{{zip_file}}}", z.namelist())
    return out


def strip_path(error) -> str:
    """Error message without the local path of the zip ('/vsizip/{/tmp/.../x.zip}/layer' -> 'layer')."""
    return re.sub(r"/vsizip/\{[^}]*\}/", "", str(error))


def zip_for_reading(source: Path, z: dict, tmp: Path) -> Path:
    """Local copy of the zip, checked against its MD5 (the zip folder may be on a network drive).
    If the MD5 does not match, the zip is downloaded again from RIGEO."""
    tmp.mkdir(parents=True, exist_ok=True)
    copy = tmp / z["nome"]
    shutil.copyfile(source, copy)
    if md5(copy) != z["md5"]:
        copy.unlink()
        download_from_rigeo(z, source)
        shutil.copyfile(source, copy)
    return copy


def harmonize_map(task: dict) -> list[dict]:
    """Reads all susceptibility layers of one map and writes _by_map/<handle>.parquet.
    Returns the rows of the layer log (camadas.csv, whose columns and values stay in Portuguese)."""
    handle, cds, boxes = task["handle"], task["cd_mun"], task["boxes"]
    by_map, tmp = Path(task["by_map"]), Path(task["tmp"]) / handle_folder(handle)
    box = tuple(pd.DataFrame(boxes).agg({0: "min", 1: "min", 2: "max", 3: "max"}))
    log, parts, signatures = [], [], []
    for z, source in zip(task["zips"], task["sources"]):
        try:
            zip_file = zip_for_reading(Path(source), z, tmp)
            layers = zip_layers(zip_file, tmp)
        except (zipfile.BadZipFile, IOError, requests.RequestException, subprocess.CalledProcessError) as e:
            log.append({"handle": handle, "arquivo_zip": z["nome"], "camada": "", "situacao": f"erro: {strip_path(e)}"})
            continue
        log.append({"handle": handle, "arquivo_zip": z["nome"], "camada": "", "situacao": "zip: md5 ok"})
        for path, layer, gdal in layers:
            kind = layer_type(path, layer)
            if kind is None:
                if SUSC_WORDS.search(norm(layer)):  # log what was left out by its name
                    log.append({"handle": handle, "arquivo_zip": zip_file.name, "camada": path,
                                "situacao": "excluida pelo nome"})
                continue
            row = {"handle": handle, "arquivo_zip": zip_file.name, "camada": path, "tipo": kind}
            try:
                gdf, crs_orig, reason = read_layer(gdal, layer or None, box)
            except Exception as e:  # noqa: BLE001
                log.append({**row, "situacao": f"erro: {strip_path(e)[:150]}"})
                continue
            row["crs_orig"] = crs_orig
            if gdf is None:
                log.append({**row, "situacao": f"descartada: {reason}"})
                continue
            # The same layer often comes twice (shapefile and GeoPackage, or sig_ and bc_ zips)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # area in degrees: only good for comparing layers
                area = float(gdf.geometry.area.sum())
            same = next((c for t, n, a, c in signatures
                         if t == kind and n == len(gdf) and abs(a - area) <= 1e-4 * area), None)
            if same:
                log.append({**row, "n": len(gdf), "situacao": f"duplicada de {same}"})
                continue
            signatures.append((kind, len(gdf), area, path))
            col = next((c for cand in CLASS_COLUMNS for c in gdf.columns if c.lower() == cand), None)
            orig = gdf[col].astype("string").map(lambda v: fix_encoding(v) if isinstance(v, str) else v) \
                if col else pd.Series(pd.NA, index=gdf.index, dtype="string")
            cls = orig.map(normalize_class)
            if kind in BASIN_TYPES and cls.isna().all():
                cls = pd.Series("suscetivel", index=gdf.index)  # layer with only the susceptible basins
            sch = scheme(set(cls.dropna()))
            col_proc = next((c for c in gdf.columns if c.lower() == "processo"), None)
            theme, process = LAYER_TYPE[kind]
            out = gpd.GeoDataFrame({
                "handle": handle, "tema": theme, "processo": process, "esquema": sch,
                "classe": cls.astype("string"),
                "classe_num": cls.map(CLASS_NUM).astype("Int8"),
                "classe_orig": orig,
                "processo_orig": gdf[col_proc].astype("string") if col_proc
                else pd.Series(pd.NA, index=gdf.index, dtype="string"),
                "arquivo_zip": zip_file.name, "camada": path,
            }, geometry=gdf.geometry, crs=CRS)
            parts.append(out)
            log.append({**row, "n": len(gdf), "esquema": sch, "situacao": "usada",
                        "classes": "|".join(sorted(orig.dropna().unique())) if col else "",
                        "coluna_classe": col or ""})
    shutil.rmtree(tmp, ignore_errors=True)
    if not parts:
        log.append({"handle": handle, "arquivo_zip": "", "camada": "", "situacao": "carta sem camada de suscetibilidade"})
        return log
    gdf = pd.concat(parts, ignore_index=True)
    if len(cds) == 1:
        gdf["cd_mun"] = cds[0]
    else:  # map of more than one municipality ("Corumbá e Ladário"): by the interior point of each polygon
        muns = read_boundaries(Path(task["boundaries"]))
        muns = muns[muns["cd_mun"].isin(cds)][["cd_mun", "geometry"]]
        pts = gpd.GeoDataFrame(geometry=gdf.geometry.representative_point(), crs=CRS)
        joined = gpd.sjoin_nearest(pts, muns, how="left")
        gdf["cd_mun"] = joined[~joined.index.duplicated()]["cd_mun"].values
    gdf.to_parquet(by_map / f"{handle_folder(handle)}.parquet", compression="zstd")
    return log


def merge_csv(new: pd.DataFrame, path: Path, handles) -> None:
    """Writes `new`, replacing only the rows of the maps in this run (runs by state)."""
    if path.exists():
        old = pd.read_csv(path, dtype=str, keep_default_na=False)
        new = pd.concat([old[~old["handle"].isin(set(handles))], new.fillna("").astype(str)])
    write_atomic(path, lambda p: new.to_csv(p, index=False))


def harmonize(cfg: Config, states: list[str] | None, redo: bool, workers: int) -> None:
    items = filter_states(read_items(cfg), states)
    items = items[(items["status"] == "ok") & (items["cd_mun"] != "")]
    maps = items.drop_duplicates("handle").copy()
    muns = Municipalities(cfg.boundaries, with_geometry=True)
    boxes = muns.df.geometry.bounds
    cfg.by_map.mkdir(parents=True, exist_ok=True)

    tasks = []
    for c in maps.itertuples():
        zips = json.loads(c.zips)
        if not all(present(cfg, c.handle, z) for z in zips):
            print(f"  [WARNING] {c.handle} ({c.nm_mun}): zip not downloaded yet, run `download`")
            continue
        if (cfg.by_map / f"{handle_folder(c.handle)}.json").exists() and not redo:
            continue
        cds = c.cd_mun.split("|")
        tasks.append({"handle": c.handle, "zips": zips, "cd_mun": cds,
                      "sources": [str(zip_path(cfg, c.handle, z)) for z in zips],
                      "boxes": boxes.loc[cds].values.tolist(), "boundaries": str(cfg.boundaries),
                      "by_map": str(cfg.by_map), "tmp": str(cfg.tmp)})
    print(f"{len(maps)} maps, {len(tasks)} to process")
    with ProcessPoolExecutor(workers) as ex:
        futures = {ex.submit(harmonize_map, t): t for t in tasks}
        for n, f in enumerate(as_completed(futures), 1):
            t = futures[f]
            try:
                log = f.result()
            except Exception as e:  # noqa: BLE001
                log = [{"handle": t["handle"], "situacao": f"erro: {str(e)[:200]}"}]
            (cfg.by_map / f"{handle_folder(t['handle'])}.json").write_text(
                json.dumps(log, ensure_ascii=False, default=str), encoding="utf-8")
            if n % 25 == 0 or n == len(tasks):
                print(f"  {n}/{len(tasks)}", flush=True)

    # Layer log of all maps (including those from previous runs)
    log = []
    for h in maps["handle"]:
        path = cfg.by_map / f"{handle_folder(h)}.json"
        if path.exists():
            log += json.loads(path.read_text(encoding="utf-8"))
    layers = pd.DataFrame(log)
    merge_csv(layers, cfg.output / "camadas.csv", maps["handle"])

    # One map per municipality and theme: the most recent one with that theme
    date = dict(zip(maps["handle"], maps["data"]))
    selection = []
    for uf, group in maps.groupby("sigla_uf"):
        paths = [cfg.by_map / f"{handle_folder(h)}.parquet" for h in group["handle"]]
        paths = [p for p in paths if p.exists()]
        if not paths:
            continue
        gdf = pd.concat([gpd.read_parquet(p) for p in paths], ignore_index=True)
        gdf["data_carta"] = gdf["handle"].map(date)
        num = gdf["handle"].str.extract(r"(\d+)$")[0].astype(int)
        order = (gdf.assign(_n=num).groupby(["cd_mun", "tema", "handle"], as_index=False)
                 .agg(data_carta=("data_carta", "first"), _n=("_n", "first"), n_poligonos=("handle", "size"),
                      esquemas=("esquema", lambda s: "|".join(sorted(set(s)))),
                      processos=("processo", lambda s: "|".join(sorted(set(s)))))
                 .sort_values(["cd_mun", "tema", "data_carta", "_n"], ascending=[True, True, False, False]))
        order["situacao"] = "usada"
        order.loc[order.duplicated(["cd_mun", "tema"]), "situacao"] = "substituida por carta mais recente"
        selection.append(order.drop(columns="_n"))
        used = order[order["situacao"] == "usada"][["cd_mun", "tema", "handle"]]
        gdf = gdf.merge(used, on=["cd_mun", "tema", "handle"])
        gdf["nm_mun"] = gdf["cd_mun"].map(muns.df["nm_mun"])
        gdf["sigla_uf"] = gdf["cd_mun"].map(muns.df["sigla_uf"])
        for theme in THEMES:
            p = gdf[gdf["tema"] == theme]
            if p.empty:
                continue
            p = gpd.GeoDataFrame(p.sort_values(["cd_mun", "processo"])[OUTPUT_COLUMNS], crs=CRS)
            write_atomic(cfg.output / parquet_name(theme, uf),
                         lambda d: p.to_parquet(d, compression="zstd", write_covering_bbox=True, index=False))
        print(f"  {uf}: " + ", ".join(f"{t} {int((gdf['tema'] == t).sum()):,} polygons" for t in THEMES))
    if selection:
        merge_csv(pd.concat(selection).merge(muns.df[["nm_mun", "sigla_uf"]], left_on="cd_mun", right_index=True),
                  cfg.selection, maps["handle"])
    statuses = layers["situacao"].fillna("").str.split(":").str[0].value_counts() if len(layers) else {}
    print("Layers:", dict(statuses))
