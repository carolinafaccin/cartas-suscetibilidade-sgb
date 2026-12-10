"""IBGE 2024 municipal boundaries, and matching the municipality name of each map to its IBGE code."""
import difflib
import re
import warnings
from pathlib import Path

import geopandas as gpd

from src.utils import download_file, norm

BOUNDARIES_URL = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/"
                  "municipio_2024/Brasil/BR_Municipios_2024.zip")
CRS = "EPSG:4674"


def ensure_boundaries(path: Path) -> None:
    if not path.exists():
        print(f"IBGE 2024 municipal boundaries -> {path}")
        download_file(BOUNDARIES_URL, path)


def read_boundaries(path: Path, with_geometry: bool = True, all_columns: bool = False) -> gpd.GeoDataFrame:
    """cd_mun, nm_mun, sigla_uf (or all IBGE columns) and geometry in EPSG:4674,
    from the GeoPackage or from IBGE's zip."""
    source = f"/vsizip/{path}" if path.suffix == ".zip" else str(path)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = gpd.read_file(source, ignore_geometry=not with_geometry)
    m = m.rename(columns={c: c.lower() for c in m.columns})  # IBGE's shapefile uses CD_MUN, NM_MUN...
    m["cd_mun"] = m["cd_mun"].astype(str)
    if not all_columns:
        m = m[["cd_mun", "nm_mun", "sigla_uf"] + (["geometry"] if with_geometry else [])]
    return m.to_crs(CRS) if with_geometry else m


class Municipalities:
    """Matches name + state (UF) from the portal or the map title to the IBGE 2024 boundaries."""

    def __init__(self, boundaries: Path, with_geometry: bool = False):
        m = read_boundaries(boundaries, with_geometry)
        self.df = m.set_index("cd_mun")
        self.by_state: dict[str, dict[str, str]] = {}
        for cd, nm, uf in zip(m["cd_mun"], m["nm_mun"], m["sigla_uf"]):
            self.by_state.setdefault(uf, {})[norm(nm)] = cd

    def match(self, uf: str, name: str) -> str | None:
        names = self.by_state.get(uf, {})
        n = norm(name)
        if not n:
            return None
        if n in names:
            return names[n]
        prefix = [k for k in names if k.startswith(n + " ")]
        if len(prefix) == 1:  # "Camocim" -> "Camocim de São Félix"
            return names[prefix[0]]
        close = difflib.get_close_matches(n, names, n=1, cutoff=0.85)  # "Jacbobina", "Vázea Grande"
        return names[close[0]] if close else None

    def match_list(self, uf: str, text: str) -> list[str]:
        """One name, or several separated by commas or ' e ' ("and"; "Corumbá e Ladário")."""
        cd = self.match(uf, text)
        if cd:
            return [cd]
        parts = [p for p in re.split(r",|\se\s", text) if p.strip()]
        cds = [self.match(uf, p) for p in parts] if len(parts) > 1 else []
        return cds if cds and all(cds) else []


# "Município de X - UF" ("município" = municipality), as in the RIGEO titles
RE_TITLE = re.compile(r"(?i:munic[íi]pios?)\s+d[eao]s?\s+(.+?)\s*[-–/(,]\s*([A-Z]{2})\b\)?\s*\.?$")


def map_municipalities(muns: Municipalities, title: str, portal_uf: str, portal_name: str) -> tuple[list[str], str]:
    """IBGE codes of the map: from the title of the RIGEO item and, failing that, from the name on the portal.
    The second value goes to the `municipio_por` column of the catalog ("titulo" or "portal")."""
    m = RE_TITLE.search(title.strip())
    if m:
        cds = muns.match_list(m.group(2), m.group(1))
        if cds:
            return cds, "titulo"
    cds = muns.match_list(portal_uf, portal_name)
    return cds, ("portal" if cds else "")
