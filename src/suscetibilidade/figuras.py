"""README figures and the Zenodo preview image.

panorama_nacional  municipalities with a map in Brazil and coverage by major region (also previa.jpg)
sudeste_sul        close-up of the Southeast and South, where coverage is almost continuous
exemplo_encantado  mass movement and flood classes in the map of Encantado-RS (Taquari Valley)
processos          municipalities by process, splitting ordinal and binary classes
cartas_por_ano     maps by year of publication in RIGEO

The first three are 4:5 (2160 x 2700 px), LinkedIn's image format.

Text in Source Code Pro (SIL Open Font License), downloaded from Adobe's repository on the first
run to <dados_dir>/fontes/.
"""
import warnings
from pathlib import Path

import geopandas as gpd
import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import Rectangle

from .coletar import ler_itens
from .config import DOCS_IMG, Config
from .harmonizar import nome_parquet
from .municipios import ler_malha
from .util import baixar_arquivo

# ── Style ─────────────────────────────────────────────────────────────────────
FONTE_URL = "https://github.com/adobe-fonts/source-code-pro/raw/release/TTF/SourceCodePro-{}.ttf"
TINTA, CINZA_TEXTO, EIXO, GRADE = "#2B2A26", "#6B675E", "#DAD2CC", "#E7E1DA"
FUNDO = "#FBF8F4"                                       # background of all figures
TERRA_BR = "#E8E1D8"                                    # municipalities and states with no map
TERRA = "#F1ECE5"                                       # background of a single-municipality map
DESTAQUE = "#D94701"                                    # single series
CATEGORIAS = ["#5E8A3F", "#8C2F0C"]                     # two unordered categories
MASSA = {"baixa": "#E28A5C", "media": "#C2410C", "alta": "#6B1E04"}  # ordinal ramp, one hue per theme
INUNDACAO = {"baixa": "#6FA3E3", "media": "#2A6FC9", "alta": "#0D3F7A"}
# Palettes checked with a color-vision-deficiency and contrast validator (ramps: monotonic
# lightness, visible steps and the lightest step at 2:1 against the background; categories:
# separation under deuteranopia and tritanopia).

FONTE = "Source: SGB/CPRM municipal susceptibility maps (RIGEO). Boundaries: IBGE 2024."
DOI = "Data: doi.org/10.5281/zenodo.23417168"
REPO = "Code: github.com/carolinafaccin/cartas-suscetibilidade-sgb"
HEAD, FOOT = 1.35, 0.75  # inches reserved for the header and the footer
POST = (8, 10)           # 4:5, saved at 270 dpi

EXEMPLO = ("4306809", "RS", "Encantado")
NOME_CLASSE = {"alta": "High", "media": "Medium", "baixa": "Low"}
REGIOES = {"1": "North", "2": "Northeast", "3": "Southeast", "4": "South", "5": "Center-West"}
NOME_PROCESSO = {"inundacao": "Flood", "enxurrada": "Flash flood", "movimento_massa": "Mass movement",
                 "corrida_massa": "Debris flow", "bacias_corrida_enxurrada": "Basins (debris flow\nand flash flood)"}
ESQUEMAS = {"ordinal": ("High, medium and low", CATEGORIAS[0]), "binario": ("Susceptible only", CATEGORIAS[1])}


def preparar(fontes: Path) -> None:
    for peso in ("Regular", "Semibold"):
        arq = fontes / f"SourceCodePro-{peso}.ttf"
        if not arq.exists():
            baixar_arquivo(FONTE_URL.format(peso), arq)
        font_manager.fontManager.addfont(str(arq))
    mpl.rcParams.update({
        "font.family": "Source Code Pro", "font.size": 9.5, "text.color": TINTA,
        "axes.edgecolor": EIXO, "axes.labelcolor": CINZA_TEXTO,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": CINZA_TEXTO, "ytick.color": CINZA_TEXTO,
        "axes.grid": True, "axes.axisbelow": True, "grid.color": GRADE, "grid.linewidth": 0.8,
        "figure.facecolor": FUNDO, "axes.facecolor": FUNDO, "savefig.facecolor": FUNDO,
        "legend.frameon": False,
    })


