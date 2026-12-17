"""Análise de similitude (redes de coocorrência de formas) -- método IRaMuTeQ.

Escolhas de cálculo em relação ao ``simi.R`` original:

* célula ``d`` da tabela 2x2 = ``N - a - b - c`` com N = nº de UCEs (``nrow``),
  como no caminho que o IRaMuTeQ executa; o trecho do ``simi.R`` que usa ``ncol``
  (nº de formas) é código morto;
* a matriz de coocorrência é construída a partir da matriz BINÁRIA (presença por
  UCE), e não de contagens, evitando inflar as arestas;
* coeficientes (jaccard, dice, cosseno, phi) bem definidos sobre a 2x2 correta;
* os demais índices do IRaMuTeQ ficam em ``similitude_indices``, com o
  tratamento de NaN e infinitos do oficial.

A árvore máxima (``arbre maximum``) é o grafo de similitude canônico: liga todas
as formas pelos vínculos mais fortes sem ciclos. Ela sai como no ``do.simi``
do oficial, pelo Prim do igraph sobre ``1 / w`` ou ``1 - w``, e por isso
escolhe as mesmas arestas que o R também no empate de peso. O grafo completo
(``max.tree = FALSE`` do oficial) leva todo par de peso positivo.
Comunidades, layout, GEXF e figura seguem o grafo escolhido. O limiar de
aresta (``seuil``) tira, desse grafo, as arestas de peso até ele e as formas
que ficam sem aresta.

As comunidades saem do Louvain com reinícios de semente fixa. O Louvain do igraph
sorteia a ordem dos nós, e a mesma árvore dava partições diferentes a cada
execução. Fica a partição de maior modularidade entre os reinícios.

O edge betweenness (``--comunidades edge_betweenness``, padrão da interface do
IRaMuTeQ) não sorteia nada. Lê o peso como comprimento da aresta, como o
``cluster_edge_betweenness`` do igraph do R que o oficial chama, e corta o
dendrograma na maior modularidade ponderada.

Sem o igraph, as comunidades ficam ausentes (None). Antes todas as formas caíam
na comunidade 0, e a saída parecia um resultado de uma comunidade só.
"""

from __future__ import annotations

import random
import types
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from labiialex_pipeline import similitude_indices, similitude_janela
from labiialex_pipeline.errors import SimilitudeError

#: Índices de associação suportados (lista em ``similitude_indices``).
INDICES = similitude_indices.INDICES

#: Grafo desenhado: a árvore máxima (padrão, ``max.tree = TRUE`` do oficial) ou
#: o grafo completo com todos os pares de peso positivo (``max.tree = FALSE``).
GRAPH_TREE = "arvore"
GRAPH_COMPLETE = "completo"
GRAPHS = (GRAPH_TREE, GRAPH_COMPLETE)

#: Índice que o oficial chama de ``cooc``: a árvore usa ``1 / w``, e os demais
#: índices ``1 - w`` (``simi.R:142-147``).
TREE_INVERSE_INDEX = "cooccurrence"
#: Comunidade das formas que o limiar tira do grafo.
NO_COMMUNITY = -1
#: Aviso quando o limiar é igual ou maior que o maior valor do índice. O
#: oficial (``simi.R:160``) troca o limiar por -Inf, e nenhuma aresta sai.
SEUIL_IGNORED_WARNING = (
    "limiar {seuil} maior ou igual ao maior valor do índice ({maximum}); "
    "nenhuma aresta tirada, só as formas sem aresta, como no IRaMuTeQ"
)
#: Casas decimais do maior valor do índice no aviso do limiar.
SEUIL_WARNING_DECIMALS = 4

#: Normalização da forma no desempate do ``--top``, a mesma do mapa de calor
#: (``extras.HEATMAP_SORT_FORM``).
TOP_SORT_FORM: str = "NFC"
#: Erro de formas e frequências de tamanhos diferentes no ``--top``.
TOP_LENGTH_ERROR = ("o --top recebeu {forms} formas e {frequency} frequências; "
                    "as duas listas seguem as colunas da matriz")

#: Reinícios do Louvain; fica a partição de maior modularidade entre eles.
LOUVAIN_RESTARTS = 20
#: Semente do primeiro reinício; o reinício k usa LOUVAIN_SEED_BASE + k.
LOUVAIN_SEED_BASE = 0
#: Diferença de modularidade abaixo da qual dois reinícios empatam.
MODULARITY_TOLERANCE = 1e-12
#: Casas decimais da modularidade e da estabilidade nas saídas.
SUMMARY_DECIMALS = 4
#: Algoritmo registrado nas saídas: com detecção, sem arestas e sem igraph.
COMMUNITY_ALGORITHM = "louvain"
EDGE_BETWEENNESS_ALGORITHM = "edge_betweenness"
NO_COMMUNITY_ALGORITHM = "nenhum"
MISSING_COMMUNITY_ALGORITHM = "ausente"
#: Algoritmos de comunidades aceitos; o primeiro é o padrão (RN-07).
COMMUNITY_ALGORITHMS = (COMMUNITY_ALGORITHM, EDGE_BETWEENNESS_ALGORITHM)
#: Aviso das saídas quando o igraph não está instalado.
MISSING_IGRAPH_WARNING = (
    "python-igraph não instalado; comunidades de Louvain não calculadas"
)
#: O mesmo aviso quando o algoritmo pedido é o edge betweenness.
MISSING_IGRAPH_WARNING_EB = (
    "python-igraph não instalado; comunidades de edge betweenness não calculadas"
)


