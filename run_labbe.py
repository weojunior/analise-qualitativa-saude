#!/usr/bin/env python3
"""Distância intertextual de Labbé entre os grupos (textos).

Agrega o corpus em uma tabela forma × grupo, somando as ocorrências de cada
forma ativa por grupo (``dtm_contagens.csv`` da preparação), e calcula a
distância de Labbé pelo port em Python do ``distance-labbe.R`` do IRaMuTeQ 0.8
alpha 7 (``labiialex_pipeline.labbe``), sem depender do R. Numa preparação
anterior ao ``dtm_contagens.csv``, soma o ``dtm.csv`` binário e avisa. Gera a
matriz de distâncias, um heatmap e um agrupamento hierárquico dos grupos por
proximidade lexical, o que complementa a análise de saturação (quais grupos se
parecem entre si).

Uso:
    python run_labbe.py --prepared OUT_DIR [--by grupo]
"""

from __future__ import annotations

import argparse
import csv
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.spatial.distance import squareform

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import figuras, manifesto  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ConfigError,
    LabbeError,
    PipelineError,
)
from labiialex_pipeline.figuras_classes import (  # noqa: E402
    abreviar_nomes, escrever_em_duas_linhas)
from labiialex_pipeline.labbe import MIN_TEXTOS, distancia_labbe  # noqa: E402
from labiialex_pipeline.matrix import NOME_DTM, NOME_DTM_CONTAGENS  # noqa: E402
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402
from labiialex_pipeline.variaveis import (  # noqa: E402
    contar_uces_sem_valor,
    uces_com_valor,
)

#: Código de saída quando a distância não pode ser calculada.
CODIGO_FALHA = 3

#: Arquivos que a etapa grava na labbe/, fora o manifesto dela. Os de uma rodada
#: anterior saem antes do cálculo, para o relatório não mostrar outra variável.
NOME_TABELA = "_labbe_table.csv"
NOME_DISTANCIA = "labbe_distance.csv"
NOME_HEATMAP = "labbe_heatmap.png"
NOME_DENDROGRAMA = "labbe_clusters.png"
SAIDAS = (NOME_TABELA, NOME_DISTANCIA, NOME_HEATMAP, NOME_DENDROGRAMA)
#: Manifesto da etapa. O antigo sai com as saídas que ele descreve, e o novo só
#: é gravado com código 0.
NOME_MANIFESTO = "manifesto_labbe.json"

#: Mapa de calor, em polegadas: lado da célula, largura média da letra dos nomes,
#: espaço da escala de cor e da nota, e o menor tamanho. O maior é a página.
CELULA = 0.5
LARGURA_DA_LETRA = 0.065
ESPACO_DA_ESCALA = 0.9
ESPACO_DA_NOTA = 0.35
LARGURA_MINIMA = 4.2
ALTURA_MINIMA = 2.8
#: Soma de letras acima da qual os nomes das colunas saem inclinados.
LETRAS_NA_LINHA = 60
#: Agrupamento, em polegadas: altura de cada grupo e espaço do eixo e da nota.
ALTURA_DO_GRUPO = 0.3
MARGEM_DO_EIXO = 0.95

#: Maior nome de variável na nota das figuras.
MAX_NOME_NA_NOTA = 60
#: Grupos com altura para um nome de duas linhas, no mapa de calor e na árvore.
MAX_CELULAS_EM_DUAS_LINHAS = 10
MAX_GRUPOS_EM_DUAS_LINHAS = 25
SENTIDO_DA_DISTANCIA = ("A distância vai de 0, uso igual das palavras, a 1, nenhuma "
                        "palavra em comum.")


class Juncao(NamedTuple):
    """Junção de dois ramos da árvore: a distância, cada ramo e o vão entre eles.

    ``cima`` e ``baixo`` são a altura do ramo na fila e a distância em que ele
    começa. ``vao`` é a altura em que nenhum outro ramo passa.
    """

    distancia: float
    cima: tuple[float, float]
    baixo: tuple[float, float]
    vao: float


#: Erro do ``--by`` com nome que não é variável do corpus.
MSG_VARIAVEL_AUSENTE = (
    "o --by pede '{pedida}', que o corpus não tem. Variáveis do corpus: "
    "{disponiveis}. Nada foi apagado."
)
#: Aviso das saídas antigas que esta rodada apagou e não gravou de novo.
MSG_SAIDAS_APAGADAS = (
    "a pasta labbe/ tinha saídas de uma rodada anterior que esta rodada não "
    "grava, e elas foram apagadas: {nomes}"
)

