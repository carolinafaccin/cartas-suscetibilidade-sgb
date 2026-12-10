"""Data dictionary of the files published on Zenodo (written as dicionario.csv).

Column names, file names and the values inside the data are in Portuguese and stay that way, so
that the published files and the code that reads them keep working. The descriptions are in
English and give the meaning of each Portuguese value.
"""

PROCESSES = ["inundacao", "enxurrada", "movimento_massa", "corrida_massa", "bacias_corrida_enxurrada"]
CLASSES = ["muito_alta", "alta", "media", "baixa", "muito_baixa", "suscetivel", "nao_suscetivel", "desconhecida"]

_PROCESSES_EN = ("inundacao (flood), enxurrada (flash flood), movimento_massa (mass movement: landslides), "
                 "corrida_massa (debris flow), bacias_corrida_enxurrada (drainage basins susceptible to "
                 "debris flows and flash floods)")
_CLASSES_EN = ("muito_alta (very high), alta (high), media (medium), baixa (low), muito_baixa (very low), "
               "suscetivel (susceptible), nao_suscetivel (not susceptible), desconhecida (unknown: the original "
               "value could not be classified)")

_PARQUET = [
    ("cd_mun", "string", "IBGE municipality code (2024 municipal boundaries, 7 digits). In a map covering more than one municipality, each polygon goes to the municipality that contains its interior point"),
    ("nm_mun", "string", "Municipality name (IBGE 2024 municipal boundaries)"),
    ("sigla_uf", "string", "State (UF) abbreviation"),
    ("handle", "string", "Identifier of the map's item in RIGEO, the SGB repository. Map page: https://rigeo.sgb.gov.br/handle/<handle>"),
    ("data_carta", "string", "Publication date of the map in RIGEO (dc.date.issued), YYYY or YYYY-MM"),
    ("tema", "string", "Theme, the same as in the file name: inundacao (flood: flood and flash flood) or massa (mass movement: mass movement, debris flow and basins)"),
    ("processo", "string", "Process, set from the name of the layer in the map: " + _PROCESSES_EN),
    ("esquema", "string", "How the layer classifies susceptibility: ordinal (high, medium, low), binario (binary: susceptible or not) or sem_classe (no class)"),
    ("classe", "string", "Normalized susceptibility class: " + _CLASSES_EN),
    ("classe_num", "integer", "5 very high, 4 high, 3 medium, 2 low, 1 very low. Only for the ordinal scheme; empty for binary classes"),
    ("classe_orig", "string", "Original value of the class column in the map (in Portuguese)"),
    ("processo_orig", "string", "Original value of the process column in the map, when there is one"),
    ("arquivo_zip", "string", "RIGEO zip the layer was read from"),
    ("camada", "string", "Path of the layer inside the zip (shapefile, or GeoPackage/geodatabase::layer)"),
    ("geometry", "geometry", "MultiPolygon in SIRGAS 2000 (EPSG:4674): original geometry of the map, not simplified, 2D, repaired with make_valid"),
]

_MAPS = [
    ("handle", "string", "Identifier of the item in RIGEO (empty when the SGB portal has no link to RIGEO)"),
    ("url_rigeo", "string", "Page of the map in RIGEO, with the map PDF, the GIS files and metadata"),
    ("titulo", "string", "Title of the map in RIGEO (in Portuguese)"),
    ("sigla_uf", "string", "State (UF) of the map"),
    ("cd_mun", "string", "IBGE code(s) of the municipality(ies) of the map, separated by |"),
    ("nm_mun", "string", "Name(s) of the municipality(ies) in the IBGE 2024 boundaries, separated by |"),
    ("nm_mun_portal", "string", "Municipality name as it appears on the SGB portal"),
    ("data_carta", "string", "Publication date in RIGEO (dc.date.issued)"),
    ("autores", "string", "Authors of the map (dc.contributor.author)"),
    ("escala", "string", "Map scale, taken from dc.format"),
    ("citacao", "string", "Citation recommended by the SGB (dc.identifier.citation)"),
    ("licenca_rigeo", "string", "Value of dc.rights in RIGEO (open or empty)"),
    ("zips", "string", "Zips of the item read in the harmonization, separated by |"),
    ("incluida", "string", "sim (yes) if the map has polygons in the susceptibility files, nao (no) otherwise"),
    ("temas", "string", "Themes with polygons from this map (inundacao, massa)"),
    ("processos", "string", "Processes with polygons from this map"),
    ("n_poligonos", "integer", "Number of polygons from this map in the susceptibility files"),
    ("motivo", "string", "For a map not included: why it was left out (in Portuguese; the README of the code repository has the English text of each reason)"),
]

