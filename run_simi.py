#!/usr/bin/env python3
"""Parte 4: análise de similitude (rede de coocorrência), Python x R (igraph).

Uso:
    python run_simi.py --prepared OUT_DIR [--index cooccurrence] [--top 60]
        [--grafo arvore|completo] [--comunidades louvain|edge_betweenness]
        [--seuil X] [--palavra FORMA] [--janela N]

    --index aceita os índices de labiialex_pipeline/similitude_indices.py
    (INDICES). Nome desconhecido sai com "ERRO: ..." e código 2.
    --top é o número máximo de formas: as mais frequentes. No empate de
    frequência no corte, entra a forma menor em NFC por ponto de código
    (ácido vem depois de zinco), e a forma repetida fica com a coluna anterior.
    --grafo completo leva todo par de índice positivo; o padrão é a árvore.
    --comunidades edge_betweenness segue o padrão da interface do IRaMuTeQ;
    o padrão daqui é o Louvain (RN-07).
    --seuil tira as arestas de peso até X e as formas que ficam sem aresta
    (desligado por padrão). X está na escala do índice: fora da coocorrência,
    a interface do IRaMuTeQ pede milésimos (200 na tela com Jaccard equivale
    a --seuil 0.2). As formas tiradas somem dos CSV, do PNG e do GEXF
    e ficam em seuil_removed_forms no json. Limiar que não deixa nenhuma forma
    sai com "ERRO: ..." e código 2.
    --palavra FORMA monta também a rede de uma palavra (desligada por padrão):
    só as associações da forma com as demais, com o mesmo --grafo, --seuil e
    --comunidades. Forma fora da matriz ou do --top sai com "ERRO: ..." e
    código 2. Forma sem associação: aviso, json com 0 vizinhos e código 0. As
    saídas da rede padrão não mudam.
    --janela N troca a co-presença na UCE pela coocorrência por janela
    (desligada por padrão): duas formas coocorrem quando aparecem a até N
    posições uma da outra na mesma UCE, na sequência de formas ativas da
    preparação, que é relida do corpus com o dicionário. O peso da aresta
    passa a ser essa contagem, e a coluna coocorrencia do simi_edges.csv
    continua a co-presença por UCE. Só aceita --index cooccurrence: outro
    índice sai com "ERRO: ..." e código 2.

Saídas em OUT_DIR/simi/:
    simi_nodes.csv     forma, frequência, comunidade (vazia sem o python-igraph
                       ou sem nenhuma ligação)
    simi_edges.csv     forma_i, forma_j, coocorrência, phi
    simi_graph.png     árvore máxima de similitude (cor = comunidade)
    simi_graph.gexf    a mesma árvore para o Gephi, com as posições do PNG e sem
                       a data do dia no <meta>; como o PNG, é figura: igual
                       entre rodadas na mesma máquina, sem garantia entre
                       máquinas (compare os CSV e o JSON)
    simi_graph.net     o mesmo grafo em Pajek (forma, frequência, comunidade,
                       peso), sem layout e sem data (RN-24)
    simi_graph.graphml o mesmo grafo em GraphML, com o peso em weight (RN-24)
    simi_centralidades.csv   forma, grau, força, intermediação, proximidade e
                       autovetor de cada forma do grafo desenhado (RN-23),
                       como o igraph 2.3.1; proximidade vazia na forma
                       isolada e intermediação vazia com menos de 3 formas
    simi_sensibilidade.json   sensibilidade das comunidades (RN-21), só quando
                       há comunidades: cada reinício do Louvain (semente,
                       modularidade, comunidades, NMI e ARI contra a partição
                       escolhida) ou o registro de que o edge betweenness é
                       determinístico
    simi_sensibilidade_formas.csv   forma, comunidade e fração dos reinícios
                       na comunidade pareada (só no Louvain)
    simi_palavra_<nome>.json   rede da palavra (só com --palavra): vizinhos,
                       grau, força, peso de cada aresta, comunidades e aviso.
                       <nome> é a forma sem acento, em minúsculas, com a-z,
                       0-9 e sublinhado (até 60 caracteres)
    simi_palavra_<nome>_arestas.csv, _nos.csv, .png e .gexf   o grafo da
                       rede da palavra, como os da rede padrão (sem eles
                       quando a forma não tem associação)
    simi_comparison.json   cruzamento Python x R
                           + comunidades (algoritmo, reinícios, modularidade,
                           estabilidade, aviso de igraph ausente)
                           + layout (algoritmo, iterações, convergência, aviso)
                           + aviso do índice (só no binomial e no binomial_z)
                           + opções de seleção (só fora do padrão: grafo,
                           comunidades, seuil, seuil_warning,
                           seuil_removed_forms, janela)
"""

from __future__ import annotations

