"""IBGE 2024 municipal boundaries, and matching the municipality name of each map to its IBGE code."""
import difflib
import re
import warnings
from pathlib import Path

import geopandas as gpd

from .util import baixar_arquivo, norm

URL_MALHA = ("https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/"
             "municipio_2024/Brasil/BR_Municipios_2024.zip")
CRS = "EPSG:4674"


def garantir_malha(caminho: Path) -> None:
    if not caminho.exists():
        print(f"IBGE 2024 municipal boundaries -> {caminho}")
        baixar_arquivo(URL_MALHA, caminho)


def ler_malha(caminho: Path, com_geometria: bool = True, todas_colunas: bool = False) -> gpd.GeoDataFrame:
    """cd_mun, nm_mun, sigla_uf (or all IBGE columns) and geometry in EPSG:4674,
    from the GeoPackage or from IBGE's zip."""
    fonte = f"/vsizip/{caminho}" if caminho.suffix == ".zip" else str(caminho)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = gpd.read_file(fonte, ignore_geometry=not com_geometria)
    m = m.rename(columns={c: c.lower() for c in m.columns})  # IBGE's shapefile uses CD_MUN, NM_MUN...
    m["cd_mun"] = m["cd_mun"].astype(str)
    if not todas_colunas:
        m = m[["cd_mun", "nm_mun", "sigla_uf"] + (["geometry"] if com_geometria else [])]
    return m.to_crs(CRS) if com_geometria else m


class Municipios:
    """Matches name + state (UF) from the portal or the map title to the IBGE 2024 boundaries."""

    def __init__(self, malha: Path, com_geometria: bool = False):
        m = ler_malha(malha, com_geometria)
        self.df = m.set_index("cd_mun")
        self.por_uf: dict[str, dict[str, str]] = {}
        for cd, nm, uf in zip(m["cd_mun"], m["nm_mun"], m["sigla_uf"]):
            self.por_uf.setdefault(uf, {})[norm(nm)] = cd

    def casar(self, uf: str, nome: str) -> str | None:
        nomes = self.por_uf.get(uf, {})
        n = norm(nome)
        if not n:
            return None
        if n in nomes:
            return nomes[n]
        prefixo = [k for k in nomes if k.startswith(n + " ")]
        if len(prefixo) == 1:  # "Camocim" -> "Camocim de São Félix"
            return nomes[prefixo[0]]
        parecido = difflib.get_close_matches(n, nomes, n=1, cutoff=0.85)  # "Jacbobina", "Vázea Grande"
        return nomes[parecido[0]] if parecido else None

    def casar_lista(self, uf: str, texto: str) -> list[str]:
        """One name, or several separated by commas or ' e ' ("and"; "Corumbá e Ladário")."""
        cd = self.casar(uf, texto)
        if cd:
            return [cd]
        partes = [p for p in re.split(r",|\se\s", texto) if p.strip()]
        cds = [self.casar(uf, p) for p in partes] if len(partes) > 1 else []
        return cds if cds and all(cds) else []


RE_TITULO = re.compile(r"(?i:munic[íi]pios?)\s+d[eao]s?\s+(.+?)\s*[-–/(,]\s*([A-Z]{2})\b\)?\s*\.?$")


def municipios_da_carta(muns: Municipios, titulo: str, uf_portal: str, nm_portal: str) -> tuple[list[str], str]:
    """IBGE codes of the map: from the title of the RIGEO item and, failing that, from the name on the portal."""
    m = RE_TITULO.search(titulo.strip())
    if m:
        cds = muns.casar_lista(m.group(2), m.group(1))
        if cds:
            return cds, "titulo"
    cds = muns.casar_lista(uf_portal, nm_portal)
    return cds, ("portal" if cds else "")
