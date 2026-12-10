"""Figure style: colors, fonts and the helpers shared by the figures.

Text in Source Code Pro (SIL Open Font License), installed on the system; without it, the figures
fall back to DejaVu Sans Mono, which ships with matplotlib. No font files are kept in the repository.
"""
from pathlib import Path

import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Rectangle

INK, MUTED, AXIS, GRID = "#2B2A26", "#6B675E", "#DAD2CC", "#E7E1DA"
BACKGROUND = "#FBF8F4"                                  # background of all figures
LAND_BR = "#E8E1D8"                                     # municipalities and states with no map
LAND = "#F1ECE5"                                        # background of a single-municipality map
ACCENT = "#D94701"                                      # single series
CATEGORIES = ["#5E8A3F", "#8C2F0C"]                     # two unordered categories
# Ordinal ramps, one hue per theme, keyed by the class values in the data (baixa = low, media = medium, alta = high)
MASS = {"baixa": "#E28A5C", "media": "#C2410C", "alta": "#6B1E04"}
FLOOD = {"baixa": "#6FA3E3", "media": "#2A6FC9", "alta": "#0D3F7A"}
# Palettes checked with a color-vision-deficiency and contrast validator (ramps: monotonic
# lightness, visible steps and the lightest step at 2:1 against the background; categories:
# separation under deuteranopia and tritanopia).

SOURCE = "Source: SGB/CPRM municipal susceptibility maps (RIGEO). Boundaries: IBGE 2024."
DOI = "Data: doi.org/10.5281/zenodo.23417168"
REPO = "Code: github.com/carolinafaccin/sgb-susceptibility-br"
HEAD, FOOT = 1.35, 0.75  # inches reserved for the header and the footer
POST = (8, 10)           # 4:5, saved at 270 dpi


def _register(family: str) -> str | None:
    """Register `family` from the fonts installed on the system and return it, or None if it is not there."""
    if family in {f.name for f in font_manager.fontManager.ttflist}:
        return family
    key = family.replace(" ", "").lower()
    for f in font_manager.findSystemFonts():
        if Path(f).name.replace(" ", "").lower().startswith(key):
            try:
                font_manager.fontManager.addfont(f)
            except Exception:  # noqa: BLE001
                pass
    return family if family in {f.name for f in font_manager.fontManager.ttflist} else None


def setup() -> None:
    mpl.rcParams.update({
        "font.family": _register("Source Code Pro") or "DejaVu Sans Mono", "font.size": 9.5, "text.color": INK,
        "axes.edgecolor": AXIS, "axes.labelcolor": MUTED,
        "axes.spines.top": False, "axes.spines.right": False,
        "xtick.color": MUTED, "ytick.color": MUTED,
        "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "figure.facecolor": BACKGROUND, "axes.facecolor": BACKGROUND, "savefig.facecolor": BACKGROUND,
        "legend.frameon": False,
    })


def text(fig, x, y, s, size=9.5, color=INK, weight="regular", **kw):
    return fig.text(x, y, s, fontsize=size, color=color, fontweight=weight, **kw)


def header(fig, title: str, subtitle: str, y_sub: float = 0.88) -> None:
    """Title and subtitle at a fixed distance (in inches) from the top."""
    h = fig.get_figheight()
    text(fig, 0.06, 1 - 0.5 / h, title, 17, weight="semibold", va="top", linespacing=1.15)
    text(fig, 0.06, 1 - y_sub / h, subtitle, 10, MUTED, va="top", linespacing=1.45)


def footer(fig) -> None:
    h = fig.get_figheight()
    for i, s in enumerate([REPO, DOI, SOURCE]):
        text(fig, 0.06, (0.22 + i * 0.2) / h, s, 7.5, MUTED)


def legend(target, handles, title=None, **kw):
    opts = dict(fontsize=8.5, title_fontsize=9, handlelength=1.2, alignment="left", labelspacing=0.6)
    leg = target.legend(handles=handles, title=title, **{**opts, **kw})
    if title:
        leg.get_title().set_fontweight("semibold")
    return leg


def scalebar(ax, km, x, y):
    """Scale bar in km, with (x, y) in the projected CRS of the map (meters)."""
    dy = ax.get_ylim()[1] - ax.get_ylim()[0]
    ax.plot([x, x + km * 1000], [y, y], color=INK, lw=2.2, solid_capstyle="butt")
    for xx in (x, x + km * 1000):
        ax.plot([xx, xx], [y, y + dy * 0.008], color=INK, lw=1.2)
    ax.text(x + km * 500, y + dy * 0.014, f"{km:g} km", ha="center", va="bottom", fontsize=8.5,
            path_effects=[pe.withStroke(linewidth=3, foreground=BACKGROUND)])


def box(fig, x, y, w, h, color):
    fig.add_artist(Rectangle((x, y), w, h, color=color, transform=fig.transFigure))


def text_color(background) -> str:
    r, g, b = mpl.colors.to_rgb(background)
    return "white" if 0.2126 * r ** 2.2 + 0.7152 * g ** 2.2 + 0.0722 * b ** 2.2 < 0.3 else INK


def save(fig, paths: list[Path], dpi: int = 180) -> None:
    for s in paths:
        s.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(s, dpi=120 if s.suffix == ".jpg" else dpi)
    plt.close(fig)
