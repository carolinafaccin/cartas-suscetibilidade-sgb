"""Dicionário de dados dos arquivos publicados no Zenodo (gravado como dicionario.csv)."""

PROCESSOS = ["inundacao", "enxurrada", "movimento_massa", "corrida_massa", "bacias_corrida_enxurrada"]
CLASSES = ["muito_alta", "alta", "media", "baixa", "muito_baixa", "suscetivel", "nao_suscetivel", "desconhecida"]

_PARQUET = [
    ("cd_mun", "texto", "Código IBGE do município (malha municipal 2024, 7 dígitos). Numa carta de mais de um município, o polígono vai para o município que contém o seu ponto interior"),
    ("nm_mun", "texto", "Nome do município (malha municipal IBGE 2024)"),
    ("sigla_uf", "texto", "Sigla da UF"),
    ("handle", "texto", "Identificador do item no RIGEO. Página da carta: https://rigeo.sgb.gov.br/handle/<handle>"),
    ("data_carta", "texto", "Data de publicação da carta no RIGEO (dc.date.issued), AAAA ou AAAA-MM"),
    ("tema", "texto", "inundacao (inundação e enxurrada) ou massa (movimento de massa, corrida de massa e bacias); o mesmo do nome do arquivo"),
    ("processo", "texto", "Processo, decidido pelo nome da camada na carta: " + ", ".join(PROCESSOS)),
    ("esquema", "texto", "Como a camada classifica: ordinal (alta, média, baixa), binario (suscetível ou não) ou sem_classe"),
    ("classe", "texto", "Classe normalizada: " + ", ".join(CLASSES)),
    ("classe_num", "inteiro", "5 muito alta, 4 alta, 3 média, 2 baixa, 1 muito baixa. Só para esquema ordinal; vazio nas classes binárias"),
    ("classe_orig", "texto", "Valor original da coluna de classe na carta"),
    ("processo_orig", "texto", "Valor original da coluna de processo na carta, quando existe"),
    ("arquivo_zip", "texto", "Zip do RIGEO de onde a camada foi lida"),
    ("camada", "texto", "Caminho da camada dentro do zip (shapefile, ou GeoPackage/geodatabase::camada)"),
    ("geometry", "geometria", "MultiPolygon em SIRGAS 2000 (EPSG:4674), geometria original da carta sem simplificação, 2D, corrigida com make_valid"),
]

_CARTAS = [
    ("handle", "texto", "Identificador do item no RIGEO (vazio quando o portal do SGB não tem link para o RIGEO)"),
    ("url_rigeo", "texto", "Página da carta no RIGEO, com PDF do mapa, SIG e metadados"),
    ("titulo", "texto", "Título da carta no RIGEO"),
    ("sigla_uf", "texto", "UF da carta"),
    ("cd_mun", "texto", "Código(s) IBGE do(s) município(s) da carta, separados por |"),
    ("nm_mun", "texto", "Nome(s) do(s) município(s) na malha IBGE 2024, separados por |"),
    ("nm_mun_portal", "texto", "Nome do município como aparece no portal do SGB"),
    ("data_carta", "texto", "Data de publicação no RIGEO (dc.date.issued)"),
    ("autores", "texto", "Autores da carta (dc.contributor.author)"),
    ("escala", "texto", "Escala do mapa, extraída de dc.format"),
    ("citacao", "texto", "Citação recomendada pelo SGB (dc.identifier.citation)"),
    ("licenca_rigeo", "texto", "Valor de dc.rights no RIGEO (open ou vazio)"),
    ("zips", "texto", "Zips do item lidos na harmonização, separados por |"),
    ("incluida", "texto", "sim se a carta tem polígonos nos arquivos de suscetibilidade, nao caso contrário"),
    ("temas", "texto", "Temas com polígonos desta carta (inundacao, massa)"),
    ("processos", "texto", "Processos com polígonos desta carta"),
    ("n_poligonos", "inteiro", "Polígonos desta carta nos arquivos de suscetibilidade"),
    ("motivo", "texto", "Para carta não incluída: por que ficou de fora"),
]