import argparse
import dataclasses
import io
import json
import re
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
# o cifrão de um nome ou de um rótulo não é fórmula do matplotlib
matplotlib.rcParams["text.parse_math"] = False
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402
import networkx as nx  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    segment_uces,
)
from labiialex_pipeline import manifesto  # noqa: E402
from labiialex_pipeline import similitude_centralidades  # noqa: E402
from labiialex_pipeline import similitude_exportacao  # noqa: E402
from labiialex_pipeline import similitude_janela  # noqa: E402
from labiialex_pipeline import similitude_palavra  # noqa: E402
from labiialex_pipeline.corpus import DEFAULT_UCE_SIZE, import_prepared  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402
from labiialex_pipeline import similitude_sensibilidade  # noqa: E402
from labiialex_pipeline.layout import force_atlas2  # noqa: E402
from labiialex_pipeline.matrix import NOME_DTM  # noqa: E402
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402
from labiialex_pipeline.similitude import (  # noqa: E402
    COMMUNITY_ALGORITHM,
    COMMUNITY_ALGORITHMS,
    EDGE_BETWEENNESS_ALGORITHM,
    GRAPH_COMPLETE,
    GRAPH_TREE,
    GRAPHS,
    NO_COMMUNITY_ALGORITHM,
    TREE_INVERSE_INDEX,
    SimilitudeGraph,
    build_similitude,
    top_form_indices,
)
from labiialex_pipeline.similitude_indices import (  # noqa: E402
    INDICES,
    validar_indice,
)
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from labiialex_pipeline.saida_r import r_gravou_dados  # noqa: E402
from labiialex_pipeline.argtypes import finite_float, positive_int  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    PipelineError,
    SimilitudeError,
)

R_DIR = Path(__file__).resolve().parent / "r"
#: Data do dia que o networkx grava no <meta> do GEXF. O atributo é opcional no
#: esquema GEXF 1.2 e o Gephi não o lê; sem ele, o arquivo só muda com a rede.
_GEXF_DATE_RE = re.compile(rb' lastmodifieddate="[^"]*"')
#: Sem posições no GEXF, o Gephi sorteia cada nó entre -500 e 500 (tamanho 10).
#: O layout sai entre -1 e 1 e vai para essa mesma área.
GEXF_POSITION_SCALE = 500.0
#: 0,01 unidade do Gephi, abaixo do que se vê na tela. Arredondar reduz, sem
#: eliminar, a diferença que outra máquina dá nas últimas casas do layout.
GEXF_POSITION_DECIMALS = 2
#: Aviso quando o ForceAtlas2 para no teto de iterações sem convergir.
LAYOUT_WARNING = ("ForceAtlas2 não convergiu em {iterations} iterações; "
                  "o simi_graph.png pode mudar entre máquinas")
#: Árvore do R para a conferência. A de uma rodada anterior sai antes.
R_EDGES_NAME = "simi_edges_r.csv"
#: Colunas do simi_edges.csv, gravadas também quando não há ligação.
EDGE_COLUMNS = ("forma_i", "forma_j", "peso", "coocorrencia")
#: Comparação com o R, gravada no fim. A de uma rodada anterior sai antes.
COMPARISON_NAME = "simi_comparison.json"
#: Aviso quando o R falha ou não grava a saída: a etapa segue só com o Python.
R_MISSING_WARNING = (
    "o R não gravou {saida} ou terminou com erro (código {codigo}). A "
    "comparação com o R fica de fora desta rodada.")
#: Aviso da rede sem nenhuma ligação (o Fager pode dar essa rede).
NO_EDGES_WARNING = (
    "nenhum par de formas teve índice '{index}' positivo. A rede sai sem "
    "ligações e sem comunidades, e a comparação com o R fica de fora.")
#: Padrão das opções de seleção. Com o padrão, a opção fica fora do
#: simi_comparison.json e do manifesto, e o run_all grava os mesmos arquivos.
SELECTION_DEFAULTS: dict[str, object] = {
    "grafo": GRAPH_TREE,
    "comunidades": COMMUNITY_ALGORITHM,
    "seuil": None,
    "janela": None,
}
#: Padrão do --palavra: desligado. Fica fora do manifesto quando não é pedido.
WORD_DEFAULT: str | None = None
#: Opções que só entram no manifesto quando diferem do padrão.
MANIFEST_DEFAULTS: dict[str, object] = {**SELECTION_DEFAULTS,
                                        "palavra": WORD_DEFAULT}
#: Arquivos de grafo da rede da palavra, além do json.
WORD_GRAPH_SUFFIXES = ("_arestas.csv", "_nos.csv", ".png", ".gexf")
#: Título da figura da rede padrão e da rede da palavra.
PLOT_HEADING = "Análise de similitude"
WORD_PLOT_HEADING = "Rede da palavra '{forma}'"
#: Até 10 comunidades a figura usa a tab10, e até 20 a tab20. Acima disso, só as
#: 20 maiores têm cor.
MAX_TAB10 = 10
MAX_COLORED = 20
#: Cinza das comunidades sem cor. Os dois cinzas da tab20 (posições 14 e 15) dão
#: lugar a duas cores, para não se confundirem com ele.
OTHER_COMMUNITIES_COLOR = "darkgray"
TAB20_GRAY_REPLACEMENTS = {14: "gold", 15: "springgreen"}
#: Aviso das comunidades sem cor própria na figura.
GRAY_WARNING = (
    "a rede tem {total} comunidades, e a figura {figura} só tem cor para as "
    "{coloridas} maiores. {resto} em cinza. O arquivo de nós "
    "traz a comunidade de cada forma.")