@dataclass(frozen=True)
class LouvainRun:
    """Um reinício do Louvain, guardado para a sensibilidade (RN-21)."""

    seed: int                    # semente do reinício
    membership: tuple[int, ...]  # partição em rótulos canônicos
    modularity: float            # modularidade ponderada da partição


@dataclass
class CommunityDetection:
    """Partição escolhida entre os reinícios do Louvain."""

    membership: np.ndarray | None  # comunidade por forma; None sem igraph
    algorithm: str               # "louvain", "nenhum" sem arestas, "ausente" sem igraph
    restarts: int                # reinícios executados
    restarts_best: int           # reinícios que chegaram à partição escolhida
    modularity: float | None     # modularidade ponderada da partição escolhida
    requested: str = COMMUNITY_ALGORITHM   # algoritmo pedido na linha de comando
    #: cada reinício do Louvain, na ordem das sementes; vazio nos demais casos.
    #: Fica fora do ``summary``, e o simi_comparison.json não muda.
    runs: tuple[LouvainRun, ...] = ()

    @property
    def n_communities(self) -> int | None:
        """Número de comunidades, None quando não foram calculadas."""
        if self.membership is None:
            return None
        return int(self.membership.max() + 1)

    def summary(self) -> dict[str, object]:
        """Resume a detecção para o simi_comparison.json.

        Returns:
            Algoritmo, reinícios, reinícios que chegaram à partição escolhida,
            modularidade e estabilidade (fração desses reinícios), estas duas
            como None quando não houve detecção, e o aviso de igraph ausente
            (None quando o igraph está instalado).
        """
        modularity = (None if self.modularity is None
                      else round(self.modularity, SUMMARY_DECIMALS))
        stability = (round(self.restarts_best / self.restarts, SUMMARY_DECIMALS)
                     if self.restarts else None)
        return {
            "community_algorithm": self.algorithm,
            "community_restarts": self.restarts,
            "community_restarts_best": self.restarts_best,
            "community_modularity": modularity,
            "community_stability": stability,
            "community_warning": (
                (MISSING_IGRAPH_WARNING_EB
                 if self.requested == EDGE_BETWEENNESS_ALGORITHM
                 else MISSING_IGRAPH_WARNING)
                if self.algorithm == MISSING_COMMUNITY_ALGORITHM else None),
        }


@dataclass
class SimilitudeGraph:
    forms: list[str]
    frequency: np.ndarray            # nº de UCEs em que cada forma aparece
    cooccurrence: np.ndarray         # matriz forma x forma (coocorrência em UCEs)
    similarity: np.ndarray           # índice de associação escolhido
    mst_edges: list[tuple[int, int, float]]   # (i, j, peso) da árvore máxima
    communities: np.ndarray | None   # comunidade por forma; None sem igraph
    index: str
    detection: CommunityDetection    # como a partição foi escolhida
    #: aviso do binomial ou do binomial_z; None nos demais índices
    index_warning: similitude_indices.AvisoIndice | None = None
    #: (i, j, peso) do grafo desenhado; a árvore máxima no padrão
    edges: list[tuple[int, int, float]] | None = None
    #: índices das formas que ficam no grafo desenhado, em ordem crescente
    nodes: list[int] | None = None
    grafo: str = GRAPH_TREE          # "arvore" ou "completo"
    comunidades: str = COMMUNITY_ALGORITHM   # "louvain" ou "edge_betweenness"
    seuil: float | None = None       # limiar de aresta; None quando desligado
    #: aviso do limiar igual ou acima do máximo; None nos demais casos
    seuil_warning: str | None = None

    @property
    def removed_forms(self) -> list[str]:
        """Formas que o limiar tirou do grafo desenhado, na ordem das colunas."""
        if self.nodes is None:
            return []
        kept = set(self.nodes)
        return [form for k, form in enumerate(self.forms) if k not in kept]


@dataclass
class ThresholdResult:
    """Grafo depois do limiar de aresta."""

    edges: list[tuple[int, int, float]]   # arestas que ficam
    nodes: list[int]                      # formas que ficam, em ordem crescente
    ignored: bool                         # limiar igual ou acima do máximo


