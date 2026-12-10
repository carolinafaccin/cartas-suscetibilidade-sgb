"""README figures and the Zenodo preview image.

national_overview   municipalities with a map in Brazil and coverage by major region (also previa.jpg)
southeast_south     close-up of the Southeast and South, where coverage is almost continuous
encantado_example   mass movement and flood classes in the map of Encantado-RS (Taquari Valley)
processes           municipalities by process, splitting ordinal and binary classes
maps_by_year        maps by year of publication in RIGEO

The first three are 4:5 (2160 x 2700 px), LinkedIn's image format. Style and fonts in style.py.
"""
import warnings
from pathlib import Path

import geopandas as gpd
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import Rectangle

from src.collect.catalog import read_items
from src.config import DOCS_IMG, Config
from src.figures.style import (ACCENT, BACKGROUND, CATEGORIES, FLOOD, FOOT, HEAD, INK, LAND, LAND_BR, MASS, MUTED,
                               POST, box, footer, header, legend, save, scalebar, setup, text, text_color)
from src.harmonize.harmonize import parquet_name
from src.municipalities import read_boundaries

EXAMPLE = ("4306809", "RS", "Encantado")
CLASS_NAME = {"alta": "High", "media": "Medium", "baixa": "Low"}
REGIONS = {"1": "North", "2": "Northeast", "3": "Southeast", "4": "South", "5": "Center-West"}
PROCESS_NAME = {"inundacao": "Flood", "enxurrada": "Flash flood", "movimento_massa": "Mass movement",
                "corrida_massa": "Debris flow", "bacias_corrida_enxurrada": "Basins (debris flow\nand flash flood)"}
SCHEMES = {"ordinal": ("High, medium and low", CATEGORIES[0]), "binario": ("Susceptible only", CATEGORIES[1])}


def _year(date: pd.Series) -> pd.Series:
    return pd.to_numeric(date.str[:4], errors="coerce")


def _n_portal(cfg: Config) -> int:
    """Municipalities listed on the SGB portal (one row can hold more than one, as in coverage)."""
    return sum(max(1, len(cd.split("|"))) if cd else 1 for cd in read_items(cfg)["cd_mun"])


# ── Figures ───────────────────────────────────────────────────────────────────

def national_overview(muns, states, with_map, n_portal: int, paths: list[Path]) -> None:
    fig = plt.figure(figsize=POST)
    header(fig, "Brazilian municipalities with\nsusceptibility maps",
           "SGB mass movement and flood susceptibility maps, now in\none harmonized, open national dataset.",
           y_sub=1.17)
    ax = fig.add_axes([0.0, 0.41, 0.70, 0.40])
    states.plot(ax=ax, color=LAND_BR, linewidth=0)
    with_map.plot(ax=ax, color=ACCENT, linewidth=0)
    states.boundary.plot(ax=ax, color=BACKGROUND, linewidth=0.4)
    ax.set_aspect("equal")
    ax.axis("off")
    for i, (v, label) in enumerate([(n_portal, "municipalities with a\nmap on the SGB portal"),
                                    (len(with_map), "municipalities with\nharmonized data"),
                                    (with_map["sigla_uf"].nunique(), "states")]):
        y = 0.74 - i * 0.12
        text(fig, 0.72, y, str(v), 24, ACCENT if i == 1 else INK, "semibold")
        text(fig, 0.72, y - 0.012, label, 9, MUTED, va="top", linespacing=1.4)
    # coverage by major region: municipalities with a map over the region's total
    tot = muns["cd_mun"].str[0].map(REGIONS).value_counts()
    n = with_map["cd_mun"].str[0].map(REGIONS).value_counts()
    pct = (100 * n / tot).sort_values(ascending=False)
    text(fig, 0.06, 0.37, "Municipalities with a map, % of the region's total", 10, weight="semibold")
    for i, (reg, v) in enumerate(pct.items()):
        y = 0.325 - i * 0.046
        text(fig, 0.06, y, reg, 9.5, MUTED, va="center")
        box(fig, 0.25, y - 0.012, 0.52, 0.024, LAND_BR)
        box(fig, 0.25, y - 0.012, 0.52 * v / 100, 0.024, ACCENT)
        text(fig, 0.79, y, f"{v:.0f}%", 9.5, weight="semibold", va="center")
        text(fig, 0.86, y, f"{n[reg]}/{tot[reg]}", 8, MUTED, va="center")
    footer(fig)
    save(fig, paths, dpi=270)