#: Aviso das UCEs sem valor na variável, como o da AFC. O manifesto recebe a
#: frase sem o nome da variável.
MSG_SEM_VALOR = (
    "{sem_valor} de {total} UCEs sem valor {onde} ficam fora da distância de Labbé."
)

#: Metadados das UCEs na pasta preparada.
NOME_META = "uce_meta.csv"

#: Colunas do uce_meta que a preparação grava e não são variáveis de grupo. O
#: nome exato, e não o prefixo n_, porque n_sessao é variável do pesquisador.
COLUNAS_NAO_VARIAVEIS = {"uce_id", "uci_id", "n_tokens", "n_active"}

#: Sem o --by, vale a variável com este nome, se existir. As que começam com o
#: prefixo só são escolhidas quando não há outra.
VARIAVEL_PADRAO = "grupo"
PREFIXO_POR_ULTIMO = "n_"

#: O texto mais curto precisa passar de 1.000 palavras ("la taille du plus
#: court doit dépasser 1 000 mots", Labbé e Labbé 2003, parágrafo 24,
#: https://doi.org/10.4000/corpus.31). Por isso 1.000 exatos já geram aviso.
MIN_PALAVRAS_POR_GRUPO = 1000

#: Maior razão aceita entre o maior e o menor tamanho ("une échelle des
#: dimensions supérieure à 1/10" é evitada, idem). Acima de 10, avisa.
MAX_RAZAO_ENTRE_TAMANHOS = 10

#: Coluna do ``uce_meta.csv`` com o número de palavras (tokens) de cada UCE.
COLUNA_PALAVRAS = "n_tokens"

#: Motivos de a tabela somar o ``dtm.csv``, gravados no manifesto.
MOTIVO_SEM_CONTAGENS = "sem_dtm_contagens"
MOTIVO_FORA_DE_SINCRONIA = "dtm_contagens_fora_de_sincronia"

#: Aviso de cada motivo de voltar ao ``dtm.csv``.
AVISOS_DA_MATRIZ = {
    MOTIVO_SEM_CONTAGENS: (
        f"a pasta preparada não tem o {NOME_DTM_CONTAGENS} (preparação anterior "
        f"a ele). A tabela forma x grupo soma o {NOME_DTM}, que conta UCEs com "
        "a forma, e o método de Labbé pede ocorrências. Rode o run_prepare.py "
        "de novo para usar as ocorrências."
    ),
    MOTIVO_FORA_DE_SINCRONIA: (
        f"as contagens do {NOME_DTM_CONTAGENS} não correspondem à matriz do "
        f"{NOME_DTM} (formas ou UCEs diferentes). A tabela forma x grupo soma o "
        f"{NOME_DTM}, que conta UCEs com a forma, e o método de Labbé pede "
        "ocorrências. Rode o run_prepare.py de novo para usar as ocorrências."
    ),
}

#: Grandeza do tamanho de cada grupo, dita no aviso de tamanho.
GRANDEZA_PALAVRAS = (
    f"palavras do texto (soma do {COLUNA_PALAVRAS} do uce_meta.csv nas UCEs do "
    "grupo)"
)
GRANDEZA_OCORRENCIAS = (
    "ocorrências das formas da tabela, aproximação porque o uce_meta.csv não "
    f"tem a coluna {COLUNA_PALAVRAS}"
)
GRANDEZA_UCES = (
    "UCEs com a forma na tabela, aproximação porque o uce_meta.csv não tem a "
    f"coluna {COLUNA_PALAVRAS}"
)

#: Fecho do aviso de tamanho quando as distâncias foram gravadas.
FECHO_AVISO_TAMANHO = "As distâncias foram calculadas, mas leia-as com cautela."


def _ler_grade(caminho: Path) -> tuple[str, list[str]]:
    """Lê o cabeçalho e a coluna ``uce_id`` de uma matriz UCE x forma.

    Args:
        caminho: CSV com ``;``, primeira coluna ``uce_id``.

    Returns:
        A linha do cabeçalho e os ids das UCEs, na ordem do arquivo.
    """
    with caminho.open(encoding="utf-8", newline="") as handle:
        cabecalho = handle.readline().rstrip("\r\n")
        ids = [linha.split(";", 1)[0] for linha in handle]
    return cabecalho, ids


