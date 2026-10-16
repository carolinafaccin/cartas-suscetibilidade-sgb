"""Figuras de exemplo do README e a imagem de prévia do Zenodo.

panorama_nacional  municípios com carta, pelo período de publicação (também previa.jpg)
exemplo_blumenau   classes de movimento de massa e inundação na carta de Blumenau-SC
municipios_por_uf  municípios com carta em cada UF
processos          municípios por processo, separando classe ordinal e binária
cartas_por_ano     cartas por ano de publicação no RIGEO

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
from matplotlib.patches import Patch

from .config import DOCS_IMG, Config
from .harmonizar import nome_parquet
from .municipios import ler_malha
from .util import baixar_arquivo

# ── Estilo ────────────────────────────────────────────────────────────────────
FONTE_URL = "https://github.com/adobe-fonts/source-code-pro/raw/release/TTF/SourceCodePro-{}.ttf"
TINTA, CINZA_TEXTO, EIXO, GRADE = "#383D2F", "#737464", "#DAD2CC", "#E7E1DA"
TERRA = "#F4F0EA"                                       # fundo do mapa de um município
TERRA_BR = "#E7E1DA"                                    # fundo do mapa do Brasil, com mais contraste com o branco
LARANJA = ["#F0A07A", "#E2733D", "#C24A12", "#8E300B", "#561A03"]  # rampa sequencial
CATEGORIAS = ["#5E8A3F", "#8C2F0C"]                     # duas categorias sem ordem
DESTAQUE = "#D94701"                                    # série única
# Paletas conferidas com um validador de daltonismo e contraste (rampas: luminosidade
# monotônica e passos visíveis; categorias: separação para deuteranopia e tritanopia).

FONTE = ("Fonte: Serviço Geológico do Brasil (SGB/CPRM), cartas municipais no RIGEO; "
         "harmonização: Faccin (2026). Malha municipal: IBGE 2024.")
REPO = "github.com/carolinafaccin/cartas-suscetibilidade-sgb"
HEAD, FOOT = 1.35, 0.6  # polegadas reservadas para o cabeçalho e o rodapé

EXEMPLO = ("4202404", "SC", "Blumenau")
CLASSES = {"baixa": LARANJA[0], "media": LARANJA[2], "alta": LARANJA[4]}  # a mesma cor nos dois temas
NOME_CLASSE = {"alta": "Alta", "media": "Média", "baixa": "Baixa"}
PERIODOS = [("até 2015", 0, 2015), ("2016–2019", 2016, 2019), ("2020–2023", 2020, 2023), ("2024–2026", 2024, 2026)]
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
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "legend.frameon": False,
    })


def cabecalho(fig, titulo: str, subtitulo: str) -> None:
    """Título e subtítulo a uma distância fixa (em polegadas) do topo."""
    h = fig.get_figheight()
    fig.text(0.04, 1 - 0.35 / h, titulo, fontsize=15, fontweight="semibold", ha="left", va="top")
    fig.text(0.04, 1 - 0.78 / h, subtitulo, fontsize=9.5, ha="left", va="top", color=CINZA_TEXTO)


def rodape(fig) -> None:
    h = fig.get_figheight()
    fig.text(0.04, 0.22 / h, FONTE, fontsize=7.5, ha="left", va="bottom", color=CINZA_TEXTO)
    fig.text(0.04, 0.06 / h, REPO, fontsize=7.5, ha="left", va="bottom", color=CINZA_TEXTO)


def legenda(alvo, handles, titulo=None, **kw):
    opts = dict(fontsize=8.5, title_fontsize=9, handlelength=1.2, alignment="left", labelspacing=0.6)
    leg = alvo.legend(handles=handles, title=titulo, **{**opts, **kw})
    if titulo:
        leg.get_title().set_fontweight("semibold")
    return leg


def legenda_topo(fig, handles, titulo, ncols):
    """Legenda logo abaixo do subtítulo, com a borda esquerda alinhada ao título (x = 0,04)."""
    return legenda(fig, handles, titulo, loc="upper left", bbox_to_anchor=(0.04, 1 - 1.15 / fig.get_figheight()),
                   ncols=ncols, borderpad=0, borderaxespad=0, columnspacing=1.6)


def eixos_mapa(ax, bounds, pad):
    x0, y0, x1, y1 = bounds
    ax.set_xlim(x0 - pad, x1 + pad)
    ax.set_ylim(y0 - pad, y1 + pad)
    ax.set_aspect("equal")
    ax.axis("off")


def escala(ax, km, loc):
    """Barra de escala em metros (CRS projetado), na posição `loc` em fração do eixo."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    x, y = x0 + (x1 - x0) * loc[0], y0 + (y1 - y0) * loc[1]
    ax.plot([x, x + km * 1000], [y, y], color=TINTA, lw=2, solid_capstyle="butt")
    ax.text(x + km * 500, y + (y1 - y0) * 0.012, f"{km:g} km", ha="center", va="bottom", fontsize=8,
            path_effects=[pe.withStroke(linewidth=2.5, foreground="white")])


