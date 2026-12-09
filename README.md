# cartas-suscetibilidade-sgb

**The municipal landslide and flood susceptibility maps (*cartas de suscetibilidade a movimentos gravitacionais de massa e inundação*) of the Geological Survey of Brazil (SGB/CPRM) in a single, harmonized national dataset.** It covers 839 municipalities in all 27 states (UFs) and 2.57 million polygons, in GeoParquet, with the IBGE municipality code in every polygon, normalized classes and the original geometry. The dataset is open on [Zenodo](https://doi.org/10.5281/zenodo.23417168).

This repository has the full code: collecting the catalog from the SGB portal and from RIGEO (the SGB's institutional repository), downloading the map zips, harmonization, supporting tables, validation, figures and the coverage table.

**Last collection**: 2026-10-13

![Map of Brazil with the 839 municipalities with harmonized data in orange, next to the numbers 860 municipalities with a map on the SGB portal, 839 in the dataset and 27 states, and bars with the share of municipalities with a map in each major region: Southeast 28%, South 16%, North 13%, Northeast 6% and Center-West 4%](docs/img/panorama_nacional.png)

## Data in the dataset

| Theme | Process | Classes | Municipalities |
|---|---|---|---:|
| Flood (`inundacao`) | flood (`inundacao`) | high, medium, low | 834 |
| | flash flood (`enxurrada`) | susceptible only | 500 |
| Mass movement (`massa`) | mass movement, i.e. landslides (`movimento_massa`) | high, medium, low | 839 |
| | debris flow (`corrida_massa`) | susceptible only | 304 |
| | debris flow and flash flood basins (`bacias_corrida_enxurrada`) | high, medium, low (6 municipalities susceptible only) | 192 |

One file per theme and state (`suscetibilidade_inundacao_<UF>.parquet`, `suscetibilidade_massa_<UF>.parquet`) and five supporting tables: `cartas.csv` (each map, with its authors, scale and the citation recommended by the SGB), `municipios.csv`, `resumo_por_uf.csv`, `camadas.csv` (provenance of each layer) and `dicionario.csv` (data dictionary). The 2024 IBGE municipal boundaries used for the municipality codes come along (`malha_municipal_ibge_2024.parquet`). Each map has its own authors, and anyone using the map of a municipality should cite it too. Each column is described in `dicionario.csv`, and each file in the description of the Zenodo record.

![Two maps of Encantado-RS, in the Taquari Valley: mass movement, with high and medium classes on the slopes of almost the whole municipality (28% of the area in the high class), and flood, with the high class along the Taquari River and its tributaries (8% of the area)](docs/img/exemplo_encantado.png)

![Horizontal bars with the number of municipalities by process: flood 834 and mass movement 839 with high, medium and low classes; flash flood 500 and debris flow 304 only as susceptible areas; basins 186 with classes and 6 susceptible only](docs/img/processos.png)

### Portuguese names in the data

File names, column names and the values inside the data are in Portuguese, as in the SGB maps, and stay that way so that the published files and the code that reads them keep working. `dicionario.csv` (and `src/suscetibilidade/dicionario.py`) describes every column in English. The values used most:

| Column | Value | Meaning |
|---|---|---|
| `tema` | `inundacao`, `massa` | flood, mass movement |
| `processo` | `inundacao`, `enxurrada`, `movimento_massa`, `corrida_massa`, `bacias_corrida_enxurrada` | flood, flash flood, mass movement (landslides), debris flow, drainage basins susceptible to debris flows and flash floods |
| `esquema` | `ordinal`, `binario`, `sem_classe` | high/medium/low classes, susceptible or not, no class |
| `classe` | `muito_alta`, `alta`, `media`, `baixa`, `muito_baixa` | very high, high, medium, low, very low (`classe_num` 5 to 1) |
| `classe` | `suscetivel`, `nao_suscetivel`, `desconhecida` | susceptible, not susceptible, unknown |
| `incluida` (`cartas.csv`) | `sim`, `nao` | yes, no |

Other terms: *carta* is a map sheet (one per municipality), *município* a municipality, *UF* a state, *malha municipal* the municipal boundaries.

### Data in the maps that is not in the dataset

This version only has the susceptibility polygons. The harmonized dataset does not include the feature inventory (such as landslide scars, erosion features, rock walls, slope deposits, boulder fields, wetlands), the relief patterns and the field points, which are the SGB's own survey data. Also left out are flash floods and debris flows drawn as lines (the polygon of the same process is already in the dataset), the `_UHT` variant of the mass movement layer, the geology, soils and rainfall clipped from regional maps, the base map and the risk areas.

## Coverage

The SGB portal lists 860 municipalities with a map. Of these, 839 made it into the dataset, and the other 21 were left out because of problems in the source or because they are in a file format that was not read:

| Status | N | Details |
|---|---:|---|
| Listed on the SGB portal | 860 | 859 portal rows, 854 maps in RIGEO |
| **Included in the dataset** | **839** | 837 with both themes; mass movement only (the map has no flood layer): Porto Nacional (TO), Santa Tereza do Tocantins (TO) |
| **Not included** | **21** | |
| The RIGEO item has no zip with the GIS | 4 | Boa Esperança (ES), Correia Pinto (SC), Curitibanos (SC), Marília (SP) |
| The RIGEO item holds the zip of another municipality | 4 | Gurupá (PA), Santana do Araguaia (PA), São José do Cerrito (SC), Itaoca (SP) |
| RIGEO returns error 500 when downloading the GIS zip | 3 | Canelinha (SC), Corupá (SC), Registro (SP) |
| Susceptibility is in a Personal Geodatabase (.mdb), a format not read | 3 | Alto Alegre dos Parecis (RO), Cacoal (RO), Espigão D'Oeste (RO) |
| The SGB portal lists the municipality, but with no link to RIGEO | 3 | Boa Esperança (MG), Cáceres (MT), Tapiratiba (SP) |
| The item only has the base map and DEM, no susceptibility vectors | 2 | Marechal Floriano (ES), Santana de Parnaíba (SP) |
| The SGB portal links the municipality to the map of Caratinga | 1 | Chalé (MG) |
| The SGB portal links the municipality to the map of Morro da Fumaça | 1 | Balneário Rincão (SC) |

The table comes from `python pipeline.py diagnostico`. In `cartas.csv`, the reason (`motivo`) of each map left out is in Portuguese; the table above has the English text. SGB catalog consulted on 13 October 2026.

![Map of the Southeast and South with the municipalities with a map in orange: 627 of the 839, in an almost continuous strip from the coast of Rio de Janeiro to that of Santa Catarina, with a miniature of Brazil showing the extent](docs/img/sudeste_sul.png)

![Bars with the number of maps by year of publication: one in 2006, 80 in 2014, 208 in 2015 and between 32 and 86 a year from 2016 to 2026](docs/img/cartas_por_ano.png)

## How it works

```mermaid
flowchart LR
    A["SGB portal<br/>municipalities with a map"] --> C[coletar]
    B["RIGEO (DSpace API)<br/>items, authors, zips, MD5"] --> C
    C --> D[baixar] --> E[harmonizar] --> F[tabelas] --> G[validar]
    E --> H["GeoParquet per theme and state<br/>camadas.csv"]
    F --> I["cartas.csv, municipios.csv,<br/>resumo_por_uf.csv, dicionario.csv"]
    F --> J[figuras]
```

The pipeline steps keep their Portuguese names (they are also the module names): `coletar` (collect), `baixar` (download), `harmonizar` (harmonize), `tabelas` (tables), `validar` (validate), `figuras` (figures) and `diagnostico` (diagnostics).

1. **coletar**: reads from the SGB portal the municipalities with a map and, from the RIGEO API, the item of each map (title, date, authors, citation, scale, zips and MD5). The IBGE code comes from the map title ("município de X - UF") or from the name on the portal, matched to the 2024 IBGE municipal boundaries by the name without accents, by a unique prefix or by similarity (the portal has typos such as "Jacbobina").
2. **baixar**: downloads the zips with the GIS of each map and checks them against their MD5. RIGEO serves about 150 KB/s per connection and accepts 6 connections: the full download, about 350 GB, takes days.
3. **harmonizar**: opens shapefiles, GeoPackages, `.gdb` geodatabases and `.rar` files inside the zip; classifies each layer by its name as flood, flash flood, mass movement, debris flow or basins, with explicit exclusions; normalizes the class without mixing the ordinal and binary schemes; reprojects to SIRGAS 2000 (EPSG:4674), drops Z values and repairs geometries with `make_valid`, without simplifying; drops repeated layers (same number of features and same area); in a map covering more than one municipality, each polygon goes to the municipality that contains its interior point; and keeps the most recent map of each municipality and theme.
4. **tabelas**: the supporting tables, the data dictionary and the municipal boundaries in GeoParquet.
5. **validar**: checks columns, CRS, the GeoParquet 1.1 bbox column, `cd_mun` in every polygon, valid classes and processes, and the columns of the tables against the data dictionary. Exits with an error if anything fails.
6. **figuras** and **diagnostico**: the figures in this README, the Zenodo `previa.jpg` and the coverage table.

## Running

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp config/config.local.json.example config/config.local.json   # fill in the folders
python pipeline.py coletar
python pipeline.py baixar
python pipeline.py harmonizar
python pipeline.py tabelas
python pipeline.py validar
python pipeline.py figuras
python pipeline.py diagnostico
```

`coletar`, `baixar` and `harmonizar` accept `--uf AC,ES` to run only some states; `harmonizar --refazer` processes again the maps already read. The `.rar` of some maps is opened with `bsdtar`, which ships with macOS and with `libarchive` on Linux.

`config/config.local.json` (outside git):

| Key | Purpose |
|---|---|
| `dados_dir` | intermediate files of the harmonization (about 13 GB in a full run) and the figure fonts |
| `zips_dir` | the map zips, in `<handle>/<original name>`. Empty: `<dados_dir>/zips` |
| `saida_dir` | the files published on Zenodo (about 14 GB) |
| `malha_municipal` | IBGE 2024 municipal boundaries, as a GeoPackage or IBGE's zip. Empty: `coletar` downloads [BR_Municipios_2024.zip](https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2024/Brasil/BR_Municipios_2024.zip) to `<dados_dir>/ibge/` |

## Structure

```
pipeline.py                 steps, from collection to figures
src/suscetibilidade/
  config.py                 folders from config/config.local.json
  util.py                   text, MD5, HTTP and downloads
  municipios.py             IBGE boundaries and matching each map to its municipality
  coletar.py                SGB portal and RIGEO items
  baixar.py                 map zips, checked against their MD5
  harmonizar.py             reading layers, classes, geometry and GeoParquet
  tabelas.py                maps, municipalities, summary and boundaries
  dicionario.py             data dictionary
  validar.py                output checks
  diagnostico.py            coverage table
  figuras.py                README figures and previa.jpg
docs/
  itens_rigeo.csv           catalog: one row per municipality on the SGB portal, with the RIGEO item,
                            authors, citation, scale and the zips (name, bytes, MD5, URL)
  selecao.csv               map used per municipality and theme, and those replaced by a more recent one
  manifesto_download.csv    URL, path, size and download date of each zip
  img/                      figures in this README
```

The three CSV files in `docs/` are the state of the last collection (13 October 2026): `coletar`, `harmonizar` and `baixar` rewrite them, and the git history shows what changed in the SGB catalog between runs. Their columns and values are in Portuguese, like the published data.

## Credits

Susceptibility maps: [Geological Survey of Brazil (Serviço Geológico do Brasil, SGB/CPRM)](https://www.sgb.gov.br/), one per municipality, each with its own authors (`cartas.csv`). Municipal boundaries: [IBGE](https://www.ibge.gov.br/), 2024. The figures use the [Source Code Pro](https://github.com/adobe-fonts/source-code-pro) font (SIL Open Font License).

## License

Code: GNU General Public License v3.0, see [LICENSE](LICENSE). Data on Zenodo: CC BY 4.0, with citation of the SGB and of the authors of each map.