_MUNICIPALITIES = [
    ("cd_mun", "string", "IBGE municipality code"),
    ("nm_mun", "string", "Municipality name"),
    ("sigla_uf", "string", "State (UF) abbreviation"),
    ("handle_inundacao", "string", "Map used for the inundacao (flood) theme"),
    ("data_inundacao", "string", "Publication date of that map"),
    ("handle_massa", "string", "Map used for the massa (mass movement) theme"),
    ("data_massa", "string", "Publication date of that map"),
] + [c for p in PROCESSES for c in [
    (f"{p}_esquema", "string", f"Class scheme of the {p} process in the municipality: ordinal, binario (binary) or sem_classe (no class), several separated by |; empty if the map does not cover the process"),
    (f"{p}_poligonos", "integer", f"Number of polygons of the {p} process"),
]]

_SUMMARY = [
    ("sigla_uf", "string", "State (UF) abbreviation"),
    ("tema", "string", "Theme: inundacao (flood) or massa (mass movement)"),
    ("processo", "string", "Process (see the processo column of the susceptibility files)"),
    ("classe", "string", "Normalized class (see the classe column of the susceptibility files)"),
    ("municipios", "integer", "Municipalities with at least one polygon in this combination"),
    ("poligonos", "integer", "Number of polygons"),
]

_LAYERS = [
    ("handle", "string", "RIGEO item"),
    ("arquivo_zip", "string", "Zip read"),
    ("camada", "string", "Path of the layer inside the zip; empty in the row that logs the zip itself"),
    ("tipo", "string", "Type assigned from the layer name: inundacao (flood), enxurrada (flash flood), movimento_massa (mass movement), corrida_massa (debris flow) or bacias (basins)"),
    ("crs_orig", "string", "Original coordinate reference system of the layer ('sem crs, assumido <CRS>': no CRS in the source, <CRS> assumed)"),
    ("n", "integer", "Number of features"),
    ("esquema", "string", "Class scheme of the layer: ordinal, binario (binary), sem_classe (no class) or misto (mixed)"),
    ("situacao", "string", "What happened to the layer: usada (used); duplicada de <layer> (duplicate of another layer, left out); descartada: <reason> (discarded: vazia = empty, fora do município (crs errado?) = outside the municipality (wrong CRS?), geometria <type> = not polygons, sem geometria válida = no valid geometry); excluida pelo nome (excluded by its name); erro: <message> (error reading it); zip: md5 ok (in the row that logs the zip); carta sem camada de suscetibilidade (map with no susceptibility layer)"),
    ("classes", "string", "Original values of the class column, separated by |"),
    ("coluna_classe", "string", "Name of the class column in the original layer"),
]

_BOUNDARIES = [
    ("cd_mun", "string", "IBGE municipality code (7 digits). Includes the operational areas Lagoa Mirim (4300001) and Lagoa dos Patos (4300002), in RS, which are not municipalities"),
    ("nm_mun", "string", "Municipality name"),
    ("cd_rgi", "string", "Code of the immediate geographic region (região geográfica imediata)"),
    ("nm_rgi", "string", "Name of the immediate geographic region"),
    ("cd_rgint", "string", "Code of the intermediate geographic region (região geográfica intermediária)"),
    ("nm_rgint", "string", "Name of the intermediate geographic region"),
    ("cd_uf", "string", "State (UF) code"),
    ("nm_uf", "string", "State name"),
    ("sigla_uf", "string", "State (UF) abbreviation"),
    ("cd_regia", "string", "Code of the major region (grande região)"),
    ("nm_regia", "string", "Name of the major region (Norte, Nordeste, Sudeste, Sul, Centro-Oeste)"),
    ("sigla_rg", "string", "Abbreviation of the major region"),
    ("cd_concu", "string", "Code of the urban concentration (concentração urbana), when the municipality is part of one"),
    ("nm_concu", "string", "Name of the urban concentration"),
    ("area_km2", "decimal", "Area of the municipality in km², computed by IBGE"),
    ("geometry", "geometry", "MultiPolygon in SIRGAS 2000 (EPSG:4674), original IBGE geometry (BR_Municipios_2024)"),
]

FILES = {
    "suscetibilidade_<tema>_<UF>.parquet": _PARQUET,
    "cartas.csv": _MAPS,
    "municipios.csv": _MUNICIPALITIES,
    "resumo_por_uf.csv": _SUMMARY,
    "camadas.csv": _LAYERS,
    "malha_municipal_ibge_2024.parquet": _BOUNDARIES,
}

PARQUET_COLUMNS = [c for c, _, _ in _PARQUET]


def rows() -> list[dict]:
    return [{"arquivo": file, "coluna": c, "tipo": t, "descricao": d}
            for file, cols in FILES.items() for c, t, d in cols]