#: Espessura da ligação na figura: mínima, e o que a mais forte soma a ela.
EDGE_WIDTH_BASE = 1
EDGE_WIDTH_RANGE = 2
#: Título da figura por tipo de grafo.
PLOT_TITLES = {GRAPH_TREE: "árvore máxima", GRAPH_COMPLETE: "grafo completo"}


def load_dtm(path: Path):
    frame = pd.read_csv(path, sep=";", dtype=str, encoding="utf-8")
    forms = list(frame.columns[1:])
    values = frame.iloc[:, 1:].to_numpy(dtype=np.int8)
    return values, forms


def build_nx_graph(graph):
    """Grafo networkx do grafo desenhado, com atributos (para plot e GEXF).

    Só entram as formas que ficaram depois do limiar. O nó leva o índice da
    forma em ``graph.forms``.
    """
    g = nx.Graph()
    for i in graph.nodes:
        form = graph.forms[i]
        attrs = {"label": form, "forma": form, "frequencia": int(graph.frequency[i])}
        if graph.communities is not None:      # sem igraph, sem atributo
            attrs["comunidade"] = int(graph.communities[i])
        g.add_node(i, **attrs)
    for i, j, w in graph.edges:
        g.add_edge(i, j, weight=float(w))
    return g


def compute_positions(graph, g, layout: str):
    """Posições dos nós e o registro do layout para o simi_comparison.json.

    Args:
        graph: resultado da similitude (formas e grafo desenhado).
        g: grafo networkx do grafo desenhado.
        layout: "fa2" (ForceAtlas2) ou "spring" (Fruchterman-Reingold).

    Returns:
        As posições por nó e os campos layout_* (iterações, convergência e
        aviso valem só para o ForceAtlas2; no spring ficam None).
    """
    if layout == "fa2":
        position = {node: k for k, node in enumerate(graph.nodes)}
        result = force_atlas2(
            len(graph.nodes),
            [(position[i], position[j], w) for i, j, w in graph.edges])
        coords = result.positions
        warning = (None if result.converged
                   else LAYOUT_WARNING.format(iterations=result.iterations))
        info = {"layout_algorithm": "fa2", "layout_iterations": result.iterations,
                "layout_converged": result.converged, "layout_warning": warning}
        return ({i: (float(coords[position[i], 0]), float(coords[position[i], 1]))
                 for i in g.nodes()},
                info)
    info = {"layout_algorithm": "spring", "layout_iterations": None,
            "layout_converged": None, "layout_warning": None}
    return nx.spring_layout(g, weight="weight", seed=42, k=0.6), info


def gray_communities(communities: np.ndarray) -> int:
    """Conta as comunidades que ficam em cinza na figura.

    Args:
        communities: comunidade por forma, numeradas de 0 em diante.

    Returns:
        O que passa de ``MAX_COLORED``, ou 0.
    """
    return max(0, int(max(communities)) + 1 - MAX_COLORED)


def community_colors(
    communities: np.ndarray, nodes: Sequence[int],
) -> list[object]:
    """Escolhe a cor de cada nó pela comunidade, sem repetir cor.

    Args:
        communities: comunidade por forma, numeradas de 0 em diante.
        nodes: índices das formas desenhadas, na ordem do desenho.

    Returns:
        Uma cor por nó. Acima de ``MAX_COLORED`` comunidades, as maiores em
        número de formas têm cor (no empate, a de menor número) e as demais
        ficam em cinza.
    """
    total = int(max(communities)) + 1
    if total <= MAX_TAB10:
        palette = plt.cm.tab10(np.linspace(0, 1, total))
        return [palette[communities[n]] for n in nodes]
    if total <= MAX_COLORED:
        return [plt.cm.tab20(int(communities[n])) for n in nodes]
    sizes = Counter(int(communities[n]) for n in nodes)
    largest = sorted(sizes, key=lambda c: (-sizes[c], c))[:MAX_COLORED]
    color_of = {
        community: to_rgba(TAB20_GRAY_REPLACEMENTS.get(k, plt.cm.tab20(k)))
        for k, community in enumerate(largest)
    }
    gray = to_rgba(OTHER_COMMUNITIES_COLOR)
    return [color_of.get(int(communities[n]), gray) for n in nodes]