def escolher_matriz(prepared: Path) -> tuple[Path, str | None]:
    """Escolhe a matriz UCE x forma que a tabela forma x grupo soma.

    O ``dtm_contagens.csv`` só vale se tem o cabeçalho (formas) e a coluna
    ``uce_id`` do ``dtm.csv``.

    Args:
        prepared: pasta preparada.

    Returns:
        O caminho do ``dtm_contagens.csv`` e None quando ele vale. Senão, o do
        ``dtm.csv`` binário e o motivo (``MOTIVO_SEM_CONTAGENS`` ou
        ``MOTIVO_FORA_DE_SINCRONIA``).
    """
    contagens = prepared / NOME_DTM_CONTAGENS
    binaria = prepared / NOME_DTM
    if not contagens.is_file():
        return binaria, MOTIVO_SEM_CONTAGENS
    if _ler_grade(contagens) != _ler_grade(binaria):
        return binaria, MOTIVO_FORA_DE_SINCRONIA
    return contagens, None


def _cabecalho_do_meta(prepared: Path) -> list[str]:
    """Lê o cabeçalho do ``uce_meta.csv`` como está no arquivo.

    O ``read_csv`` do pandas renomeia a coluna de nome repetido, e uma pasta
    antiga pode ter variável com o nome de uma contagem da preparação.

    Args:
        prepared: pasta preparada.

    Returns:
        O nome de cada coluna, na ordem do arquivo.
    """
    with (prepared / NOME_META).open(encoding="utf-8-sig", newline="") as handle:
        return next(csv.reader(handle, delimiter=";"), [])


def medir_grupos(
    prepared: Path, by: str, table: pd.DataFrame,
) -> tuple[pd.Series, bool]:
    """Mede o tamanho de cada grupo da tabela para o aviso de tamanho.

    Args:
        prepared: pasta preparada, com o ``uce_meta.csv``.
        by: variável de grupo do ``uce_meta.csv``.
        table: tabela forma x grupo.

    Returns:
        O tamanho de cada grupo da tabela e True quando é a soma do
        ``n_tokens`` de todas as UCEs do grupo no ``uce_meta.csv``. Sem essa
        coluna, os totais da tabela e False.
    """
    colunas = _cabecalho_do_meta(prepared)
    if COLUNA_PALAVRAS not in colunas:
        return table.sum(axis=0), False
    meta = pd.read_csv(prepared / NOME_META, sep=";", dtype=str, encoding="utf-8")
    # a preparação grava a dela no fim; antes pode haver variável com esse nome
    posicao = len(colunas) - 1 - colunas[::-1].index(COLUNA_PALAVRAS)
    palavras = pd.to_numeric(meta.iloc[:, posicao]).astype(np.int64)
    somas = palavras.groupby(meta[by].astype(str)).sum()
    return somas.reindex(table.columns, fill_value=0), True


def aviso_de_tamanho(
    tamanhos: pd.Series, grandeza: str, com_grupos: bool = True,
) -> str | None:
    """Confere as condições de uso de Labbé e Labbé (2003, parágrafo 24).

    Args:
        tamanhos: tamanho de cada grupo.
        grandeza: o que o tamanho mede, dito no aviso.
        com_grupos: se lista o nome e o tamanho de cada grupo. O manifesto
            passa False, porque só recebe contagens.

    Returns:
        O texto do aviso, com o tamanho dos grupos, quando o menor não passa de
        ``MIN_PALAVRAS_POR_GRUPO`` ou a razão entre o maior e o menor passa de
        ``MAX_RAZAO_ENTRE_TAMANHOS``. None quando as duas condições valem.
    """
    menor = int(tamanhos.min())
    maior = int(tamanhos.max())
    razao = maior / menor if menor > 0 else float("inf")
    if menor > MIN_PALAVRAS_POR_GRUPO and razao <= MAX_RAZAO_ENTRE_TAMANHOS:
        return None
    if com_grupos:
        lista = ", ".join(f"{g}={int(valor)}" for g, valor in tamanhos.items())
        fecho = f"Tamanhos por grupo: {lista}."
    else:
        fecho = f"São {len(tamanhos)} grupos."
    return (
        f"a distância de Labbé pede que o menor grupo passe de "
        f"{MIN_PALAVRAS_POR_GRUPO} palavras e que o maior não passe de "
        f"{MAX_RAZAO_ENTRE_TAMANHOS} vezes o menor (Labbé e Labbé 2003, "
        f"parágrafo 24). Tamanho medido em {grandeza}. O menor tamanho é "
        f"{menor} e a razão é {razao:.3f} (maior sobre menor). {fecho}"
    )