def cor_do_texto(fundo) -> str:
    r, g, b = mpl.colors.to_rgb(fundo)
    return "white" if 0.2126 * r ** 2.2 + 0.7152 * g ** 2.2 + 0.0722 * b ** 2.2 < 0.3 else TINTA


def salvar(fig, saidas: list[Path]) -> None:
    for s in saidas:
        s.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(s, dpi=120 if s.suffix == ".jpg" else 180)
    plt.close(fig)


def _ano(data: pd.Series) -> pd.Series:
    return pd.to_numeric(data.str[:4], errors="coerce")


# ── Figuras ───────────────────────────────────────────────────────────────────

def panorama_nacional(muns, ufs, municipios: pd.DataFrame, saidas: list[Path]) -> None:
    muns = muns.assign(geometry=muns.geometry.simplify(500))
    ano = municipios.set_index("cd_mun")[["data_massa", "data_inundacao"]].bfill(axis=1).iloc[:, 0]
    com = muns.merge(_ano(ano).rename("ano"), left_on="cd_mun", right_index=True)
    largura, altura = 9, 9.2
    fig = plt.figure(figsize=(largura, altura))
    topo, base = 1 - (HEAD + 0.75) / altura, FOOT / altura + 0.02
    ax = fig.add_axes([0.04, base, 0.92, topo - base])
    ufs.plot(ax=ax, color=TERRA_BR, linewidth=0)
    handles = []
    for (rotulo, a0, a1), cor in zip(PERIODOS, LARANJA[1:]):  # sem o passo mais claro, que some no fundo
        com[com["ano"].between(a0, a1)].plot(ax=ax, color=cor, linewidth=0)
        handles.append(Patch(color=cor, label=f"{rotulo} ({int(com['ano'].between(a0, a1).sum())})"))
    ufs.boundary.plot(ax=ax, color="white", linewidth=0.6)
    ax.set_aspect("equal")
    ax.axis("off")
    legenda_topo(fig, handles, "Publicação da carta (municípios)", ncols=4)
    cabecalho(fig, "Cartas de suscetibilidade do SGB",
              f"{len(com)} municípios com carta de suscetibilidade, pelo ano de publicação.")
    rodape(fig)
    salvar(fig, saidas)


def exemplo_blumenau(saida_dir: Path, muns, saidas: list[Path]) -> None:
    cd, uf, nome = EXEMPLO
    contorno = muns[muns["cd_mun"] == cd].to_crs(31982)
    largura, altura = 10, 9
    fig = plt.figure(figsize=(largura, altura))
    topo, base = 1 - (HEAD + 0.75) / altura, FOOT / altura + 0.02
    eixos = [fig.add_axes([0.04, base, 0.44, topo - base]), fig.add_axes([0.52, base, 0.44, topo - base])]
    for ax, tema, processo, titulo in [(eixos[0], "massa", "movimento_massa", "Movimento de massa"),
                                       (eixos[1], "inundacao", "inundacao", "Inundação")]:
        g = gpd.read_parquet(saida_dir / nome_parquet(tema, uf), filters=[("cd_mun", "==", cd)]).to_crs(31982)
        g = g[(g["processo"] == processo) & g["classe"].isin(CLASSES)]
        contorno.plot(ax=ax, color=TERRA, linewidth=0)
        for classe in ["baixa", "media", "alta"]:  # alta por cima
            g[g["classe"] == classe].plot(ax=ax, color=CLASSES[classe], linewidth=0)
        contorno.boundary.plot(ax=ax, color=TINTA, linewidth=0.7)
        eixos_mapa(ax, contorno.total_bounds, pad=800)
        escala(ax, km=5, loc=(0.66, 0.04))
        ax.set_title(titulo, loc="left", fontsize=10.5, fontweight="semibold")
    legenda_topo(fig, [Patch(color=CLASSES[c], label=NOME_CLASSE[c]) for c in ["alta", "media", "baixa"]],
                 "Suscetibilidade", ncols=3)
    cabecalho(fig, f"Exemplo: carta de {nome}-{uf}",
              "Classes de suscetibilidade a movimento de massa e a inundação (carta de 2015).")
    rodape(fig)
    salvar(fig, saidas)