def southeast_south(muns, states, with_map, path: Path) -> None:
    ext = (4.95e6, 6.62e6, 6.40e6, 8.05e6)  # x0, y0, x1, y1 in EPSG:5880, from northern SC to southern ES
    sel = with_map.cx[ext[0]:ext[2], ext[1]:ext[3]]
    fig = plt.figure(figsize=POST)
    header(fig, "SGB susceptibility maps", f"Harmonized maps for {len(with_map)} Brazilian municipalities.")
    ax = fig.add_axes([0.02, 0.118, 0.96, 0.757])
    muns.cx[ext[0]:ext[2], ext[1]:ext[3]].plot(ax=ax, color=LAND_BR, edgecolor=BACKGROUND, linewidth=0.15)
    sel.plot(ax=ax, color=ACCENT, edgecolor=BACKGROUND, linewidth=0.15)
    states.boundary.plot(ax=ax, color=INK, linewidth=0.5, alpha=0.5)
    ax.set_xlim(ext[0], ext[2])
    ax.set_ylim(ext[1], ext[3])
    ax.set_aspect("equal")
    ax.axis("off")
    labels = {"SP": (5.45e6, 7.55e6), "MG": (5.95e6, 7.92e6), "RJ": (6.22e6, 7.62e6), "ES": (6.33e6, 7.98e6),
              "PR": (5.15e6, 7.25e6), "SC": (5.2e6, 6.86e6)}
    for uf, (x, y) in labels.items():
        ax.text(x, y, uf, fontsize=11, fontweight="semibold", ha="center", va="center",
                path_effects=[pe.withStroke(linewidth=3, foreground=BACKGROUND)])
    scalebar(ax, 100, 5.72e6, 6.68e6)
    # Brazil in miniature, with the close-up extent
    ins = fig.add_axes([0.68, 0.14, 0.28, 0.25])
    states.plot(ax=ins, color=LAND_BR, linewidth=0)
    with_map.plot(ax=ins, color=ACCENT, linewidth=0)
    states.boundary.plot(ax=ins, color=BACKGROUND, linewidth=0.3)
    ins.add_patch(Rectangle((ext[0], ext[1]), ext[2] - ext[0], ext[3] - ext[1], fill=False,
                            edgecolor=INK, linewidth=0.9))
    ins.set_aspect("equal")
    ins.axis("off")
    text(fig, 0.06, 0.092, f"In this view: {len(sel)} of the {len(with_map)} municipalities with a map", 9, MUTED)
    footer(fig)
    save(fig, [path], dpi=270)


def encantado_example(output_dir: Path, muns, states, municipalities: pd.DataFrame, path: Path) -> None:
    cd, uf, name = EXAMPLE
    m = muns.to_crs(31982)
    target = m[m["cd_mun"] == cd]
    x0, y0, x1, y1 = target.total_bounds
    pad = 0.06 * max(x1 - x0, y1 - y0)
    neighbors = m.cx[x0 - 3 * pad:x1 + 3 * pad, y0 - 3 * pad:y1 + 3 * pad]
    year = int(_year(municipalities.loc[municipalities["cd_mun"] == cd, "data_massa"]).iloc[0])
    W, H = POST
    fig = plt.figure(figsize=POST)
    header(fig, f"{name} ({uf}), in the Taquari Valley",
           f"SGB susceptibility map ({year}), from the harmonized dataset.\n"
           "The municipality was hit by the 2023 and 2024 floods.")
    # two maps side by side (the municipality is taller than wide), centered between header and footer
    hf = 0.47 * W * (y1 - y0 + 2 * pad) / (x1 - x0 + 2 * pad) / H
    block = hf + 0.15  # maps, legend and numbers
    top = min(0.82, 0.10 + (0.72 - block) / 2 + block)
    area = target.area.iloc[0]
    high = []
    for (theme, process, title, colors, label), x in zip(
            [("massa", "movimento_massa", "Mass movement", MASS, "mass movement"),
             ("inundacao", "inundacao", "Flood", FLOOD, "flooding")], [0.02, 0.51]):
        ax = fig.add_axes([x, top - hf, 0.47, hf])
        g = gpd.read_parquet(output_dir / parquet_name(theme, uf), filters=[("cd_mun", "==", cd)]).to_crs(31982)
        g = g[(g["processo"] == process) & g["classe"].isin(colors)]
        high_area = g[g["classe"] == "alta"].union_all().intersection(target.geometry.iloc[0]).area
        high.append((100 * high_area / area, label, colors["alta"]))
        neighbors.plot(ax=ax, color=BACKGROUND, edgecolor=LAND_BR, linewidth=0.6)
        target.plot(ax=ax, color=LAND, linewidth=0)
        for cls in ["baixa", "media", "alta"]:  # high on top
            g[g["classe"] == cls].plot(ax=ax, color=colors[cls], linewidth=0)
        target.boundary.plot(ax=ax, color=INK, linewidth=0.8)
        ax.set_xlim(x0 - pad, x1 + pad)
        ax.set_ylim(y0 - pad, y1 + pad)
        ax.set_aspect("equal")
        ax.axis("off")
        ax.text(0.0, 1.01, title, transform=ax.transAxes, fontsize=11.5, fontweight="semibold", va="bottom")
        for k, cls in enumerate(["alta", "media", "baixa"]):
            lx, ly = x + 0.02 + k * 0.12, top - hf - 0.022
            box(fig, lx, ly - 0.006, 0.025, 0.012, colors[cls])
            text(fig, lx + 0.032, ly, CLASS_NAME[cls], 8.5, MUTED, va="center")
    scalebar(ax, 2, x1 - 2000, y0 - pad * 0.6)
    # share of the municipality's area with high susceptibility
    base = top - hf - 0.08
    for k, (v, label, color) in enumerate(high):
        x = 0.06 + k * 0.47
        box(fig, x, base - 0.002, 0.012, 0.03, color)
        text(fig, x + 0.025, base - 0.002, f"{v:.0f}%", 24, weight="semibold", va="bottom")
        text(fig, x, base - 0.015, f"of the area with high\nsusceptibility to {label}", 9, MUTED, va="top",
             linespacing=1.4)
    # location in the state
    loc = fig.add_axes([0.80, 0.84, 0.15, 0.12])
    states[states["sigla_uf"] == uf].plot(ax=loc, color=LAND_BR, linewidth=0)
    pt = muns[muns["cd_mun"] == cd].representative_point().iloc[0]
    loc.scatter([pt.x], [pt.y], s=14, color=ACCENT, linewidth=0)
    loc.scatter([pt.x], [pt.y], s=90, facecolor="none", edgecolor=ACCENT, linewidth=1.2)
    loc.set_aspect("equal")
    loc.axis("off")
    loc.text(0.5, -0.05, uf, transform=loc.transAxes, ha="center", va="top", fontsize=8.5, color=MUTED)
    footer(fig)
    save(fig, [path], dpi=270)