def texto(fig, x, y, s, size=9.5, cor=TINTA, peso="regular", **kw):
    return fig.text(x, y, s, fontsize=size, color=cor, fontweight=peso, **kw)


def cabecalho(fig, titulo: str, subtitulo: str, y_sub: float = 0.88) -> None:
    """Title and subtitle at a fixed distance (in inches) from the top."""
    h = fig.get_figheight()
    texto(fig, 0.06, 1 - 0.5 / h, titulo, 17, peso="semibold", va="top", linespacing=1.15)
    texto(fig, 0.06, 1 - y_sub / h, subtitulo, 10, CINZA_TEXTO, va="top", linespacing=1.45)


def rodape(fig) -> None:
    h = fig.get_figheight()
    for i, s in enumerate([REPO, DOI, FONTE]):
        texto(fig, 0.06, (0.22 + i * 0.2) / h, s, 7.5, CINZA_TEXTO)


def legenda(alvo, handles, titulo=None, **kw):
    opts = dict(fontsize=8.5, title_fontsize=9, handlelength=1.2, alignment="left", labelspacing=0.6)
    leg = alvo.legend(handles=handles, title=titulo, **{**opts, **kw})
    if titulo:
        leg.get_title().set_fontweight("semibold")
    return leg


def escala(ax, km, x, y):
    """Scale bar in km, with (x, y) in the projected CRS of the map (meters)."""
    dy = ax.get_ylim()[1] - ax.get_ylim()[0]
    ax.plot([x, x + km * 1000], [y, y], color=TINTA, lw=2.2, solid_capstyle="butt")
    for xx in (x, x + km * 1000):
        ax.plot([xx, xx], [y, y + dy * 0.008], color=TINTA, lw=1.2)
    ax.text(x + km * 500, y + dy * 0.014, f"{km:g} km", ha="center", va="bottom", fontsize=8.5,
            path_effects=[pe.withStroke(linewidth=3, foreground=FUNDO)])


def caixa(fig, x, y, w, h, cor):
    fig.add_artist(Rectangle((x, y), w, h, color=cor, transform=fig.transFigure))


def cor_do_texto(fundo) -> str:
    r, g, b = mpl.colors.to_rgb(fundo)
    return "white" if 0.2126 * r ** 2.2 + 0.7152 * g ** 2.2 + 0.0722 * b ** 2.2 < 0.3 else TINTA


def salvar(fig, saidas: list[Path], dpi: int = 180) -> None:
    for s in saidas:
        s.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(s, dpi=120 if s.suffix == ".jpg" else dpi)
    plt.close(fig)


def _ano(data: pd.Series) -> pd.Series:
    return pd.to_numeric(data.str[:4], errors="coerce")


def _n_portal(cfg: Config) -> int:
    """Municipalities listed on the SGB portal (one row can hold more than one, as in diagnostico)."""
    return sum(max(1, len(cd.split("|"))) if cd else 1 for cd in ler_itens(cfg)["cd_mun"])


# ── Figures ───────────────────────────────────────────────────────────────────