def aggregate_form_by_group(
    prepared: Path, by: str, matriz: Path | None = None,
) -> pd.DataFrame:
    """Soma a matriz UCE x forma por grupo e devolve a tabela forma x grupo.

    Args:
        prepared: pasta preparada, com a matriz e o ``uce_meta.csv``.
        by: variável de grupo do ``uce_meta.csv``.
        matriz: CSV UCE x forma a somar. Se None, o de ``escolher_matriz``.

    Returns:
        Tabela forma x grupo, sem as formas de total zero e sem as UCEs que
        ``uces_com_valor`` conta como sem valor na variável.
    """
    if matriz is None:
        matriz, _ = escolher_matriz(prepared)
    dtm = pd.read_csv(matriz, sep=";", dtype=str, encoding="utf-8")
    uce_ids = dtm.iloc[:, 0].astype(str)
    forms = list(dtm.columns[1:])
    values = dtm.iloc[:, 1:].to_numpy(dtype=np.int64)

    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str, encoding="utf-8")
    valores = uce_ids.map(dict(zip(meta["uce_id"].astype(str), meta[by])))
    mask, groups = uces_com_valor(valores)

    table = pd.DataFrame(values[mask], columns=forms)
    # os grupos ficam fora da tabela: a forma pode ter o nome da variável
    grouped = table.groupby(np.array(groups, dtype=object)).sum().T  # forma × grupo
    grouped = grouped.loc[grouped.sum(axis=1) > 0]  # descarta formas zeradas
    grouped.columns = [str(c) for c in grouped.columns]
    return grouped


def _variaveis_disponiveis(prepared: Path) -> list[str]:
    """Lista as variáveis de grupo do metadata (exclui ids e colunas de contagem)."""
    return [c for c in _cabecalho_do_meta(prepared)
            if c not in COLUNAS_NAO_VARIAVEIS]


def _achar_variavel(pedida: str, disponiveis: list[str]) -> str:
    """Acha a variável do ``--by``, escrita com qualquer forma de acento.

    O cabeçalho da planilha e o terminal podem guardar a mesma letra acentuada
    como um caractere ou como dois.

    Args:
        pedida: nome do ``--by``.
        disponiveis: variáveis do metadata.

    Returns:
        O nome como está no ``uce_meta.csv``.

    Raises:
        ConfigError: nenhuma variável tem esse nome.
    """
    if pedida in disponiveis:
        return pedida
    nfc = unicodedata.normalize("NFC", pedida)
    for variavel in disponiveis:
        if unicodedata.normalize("NFC", variavel) == nfc:
            return variavel
    raise ConfigError(MSG_VARIAVEL_AUSENTE.format(
        pedida=pedida, disponiveis=", ".join(disponiveis) or "nenhuma"))


def _escolher_variavel(disponiveis: list[str]) -> str | None:
    """Escolhe a variável de grupo quando o ``--by`` não vem.

    Args:
        disponiveis: variáveis do metadata, na ordem do arquivo.

    Returns:
        ``grupo``, se existe. Senão, a primeira que não começa com ``n_`` e,
        na falta dela, a primeira. None sem variável.
    """
    if VARIAVEL_PADRAO in disponiveis:
        return VARIAVEL_PADRAO
    # as n_ antes eram ignoradas; por último, não mudam a escolha já feita
    ordem = sorted(disponiveis, key=lambda c: c.startswith(PREFIXO_POR_ULTIMO))
    return ordem[0] if ordem else None


def _avisar_sem_valor(prepared: Path, by: str, avisos: list[str]) -> None:
    """Avisa quantas UCEs ficam fora por não ter valor na variável.

    Args:
        prepared: pasta preparada, com o ``uce_meta.csv``.
        by: variável de grupo.
        avisos: avisos do manifesto, que recebe a frase com as contagens.
    """
    meta = pd.read_csv(prepared / NOME_META, sep=";", dtype=str, encoding="utf-8")
    sem_valor = contar_uces_sem_valor(meta, [by])[by]
    if not sem_valor:
        return
    contagens = {"sem_valor": sem_valor, "total": len(meta)}
    print(f">>> AVISO: {MSG_SEM_VALOR.format(**contagens, onde=f'em {by}')}")
    avisos.append(MSG_SEM_VALOR.format(**contagens, onde="na variável de grupo"))


