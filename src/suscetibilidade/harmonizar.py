"""Lê as camadas de suscetibilidade de cada zip e grava a base harmonizada.

Para cada carta: acha as camadas de suscetibilidade (shapefile, GeoPackage, geodatabase .gdb e
.rar dentro do zip), classifica cada uma pelo nome, normaliza a classe, reprojeta para
EPSG:4674 e corrige a geometria, sem simplificar. Depois, por UF, fica uma carta por município
e tema (a mais recente) e saem os arquivos publicados:

    <saida_dir>/suscetibilidade_inundacao_<UF>.parquet   inundação e enxurrada
    <saida_dir>/suscetibilidade_massa_<UF>.parquet       movimento de massa, corrida de massa e bacias
    <saida_dir>/camadas.csv                              cada camada candidata e o que aconteceu com ela
    docs/selecao.csv                                     carta usada por município e tema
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

# ── Camadas ───────────────────────────────────────────────────────────────────
# Tipo de cada camada pelo nome normalizado (ver `tipo_camada`). Os nomes reais
# variam muito entre cartas: Inundacao_A, SuscetibilidadeInundacao, Inundaçao_A,
# Movimneto_de_massa_A, Corrida_massa_A, SuscetibilidadeCorridas, Enxurrada_A...
# Ficam de fora: camadas de linha e de edição, o rascunho de campo, a variante _UHT
# (repete a camada de movimento de massa com outra generalização), corpos d'água,
# hidrografia e as áreas de risco cadastradas, que não são suscetibilidade.
EXCLUIR_CAMINHO = re.compile(r"para_ir_ao_campo|macosx|areasderisco|areas_de_risco|hidrografia")
EXCLUIR_NOME = re.compile(
    r"(^|_)(l|p|linha)$|alinha$|linha|edicao|uht|agua|hid_|layout|relevo|ponto|cicatriz"
)
TIPO_CAMADA = {
    # tipo: (tema, processo)
    "inundacao": ("inundacao", "inundacao"),
    "enxurrada": ("inundacao", "enxurrada"),
    "movimento_massa": ("massa", "movimento_massa"),
    "corrida_massa": ("massa", "corrida_massa"),
    "bacias": ("massa", "bacias_corrida_enxurrada"),
}
BACIAS = {"enxurrada", "corrida_massa", "bacias"}  # unidade é a bacia de drenagem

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
    """Tipo da camada (chave de TIPO_CAMADA) ou None se não for de suscetibilidade."""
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
    if str(valor).lstrip().startswith("<"):  # "<!DOCTYPE": há HTML dentro de alguns shapefiles do SGB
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
    """Fuso UTM SIRGAS 2000 hemisfério sul pela longitude (fuso 22S -> EPSG:31982)."""
    return f"EPSG:{31960 + int((lon + 180) // 6) + 1}"


def confere_posicao(gdf: gpd.GeoDataFrame, caixa: tuple) -> bool:
    """A camada (já em EPSG:4674) cai na caixa do município, com folga de ~20 km."""
    x0, y0, x1, y1 = gdf.total_bounds
    return not (x1 < caixa[0] - 0.2 or x0 > caixa[2] + 0.2 or y1 < caixa[1] - 0.2 or y0 > caixa[3] + 0.2)


def ler_bruto(caminho_gdal: str, camada: str | None) -> gpd.GeoDataFrame:
    """pyogrio com os dois defeitos de shapefile do SGB tratados: atributos em cp1252 sem .cpg
    ("Inundaçao" dá UnicodeDecodeError em UTF-8) e anel aberto, que o GEOS recusa e derruba a
    camada inteira. Neste segundo caso as feições com anel aberto são descartadas."""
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
        raise UnicodeDecodeError("utf-8", b"", 0, 1, f"nem utf-8 nem cp1252: {caminho_gdal}")


def ler_camada(caminho_gdal: str, camada: str, caixa: tuple) -> tuple[gpd.GeoDataFrame | None, str, str]:
    """Lê, corrige CRS e geometria. Devolve (gdf em EPSG:4674 ou None, crs original, motivo)."""
    gdf = ler_bruto(caminho_gdal, camada)
    crs_orig = gdf.crs.to_string() if gdf.crs else ""
    if gdf.empty:
        return None, crs_orig, "vazia"
    gdf = gdf[gdf.geometry.notna()]
    tipos = set(gdf.geom_type.unique())
    if not tipos & {"Polygon", "MultiPolygon"}:
        return None, crs_orig, f"geometria {'/'.join(sorted(map(str, tipos)))}"
    if gdf.crs is None:  # sem .prj: geográfico se as coordenadas couberem, senão UTM pelo município
        x0, y0, x1, y1 = gdf.total_bounds
        geografico = -80 < x0 and x1 < -25 and -40 < y0 and y1 < 10
        gdf = gdf.set_crs(CRS if geografico else utm_sirgas((caixa[0] + caixa[2]) / 2))
        crs_orig = "sem crs, assumido " + gdf.crs.to_string()
    gdf = gdf.to_crs(CRS)
    if not confere_posicao(gdf, caixa):
        return None, crs_orig, "fora do município (crs errado?)"
    geom = shapely.make_valid(shapely.force_2d(gdf.geometry.values))
    # make_valid pode devolver GeometryCollection com linhas e pontos: fica só a parte poligonal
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
    """(caminho dentro do zip, camada, caminho GDAL) de cada shapefile, GeoPackage e geodatabase
    (.gdb), inclusive em zip aninhado. Um .rar dentro do zip é extraído em `extrair_em`."""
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
            if ".gdb/" in baixo + "/":  # a geodatabase é a pasta; os arquivos dentro dela não contam
                raiz = nome[:baixo.index(".gdb") + 4]
                if raiz not in gdbs:
                    gdbs.add(raiz)
                    camadas_gpkg_gdb(raiz, f"{prefixo_gdal}/{raiz}")
            elif baixo.endswith(".zip"):  # só um nível de aninhamento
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
                # bsdtar (vem com o macOS e com a libarchive) abre o .rar; o 7zz dá "Unsupported Method"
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
    """Mensagem de erro sem o caminho local do zip ('/vsizip/{/tmp/.../x.zip}/camada' -> 'camada')."""
    return re.sub(r"/vsizip/\{[^}]*\}/", "", str(erro))


def zip_para_leitura(origem: Path, z: dict, temporaria: Path) -> Path:
    """Cópia local do zip, conferida pelo MD5 (a pasta dos zips pode estar num disco de rede).
    Se o MD5 não bater, o zip é baixado de novo do RIGEO."""
    temporaria.mkdir(parents=True, exist_ok=True)
    copia = temporaria / z["nome"]
    shutil.copyfile(origem, copia)
    if md5(copia) != z["md5"]:
        copia.unlink()
        baixar_do_rigeo(z, origem)
        shutil.copyfile(origem, copia)
    return copia


def harmonizar_carta(tarefa: dict) -> list[dict]:
    """Lê todas as camadas de suscetibilidade de uma carta e grava _por_carta/<handle>.parquet.
    Devolve as linhas do registro de camadas."""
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
                if PALAVRAS_SUSC.search(norm(camada)):  # registra o que ficou de fora pelo nome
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
            # A mesma camada costuma vir duas vezes (shapefile e GeoPackage, ou zips sig_ e bc_)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # área em graus: só serve para comparar camadas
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
                classe = pd.Series("suscetivel", index=gdf.index)  # camada só com as bacias suscetíveis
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
    else:  # carta de mais de um município ("Corumbá e Ladário"): pelo ponto interior de cada polígono
        muns = ler_malha(Path(tarefa["malha"]))
        muns = muns[muns["cd_mun"].isin(cds)][["cd_mun", "geometry"]]
        pts = gpd.GeoDataFrame(geometry=gdf.geometry.representative_point(), crs=CRS)
        junta = gpd.sjoin_nearest(pts, muns, how="left")
        gdf["cd_mun"] = junta[~junta.index.duplicated()]["cd_mun"].values
    gdf.to_parquet(por_carta / f"{pasta_handle(handle)}.parquet", compression="zstd")
    return log


def juntar_csv(novo: pd.DataFrame, caminho: Path, handles) -> None:
    """Grava `novo` substituindo só as linhas das cartas desta rodada (rodadas por UF)."""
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
            print(f"  [AVISO] {c.handle} ({c.nm_mun}): zip ainda não baixado, rode `baixar`")
            continue
        if (cfg.por_carta / f"{pasta_handle(c.handle)}.json").exists() and not refazer:
            continue
        cds = c.cd_mun.split("|")
        tarefas.append({"handle": c.handle, "zips": zips, "cd_mun": cds,
                        "origens": [str(caminho_zip(cfg, c.handle, z)) for z in zips],
                        "caixas": caixas.loc[cds].values.tolist(), "malha": str(cfg.malha),
                        "por_carta": str(cfg.por_carta), "tmp": str(cfg.tmp)})
    print(f"{len(cartas)} cartas, {len(tarefas)} a processar")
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

    # Registro de camadas de todas as cartas (inclusive as de rodadas anteriores)
    log = []
    for h in cartas["handle"]:
        arq = cfg.por_carta / f"{pasta_handle(h)}.json"
        if arq.exists():
            log += json.loads(arq.read_text(encoding="utf-8"))
    camadas = pd.DataFrame(log)
    juntar_csv(camadas, cfg.saida / "camadas.csv", cartas["handle"])

    # Uma carta por município e tema: a mais recente que tem aquele tema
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
        print(f"  {uf}: " + ", ".join(f"{t} {int((gdf['tema'] == t).sum()):,} polígonos" for t in TEMAS))
    if selecao:
        juntar_csv(pd.concat(selecao).merge(muns.df[["nm_mun", "sigla_uf"]], left_on="cd_mun", right_index=True),
                   cfg.selecao, cartas["handle"])
    situacoes = camadas["situacao"].fillna("").str.split(":").str[0].value_counts() if len(camadas) else {}
    print("Camadas:", dict(situacoes))