def _barras_h(ax, rotulos, valores, cor):
    y = range(len(rotulos))[::-1]
    ax.barh(list(y), valores, color=cor, height=0.66, linewidth=0)
    ax.set_yticks(list(y), rotulos)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    for yi, v in zip(y, valores):
        ax.text(v, yi, f" {v}", va="center", ha="left", fontsize=8, color=CINZA_TEXTO)


def municipios_por_uf(municipios: pd.DataFrame, muns, saida: Path) -> None:
    n = municipios.groupby("sigla_uf").size().sort_values(ascending=False)
    tot = muns.groupby("sigla_uf").size()
    largura, altura = 10, 8.6
    fig = plt.figure(figsize=(largura, altura))
    ax = fig.add_axes([0.08, FOOT / altura + 0.06, 0.72, 1 - (HEAD + FOOT) / altura - 0.08])
    _barras_h(ax, list(n.index), list(n.values), DESTAQUE)
    # % dos municípios da UF numa coluna à direita, fora da área das barras
    for yi, uf in zip(range(len(n))[::-1], n.index):
        ax.text(1.14, yi, f"{100 * n[uf] / tot[uf]:.0f}%", va="center", ha="right", fontsize=8,
                color=CINZA_TEXTO, transform=ax.get_yaxis_transform())
    ax.text(1.14, len(n) - 0.2, "% dos municípios\nda UF", va="bottom", ha="right", fontsize=8,
            color=CINZA_TEXTO, transform=ax.get_yaxis_transform())
    ax.set_xlabel("Municípios com carta")
    cabecalho(fig, "Municípios com carta, por UF", f"{len(municipios)} municípios em {len(n)} UFs.")
    rodape(fig)
    salvar(fig, [saida])


def processos(municipios: pd.DataFrame, saida: Path) -> None:
    linhas = []
    for p in NOME_PROCESSO:
        esq = municipios[f"{p}_esquema"].dropna()
        linhas.append({"processo": NOME_PROCESSO[p], "ordinal": int(esq.str.contains("ordinal").sum()),
                       "binario": int((esq.str.contains("binario") & ~esq.str.contains("ordinal")).sum())})
    d = pd.DataFrame(linhas)
    largura, altura = 9, 4.6
    fig = plt.figure(figsize=(largura, altura))
    ax = fig.add_axes([0.3, FOOT / altura + 0.12, 0.62, 1 - (HEAD + FOOT) / altura - 0.14])
    y = list(range(len(d)))[::-1]
    esquerda = [0] * len(d)
    for esq, (rotulo, cor) in ESQUEMAS.items():
        ax.barh(y, d[esq], left=esquerda, color=cor, height=0.62, edgecolor="white", linewidth=2, label=rotulo)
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
    largura, altura = 9, 4.6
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
    panorama_nacional(muns, ufs, municipios, [cfg.saida / "previa.jpg", DOCS_IMG / "panorama_nacional.png"])
    exemplo_blumenau(cfg.saida, muns, [DOCS_IMG / "exemplo_blumenau.png"])
    municipios_por_uf(municipios, muns, DOCS_IMG / "municipios_por_uf.png")
    processos(municipios, DOCS_IMG / "processos.png")
    cartas_por_ano(municipios, DOCS_IMG / "cartas_por_ano.png")
    print(f"  figuras em {DOCS_IMG} e previa.jpg em {cfg.saida}")