def panorama_nacional(muns, ufs, com, n_portal: int, saidas: list[Path]) -> None:
    fig = plt.figure(figsize=POST)
    cabecalho(fig, "Brazilian municipalities with\nsusceptibility maps",
              "SGB mass movement and flood susceptibility maps, now in\none harmonized, open national dataset.",
              y_sub=1.17)
    ax = fig.add_axes([0.0, 0.41, 0.70, 0.40])
    ufs.plot(ax=ax, color=TERRA_BR, linewidth=0)
    com.plot(ax=ax, color=DESTAQUE, linewidth=0)
    ufs.boundary.plot(ax=ax, color=FUNDO, linewidth=0.4)
    ax.set_aspect("equal")
    ax.axis("off")
    for i, (v, rotulo) in enumerate([(n_portal, "municipalities with a\nmap on the SGB portal"),
                                     (len(com), "municipalities with\nharmonized data"),
                                     (com["sigla_uf"].nunique(), "states")]):
        y = 0.74 - i * 0.12
        texto(fig, 0.72, y, str(v), 24, DESTAQUE if i == 1 else TINTA, "semibold")
        texto(fig, 0.72, y - 0.012, rotulo, 9, CINZA_TEXTO, va="top", linespacing=1.4)
    # coverage by major region: municipalities with a map over the region's total
    tot = muns["cd_mun"].str[0].map(REGIOES).value_counts()
    n = com["cd_mun"].str[0].map(REGIOES).value_counts()
    pct = (100 * n / tot).sort_values(ascending=False)
    texto(fig, 0.06, 0.37, "Municipalities with a map, % of the region's total", 10, peso="semibold")
    for i, (reg, v) in enumerate(pct.items()):
        y = 0.325 - i * 0.046
        texto(fig, 0.06, y, reg, 9.5, CINZA_TEXTO, va="center")
        caixa(fig, 0.25, y - 0.012, 0.52, 0.024, TERRA_BR)
        caixa(fig, 0.25, y - 0.012, 0.52 * v / 100, 0.024, DESTAQUE)
        texto(fig, 0.79, y, f"{v:.0f}%", 9.5, peso="semibold", va="center")
        texto(fig, 0.86, y, f"{n[reg]}/{tot[reg]}", 8, CINZA_TEXTO, va="center")
    rodape(fig)
    salvar(fig, saidas, dpi=270)


def sudeste_sul(muns, ufs, com, saida: Path) -> None:
    ext = (4.95e6, 6.62e6, 6.40e6, 8.05e6)  # x0, y0, x1, y1 in EPSG:5880, from northern SC to southern ES
    sel = com.cx[ext[0]:ext[2], ext[1]:ext[3]]
    fig = plt.figure(figsize=POST)
    cabecalho(fig, "SGB susceptibility maps", f"Harmonized maps for {len(com)} Brazilian municipalities.")
    ax = fig.add_axes([0.02, 0.118, 0.96, 0.757])
    muns.cx[ext[0]:ext[2], ext[1]:ext[3]].plot(ax=ax, color=TERRA_BR, edgecolor=FUNDO, linewidth=0.15)
    sel.plot(ax=ax, color=DESTAQUE, edgecolor=FUNDO, linewidth=0.15)
    ufs.boundary.plot(ax=ax, color=TINTA, linewidth=0.5, alpha=0.5)
    ax.set_xlim(ext[0], ext[2])
    ax.set_ylim(ext[1], ext[3])
    ax.set_aspect("equal")
    ax.axis("off")
    rotulos = {"SP": (5.45e6, 7.55e6), "MG": (5.95e6, 7.92e6), "RJ": (6.22e6, 7.62e6), "ES": (6.33e6, 7.98e6),
               "PR": (5.15e6, 7.25e6), "SC": (5.2e6, 6.86e6)}
    for uf, (x, y) in rotulos.items():
        ax.text(x, y, uf, fontsize=11, fontweight="semibold", ha="center", va="center",
                path_effects=[pe.withStroke(linewidth=3, foreground=FUNDO)])
    escala(ax, 100, 5.72e6, 6.68e6)
    # Brazil in miniature, with the close-up extent
    ins = fig.add_axes([0.68, 0.14, 0.28, 0.25])
    ufs.plot(ax=ins, color=TERRA_BR, linewidth=0)
    com.plot(ax=ins, color=DESTAQUE, linewidth=0)
    ufs.boundary.plot(ax=ins, color=FUNDO, linewidth=0.3)
    ins.add_patch(Rectangle((ext[0], ext[1]), ext[2] - ext[0], ext[3] - ext[1], fill=False,
                            edgecolor=TINTA, linewidth=0.9))
    ins.set_aspect("equal")
    ins.axis("off")
    texto(fig, 0.06, 0.092, f"In this view: {len(sel)} of the {len(com)} municipalities with a map", 9, CINZA_TEXTO)
    rodape(fig)
    salvar(fig, [saida], dpi=270)