def _dizer_variavel(variavel: str) -> str:
    """Fim da nota, com ponto, menos depois das reticências do nome cortado."""
    ponto = "" if variavel.endswith("\u2026") else "."
    return f"Grupos da variável: {variavel}{ponto}"


def _nomear_grupos(labels: list[str], duas_linhas: bool) -> list[str]:
    """Nome de cada grupo, em até duas linhas quando a altura dá."""
    return (escrever_em_duas_linhas if duas_linhas else abreviar_nomes)(
        labels, figuras.MAX_ROTULO)


def desenhar_heatmap(
    m: np.ndarray, labels: list[str], variavel: str, caminho: Path,
) -> None:
    """Grava o mapa de calor das distâncias, com o valor em cada célula.

    A escala vai de 0 a 1, os limites da distância, e a diagonal fica em branco. A
    figura cresce com os grupos até a página, e os números saem quando o mais largo
    não cabe na célula.

    Args:
        m: matriz simétrica de distâncias.
        labels: nome de cada grupo, na ordem da matriz.
        variavel: variável de grupo, para a nota.
        caminho: PNG de saída.
    """
    n = len(labels)
    fora_da_diagonal = np.where(np.eye(n, dtype=bool), np.nan, m)
    nomes_da_linha = _nomear_grupos(labels, n <= MAX_CELULAS_EM_DUAS_LINHAS)
    letras = max(len(parte) for nome in nomes_da_linha for parte in nome.split("\n"))
    inclinado = n * letras > LETRAS_NA_LINHA
    nomes_ao_lado = letras * LARGURA_DA_LETRA
    largura = min(CELULA * n + nomes_ao_lado + ESPACO_DA_ESCALA,
                  figuras.LARGURA_DA_PAGINA)
    altura = (min(CELULA * n, largura - nomes_ao_lado - ESPACO_DA_ESCALA)
              + (nomes_ao_lado * 0.75 if inclinado else 0.2) + ESPACO_DA_NOTA)
    with figuras.estilo():
        fig, ax = figuras.nova(max(largura, LARGURA_MINIMA), max(altura, ALTURA_MINIMA))
        imagem = figuras.desenhar_calor(ax, fora_da_diagonal, labels, labels,
                                        maximo=1.0)
        ax.set_aspect("equal")
        ax.set_yticks(ax.get_yticks(), nomes_da_linha)
        ax.set_xticks(ax.get_xticks(), nomes_da_linha)
        if inclinado:
            ax.set_xticks(ax.get_xticks(), nomes_da_linha, rotation=45,
                          ha="right", rotation_mode="anchor")
        figuras.barra_de_cor(fig, imagem, ax, "distância de Labbé")
        figuras.anotar(fig, f"{SENTIDO_DA_DISTANCIA} Diagonal em branco: o grupo com "
                            f"ele mesmo. {_dizer_variavel(variavel)}")
        fig.canvas.draw()   # posição final dos eixos, para medir a célula
        celula = ax.get_window_extent().width / n
        for nomes in (ax.get_xticklabels(), ax.get_yticklabels()):
            figuras.encolher_nomes(nomes, celula * 72 / fig.dpi)
        if max((t.get_window_extent().width for t in ax.texts), default=0) > celula:
            for texto in list(ax.texts):
                texto.remove()
        figuras.salvar(fig, caminho)


def juncoes_do_agrupamento(link: np.ndarray, ordem: list[int]) -> list[Juncao]:
    """Lugar de cada junção na árvore deitada, com os grupos em fila.

    Args:
        link: junções do ``linkage``.
        ordem: grupos na ordem das folhas, de cima para baixo.

    Returns:
        Uma junção por linha do ``link``.
    """
    # de cada ramo: altura, distância, primeira e última folha
    ramos = [(float(k), 0.0, k, k) for k in np.argsort(ordem)]
    juncoes = []
    for a, b, distancia, _ in link:
        cima, baixo = sorted((ramos[int(a)], ramos[int(b)]), key=lambda r: r[2])
        juncoes.append(Juncao(float(distancia), cima[:2], baixo[:2],
                              (cima[3] + baixo[2]) / 2))
        ramos.append(((cima[0] + baixo[0]) / 2, float(distancia), cima[2], baixo[3]))
    return juncoes


