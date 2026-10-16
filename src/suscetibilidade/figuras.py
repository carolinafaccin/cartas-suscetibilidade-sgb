"""Figuras do README e a imagem de prévia do Zenodo.

panorama_nacional  municípios com carta no Brasil e cobertura por grande região (também previa.jpg)
sudeste_sul        recorte do Sudeste e do Sul, onde a cobertura é quase contínua
exemplo_encantado  classes de movimento de massa e inundação na carta de Encantado-RS (Vale do Taquari)
processos          municípios por processo, separando classe ordinal e binária
cartas_por_ano     cartas por ano de publicação no RIGEO

As três primeiras saem em 4:5 (2160 x 2700 px), o formato de imagem do LinkedIn.

Texto em Source Code Pro (SIL Open Font License), baixada do repositório da Adobe na primeira
execução para <dados_dir>/fontes/.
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

# ── Estilo ────────────────────────────────────────────────────────────────────
FONTE_URL = "https://github.com/adobe-fonts/source-code-pro/raw/release/TTF/SourceCodePro-{}.ttf"
TINTA, CINZA_TEXTO, EIXO, GRADE = "#2B2A26", "#6B675E", "#DAD2CC", "#E7E1DA"
FUNDO = "#FBF8F4"                                       # fundo de todas as figuras
TERRA_BR = "#E8E1D8"                                    # municípios e UFs sem carta
TERRA = "#F1ECE5"                                       # fundo do mapa de um município
DESTAQUE = "#D94701"                                    # série única
CATEGORIAS = ["#5E8A3F", "#8C2F0C"]                     # duas categorias sem ordem
MASSA = {"baixa": "#E28A5C", "media": "#C2410C", "alta": "#6B1E04"}  # rampa ordinal, um tom por tema
INUNDACAO = {"baixa": "#6FA3E3", "media": "#2A6FC9", "alta": "#0D3F7A"}
# Paletas conferidas com um validador de daltonismo e contraste (rampas: luminosidade
# monotônica, passos visíveis e o passo mais claro com 2:1 sobre o fundo; categorias:
# separação para deuteranopia e tritanopia).

FONTE = "Fonte: cartas municipais do SGB/CPRM (RIGEO). Malha: IBGE 2024."
DOI = "Dados: doi.org/10.5281/zenodo.23417169"
REPO = "Código: github.com/carolinafaccin/cartas-suscetibilidade-sgb"
HEAD, FOOT = 1.35, 0.75  # polegadas reservadas para o cabeçalho e o rodapé
POST = (8, 10)           # 4:5, salvo a 270 dpi

EXEMPLO = ("4306809", "RS", "Encantado")
NOME_CLASSE = {"alta": "Alta", "media": "Média", "baixa": "Baixa"}
REGIOES = {"1": "Norte", "2": "Nordeste", "3": "Sudeste", "4": "Sul", "5": "Centro-Oeste"}
NOME_PROCESSO = {"inundacao": "Inundação", "enxurrada": "Enxurrada", "movimento_massa": "Movimento de massa",
                 "corrida_massa": "Corrida de massa", "bacias_corrida_enxurrada": "Bacias (corrida e enxurrada)"}
ESQUEMAS = {"ordinal": ("Alta, média e baixa", CATEGORIAS[0]), "binario": ("Só suscetível", CATEGORIAS[1])}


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
    """Título e subtítulo a uma distância fixa (em polegadas) do topo."""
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
    """Barra de escala em km, com (x, y) no CRS projetado do mapa (metros)."""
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
    """Municípios listados no portal do SGB (uma linha pode ter mais de um, como em diagnostico)."""
    return sum(max(1, len(cd.split("|"))) if cd else 1 for cd in ler_itens(cfg)["cd_mun"])


# ── Figuras ───────────────────────────────────────────────────────────────────

def panorama_nacional(muns, ufs, com, n_portal: int, saidas: list[Path]) -> None:
    fig = plt.figure(figsize=POST)
    cabecalho(fig, "Municípios brasileiros com\ncartas de suscetibilidade",
              "Cartas do SGB de movimento de massa e inundação, agora numa\nbase nacional harmonizada e aberta.",
              y_sub=1.17)
    ax = fig.add_axes([0.0, 0.41, 0.70, 0.40])
    ufs.plot(ax=ax, color=TERRA_BR, linewidth=0)
    com.plot(ax=ax, color=DESTAQUE, linewidth=0)
    ufs.boundary.plot(ax=ax, color=FUNDO, linewidth=0.4)
    ax.set_aspect("equal")
    ax.axis("off")
    for i, (v, rotulo) in enumerate([(n_portal, "municípios com carta\nno portal do SGB"),
                                     (len(com), "municípios com dados\nharmonizados na base"),
                                     (com["sigla_uf"].nunique(), "UFs")]):
        y = 0.74 - i * 0.12
        texto(fig, 0.72, y, str(v), 24, DESTAQUE if i == 1 else TINTA, "semibold")
        texto(fig, 0.72, y - 0.012, rotulo, 9, CINZA_TEXTO, va="top", linespacing=1.4)
    # cobertura por grande região: municípios com carta sobre o total da região
    tot = muns["cd_mun"].str[0].map(REGIOES).value_counts()
    n = com["cd_mun"].str[0].map(REGIOES).value_counts()
    pct = (100 * n / tot).sort_values(ascending=False)
    texto(fig, 0.06, 0.37, "Municípios com carta, % do total da região", 10, peso="semibold")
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
    ext = (4.95e6, 6.62e6, 6.40e6, 8.05e6)  # x0, y0, x1, y1 em EPSG:5880, do norte de SC ao sul do ES
    sel = com.cx[ext[0]:ext[2], ext[1]:ext[3]]
    fig = plt.figure(figsize=POST)
    cabecalho(fig, "Cartas de suscetibilidade do SGB", f"Cartas harmonizadas para {len(com)} municípios do Brasil.")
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
    # o Brasil em miniatura, com o recorte
    ins = fig.add_axes([0.68, 0.14, 0.28, 0.25])
    ufs.plot(ax=ins, color=TERRA_BR, linewidth=0)
    com.plot(ax=ins, color=DESTAQUE, linewidth=0)
    ufs.boundary.plot(ax=ins, color=FUNDO, linewidth=0.3)
    ins.add_patch(Rectangle((ext[0], ext[1]), ext[2] - ext[0], ext[3] - ext[1], fill=False,
                            edgecolor=TINTA, linewidth=0.9))
    ins.set_aspect("equal")
    ins.axis("off")
    texto(fig, 0.06, 0.092, f"No recorte: {len(sel)} dos {len(com)} municípios com carta", 9, CINZA_TEXTO)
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
    cabecalho(fig, f"{nome} ({uf}), no Vale do Taquari",
              f"Carta de suscetibilidade do SGB ({ano}), na base harmonizada.\n"
              "O município foi atingido pelas enchentes de 2023 e 2024.")
    # dois mapas lado a lado (o município é mais alto que largo), centrados entre o cabeçalho e o rodapé
    hf = 0.47 * W * (y1 - y0 + 2 * pad) / (x1 - x0 + 2 * pad) / H
    bloco = hf + 0.15  # mapas, legenda e números
    topo = min(0.82, 0.10 + (0.72 - bloco) / 2 + bloco)
    area = alvo.area.iloc[0]
    altas = []
    for (tema, processo, titulo, cores, rotulo), x in zip(
            [("massa", "movimento_massa", "Movimento de massa", MASSA, "a movimento de massa"),
             ("inundacao", "inundacao", "Inundação", INUNDACAO, "a inundação")], [0.02, 0.51]):
        ax = fig.add_axes([x, topo - hf, 0.47, hf])
        g = gpd.read_parquet(saida_dir / nome_parquet(tema, uf), filters=[("cd_mun", "==", cd)]).to_crs(31982)
        g = g[(g["processo"] == processo) & g["classe"].isin(cores)]
        alta = g[g["classe"] == "alta"].union_all().intersection(alvo.geometry.iloc[0]).area
        altas.append((100 * alta / area, rotulo, cores["alta"]))
        vizinhos.plot(ax=ax, color=FUNDO, edgecolor=TERRA_BR, linewidth=0.6)
        alvo.plot(ax=ax, color=TERRA, linewidth=0)
        for classe in ["baixa", "media", "alta"]:  # alta por cima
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
    # parcela da área do município com suscetibilidade alta
    base = topo - hf - 0.08
    for k, (v, rotulo, cor) in enumerate(altas):
        x = 0.06 + k * 0.47
        caixa(fig, x, base - 0.002, 0.012, 0.03, cor)
        texto(fig, x + 0.025, base - 0.002, f"{v:.0f}%", 24, peso="semibold", va="bottom")
        texto(fig, x, base - 0.015, f"da área com suscetibilidade\nalta {rotulo}", 9, CINZA_TEXTO, va="top",
              linespacing=1.4)
    # localização na UF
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
    ax.set_xlabel("Municípios")
    legenda(ax, ax.get_legend_handles_labels()[0], "Classes da carta", loc="lower right")
    cabecalho(fig, "Municípios por processo mapeado",
              "Enxurrada e corrida de massa vêm só como área suscetível, sem graduação.")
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
    ax.set_ylabel("Cartas")
    cabecalho(fig, "Cartas por ano de publicação no RIGEO", f"{int(n.sum())} cartas com polígonos.")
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
    print(f"  figuras em {DOCS_IMG} e previa.jpg em {cfg.saida}")
