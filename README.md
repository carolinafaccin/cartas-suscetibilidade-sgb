# cartas-suscetibilidade-sgb

**As cartas municipais de suscetibilidade a movimentos gravitacionais de massa e inundação do Serviço Geológico do Brasil (SGB/CPRM) numa base nacional única.** São 839 municípios de 27 UFs e 2,57 milhões de polígonos, em GeoParquet, com o código IBGE do município em todo polígono, classes normalizadas e geometria original. A base está aberta no [Zenodo](https://doi.org/10.5281/zenodo.XXXXXXX).

Este repositório tem o código completo: coleta do catálogo no portal do SGB e no RIGEO, download dos zips das cartas, harmonização, tabelas de apoio, conferência, figuras e tabela de cobertura.

![Mapa do Brasil com os 839 municípios com carta, em quatro tons de verde pelo período de publicação: até 2015 (290), 2016–2019 (252), 2020–2023 (171) e 2024–2026 (126), concentrados no Sudeste e em Santa Catarina](docs/img/panorama_nacional.png)

## O que tem na base

| Tema | Processo | Classes | Municípios |
|---|---|---|---:|
| Inundação | inundação | alta, média, baixa | 834 |
| | enxurrada | só suscetível | 500 |
| Massa | movimento de massa | alta, média, baixa | 839 |
| | corrida de massa | só suscetível | 304 |
| | bacias de corrida e enxurrada | alta, média, baixa (6 municípios só suscetível) | 192 |

Um arquivo por tema e UF (`suscetibilidade_inundacao_<UF>.parquet`, `suscetibilidade_massa_<UF>.parquet`) e cinco tabelas de apoio: `cartas.csv` (cada carta, com autores, escala e a citação recomendada pelo SGB), `municipios.csv`, `resumo_por_uf.csv`, `camadas.csv` (procedência de cada camada) e `dicionario.csv`. Cada carta tem autores próprios, e quem usa a carta de um município deve citá-la também. A descrição de cada coluna está em `dicionario.csv`, e a dos arquivos, na descrição do registro no Zenodo.

![Dois mapas de Blumenau-SC: movimento de massa, com classe alta na maior parte do município e baixa no centro, e inundação, com classe alta ao longo do rio Itajaí-Açu e afluentes](docs/img/exemplo_blumenau.png)

![Barras horizontais com o número de municípios por processo: inundação 834 e movimento de massa 839 com classes alta, média e baixa; enxurrada 500 e corrida de massa 304 só como área suscetível; bacias 186 com classes e 6 só suscetível](docs/img/processos.png)

### O que as cartas têm e não está na base

Esta versão tem só a suscetibilidade em polígono. Ficaram para uma próxima versão o inventário de feições (cicatrizes de deslizamento, feições erosivas, paredões rochosos, depósitos de encosta, campos de blocos, alagados), os padrões de relevo e os pontos de campo, que são levantamento do próprio SGB. Não vão entrar a enxurrada e a corrida desenhadas como linha (o polígono do mesmo processo já está na base), a variante `_UHT` da camada de movimento de massa, a geologia, os solos e a chuva recortados de mapas regionais, a base cartográfica e as áreas de risco.

## Cobertura

O portal do SGB lista 860 municípios com carta. 839 entraram na base, e os outros 21 ficaram de fora por problemas na fonte ou por estarem num formato de arquivo que não foi lido:

| Situação | Municípios | Quais |
|---|---:|---|
| Listados no portal do SGB | 860 | 859 linhas do portal, 854 cartas no RIGEO |
| **Incluídos na base** | **839** | 837 com os dois temas; só massa (a carta não tem camada de inundação): Porto Nacional (TO), Santa Tereza do Tocantins (TO) |
| **Não incluídos** | **21** | |
| O item do RIGEO não tem zip com o SIG | 4 | Boa Esperança (ES), Correia Pinto (SC), Curitibanos (SC), Marília (SP) |
| O item do RIGEO traz o zip de outro município | 4 | Gurupá (PA), Santana do Araguaia (PA), São José do Cerrito (SC), Itaoca (SP) |
| A suscetibilidade está em Personal Geodatabase (.mdb), formato não lido | 3 | Alto Alegre dos Parecis (RO), Cacoal (RO), Espigão D'Oeste (RO) |
| O RIGEO responde erro 500 ao baixar o zip do SIG | 3 | Canelinha (SC), Corupá (SC), Registro (SP) |
| O portal do SGB lista o município, mas sem link para o RIGEO | 3 | Boa Esperança (MG), Cáceres (MT), Tapiratiba (SP) |
| O item só tem base cartográfica e MDE, sem vetor de suscetibilidade | 2 | Marechal Floriano (ES), Santana de Parnaíba (SP) |
| O portal liga o município à carta de Caratinga | 1 | Chalé (MG) |
| O portal liga o município à carta de Morro da Fumaça | 1 | Balneário Rincão (SC) |

A tabela sai de `python pipeline.py diagnostico`. Catálogo do SGB consultado em 13 de outubro de 2026.

![Barras horizontais com os municípios com carta por UF: SP 217, SC 151, RJ 92 (100% dos municípios), ES 76 (97%), MG 75, e as demais UFs com menos de 40](docs/img/municipios_por_uf.png)

![Barras com o número de cartas por ano de publicação: uma em 2006, 80 em 2014, 208 em 2015 e entre 32 e 86 por ano de 2016 a 2026](docs/img/cartas_por_ano.png)

## Como funciona

```mermaid
flowchart LR
    A["Portal do SGB<br/>municípios com carta"] --> C[coletar]
    B["RIGEO (API DSpace)<br/>itens, autores, zips, MD5"] --> C
    C --> D[baixar] --> E[harmonizar] --> F[tabelas] --> G[validar]
    E --> H["GeoParquet por tema e UF<br/>camadas.csv"]
    F --> I["cartas.csv, municipios.csv,<br/>resumo_por_uf.csv, dicionario.csv"]
    F --> J[figuras]
```

1. **coletar**: lê no portal do SGB os municípios com carta e, na API do RIGEO, o item de cada carta (título, data, autores, citação, escala, zips e MD5). O código IBGE vem do título da carta ("município de X - UF") ou do nome no portal, casado com a malha municipal do IBGE de 2024 pelo nome sem acento, por prefixo único ou por semelhança (o portal tem erros como "Jacbobina").
2. **baixar**: baixa os zips com o SIG de cada carta e confere pelo MD5. O RIGEO entrega cerca de 150 KB/s por conexão e aceita 6 conexões: a coleta completa, cerca de 350 GB, leva dias.
3. **harmonizar**: abre shapefile, GeoPackage, geodatabase `.gdb` e `.rar` dentro do zip; classifica cada camada pelo nome em inundação, enxurrada, movimento de massa, corrida de massa ou bacias, com exclusões explícitas; normaliza a classe sem misturar os esquemas ordinal e binário; reprojeta para SIRGAS 2000 (EPSG:4674), reduz a 2D e corrige com `make_valid`, sem simplificar; descarta a camada repetida (mesmo número de feições e mesma área); numa carta de mais de um município, cada polígono vai para o município que contém o seu ponto interior; e fica a carta mais recente de cada município e tema.
4. **tabelas**: as tabelas de apoio, o dicionário e o `LEIAME.md`, que é a descrição do registro no Zenodo, tirada de `<saida_dir>/ZENODO.md`.
5. **validar**: confere colunas, CRS, coluna de bbox do GeoParquet 1.1, `cd_mun` em todo polígono, classes e processos válidos, e as colunas das tabelas contra o dicionário. Sai com erro se algo falhar.
6. **figuras** e **diagnostico**: as figuras deste README, a `previa.jpg` do Zenodo e a tabela de cobertura.

## Rodar

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp config/config.local.json.example config/config.local.json   # preencha as pastas
python pipeline.py coletar
python pipeline.py baixar
python pipeline.py harmonizar
python pipeline.py tabelas
python pipeline.py validar
python pipeline.py figuras
python pipeline.py diagnostico
```

`coletar`, `baixar` e `harmonizar` aceitam `--uf AC,ES` para rodar só algumas UFs; `harmonizar --refazer` processa de novo as cartas já lidas. O `.rar` de algumas cartas é aberto com `bsdtar`, que vem com o macOS e com a `libarchive` no Linux.

`config/config.local.json` (fora do git):

| Chave | Para quê |
|---|---|
| `dados_dir` | intermediários da harmonização (cerca de 13 GB numa rodada completa) e a fonte das figuras |
| `zips_dir` | os zips das cartas, em `<handle>/<nome original>`. Vazio: `<dados_dir>/zips` |
| `saida_dir` | os arquivos publicados no Zenodo (cerca de 14 GB) e o `ZENODO.md`, com os campos e a descrição do registro |
| `malha_municipal` | malha municipal do IBGE 2024, em GeoPackage ou no zip do IBGE. Vazio: o `coletar` baixa [BR_Municipios_2024.zip](https://geoftp.ibge.gov.br/organizacao_do_territorio/malhas_territoriais/malhas_municipais/municipio_2024/Brasil/BR_Municipios_2024.zip) para `<dados_dir>/ibge/` |

## Publicar no Zenodo

1. Rodar o pipeline e conferir que `validar` terminou sem falhas.
2. No Zenodo, **New upload** e **Reserve DOI**. Trocar o `XXXXXXX` de `<saida_dir>/ZENODO.md` e deste README pelo número reservado e rodar `python pipeline.py tabelas` de novo para atualizar o `LEIAME.md`.
3. Enviar os arquivos de `saida_dir`, menos o `ZENODO.md`, e preencher os campos com a tabela "Campos" dele.
4. Colar a descrição e publicar. Uma versão nova (cartas novas do SGB, camadas novas) entra como **New version** do mesmo registro.

## Estrutura

```
pipeline.py                 etapas, da coleta às figuras
src/suscetibilidade/
  config.py                 pastas a partir de config/config.local.json
  util.py                   texto, MD5, HTTP e download
  municipios.py             malha do IBGE e casamento do município da carta
  coletar.py                portal do SGB e itens do RIGEO
  baixar.py                 zips das cartas, conferidos pelo MD5
  harmonizar.py             leitura das camadas, classes, geometria e GeoParquet
  tabelas.py                cartas, municípios, resumo e LEIAME.md
  dicionario.py             dicionário de dados
  validar.py                conferência da saída
  diagnostico.py            tabela de cobertura
  figuras.py                figuras do README e previa.jpg
docs/
  itens_rigeo.csv           catálogo: uma linha por município do portal do SGB, com o item do RIGEO,
                            autores, citação, escala e os zips (nome, bytes, MD5, URL)
  selecao.csv               carta usada por município e tema, e as substituídas por uma mais recente
  manifesto_download.csv    URL, caminho, tamanho e data de download de cada zip
  img/                      figuras deste README
```

Os três CSV de `docs/` são o estado da última coleta (13 de outubro de 2026): `coletar`, `harmonizar` e `baixar` os reescrevem, e o histórico do git mostra o que mudou no catálogo do SGB entre uma rodada e outra.

## Créditos

Cartas de suscetibilidade: [Serviço Geológico do Brasil (SGB/CPRM)](https://www.sgb.gov.br/), uma por município, cada uma com os seus autores (`cartas.csv`). Malha municipal: [IBGE](https://www.ibge.gov.br/), 2024. As figuras usam a fonte [Source Code Pro](https://github.com/adobe-fonts/source-code-pro) (SIL Open Font License).

## Licença

Código: GNU General Public License v3.0, ver [LICENSE](LICENSE). Dados no Zenodo: CC BY 4.0, com citação do SGB e dos autores de cada carta.