def exemplo_encantado(saida_dir: Path, muns, ufs, municipios: pd.DataFrame, saida: Path) -> None:
    cd, uf, nome = EXEMPLO
    m = muns.to_crs(31982)
    alvo = m[m["cd_mun"] == cd]
    x0, y0, x1, y1 = alvo.total_bounds
    pad = 0.06 * max(x1 - x0, y1 - y0)
    vizinhos = m.cx[x0 - 3 * pad:x1 + 3 * pad, y0 - 3 * pad:y1 + 3 * pad]
    ano = int(_ano(municipios.loc[municipios["cd_mun"] == cd, "data_massa"]).iloc[0])
    W, H = POST
    fig = plt.figure(figsize=POST)
    cabecalho(fig, f"{nome} ({uf}), in the Taquari Valley",
              f"SGB susceptibility map ({ano}), from the harmonized dataset.\n"
              "The municipality was hit by the 2023 and 2024 floods.")
    # two maps side by side (the municipality is taller than wide), centered between header and footer
    hf = 0.47 * W * (y1 - y0 + 2 * pad) / (x1 - x0 + 2 * pad) / H
    bloco = hf + 0.15  # maps, legend and numbers
    topo = min(0.82, 0.10 + (0.72 - bloco) / 2 + bloco)
    area = alvo.area.iloc[0]
    altas = []
    for (tema, processo, titulo, cores, rotulo), x in zip(
            [("massa", "movimento_massa", "Mass movement", MASSA, "mass movement"),
             ("inundacao", "inundacao", "Flood", INUNDACAO, "flooding")], [0.02, 0.51]):
        ax = fig.add_axes([x, topo - hf, 0.47, hf])
        g = gpd.read_parquet(saida_dir / nome_parquet(tema, uf), filters=[("cd_mun", "==", cd)]).to_crs(31982)
        g = g[(g["processo"] == processo) & g["classe"].isin(cores)]
        alta = g[g["classe"] == "alta"].union_all().intersection(alvo.geometry.iloc[0]).area
        altas.append((100 * alta / area, rotulo, cores["alta"]))
        vizinhos.plot(ax=ax, color=FUNDO, edgecolor=TERRA_BR, linewidth=0.6)
        alvo.plot(ax=ax, color=TERRA, linewidth=0)
        for classe in ["baixa", "media", "alta"]:  # high on top
            g[g["classe"] == classe].plot(ax=ax, color=cores[classe], linewidth=0)
        alvo.boundary.plot(ax=ax, color=TINTA, linewidth=0.8)
        ax.set_xlim(x0 - pad, x1 + pad)
        ax.set_ylim(y0 - pad, y1 + pad)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.text(0.0, 1.01, titulo, transform=ax.transAxes, fontsize=11.5, fontweight="semibold", va="bottom")
        for k, classe in enumerate(["alta", "media", "baixa"]):
            lx, ly = x + 0.02 + k * 0.12, topo - hf - 0.022
            caixa(fig, lx, ly - 0.006, 0.025, 0.012, cores[classe])
            texto(fig, lx + 0.032, ly, NOME_CLASSE[classe], 8.5, CINZA_TEXTO, va="center")
    escala(ax, 2, x1 - 2000, y0 - pad * 0.6)
    # share of the municipality's area with high susceptibility
    base = topo - hf - 0.08
    for k, (v, rotulo, cor) in enumerate(altas):
        x = 0.06 + k * 0.47
        caixa(fig, x, base - 0.002, 0.012, 0.03, cor)
        texto(fig, x + 0.025, base - 0.002, f"{v:.0f}%", 24, peso="semibold", va="bottom")
        texto(fig, x, base - 0.015, f"of the area with high\nsusceptibility to {rotulo}", 9, CINZA_TEXTO, va="top",
              linespacing=1.4)
    # location in the state
    loc = fig.add_axes([0.80, 0.84, 0.15, 0.12])
    ufs[ufs["sigla_uf"] == uf].plot(ax=loc, color=TERRA_BR, linewidth=0)
    pt = muns[muns["cd_mun"] == cd].representative_point().iloc[0]
    loc.scatter([pt.x], [pt.y], s=14, color=DESTAQUE, linewidth=0)
    loc.scatter([pt.x], [pt.y], s=90, facecolor="none", edgecolor=DESTAQUE, linewidth=1.2)
    loc.set_aspect("equal")
    loc.axis("off")
    loc.text(0.5, -0.05, uf, transform=loc.transAxes, ha="center", va="top", fontsize=8.5, color=CINZA_TEXTO)
    rodape(fig)
    salvar(fig, [saida], dpi=270)