def desenhar_agrupamento(
    link: np.ndarray, labels: list[str], variavel: str, caminho: Path,
) -> None:
    """Grava a árvore dos grupos, deitada, com a distância em cada junção.

    Args:
        link: junções do ``linkage``.
        labels: nome de cada grupo, na ordem da matriz.
        variavel: variável de grupo, para a nota.
        caminho: PNG de saída.
    """
    ordem = dendrogram(link, no_plot=True)["leaves"]
    n = len(ordem)
    with figuras.estilo():
        fig, ax = figuras.nova(
            figuras.LARGURA_MEDIA, n * ALTURA_DO_GRUPO + MARGEM_DO_EIXO)
        for j in juncoes_do_agrupamento(link, ordem):
            ax.plot([j.cima[1], j.distancia, j.distancia, j.baixo[1]],
                    [j.cima[0], j.cima[0], j.baixo[0], j.baixo[0]],
                    color=figuras.COR_PRINCIPAL, lw=1.4, solid_joinstyle="miter")
            ax.annotate(figuras.escrever_numero(j.distancia, 2),
                        (j.distancia, j.vao), xytext=(-4, 0),
                        textcoords="offset points", ha="right", va="center",
                        fontsize=figuras.CORPO_MENOR,
                        color=figuras.TINTA_SECUNDARIA)
        nomes = _nomear_grupos(labels, n <= MAX_GRUPOS_EM_DUAS_LINHAS)
        ax.set_yticks(range(n), [nomes[k] for k in ordem])
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_xlim(0, (float(link[:, 2].max()) or 1.0) * 1.05)
        ax.set_ylim(n - 0.5, -0.5)
        ax.set_xlabel("distância de Labbé")
        figuras.usar_virgula(ax.xaxis)
        figuras.anotar(fig, "O número é a distância média entre os dois lados que se "
                            f"juntam ali (ligação média). {SENTIDO_DA_DISTANCIA} "
                            f"{_dizer_variavel(variavel)}")
        fig.canvas.draw()
        figuras.encolher_nomes(ax.get_yticklabels(),
                               ax.get_window_extent().height / n * 72 / fig.dpi)
        figuras.salvar(fig, caminho)


def main() -> int:
    parser = argparse.ArgumentParser(description="Distância de Labbé entre grupos")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--by", default=None,
                        help="variável de grupo do metadata; se omitida, usa "
                             "'grupo' ou a primeira disponível")
    args = parser.parse_args()

    try:
        codigo, registro, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "labbe", {**vars(args), **registro}, Path(args.prepared),
            le_dicionario=False, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(
    args: argparse.Namespace,
) -> tuple[int, dict[str, str | None], list[str]]:
    """Apaga as saídas antigas e calcula a distância de Labbé entre grupos.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa, o que o manifesto registra além dos
        argumentos (ver ``_calcular``) e os avisos do manifesto, já escritos
        no console. O manifesto só é gravado com código 0.

    Raises:
        PastaPreparadaError: pasta inexistente ou sem um dos arquivos que a
            etapa lê, conferida antes de criar a subpasta ``labbe/``.
        ConfigError: o ``--by`` não é variável do corpus, conferido antes de
            apagar qualquer saída.
    """
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(NOME_DTM, NOME_META))
    pedida = (_achar_variavel(args.by, _variaveis_disponiveis(prepared))
              if args.by else None)
    out_dir = prepared / "labbe"
    antigas = [nome for nome in (*SAIDAS, NOME_MANIFESTO)
               if (out_dir / nome).exists()]
    abrir_etapa("labbe", prepared)   # o manifesto sai antes das outras
    for nome in antigas:
        (out_dir / nome).unlink(missing_ok=True)
    avisos: list[str] = []
    codigo: int | None = None
    try:
        codigo, registro = _calcular(pedida, prepared, out_dir, avisos)
    finally:   # também no erro inesperado, para a perda não passar em silêncio
        apagadas = [nome for nome in antigas if not (out_dir / nome).exists()
                    and not (nome == NOME_MANIFESTO and codigo == 0)]
        if apagadas:
            avisos.append(MSG_SAIDAS_APAGADAS.format(nomes=", ".join(apagadas)))
            print(f">>> AVISO: {avisos[-1]}")
    return codigo, registro, avisos