_MUNICIPIOS = [
    ("cd_mun", "texto", "Código IBGE do município"),
    ("nm_mun", "texto", "Nome do município"),
    ("sigla_uf", "texto", "Sigla da UF"),
    ("handle_inundacao", "texto", "Carta usada no tema inundação"),
    ("data_inundacao", "texto", "Data dessa carta"),
    ("handle_massa", "texto", "Carta usada no tema massa"),
    ("data_massa", "texto", "Data dessa carta"),
] + [c for p in PROCESSOS for c in [
    (f"{p}_esquema", "texto", f"Esquema de classes do processo {p} no município (vazio se a carta não mapeia o processo)"),
    (f"{p}_poligonos", "inteiro", f"Número de polígonos do processo {p}"),
]]

_RESUMO = [
    ("sigla_uf", "texto", "Sigla da UF"),
    ("tema", "texto", "inundacao ou massa"),
    ("processo", "texto", "Processo"),
    ("classe", "texto", "Classe normalizada"),
    ("municipios", "inteiro", "Municípios com ao menos um polígono nesta combinação"),
    ("poligonos", "inteiro", "Número de polígonos"),
]

_CAMADAS = [
    ("handle", "texto", "Item do RIGEO"),
    ("arquivo_zip", "texto", "Zip lido"),
    ("camada", "texto", "Caminho da camada dentro do zip; vazio na linha que registra o próprio zip"),
    ("tipo", "texto", "Tipo atribuído pelo nome da camada: inundacao, enxurrada, movimento_massa, corrida_massa ou bacias"),
    ("crs_orig", "texto", "Sistema de referência original da camada"),
    ("n", "inteiro", "Número de feições"),
    ("esquema", "texto", "Esquema de classes da camada"),
    ("situacao", "texto", "usada, duplicada de <camada>, descartada: <motivo>, excluida pelo nome, erro: <mensagem>, ou zip: md5 ok na linha que registra o zip"),
    ("classes", "texto", "Valores originais da coluna de classe, separados por |"),
    ("coluna_classe", "texto", "Nome da coluna de classe na camada original"),
]

_MALHA = [
    ("cd_mun", "texto", "Código IBGE do município (7 dígitos). Inclui as áreas operacionais Lagoa Mirim (4300001) e Lagoa dos Patos (4300002), no RS, que não são municípios"),
    ("nm_mun", "texto", "Nome do município"),
    ("cd_rgi", "texto", "Código da região geográfica imediata"),
    ("nm_rgi", "texto", "Nome da região geográfica imediata"),
    ("cd_rgint", "texto", "Código da região geográfica intermediária"),
    ("nm_rgint", "texto", "Nome da região geográfica intermediária"),
    ("cd_uf", "texto", "Código da UF"),
    ("nm_uf", "texto", "Nome da UF"),
    ("sigla_uf", "texto", "Sigla da UF"),
    ("cd_regia", "texto", "Código da grande região"),
    ("nm_regia", "texto", "Nome da grande região"),
    ("sigla_rg", "texto", "Sigla da grande região"),
    ("cd_concu", "texto", "Código da concentração urbana, quando o município faz parte de uma"),
    ("nm_concu", "texto", "Nome da concentração urbana"),
    ("area_km2", "decimal", "Área do município em km², calculada pelo IBGE"),
    ("geometry", "geometria", "MultiPolygon em SIRGAS 2000 (EPSG:4674), geometria original do IBGE (BR_Municipios_2024)"),
]

ARQUIVOS = {
    "suscetibilidade_<tema>_<UF>.parquet": _PARQUET,
    "cartas.csv": _CARTAS,
    "municipios.csv": _MUNICIPIOS,
    "resumo_por_uf.csv": _RESUMO,
    "camadas.csv": _CAMADAS,
    "malha_municipal_ibge_2024.parquet": _MALHA,
}

COLUNAS_PARQUET = [c for c, _, _ in _PARQUET]


def linhas() -> list[dict]:
    return [{"arquivo": arq, "coluna": c, "tipo": t, "descricao": d}
            for arq, cols in ARQUIVOS.items() for c, t, d in cols]