def edge_widths(
    weights: Sequence[float], index: str, max_frequency: float,
) -> list[float]:
    """Espessura de cada ligação da figura.

    Args:
        weights: peso de cada ligação.
        index: índice de associação do grafo.
        max_frequency: maior frequência entre as formas desenhadas.

    Returns:
        Na coocorrência, a espessura relativa à maior frequência. Nos demais
        índices, à ligação mais forte, porque um peso de 0 a 1 dividido pela
        frequência deixaria todas iguais.
    """
    if not weights:
        return []
    top = (max(1, max_frequency) if index == TREE_INVERSE_INDEX
           else max(weights))
    return [EDGE_WIDTH_BASE + EDGE_WIDTH_RANGE * w / top for w in weights]


def plot_graph(graph, g, pos, freq, communities, out_path,
               heading: str = PLOT_HEADING):
    """Desenha o grafo; ``freq`` traz a frequência só das formas desenhadas."""
    fig, ax = plt.subplots(figsize=(11, 9))
    sizes = 120 + 700 * (freq / freq.max())
    title = f"{heading} ({PLOT_TITLES[graph.grafo]}"
    if communities is None:           # sem igraph ou sem ligação: uma cor só
        colors = [plt.cm.tab10(0)] * len(g.nodes())
        title += ")"
    else:
        colors = community_colors(communities, list(g.nodes()))
        title += ("; cor = comunidade)" if not gray_communities(communities)
                  else f"; cor = {MAX_COLORED} maiores comunidades)")
    widths = edge_widths([g[u][v]["weight"] for u, v in g.edges()], graph.index,
                         freq.max())
    nx.draw_networkx_edges(g, pos, ax=ax, width=widths, edge_color="lightgray")
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=sizes, node_color=colors)
    nx.draw_networkx_labels(g, pos, ax=ax,
                            labels={i: graph.forms[i] for i in g.nodes()}, font_size=8)
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout(); fig.savefig(out_path, dpi=300); plt.close(fig)


def gexf_positions(pos) -> dict[int, dict[str, dict[str, float]]]:
    """Atributo viz de cada nó, com a posição do layout para o Gephi.

    Args:
        pos: posição (x, y) de cada nó, entre -1 e 1, a mesma do PNG.

    Returns:
        {nó: {"position": {"x", "y", "z"}}}, na escala do Gephi, com duas
        casas e z = 0 (o networkx grava "None" quando falta o z).
    """
    return {
        node: {"position": {"x": _gexf_coordinate(x), "y": _gexf_coordinate(y),
                            "z": 0.0}}
        for node, (x, y) in pos.items()
    }


def _gexf_coordinate(value: float) -> float:
    """Coordenada na escala do Gephi; o + 0.0 troca o -0.0 do round por 0.0."""
    return round(float(value) * GEXF_POSITION_SCALE, GEXF_POSITION_DECIMALS) + 0.0