def _calcular(
    pedida: str | None, prepared: Path, out_dir: Path, avisos: list[str],
) -> tuple[int, dict[str, str | None]]:
    """Calcula e grava a distância, ou pula quando não há par de grupos.

    Args:
        pedida: variável do ``--by``, já conferida, ou None para escolher uma
            do metadata.
        prepared: pasta preparada, já conferida.
        out_dir: pasta ``labbe/``, sem as saídas de uma rodada anterior.
        avisos: recebe as frases que vão ao manifesto, sem nome de grupo.

    Returns:
        O código de saída e o registro do manifesto: ``matriz`` (o arquivo
        somado, ou None se a etapa foi pulada antes de ler) e
        ``matriz_motivo`` (por que voltou ao ``dtm.csv``, ou None).
    """
    registro: dict[str, str | None] = {"matriz": None, "matriz_motivo": None}

    by = pedida or _escolher_variavel(_variaveis_disponiveis(prepared))
    if by is None:
        print("[pulado] distância de Labbé: variável de grupo não encontrada no "
              "metadata (disponíveis: nenhuma). Informe --by NOME.")
        return 0, registro
    if not pedida and by != VARIAVEL_PADRAO:
        print(f"Variável de grupo detectada automaticamente: '{by}'")

    matriz, motivo = escolher_matriz(prepared)
    registro = {"matriz": matriz.name, "matriz_motivo": motivo}
    if motivo is not None:
        print(f">>> AVISO: {AVISOS_DA_MATRIZ[motivo]}")
    _avisar_sem_valor(prepared, by, avisos)
    table = aggregate_form_by_group(prepared, by, matriz)
    if table.shape[1] < MIN_TEXTOS:
        grupos = ", ".join(table.columns) or "nenhum"
        print(f"[pulado] distância de Labbé: a variável '{by}' tem "
              f"{table.shape[1]} grupo(s) ({grupos}); são precisos pelo menos "
              f"{MIN_TEXTOS} para haver um par.")
        return 0, registro
    table_path = out_dir / NOME_TABELA
    table.to_csv(table_path, sep=";", encoding="utf-8")
    print(f"Tabela forma × {by}: {table.shape[0]} formas × {table.shape[1]} grupos")
    tamanhos, em_palavras = medir_grupos(prepared, by, table)
    if em_palavras:
        grandeza = GRANDEZA_PALAVRAS
    else:
        grandeza = GRANDEZA_OCORRENCIAS if motivo is None else GRANDEZA_UCES
    aviso = aviso_de_tamanho(tamanhos, grandeza)

    out_csv = out_dir / NOME_DISTANCIA
    try:
        sym = distancia_labbe(table)  # simétrica, diagonal zero
    except LabbeError as exc:
        if aviso is not None:
            print(f">>> AVISO: {aviso}")
        print(f"Falha ao calcular a distância de Labbé: {exc}")
        return CODIGO_FALHA, registro
    if aviso is not None:
        print(f">>> AVISO: {aviso} {FECHO_AVISO_TAMANHO}")
        sem_grupos = aviso_de_tamanho(tamanhos, grandeza, com_grupos=False)
        avisos.append(f"{sem_grupos} {FECHO_AVISO_TAMANHO}")
    sym.to_csv(out_csv, sep=";", encoding="utf-8")
    m = sym.to_numpy(dtype=float)
    labels = [str(c) for c in sym.columns]

    # pares mais próximos / mais distantes
    iu = np.triu_indices(len(labels), k=1)
    pairs = sorted(((m[i, j], labels[i], labels[j]) for i, j in zip(*iu)))
    print("\nGrupos mais próximos (menor distância de Labbé):")
    for d, a, b in pairs[:3]:
        print(f"  {a} ~ {b}: {d:.4f}")
    print("Grupos mais distantes:")
    for d, a, b in pairs[-3:]:
        print(f"  {a} ~ {b}: {d:.4f}")

    # as figuras dizem a variável, porque o relatório pode vir depois
    variavel = figuras.encurtar(by, MAX_NOME_NA_NOTA)
    desenhar_heatmap(m, labels, variavel, out_dir / NOME_HEATMAP)

    # agrupamento hierárquico dos grupos por proximidade lexical
    if len(labels) >= 3:
        link = linkage(squareform(m, checks=False), method="average")
        desenhar_agrupamento(link, labels, variavel, out_dir / NOME_DENDROGRAMA)

    print(f"\nResultados em {out_dir}/")
    return 0, registro


if __name__ == "__main__":
    raise SystemExit(main())