def cooccurrence_matrix(binary: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Coocorrência forma x forma a partir da matriz binária UCE x forma."""
    binary = (np.asarray(binary) > 0).astype(float)   # garante binarização
    cooc = binary.T @ binary                           # a[i,j] = UCEs com i e j
    frequency = np.diag(cooc).copy()
    return cooc, frequency


def top_form_indices(
    frequency: np.ndarray, forms: list[str], top: int
) -> np.ndarray:
    """Formas do ``--top``: as mais frequentes, com desempate pela forma.

    As formas ficam em ordem de frequência (número de UCEs) decrescente. No
    empate de frequência, decide a forma em NFC comparada por ponto de código
    (a comparação de ``str`` do Python, sem locale), a mesma regra do mapa de
    calor (``extras.HEATMAP_SORT_FORM``). Assim "ácido" vem depois de "zinco",
    e a forma em NFD empata com a mesma forma em NFC. Duas colunas com a mesma
    forma depois da NFC ficam na ordem das colunas (ordenação estável). Entram
    as ``top`` primeiras. Antes da v1.38 do catálogo, o corte usava o
    ``argsort`` não estável do numpy, e o empate na fronteira não tinha regra.

    Args:
        frequency: número de UCEs de cada forma, na ordem das colunas.
        forms: forma de cada coluna, na mesma ordem.
        top: número máximo de formas.

    Returns:
        Índices das formas escolhidas, em ordem crescente.

    Raises:
        SimilitudeError: formas e frequências de tamanhos diferentes.
    """
    frequency = np.asarray(frequency)
    if len(forms) != len(frequency):
        raise SimilitudeError(TOP_LENGTH_ERROR.format(
            forms=len(forms), frequency=len(frequency)))
    order = sorted(range(len(frequency)), key=lambda k: (
        -int(frequency[k]), unicodedata.normalize(TOP_SORT_FORM, forms[k])))
    return np.sort(np.array(order[:top], dtype=int))


def association_matrix(
    cooc: np.ndarray, frequency: np.ndarray, n_uce: int, index: str = "cooccurrence"
) -> np.ndarray:
    """Índice de associação entre formas a partir da 2x2 (a, b, c, d) correta.

    Args:
        cooc: coocorrência forma x forma em UCEs.
        frequency: número de UCEs em que cada forma aparece.
        n_uce: número de UCEs (N da tabela 2x2, ``nrow``).
        index: nome Python do índice (``similitude_indices.INDICES``).

    Returns:
        Matriz forma x forma finita, simétrica e com diagonal 0.

    Raises:
        SimilitudeError: índice desconhecido.
    """
    tabela = similitude_indices.tabela_2x2(cooc, frequency, n_uce)
    return similitude_indices.matriz_indice(index, tabela)


def complete_graph_edges(
    similarity: np.ndarray,
) -> list[tuple[int, int, float]]:
    """Grafo completo: todo par de formas com peso positivo.

    Segue a regra de positividade da árvore máxima: o par de peso zero ou
    negativo não vira aresta. O oficial (``simi.R:140``) cria aresta para todo
    valor diferente de zero.

    Args:
        similarity: matriz forma x forma simétrica do índice.

    Returns:
        Arestas (i, j, peso) com i < j, na ordem das linhas e depois das colunas.
    """
    rows, cols = np.nonzero(np.triu(similarity, k=1) > 0)
    return [(int(i), int(j), float(similarity[i, j])) for i, j in zip(rows, cols)]


def graph_edges(
    similarity: np.ndarray, grafo: str, index: str,
) -> tuple[list[tuple[int, int, float]], list[tuple[int, int, float]]]:
    """Arestas da árvore máxima e do grafo escolhido.

    Args:
        similarity: matriz forma x forma do índice.
        grafo: ``"arvore"`` ou ``"completo"``.
        index: nome Python do índice, que decide o desempate da árvore
            (``maximum_spanning_tree``).

    Returns:
        A árvore máxima e as arestas do grafo escolhido (a própria árvore no
        padrão).

    Raises:
        SimilitudeError: tipo de grafo desconhecido.
    """
    validate_graph(grafo)
    tree = maximum_spanning_tree(similarity, index)
    if grafo == GRAPH_TREE:
        return tree, tree
    return tree, complete_graph_edges(similarity)


def validate_graph(grafo: str) -> None:
    """Confere o tipo de grafo.

    Args:
        grafo: nome recebido.

    Raises:
        SimilitudeError: nome fora de ``GRAPHS``.
    """
    if grafo not in GRAPHS:
        raise SimilitudeError(
            f"grafo desconhecido: {grafo!r}; use um de {', '.join(GRAPHS)}")


def apply_threshold(
    n_nodes: int,
    edges: list[tuple[int, int, float]],
    seuil: float | None,
    maximum: float,
    weight_as_r: Callable[[float], float] | None = None,
) -> ThresholdResult:
    """Limiar de aresta como o ``seuil`` do oficial (``simi.R:159-170``).

    Tira as arestas de peso menor ou igual ao limiar e, depois, toda forma sem
    aresta, inclusive a que já estava solta antes do limiar. Se o limiar for
    igual ou maior que o maior valor do índice, o oficial o troca por -Inf:
    nenhuma aresta sai, mas as formas sem aresta saem do mesmo jeito.

    Args:
        n_nodes: número de formas.
        edges: arestas (i, j, peso) do grafo escolhido.
        seuil: limiar; None desliga o limiar e mantém o grafo inteiro.
        maximum: maior valor da matriz do índice.
        weight_as_r: peso que o R compara com o limiar, a partir do peso da
            aresta (``tree_weight_as_r`` na árvore). None compara o próprio
            peso, como no grafo completo.

    Returns:
        Arestas e formas que ficam, e se o limiar foi ignorado.
    """
    if seuil is None:
        return ThresholdResult(list(edges), list(range(n_nodes)), ignored=False)
    ignored = seuil >= maximum
    compared = weight_as_r or (lambda weight: weight)
    kept = (list(edges) if ignored
            else [e for e in edges if compared(e[2]) > seuil])
    linked = {node for i, j, _ in kept for node in (i, j)}
    return ThresholdResult(kept, sorted(linked), ignored=ignored)


def tree_weight_as_r(index: str) -> Callable[[float], float]:
    """Peso que o ``do.simi`` guarda na árvore máxima, para o limiar.

    O oficial (``simi.R:141-155``) troca o peso por ``1 / w`` na coocorrência e
    por ``1 - w`` nos demais índices, tira a árvore e desfaz a troca. O peso
    desfeito pode diferir do original na última casa (``1 / (1 / 49)`` vale
    49,000000000000007), e é ele que o limiar compara.

    Args:
        index: nome Python do índice.

    Returns:
        Função do peso original para o peso desfeito.
    """
    if index == TREE_INVERSE_INDEX:
        return lambda weight: 1 / (1 / weight)
    return lambda weight: 1 - (1 - weight)


def tree_key_as_r(index: str) -> Callable[[np.ndarray], np.ndarray]:
    """Peso trocado que o ``do.simi`` dá à árvore mínima.

    O oficial (``simi.R:141-147``) troca o peso por ``1 / w`` na coocorrência
    e por ``1 - w`` nos demais índices. Dois pesos diferentes podem dar o mesmo
    peso trocado (``1 - 0,30000000000000004`` e ``1 - 0,3`` valem 0,7), e o
    empate da árvore se decide sobre o peso trocado.

    Args:
        index: nome Python do índice.

    Returns:
        Função dos pesos originais para os pesos trocados.
    """
    if index == TREE_INVERSE_INDEX:
        return lambda weights: 1.0 / weights
    return lambda weights: 1.0 - weights


def maximum_spanning_tree(
    similarity: np.ndarray, index: str,
) -> list[tuple[int, int, float]]:
    """Árvore máxima como o ``do.simi`` do IRaMuTeQ, também no empate de peso.

    Refaz o caminho do oficial (``simi.R:136-157``) com o igraph 2.3.1 do R:
    ``graph.adjacency(mode = "lower")`` numera as arestas pela forma de maior
    índice e, dentro dela, pela de menor índice. O peso vira ``1 / w`` ou
    ``1 - w`` (``tree_key_as_r``), e o ``minimum.spanning.tree`` roda o Prim
    do igraph (``_prim_like_igraph``). Só par de peso positivo vira aresta,
    regra deste projeto (README, Índices de associação da similitude).

    Args:
        similarity: matriz forma x forma do índice, simétrica.
        index: nome Python do índice, que decide a troca do peso.

    Returns:
        Arestas (i, j, peso) com i < j, em ordem de (i, j), e o peso da matriz.
    """
    sim = np.asarray(similarity, dtype=float)
    high, low = np.nonzero(np.tril(sim, k=-1) > 0)   # ordem do mode = "lower"
    weights = sim[high, low]
    keys = tree_key_as_r(index)(weights)
    chosen = _prim_like_igraph(len(sim), low, high, keys)
    tree = [(int(low[e]), int(high[e]), float(weights[e])) for e in chosen]
    return sorted(tree)


def _prim_like_igraph(
    n_nodes: int, low: np.ndarray, high: np.ndarray, keys: np.ndarray,
) -> list[int]:
    """Prim do igraph (``igraph_i_minimum_spanning_tree_prim``) sobre as chaves.

    Parte de cada forma ainda fora da árvore, na ordem dos índices, e põe no
    heap as arestas dela para formas de fora, na ordem do vizinho. Tira do
    heap a de menor chave e, se ela leva a uma forma nova, a forma entra e as
    arestas dela vão ao heap. O empate se decide pelo heap do igraph
    (``_IgraphHeap``). Código C de referência: ``src/misc/spanning_trees.c``
    do igraph 0.10.16. A regra foi conferida contra o R no fixture ``arv_*``.

    Args:
        n_nodes: número de formas.
        low: forma de menor índice de cada aresta.
        high: forma de maior índice de cada aresta.
        keys: peso trocado de cada aresta (menor entra antes).

    Returns:
        Índices das arestas da árvore, na ordem em que entraram.
    """
    incident: list[list[tuple[int, int]]] = [[] for _ in range(n_nodes)]
    for edge, (a, b) in enumerate(zip(low.tolist(), high.tolist())):
        incident[a].append((b, edge))
        incident[b].append((a, edge))
    # As arestas chegam em ordem de (maior, menor), e cada lista já sai pelo
    # vizinho. A ordenação fica como defesa, se a numeração mudar.
    for edges in incident:
        edges.sort()
    key_list = keys.tolist()
    added = [False] * n_nodes
    chosen: list[int] = []
    heap = _IgraphHeap()

    def _push_edges_of(node: int) -> None:
        for neighbor, edge in incident[node]:
            if not added[neighbor]:
                heap.push(-key_list[edge], node, edge)

    for start in range(n_nodes):
        if added[start]:
            continue
        added[start] = True
        _push_edges_of(start)
        while heap:
            origin, edge = heap.pop_max()
            target = int(high[edge]) if origin == low[edge] else int(low[edge])
            if not added[target]:
                added[target] = True
                chosen.append(edge)
                _push_edges_of(target)
    return chosen


class _IgraphHeap:
    """Heap binário de máximo como o ``igraph_d_indheap_t`` do igraph.

    Guarda (valor, forma de origem, aresta). O desempate segue o igraph, que
    não compara as arestas: ao subir, o elemento novo passa o pai de mesmo
    valor (só para quando é estritamente menor), e ao descer, no empate entre
    os dois filhos, vai para o da esquerda. Código C de referência:
    ``src/core/indheap.c`` do igraph 0.10.16.
    """

    def __init__(self) -> None:
        self._values: list[float] = []
        self._items: list[tuple[int, int]] = []

    def __bool__(self) -> bool:
        """Verdadeiro enquanto houver elemento no heap."""
        return bool(self._values)

    def push(self, value: float, origin: int, edge: int) -> None:
        """Põe um elemento e o sobe, como o ``igraph_d_indheap_push``.

        A subida (``igraph_d_indheap_i_shift_up``) troca com o pai enquanto o
        elemento não for estritamente menor que ele.

        Args:
            value: chave do elemento (menos o peso trocado da aresta).
            origin: forma de onde a aresta saiu.
            edge: índice da aresta.
        """
        self._values.append(value)
        self._items.append((origin, edge))
        node = len(self._values) - 1
        while node > 0:
            parent = (node + 1) // 2 - 1
            if self._values[node] < self._values[parent]:
                break
            self._swap(node, parent)
            node = parent

    def pop_max(self) -> tuple[int, int]:
        """Tira o topo, como o ``igraph_d_indheap_delete_max``.

        Troca o topo com o último, tira o último e afunda o novo topo.

        Returns:
            Forma de origem e índice da aresta do elemento tirado.
        """
        top = self._items[0]
        self._swap(0, len(self._values) - 1)
        self._values.pop()
        self._items.pop()
        self._sink(0)
        return top

    def _sink(self, node: int) -> None:
        """Afunda um elemento como o ``igraph_d_indheap_i_sink``.

        Escolhe o filho da esquerda quando ele é maior ou igual ao da direita,
        e só troca quando o elemento é estritamente menor que esse filho.
        """
        size = len(self._values)
        while True:
            left = (node + 1) * 2 - 1
            right = left + 1
            if left >= size:
                return
            child = (left if right == size
                     or self._values[left] >= self._values[right] else right)
            if not self._values[node] < self._values[child]:
                return
            self._swap(node, child)
            node = child

    def _swap(self, a: int, b: int) -> None:
        """Troca duas posições do heap (``igraph_d_indheap_i_switch``)."""
        values, items = self._values, self._items
        values[a], values[b] = values[b], values[a]
        items[a], items[b] = items[b], items[a]


def detect_communities(
    n_nodes: int,
    edges: list[tuple[int, int, float]],
    algorithm: str = COMMUNITY_ALGORITHM,
) -> CommunityDetection:
    """Comunidades (Louvain ou edge betweenness via igraph) sobre o grafo.

    No Louvain, roda LOUVAIN_RESTARTS reinícios, cada um com semente própria, e
    fica com a partição de maior modularidade. No empate vale o primeiro
    reinício. O estado do ``random`` global não muda o resultado. O edge
    betweenness não sorteia nada (``_edge_betweenness_detection``).

    Args:
        n_nodes: número de formas (nós do grafo).
        edges: arestas (i, j, peso) do grafo desenhado.
        algorithm: ``"louvain"`` (padrão) ou ``"edge_betweenness"``.

    Returns:
        Partição escolhida e, no Louvain, quantos reinícios chegaram a ela e
        cada reinício (``runs``, para a sensibilidade de RN-21). Sem o igraph,
        partição None e algoritmo "ausente".

    Raises:
        SimilitudeError: algoritmo desconhecido.
    """
    validate_community_algorithm(algorithm)
    try:
        import igraph
    except ImportError:
        return _missing_detection(algorithm)
    g = igraph.Graph(n=n_nodes, edges=[(i, j) for i, j, _ in edges])
    g.es["weight"] = [w for _, _, w in edges]
    if g.ecount() == 0:
        return _no_detection(n_nodes, algorithm)
    if algorithm == EDGE_BETWEENNESS_ALGORITHM:
        return _edge_betweenness_detection(igraph, n_nodes, edges)
    seeds = [LOUVAIN_SEED_BASE + k for k in range(LOUVAIN_RESTARTS)]
    runs = [_louvain_run(igraph, g, seed) for seed in seeds]
    best_partition, best_modularity = runs[0]
    for partition, modularity in runs[1:]:
        if modularity > best_modularity + MODULARITY_TOLERANCE:
            best_partition, best_modularity = partition, modularity
    return CommunityDetection(
        membership=np.asarray(best_partition, dtype=int),
        algorithm=COMMUNITY_ALGORITHM,
        restarts=LOUVAIN_RESTARTS,
        restarts_best=sum(partition == best_partition for partition, _ in runs),
        modularity=float(best_modularity),
        runs=tuple(LouvainRun(seed, partition, float(modularity))
                   for seed, (partition, modularity) in zip(seeds, runs)),
    )


def validate_community_algorithm(algorithm: str) -> None:
    """Confere o algoritmo de comunidades.

    Args:
        algorithm: nome recebido.

    Raises:
        SimilitudeError: nome fora de ``COMMUNITY_ALGORITHMS``.
    """
    if algorithm not in COMMUNITY_ALGORITHMS:
        raise SimilitudeError(
            f"algoritmo de comunidades desconhecido: {algorithm!r}; use um de "
            f"{', '.join(COMMUNITY_ALGORITHMS)}")


def edge_betweenness_removals(
    igraph_module: types.ModuleType, n_nodes: int, edges: list[tuple[int, int, float]],
) -> list[int]:
    """Ordem em que o edge betweenness (Girvan e Newman) tira as arestas.

    Como o ``cluster_edge_betweenness`` do igraph 2.3.1 do R, que o oficial
    chama sobre o grafo com o atributo ``weight``: o peso entra como
    comprimento da aresta nos caminhos mínimos. A cada passo sai a aresta de
    maior intermediação no grafo que sobrou, e no empate a de menor índice.
    O python-igraph 1.0 lê o peso de outro jeito (razão entre intermediação e
    peso), por isso o laço fica aqui e o igraph só calcula a intermediação.

    Args:
        igraph_module: o módulo igraph importado.
        n_nodes: número de formas.
        edges: arestas (i, j, peso), com peso positivo.

    Returns:
        Índices das arestas em ``edges``, na ordem de remoção.
    """
    graph = igraph_module.Graph(n=n_nodes, edges=[(i, j) for i, j, _ in edges])
    weights = [w for _, _, w in edges]
    alive = list(range(len(edges)))
    order: list[int] = []
    while alive:
        betweenness = graph.edge_betweenness(directed=False, weights=weights)
        position = betweenness.index(max(betweenness))
        order.append(alive.pop(position))
        weights.pop(position)
        graph.delete_edges(position)
    return order


def _edge_betweenness_detection(
    igraph_module: types.ModuleType, n_nodes: int, edges: list[tuple[int, int, float]],
) -> CommunityDetection:
    """Corta o dendrograma do edge betweenness na maior modularidade.

    As arestas voltam na ordem inversa da remoção, e cada uma que liga dois
    grupos é uma fusão, como os ``merges`` do igraph. A modularidade ponderada
    de cada passo é a do grafo inteiro. Vale o primeiro passo de maior
    modularidade (mais comunidades no empate), como o ``which.max`` do R.

    Args:
        igraph_module: o módulo igraph importado.
        n_nodes: número de formas.
        edges: arestas (i, j, peso) do grafo desenhado.

    Returns:
        A partição em rótulos canônicos, sem reinícios.
    """
    graph = igraph_module.Graph(n=n_nodes, edges=[(i, j) for i, j, _ in edges])
    weights = [w for _, _, w in edges]
    group = list(range(n_nodes))
    best = tuple(group)
    best_modularity = graph.modularity(list(best), weights=weights)
    for k in reversed(edge_betweenness_removals(igraph_module, n_nodes, edges)):
        i, j, _ = edges[k]
        old, new = group[j], group[i]
        if old == new:
            continue
        group = [new if g == old else g for g in group]
        modularity = graph.modularity(group, weights=weights)
        if modularity > best_modularity + MODULARITY_TOLERANCE:
            best, best_modularity = tuple(group), modularity
    return CommunityDetection(
        membership=np.asarray(_canonical_labels(list(best)), dtype=int),
        algorithm=EDGE_BETWEENNESS_ALGORITHM,
        restarts=0,
        restarts_best=0,
        modularity=float(best_modularity),
        requested=EDGE_BETWEENNESS_ALGORITHM,
    )


def _louvain_run(igraph_module, graph, seed: int) -> tuple[tuple[int, ...], float]:
    """Um reinício do Louvain com gerador próprio; devolve o gerador global depois.

    Args:
        igraph_module: o módulo igraph importado.
        graph: grafo igraph com o atributo de aresta ``weight``.
        seed: semente deste reinício.

    Returns:
        Partição em rótulos canônicos e a sua modularidade ponderada.
    """
    igraph_module.set_random_number_generator(random.Random(seed))
    try:
        membership = graph.community_multilevel(weights="weight").membership
    finally:
        igraph_module.set_random_number_generator(random)
    modularity = graph.modularity(membership, weights="weight")
    return _canonical_labels(membership), modularity


def _canonical_labels(membership: list[int]) -> tuple[int, ...]:
    """Renumera as comunidades pela ordem em que a primeira forma de cada uma aparece.

    O igraph pode dar números diferentes à mesma partição em reinícios
    diferentes. Com a renumeração, partições iguais têm rótulos iguais.

    Args:
        membership: comunidade por forma, como o igraph devolve.

    Returns:
        Comunidade por forma, com 0 para a comunidade da primeira forma.
    """
    labels: dict[int, int] = {}
    return tuple(labels.setdefault(c, len(labels)) for c in membership)


def _no_detection(
    n_nodes: int, requested: str = COMMUNITY_ALGORITHM,
) -> CommunityDetection:
    """Todas as formas numa comunidade só: o grafo não tem arestas."""
    return CommunityDetection(
        membership=np.zeros(n_nodes, dtype=int),
        algorithm=NO_COMMUNITY_ALGORITHM,
        restarts=0,
        restarts_best=0,
        modularity=None,
        requested=requested,
    )


def _missing_detection(requested: str = COMMUNITY_ALGORITHM) -> CommunityDetection:
    """Comunidades ausentes: o igraph não está instalado."""
    return CommunityDetection(
        membership=None,
        algorithm=MISSING_COMMUNITY_ALGORITHM,
        restarts=0,
        restarts_best=0,
        modularity=None,
        requested=requested,
    )


def build_similitude(
    binary: np.ndarray,
    forms: list[str],
    n_uce: int,
    index: str = "cooccurrence",
    grafo: str = GRAPH_TREE,
    seuil: float | None = None,
    comunidades: str = COMMUNITY_ALGORITHM,
    pesos: np.ndarray | None = None,
) -> SimilitudeGraph:
    """Pipeline completo: coocorrência, associação, grafo e comunidades.

    Args:
        binary: matriz binária UCE x forma.
        forms: formas, na ordem das colunas.
        n_uce: número de UCEs.
        index: nome Python do índice de associação.
        grafo: ``"arvore"`` (árvore máxima, padrão) ou ``"completo"``.
        seuil: limiar de aresta (``apply_threshold``); None desliga.
        comunidades: ``"louvain"`` (padrão) ou ``"edge_betweenness"``.
        pesos: matriz forma x forma que toma o lugar do índice como peso (a
            contagem por janela de ``similitude_janela``, RN-22); None usa o
            índice. Só vale com a coocorrência, e a ``cooccurrence`` do
            resultado continua a co-presença por UCE.

    Returns:
        O grafo, com o aviso do índice quando ele tem um. A árvore máxima fica
        em ``mst_edges`` inteira, também no grafo completo e com limiar, para o
        cruzamento com o R. As comunidades saem do grafo depois do limiar, e a
        forma tirada fica com ``NO_COMMUNITY``.

    Raises:
        SimilitudeError: índice, tipo de grafo ou algoritmo de comunidades
            desconhecido, limiar que não deixa nenhuma forma no grafo, ou
            ``pesos`` com outro índice que não a coocorrência.
    """
    validate_graph(grafo)
    validate_community_algorithm(comunidades)
    cooc, frequency = cooccurrence_matrix(binary)
    tabela = similitude_indices.tabela_2x2(cooc, frequency, n_uce)
    if pesos is None:
        cru = similitude_indices.indice_cru(index, tabela)
    else:
        similitude_indices.validar_indice(index)
        similitude_janela.validar_indice_da_janela(index)
        cru = np.asarray(pesos, dtype=float)
    sim = similitude_indices.finalizar_matriz(cru)
    selection = select_graph(sim, grafo, seuil, index)
    tree, kept, maximum = selection.tree, selection.kept, selection.maximum
    detection = detect_communities(
        len(kept.nodes), community_edges(kept, comunidades), comunidades)
    return SimilitudeGraph(
        forms=forms, frequency=frequency, cooccurrence=cooc, similarity=sim,
        mst_edges=tree,
        communities=_spread_communities(detection.membership, kept.nodes,
                                         len(forms)),
        index=index, detection=detection,
        index_warning=similitude_indices.aviso_do_indice(index, tabela, cru),
        edges=kept.edges, nodes=kept.nodes, grafo=grafo,
        comunidades=comunidades, seuil=seuil,
        seuil_warning=(
            SEUIL_IGNORED_WARNING.format(
                seuil=seuil, maximum=round(maximum, SEUIL_WARNING_DECIMALS))
            if kept.ignored else None),
    )


@dataclass
class GraphSelection:
    """Grafo escolhido a partir da matriz do índice, antes das comunidades."""

    tree: list[tuple[int, int, float]]   # árvore máxima inteira
    kept: ThresholdResult                # grafo escolhido depois do limiar
    maximum: float                       # maior valor da matriz do índice


def select_graph(
    similarity: np.ndarray, grafo: str, seuil: float | None, index: str,
) -> GraphSelection:
    """Árvore ou grafo completo, com o limiar, a partir da matriz do índice.

    Args:
        similarity: matriz forma x forma do índice, já finalizada.
        grafo: ``"arvore"`` ou ``"completo"``.
        seuil: limiar de aresta; None desliga.
        index: nome Python do índice, que decide o desempate da árvore
            (``maximum_spanning_tree``) e o peso comparado com o limiar na
            árvore (``tree_weight_as_r``).

    Returns:
        A árvore máxima inteira, o grafo escolhido depois do limiar e o maior
        valor da matriz.

    Raises:
        SimilitudeError: tipo de grafo desconhecido ou limiar que não deixa
            nenhuma forma no grafo.
    """
    tree, edges = graph_edges(similarity, grafo, index)
    maximum = float(similarity.max()) if similarity.size else 0.0
    kept = apply_threshold(
        len(similarity), edges, seuil, maximum,
        tree_weight_as_r(index) if grafo == GRAPH_TREE else None)
    if not kept.nodes:
        raise SimilitudeError(
            f"o limiar {seuil} não deixa nenhuma forma no grafo; "
            "nenhum par tem índice positivo acima dele")
    return GraphSelection(tree=tree, kept=kept, maximum=maximum)


def community_edges(
    kept: ThresholdResult, algorithm: str,
) -> list[tuple[int, int, float]]:
    """Arestas do grafo depois do limiar, renumeradas para a detecção.

    No edge betweenness a ordem das arestas decide o desempate da
    intermediação, e elas vão na ordem do ``g.toplot`` do oficial
    (``edge_order_like_r``). No Louvain a ordem fica a de sempre.

    Args:
        kept: grafo depois do limiar.
        algorithm: algoritmo de comunidades.

    Returns:
        Arestas (i, j, peso) com as formas renumeradas de 0 em diante, na
        ordem de ``kept.nodes``.
    """
    edges = kept.edges
    if algorithm == EDGE_BETWEENNESS_ALGORITHM:
        edges = edge_order_like_r(edges)
    position = {node: k for k, node in enumerate(kept.nodes)}
    return [(position[i], position[j], w) for i, j, w in edges]


def edge_order_like_r(
    edges: list[tuple[int, int, float]],
) -> list[tuple[int, int, float]]:
    """Ordena as arestas como o ``graph.adjacency(mode = "lower")`` do R.

    O R percorre o triângulo inferior por coluna: a aresta entra pela forma de
    maior índice e, dentro dela, pela de menor índice. O ``mst`` do igraph
    guarda essa ordem, e o limiar e a retirada de formas também.

    Args:
        edges: arestas (i, j, peso) em qualquer ordem.

    Returns:
        As mesmas arestas, com i < j, em ordem de (j, i).
    """
    pairs = [(min(i, j), max(i, j), w) for i, j, w in edges]
    return sorted(pairs, key=lambda e: (e[1], e[0]))


def _spread_communities(
    membership: np.ndarray | None, nodes: list[int], n_forms: int,
) -> np.ndarray | None:
    """Leva a partição do grafo depois do limiar para todas as formas.

    Args:
        membership: comunidade de cada forma que ficou; None sem igraph.
        nodes: índices das formas que ficaram.
        n_forms: número de formas antes do limiar.

    Returns:
        Comunidade por forma, com ``NO_COMMUNITY`` nas formas tiradas, ou
        None sem igraph. Sem forma tirada, a própria partição.
    """
    if membership is None or len(nodes) == n_forms:
        return membership
    spread = np.full(n_forms, NO_COMMUNITY, dtype=int)
    spread[nodes] = membership
    return spread