def processes(municipalities: pd.DataFrame, path: Path) -> None:
    rows = []
    for p in PROCESS_NAME:
        sch = municipalities[f"{p}_esquema"].dropna()
        rows.append({"process": PROCESS_NAME[p], "ordinal": int(sch.str.contains("ordinal").sum()),
                     "binario": int((sch.str.contains("binario") & ~sch.str.contains("ordinal")).sum())})
    d = pd.DataFrame(rows)
    width, height = 9, 4.8
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([0.3, FOOT / height + 0.12, 0.62, 1 - (HEAD + FOOT) / height - 0.14])
    y = list(range(len(d)))[::-1]
    left = [0] * len(d)
    for sch, (label, color) in SCHEMES.items():
        ax.barh(y, d[sch], left=left, color=color, height=0.62, edgecolor=BACKGROUND, linewidth=2, label=label)
        for yi, l, v in zip(y, left, d[sch]):
            if v >= 40:
                ax.text(l + v / 2, yi, str(v), va="center", ha="center", fontsize=8, color=text_color(color))
        left = [a + b for a, b in zip(left, d[sch])]
    ax.set_yticks(y, d["process"])
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="y", visible=False)
    ax.spines["left"].set_visible(False)
    ax.set_xlabel("Municipalities")
    legend(ax, ax.get_legend_handles_labels()[0], "Map classes", loc="lower right")
    header(fig, "Municipalities by mapped process",
           "Flash floods and debris flows are mapped only as susceptible areas, with no grading.")
    footer(fig)
    save(fig, [path])


def maps_by_year(municipalities: pd.DataFrame, path: Path) -> None:
    dates = pd.concat([municipalities[["handle_massa", "data_massa"]].set_axis(["h", "d"], axis=1),
                       municipalities[["handle_inundacao", "data_inundacao"]].set_axis(["h", "d"], axis=1)])
    n = _year(dates.dropna().drop_duplicates("h")["d"]).value_counts().sort_index()
    n = n.reindex(range(int(n.index.min()), int(n.index.max()) + 1), fill_value=0)
    width, height = 9, 4.8
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes([0.08, FOOT / height + 0.12, 0.88, 1 - (HEAD + FOOT) / height - 0.14])
    ax.bar(n.index, n.values, color=ACCENT, width=0.66, linewidth=0)
    for x, v in n.items():
        if v:
            ax.text(x, v, str(v), ha="center", va="bottom", fontsize=7.5, color=MUTED)
    ax.set_xticks(list(n.index)[::2])
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Maps")
    header(fig, "Maps by year of publication in RIGEO", f"{int(n.sum())} maps with polygons.")
    footer(fig)
    save(fig, [path])


def figures(cfg: Config) -> None:
    setup()
    municipalities = pd.read_csv(cfg.output / "municipios.csv", dtype=str)
    muns = read_boundaries(cfg.boundaries).to_crs(5880)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        states = muns.dissolve("sigla_uf").reset_index()
    states["geometry"] = states.geometry.simplify(1500)
    simple = muns.assign(geometry=muns.geometry.simplify(400))
    with_map = simple[simple["cd_mun"].isin(municipalities["cd_mun"])]
    national_overview(muns, states, with_map, _n_portal(cfg),
                      [cfg.output / "previa.jpg", DOCS_IMG / "national_overview.png"])
    southeast_south(simple, states, with_map, DOCS_IMG / "southeast_south.png")
    encantado_example(cfg.output, muns, states, municipalities, DOCS_IMG / "encantado_example.png")
    processes(municipalities, DOCS_IMG / "processes.png")
    maps_by_year(municipalities, DOCS_IMG / "maps_by_year.png")
    print(f"  figures in {DOCS_IMG} and previa.jpg in {cfg.output}")