def processos(municipios: pd.DataFrame, saida: Path) -> None:
    linhas = []
    for p in NOME_PROCESSO:
        esq = municipios[f"{p}_esquema"].dropna()
        linhas.append({"processo": NOME_PROCESSO[p], "ordinal": int(esq.str.contains("ordinal").sum()),
                       "binario": int((esq.str.contains("binario") & ~esq.str.contains("ordinal")).sum())})
    d = pd.DataFrame(linhas)
    largura, altura = 9, 4.8
    fig = plt.figure(figsize=(largura, altura))
    ax = fig.add_axes([0.3, FOOT / altura + 0.12, 0.62, 1 - (HEAD + FOOT) / altura - 0.14])
    y = list(range(len(d)))[::-1]
    esquerda = [0] * len(d)
    for esq, (rotulo, cor) in ESQUEMAS.items():
        ax.barh(y, d[esq], left=esquerda, color=cor, height=0.62, edgecolor=FUNDO, linewidth=2, label=rotulo)
        for yi, l, v in zip(y, esquerda, d[esq]):
            if v >= 40:
                ax.text(l + v / 2, yi, str(v), va="center", ha="center", fontsize=8, color=cor_do_texto(cor))
        esquerda = [a + b for a, b in zip(esquerda, d[esq])]
    ax.set_yticks(y, d["processo"])
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Municipalities")
    legenda(ax, ax.get_legend_handles_labels()[0], "Map classes", loc="lower right")
    cabecalho(fig, "Municipalities by mapped process",
              "Flash floods and debris flows are mapped only as susceptible areas, with no grading.")
    rodape(fig)
    salvar(fig, [saida])


def cartas_por_ano(municipios: pd.DataFrame, saida: Path) -> None:
    datas = pd.concat([municipios[["handle_massa", "data_massa"]].set_axis(["h", "d"], axis=1),
                       municipios[["handle_inundacao", "data_inundacao"]].set_axis(["h", "d"], axis=1)])
    n = _ano(datas.dropna().drop_duplicates("h")["d"]).value_counts().sort_index()
    n = n.reindex(range(int(n.index.min()), int(n.index.max()) + 1), fill_value=0)
    largura, altura = 9, 4.8
    fig = plt.figure(figsize=(largura, altura))
    ax = fig.add_axes([0.08, FOOT / altura + 0.12, 0.88, 1 - (HEAD + FOOT) / altura - 0.14])
    ax.bar(n.index, n.values, color=DESTAQUE, width=0.66, linewidth=0)
    for x, v in n.items():
        if v:
            ax.text(x, v, str(v), ha="center", va="bottom", fontsize=7.5, color=CINZA_TEXTO)
    ax.set_xticks(list(n.index)[::2])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Maps")
    cabecalho(fig, "Maps by year of publication in RIGEO", f"{int(n.sum())} maps with polygons.")
    rodape(fig)
    salvar(fig, [saida])


def figuras(cfg: Config) -> None:
    preparar(cfg.dados / "fontes")
    municipios = pd.read_csv(cfg.saida / "municipios.csv", dtype=str)
    muns = ler_malha(cfg.malha).to_crs(5880)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        ufs = muns.dissolve("sigla_uf").reset_index()
    ufs["geometry"] = ufs.geometry.simplify(1500)
    simples = muns.assign(geometry=muns.geometry.simplify(400))
    com = simples[simples["cd_mun"].isin(municipios["cd_mun"])]
    panorama_nacional(muns, ufs, com, _n_portal(cfg), [cfg.saida / "previa.jpg", DOCS_IMG / "panorama_nacional.png"])
    sudeste_sul(simples, ufs, com, DOCS_IMG / "sudeste_sul.png")
    exemplo_encantado(cfg.saida, muns, ufs, municipios, DOCS_IMG / "exemplo_encantado.png")
    processos(municipios, DOCS_IMG / "processos.png")
    cartas_por_ano(municipios, DOCS_IMG / "cartas_por_ano.png")
    print(f"  figures in {DOCS_IMG} and previa.jpg in {cfg.saida}")