def write_gexf_without_date(g, out_path: Path) -> None:
    """Grava o GEXF do networkx sem a data do dia no <meta>.

    Com a data, rodadas em dias diferentes davam arquivos diferentes e
    quebravam a comparação por hash. O <meta> fica com o creator.

    Args:
        g: grafo networkx da árvore máxima.
        out_path: caminho do simi_graph.gexf.
    """
    buffer = io.BytesIO()
    nx.write_gexf(g, buffer)
    out_path.write_bytes(_GEXF_DATE_RE.sub(b"", buffer.getvalue()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Similitude (Python x R igraph)")
    parser.add_argument("--prepared", required=True)
    # sem choices: nome desconhecido para com SimilitudeError ("ERRO:", código 2)
    parser.add_argument("--index", default="cooccurrence",
                        help="índice de associação: " + ", ".join(INDICES))
    parser.add_argument("--top", type=positive_int, default=60,
                        help="nº de formas mais frequentes")
    parser.add_argument("--layout", choices=["fa2", "spring"], default="fa2",
                        help="fa2 = ForceAtlas2 (Gephi); spring = Fruchterman-Reingold")
    parser.add_argument("--grafo", choices=GRAPHS,
                        default=SELECTION_DEFAULTS["grafo"],
                        help="arvore = árvore máxima; completo = todo par de "
                             "índice positivo")
    parser.add_argument("--comunidades", choices=COMMUNITY_ALGORITHMS,
                        default=SELECTION_DEFAULTS["comunidades"],
                        help="louvain (20 reinícios) ou edge_betweenness "
                             "(padrão da interface do IRaMuTeQ)")
    parser.add_argument("--palavra", metavar="FORMA", default=WORD_DEFAULT,
                        help="monta também a rede de uma palavra: só as "
                             "associações dessa forma (uma das formas do "
                             "--top), com o mesmo grafo, limiar e comunidades")
    parser.add_argument("--seuil", type=finite_float,
                        default=SELECTION_DEFAULTS["seuil"],
                        help="limiar de aresta na escala do índice: tira as "
                             "arestas de peso até ele e as formas sem aresta "
                             "(desligado por padrão). Fora da coocorrência, o "
                             "IRaMuTeQ pede milésimos: 200 na tela com Jaccard "
                             "é --seuil 0.2")
    parser.add_argument("--janela", type=positive_int, metavar="N",
                        default=SELECTION_DEFAULTS["janela"],
                        help="coocorrência por janela: formas a até N "
                             "posições na mesma UCE (desligada por padrão; "
                             "só com --index cooccurrence)")
    args = parser.parse_args()

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        # só a janela relê o corpus com o dicionário
        codigo, linhas = manifesto.registrar_etapa_cli(
            "simi", manifest_parameters(args), Path(args.prepared),
            le_dicionario=args.janela is not None, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def manifest_parameters(args: argparse.Namespace) -> dict[str, object]:
    """Parâmetros do manifesto, sem as opções de seleção que estão no padrão.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        Os argumentos, menos grafo, comunidades, limiar, janela e palavra
        quando valem o padrão. Assim o manifesto do run_all fica igual ao de antes das
        opções.
    """
    return {key: value for key, value in vars(args).items()
            if key not in MANIFEST_DEFAULTS or value != MANIFEST_DEFAULTS[key]}


def selection_summary(graph, janela: int | None = None) -> dict[str, object]:
    """Opções de seleção fora do padrão, para o simi_comparison.json.

    Args:
        graph: resultado da similitude.
        janela: janela do ``--janela``; None quando desligada.

    Returns:
        ``grafo`` e ``comunidades`` quando diferem do padrão. Com limiar, o
        ``seuil``, o ``seuil_warning`` (None se o limiar atuou) e as
        ``seuil_removed_forms``. Com janela, a ``janela``. Vazio com os
        padrões.
    """
    summary: dict[str, object] = {}
    if graph.grafo != SELECTION_DEFAULTS["grafo"]:
        summary["grafo"] = graph.grafo
    if graph.comunidades != SELECTION_DEFAULTS["comunidades"]:
        summary["comunidades"] = graph.comunidades
    if graph.seuil is not None:
        summary["seuil"] = graph.seuil
        summary["seuil_warning"] = graph.seuil_warning
        summary["seuil_removed_forms"] = graph.removed_forms
    if janela is not None:
        summary["janela"] = janela
    return summary


def load_sequences(prepared: Path) -> list[list[str]]:
    """Formas ativas de cada UCE, na ordem do texto, como na preparação.

    Relê o corpus e refaz o corte em UCEs com o dicionário e as opções do
    ``prepared.json``, como o run_lda.py, porque a preparação não grava a
    sequência. É a mesma sequência de onde sai a matriz (``build_dtm``).

    Args:
        prepared: pasta preparada.

    Returns:
        Uma lista de formas ativas por UCE, inclusive as abaixo do
        ``min_freq``, que ocupam a sua posição na janela.

    Raises:
        SimilitudeError: pasta sem o prepared.json.
        PipelineError: corpus ou dicionário que não podem ser lidos.
    """
    info_path = prepared / "prepared.json"
    if not info_path.is_file():
        raise SimilitudeError(
            f"--janela relê o corpus e precisa do {info_path}; rode antes o "
            "run_prepare.py nesta pasta")
    info = json.loads(info_path.read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)
    # o mesmo estado do lema da preparação, para casar com o dtm.csv (RN-11)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    uce_size = info.get("uce_size_target", DEFAULT_UCE_SIZE)
    return [uce.active_lemmas for uci in ucis
            for uce in segment_uces(uci, processor, uce_size=uce_size)]


def drawn_edges(graph: SimilitudeGraph) -> list[tuple[int, int, float]]:
    """Arestas do grafo desenhado, com as formas numeradas pela posição.

    Args:
        graph: resultado da similitude.

    Returns:
        Arestas (i, j, peso), com i e j na ordem de ``graph.nodes`` (a do
        simi_nodes.csv), de 0 em diante.
    """
    position = {node: k for k, node in enumerate(graph.nodes)}
    return [(position[i], position[j], w) for i, j, w in graph.edges]


def write_centralities(graph: SimilitudeGraph, out_dir: Path) -> None:
    """Grava as centralidades do grafo desenhado, sem nada no console (RN-23).

    Args:
        graph: resultado da similitude.
        out_dir: pasta simi/.
    """
    result = similitude_centralidades.calcular_centralidades(
        len(graph.nodes), drawn_edges(graph))
    table = similitude_centralidades.tabela_centralidades(
        [graph.forms[i] for i in graph.nodes], result)
    table.to_csv(out_dir / similitude_centralidades.ARQUIVO_CENTRALIDADES,
                 sep=";", index=False, encoding="utf-8")


def write_exports(graph: SimilitudeGraph, out_dir: Path) -> None:
    """Grava o grafo desenhado em Pajek e GraphML, sem nada no console (RN-24).

    Args:
        graph: resultado da similitude.
        out_dir: pasta simi/.

    Raises:
        SimilitudeError: forma que o rótulo do Pajek não aceita.
    """
    similitude_exportacao.gravar_exportacoes(
        similitude_exportacao.GrafoExportado(
            formas=[graph.forms[i] for i in graph.nodes],
            frequencias=[int(graph.frequency[i]) for i in graph.nodes],
            comunidades=(None if graph.communities is None
                         else [int(graph.communities[i]) for i in graph.nodes]),
            arestas=drawn_edges(graph),
        ),
        out_dir)


def write_sensitivity(graph: SimilitudeGraph, out_dir: Path) -> None:
    """Grava a sensibilidade das comunidades, sem nada no console (RN-21).

    Sem comunidades (grafo sem arestas ou igraph ausente), apaga os arquivos
    de uma rodada anterior, para o relatório não mostrar outra rede.

    Args:
        graph: resultado da similitude.
        out_dir: pasta simi/.
    """
    json_path = out_dir / similitude_sensibilidade.ARQUIVO_JSON
    forms_path = out_dir / similitude_sensibilidade.ARQUIVO_FORMAS
    result = similitude_sensibilidade.sensibilidade(
        graph.detection, [graph.forms[i] for i in graph.nodes])
    if result is None:
        json_path.unlink(missing_ok=True)
        forms_path.unlink(missing_ok=True)
        return
    json_path.write_text(json.dumps(result.resumo, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    if result.formas is None:
        forms_path.unlink(missing_ok=True)
    else:
        result.formas.to_csv(forms_path, sep=";", index=False, encoding="utf-8")


def write_word_network(
    graph: SimilitudeGraph, args: argparse.Namespace, out_dir: Path,
    avisos: list[str],
) -> None:
    """Grava a rede da palavra do ``--palavra`` em arquivos próprios (RN-20).

    Args:
        graph: resultado da similitude da rede inteira.
        args: argumentos da linha de comando, com ``palavra`` preenchido.
        out_dir: pasta simi/.
        avisos: avisos da etapa, que recebe o das comunidades em cinza.

    Raises:
        SimilitudeError: limiar que não deixa nenhuma forma na rede da palavra.
    """
    rede = similitude_palavra.montar_rede_palavra(
        graph.similarity, graph.forms, graph.frequency, args.palavra,
        index=args.index, grafo=args.grafo, seuil=args.seuil,
        comunidades=args.comunidades)
    stem = similitude_palavra.PREFIXO_ARQUIVO + similitude_palavra.nome_seguro(
        args.palavra)
    graph_files = {suffix: out_dir / f"{stem}{suffix}"
                   for suffix in WORD_GRAPH_SUFFIXES}
    summary = rede.resumo()
    if args.janela is not None:
        # a matriz da palavra é a da janela; o report.html compara a opção
        summary["janela"] = args.janela
    if rede.vazia:
        for path in graph_files.values():      # de uma rodada anterior
            path.unlink(missing_ok=True)
        _write_json(out_dir / f"{stem}.json", summary)
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {rede.aviso}")
        return
    pd.DataFrame({
        "forma": [rede.forms[i] for i in rede.nodes],
        "frequencia": rede.frequency[rede.nodes].astype(int),
        "comunidade": (rede.communities[rede.nodes]
                       if rede.communities is not None
                       else [None] * len(rede.nodes)),
    }).to_csv(graph_files["_nos.csv"], sep=";", index=False, encoding="utf-8")
    pd.DataFrame([
        {"forma_i": rede.forms[i], "forma_j": rede.forms[j],
         "peso": round(w, 4), "coocorrencia": int(graph.cooccurrence[i, j])}
        for i, j, w in rede.edges
    ]).to_csv(graph_files["_arestas.csv"], sep=";", index=False,
              encoding="utf-8")
    g = build_nx_graph(rede)
    pos, layout_info = compute_positions(rede, g, args.layout)
    plot_graph(rede, g, pos, rede.frequency[rede.nodes], rede.communities,
               graph_files[".png"],
               heading=WORD_PLOT_HEADING.format(forma=rede.forma))
    _avisar_cinza(avisos, rede.communities, "da rede da palavra")
    nx.set_node_attributes(g, gexf_positions(pos), "viz")
    write_gexf_without_date(g, graph_files[".gexf"])
    _write_json(out_dir / f"{stem}.json", {**summary, **layout_info})
    print(f"\nRede da palavra '{rede.forma}': {len(rede.vizinhos)} vizinhos "
          f"(grau {rede.grau}, força {round(rede.forca, 4)}); arquivos "
          f"{stem}.* em {out_dir}/")
    if rede.seuil_warning:
        print(f"\n>>> AVISO: rede da palavra: {rede.seuil_warning}")


def _write_json(path: Path, content: dict[str, object]) -> None:
    """Grava o json com acentos e recuo de 2, como o simi_comparison.json.

    Args:
        path: caminho do arquivo.
        content: conteúdo do json.
    """
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2),
                    encoding="utf-8")


def _avisar(avisos: list[str], aviso: str) -> None:
    """Escreve o aviso no console e o guarda para o manifesto da etapa.

    Args:
        avisos: avisos da etapa, que recebe mais um.
        aviso: frase sem o marcador.
    """
    # o marcador >>> faz o run_all repassar o aviso ao console
    print(f">>> AVISO: {aviso}")
    avisos.append(aviso)


def _avisar_cinza(
    avisos: list[str], communities: np.ndarray | None, figura: str,
) -> None:
    """Avisa quando a figura deixa comunidades em cinza.

    Args:
        avisos: avisos da etapa.
        communities: comunidade por forma, ou None sem o igraph.
        figura: nome da figura no aviso.
    """
    cinza = 0 if communities is None else gray_communities(communities)
    if cinza:
        resto = "A outra está" if cinza == 1 else f"As outras {cinza} estão"
        _avisar(avisos, GRAY_WARNING.format(
            total=cinza + MAX_COLORED, figura=figura, coloridas=MAX_COLORED,
            resto=resto))


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Roda a análise de similitude.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos que vão ao manifesto, já
        escritos no console. O manifesto só é gravado com código 0.

    Raises:
        PastaPreparadaError: pasta inexistente, sem ``prepared.json`` ou sem
            ``dtm.csv``, conferida antes de criar a subpasta ``simi/``.
        PipelineError: opção ou insumo que a etapa não aceita.
    """
    validar_indice(args.index)
    similitude_janela.validar_janela(args.janela, args.index)
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(NOME_DTM,))
    out_dir = prepared / "simi"
    avisos: list[str] = []

    values, forms = load_dtm(prepared / NOME_DTM)
    n_uce = values.shape[0]
    freq_all = (values > 0).sum(axis=0)
    keep = top_form_indices(freq_all, forms, args.top)
    sub = values[:, keep]
    sub_forms = [forms[i] for i in keep]
    if args.palavra is not None:
        # antes de gravar qualquer arquivo; o manifesto registra a forma em NFC
        args.palavra = similitude_palavra.normalizar_palavra(args.palavra)
        similitude_palavra.validar_palavra(args.palavra, sub_forms, forms)
    weights = None
    if args.janela is not None:
        weights = similitude_janela.matriz_janela(
            load_sequences(prepared), sub_forms, args.janela)
    print(f"Similitude sobre {len(sub_forms)} formas (top por frequência), "
          f"{n_uce} UCEs, índice '{args.index}'.")
    if args.janela is not None:
        print(f"Coocorrência por "
              f"{similitude_janela.descrever_janela(args.janela)} na UCE.")

    graph = build_similitude(sub, sub_forms, n_uce, index=args.index,
                             grafo=args.grafo, seuil=args.seuil,
                             comunidades=args.comunidades, pesos=weights)
    if graph.seuil_warning:
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {graph.seuil_warning}")
    if graph.removed_forms:
        print(f"Limiar {graph.seuil}: {len(graph.removed_forms)} formas fora do "
              f"grafo ({', '.join(graph.removed_forms)}).")

    # sem ligação, a detecção põe tudo na comunidade 0, que não é um achado
    n_communities = graph.detection.n_communities
    if graph.detection.algorithm == NO_COMMUNITY_ALGORITHM:
        graph = dataclasses.replace(graph, communities=None)
        n_communities = 0

    abrir_etapa("simi", prepared)
    # a comparação antiga não fica ao lado do grafo novo, se a etapa quebrar
    (out_dir / COMPARISON_NAME).unlink(missing_ok=True)
    # nós e arestas do grafo desenhado (sem as formas que o limiar tirou)
    # a comunidade fica vazia sem o igraph ou sem ligação
    pd.DataFrame({
        "forma": [graph.forms[i] for i in graph.nodes],
        "frequencia": graph.frequency[graph.nodes].astype(int),
        "comunidade": (graph.communities[graph.nodes]
                       if graph.communities is not None
                       else [None] * len(graph.nodes)),
    }).to_csv(out_dir / "simi_nodes.csv", sep=";", index=False, encoding="utf-8")
    edge_rows = [
        {"forma_i": graph.forms[i], "forma_j": graph.forms[j],
         "peso": round(w, 4),
         "coocorrencia": int(graph.cooccurrence[i, j])}
        for i, j, w in graph.edges
    ]
    pd.DataFrame(edge_rows, columns=list(EDGE_COLUMNS)).to_csv(
        out_dir / "simi_edges.csv", sep=";", index=False, encoding="utf-8")
    write_centralities(graph, out_dir)

    g = build_nx_graph(graph)
    pos, layout_info = compute_positions(graph, g, args.layout)
    if layout_info["layout_warning"]:
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {layout_info['layout_warning']}")
    plot_graph(graph, g, pos, graph.frequency[graph.nodes], graph.communities,
               out_dir / "simi_graph.png")
    _avisar_cinza(avisos, graph.communities, "simi_graph.png")
    # GEXF para abrir no Gephi (atributos: forma, frequência, comunidade; peso
    # nas arestas; posição do PNG em viz)
    nx.set_node_attributes(g, gexf_positions(pos), "viz")
    write_gexf_without_date(g, out_dir / "simi_graph.gexf")
    write_exports(graph, out_dir)
    print(f"GEXF para o Gephi: {out_dir / 'simi_graph.gexf'} (layout '{args.layout}')")

    # cruzamento com R igraph (mesma matriz de similaridade -> árvore máxima);
    # confere a árvore inteira, antes do limiar, também no grafo completo
    sim_path = out_dir / "_sim_matrix.csv"
    pd.DataFrame(graph.similarity, index=graph.forms, columns=graph.forms).to_csv(
        sim_path, sep=";", encoding="utf-8")
    r_edges = out_dir / R_EDGES_NAME
    r_edges.unlink(missing_ok=True)  # nunca ler a árvore de uma rodada anterior
    r_ok = False
    if graph.mst_edges:
        proc = run_rscript(R_DIR / "simi_reference.R", sim_path, r_edges)
        print(proc.stdout.strip() or proc.stderr.strip()[:300])
        r_ok = r_gravou_dados(proc, r_edges)
        if not r_ok:
            _avisar(avisos, R_MISSING_WARNING.format(
                saida=r_edges.name, codigo=proc.returncode))
    else:
        _avisar(avisos, NO_EDGES_WARNING.format(index=args.index))

    comparison = {"n_forms": len(sub_forms), "n_uce": int(n_uce),
                  "index": args.index,
                  "n_communities": n_communities,
                  **graph.detection.summary(), **layout_info}
    if graph.index_warning is not None:
        # só no binomial e no binomial_z: o json do índice padrão não muda
        comparison["index_warning"] = graph.index_warning.mensagem
        comparison[graph.index_warning.campo] = graph.index_warning.pares
        if graph.index_warning.mensagem:
            # o marcador >>> faz o run_all repassar o aviso ao console
            print(f"\n>>> AVISO: {graph.index_warning.mensagem}")
    # só fora do padrão: o json do run_all não muda
    comparison.update(selection_summary(graph, args.janela))
    py_w = sum(w for _, _, w in graph.mst_edges)
    comparison["python_mst_total_weight"] = round(float(py_w), 4)
    if r_ok:
        # a forma é texto: "nan" e "null" não são valor ausente
        r_df = pd.read_csv(r_edges, sep=";", keep_default_na=False,
                           dtype={"forma_i": str, "forma_j": str})
        comparison["r_mst_total_weight"] = round(float(r_df["peso"].sum()), 4)
        py_set = {frozenset((graph.forms[i], graph.forms[j])) for i, j, _ in graph.mst_edges}
        r_set = {frozenset((str(a), str(b))) for a, b in zip(r_df["forma_i"], r_df["forma_j"])}
        inter = len(py_set & r_set)
        union = len(py_set | r_set)
        comparison["mst_edge_jaccard_py_vs_r"] = round(inter / union, 4) if union else 0.0
        print(f"\n>>> Árvore máxima: peso total Python={py_w:.2f} vs R={r_df['peso'].sum():.2f}; "
              f"arestas em comum (Jaccard) = {comparison['mst_edge_jaccard_py_vs_r']}")

    (out_dir / COMPARISON_NAME).write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    write_sensitivity(graph, out_dir)
    if args.palavra is not None:
        write_word_network(graph, args, out_dir, avisos)
    if comparison["community_warning"]:
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {comparison['community_warning']}")
        print(f"\nResultados em {out_dir}/")
        return 0, avisos
    if not graph.mst_edges:      # sem ligação não há comunidade a listar
        print(f"\nResultados em {out_dir}/")
        return 0, avisos
    print(f"\nComunidades encontradas: {comparison['n_communities']}")
    if graph.detection.restarts:
        print(f"  Louvain, melhor de {graph.detection.restarts} reinícios: "
              f"modularidade {comparison['community_modularity']}; "
              f"{graph.detection.restarts_best} reinícios chegaram a esta partição")
    elif graph.detection.algorithm == EDGE_BETWEENNESS_ALGORITHM:
        print(f"  Edge betweenness: modularidade "
              f"{comparison['community_modularity']}")
    nodes = pd.read_csv(out_dir / "simi_nodes.csv", sep=";",
                        dtype={"forma": str}, keep_default_na=False)
    for com in sorted(nodes["comunidade"].unique()):
        top = nodes[nodes["comunidade"] == com].nlargest(8, "frequencia")["forma"].tolist()
        print(f"  Comunidade {com}: {', '.join(top)}")
    print(f"\nResultados em {out_dir}/")
    return 0, avisos


if __name__ == "__main__":
    raise SystemExit(main())
