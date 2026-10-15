"""Análise de similitude (redes de coocorrência de formas) -- método IRaMuTeQ.

Correções em relação ao ``simi.R`` original:

* célula ``d`` da tabela 2x2 = ``N - a - b - c`` com N = nº de UCEs (``nrow``),
  e não ``ncol`` (nº de formas), que produzia ``d`` errado/negativo;
* a matriz de coocorrência é construída a partir da matriz BINÁRIA (presença por
  UCE), e não de contagens, evitando inflar as arestas;
* coeficientes (jaccard, dice, cosseno, phi) bem definidos sobre a 2x2 correta.

A árvore máxima (``arbre maximum``) é o grafo de similitude canônico: liga todas
as formas pelos vínculos mais fortes sem ciclos.

As comunidades saem do Louvain com reinícios de semente fixa. O Louvain do igraph
sorteia a ordem dos nós, e a mesma árvore dava partições diferentes a cada
execução. Fica a partição de maior modularidade entre os reinícios.

Sem o igraph, as comunidades ficam ausentes (None). Antes todas as formas caíam
na comunidade 0, e a saída parecia um resultado de uma comunidade só.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import numpy as np
from scipy.sparse.csgraph import minimum_spanning_tree

#: Índices de associação suportados.
INDICES = ("cooccurrence", "jaccard", "dice", "cosine", "phi")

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
NO_COMMUNITY_ALGORITHM = "nenhum"
MISSING_COMMUNITY_ALGORITHM = "ausente"
#: Aviso das saídas quando o igraph não está instalado.
MISSING_IGRAPH_WARNING = (
    "python-igraph não instalado; comunidades de Louvain não calculadas"
)


@dataclass
class CommunityDetection:
    """Partição escolhida entre os reinícios do Louvain."""

    membership: np.ndarray | None  # comunidade por forma; None sem igraph
    algorithm: str               # "louvain", "nenhum" sem arestas, "ausente" sem igraph
    restarts: int                # reinícios executados
    restarts_best: int           # reinícios que chegaram à partição escolhida
    modularity: float | None     # modularidade ponderada da partição escolhida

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
                MISSING_IGRAPH_WARNING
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


def cooccurrence_matrix(binary: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Coocorrência forma x forma a partir da matriz binária UCE x forma."""
    binary = (np.asarray(binary) > 0).astype(float)   # garante binarização
    cooc = binary.T @ binary                           # a[i,j] = UCEs com i e j
    frequency = np.diag(cooc).copy()
    return cooc, frequency


def association_matrix(
    cooc: np.ndarray, frequency: np.ndarray, n_uce: int, index: str = "cooccurrence"
) -> np.ndarray:
    """Índice de associação entre formas a partir da 2x2 (a,b,c,d) CORRETA."""
    if index not in INDICES:
        raise ValueError(f"Índice desconhecido: {index}")
    a = cooc.astype(float)
    fi = frequency[:, None]
    fj = frequency[None, :]
    b = fi - a
    c = fj - a
    d = n_uce - a - b - c            # CORREÇÃO: N de UCEs (nrow), não nº de formas
    with np.errstate(divide="ignore", invalid="ignore"):
        if index == "cooccurrence":
            sim = a.copy()
        elif index == "jaccard":
            sim = a / (a + b + c)
        elif index == "dice":
            sim = 2 * a / (2 * a + b + c)
        elif index == "cosine":
            sim = a / np.sqrt((a + b) * (a + c))
        else:  # phi (precisa de d correto)
            num = a * d - b * c
            den = np.sqrt((a + b) * (c + d) * (a + c) * (b + d))
            sim = num / den
    sim = np.nan_to_num(sim, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(sim, 0.0)
    return sim


def maximum_spanning_tree(similarity: np.ndarray) -> list[tuple[int, int, float]]:
    """Árvore máxima: MST sobre o negativo da similaridade (apenas pesos > 0)."""
    sim = np.where(similarity > 0, similarity, 0.0)
    mst = minimum_spanning_tree(-sim)        # minimiza -sim = maximiza sim
    coo = mst.tocoo()
    edges = [(int(i), int(j), float(-w)) for i, j, w in zip(coo.row, coo.col, coo.data)]
    return edges


def detect_communities(
    n_nodes: int, edges: list[tuple[int, int, float]]
) -> CommunityDetection:
    """Comunidades (Louvain via igraph) sobre o grafo da árvore máxima.

    Roda LOUVAIN_RESTARTS reinícios, cada um com semente própria, e fica com a
    partição de maior modularidade. No empate vale o primeiro reinício. O
    estado do ``random`` global não muda o resultado.

    Args:
        n_nodes: número de formas (nós do grafo).
        edges: arestas (i, j, peso) da árvore máxima.

    Returns:
        Partição escolhida e quantos reinícios chegaram a ela. Sem o igraph,
        partição None e algoritmo "ausente".
    """
    try:
        import igraph
    except ImportError:
        return _missing_detection()
    g = igraph.Graph(n=n_nodes, edges=[(i, j) for i, j, _ in edges])
    g.es["weight"] = [w for _, _, w in edges]
    if g.ecount() == 0:
        return _no_detection(n_nodes)
    runs = [_louvain_run(igraph, g, LOUVAIN_SEED_BASE + k)
            for k in range(LOUVAIN_RESTARTS)]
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


def _no_detection(n_nodes: int) -> CommunityDetection:
    """Todas as formas numa comunidade só: a árvore não tem arestas."""
    return CommunityDetection(
        membership=np.zeros(n_nodes, dtype=int),
        algorithm=NO_COMMUNITY_ALGORITHM,
        restarts=0,
        restarts_best=0,
        modularity=None,
    )


def _missing_detection() -> CommunityDetection:
    """Comunidades ausentes: o igraph não está instalado."""
    return CommunityDetection(
        membership=None,
        algorithm=MISSING_COMMUNITY_ALGORITHM,
        restarts=0,
        restarts_best=0,
        modularity=None,
    )


def build_similitude(
    binary: np.ndarray,
    forms: list[str],
    n_uce: int,
    index: str = "cooccurrence",
) -> SimilitudeGraph:
    """Pipeline completo: coocorrência -> associação -> árvore máxima -> comunidades."""
    cooc, frequency = cooccurrence_matrix(binary)
    sim = association_matrix(cooc, frequency, n_uce, index=index)
    edges = maximum_spanning_tree(sim)
    detection = detect_communities(len(forms), edges)
    return SimilitudeGraph(
        forms=forms, frequency=frequency, cooccurrence=cooc, similarity=sim,
        mst_edges=edges, communities=detection.membership, index=index,
        detection=detection,
    )


def phi_buggy_vs_correct(
    cooc: np.ndarray, frequency: np.ndarray, n_uce: int, n_forms: int
) -> dict:
    """Demonstra o bug do simi.R: d = nº de formas (errado) vs N de UCEs (correto)."""
    a = cooc.astype(float)
    b = frequency[:, None] - a
    c = frequency[None, :] - a

    def phi(d):
        with np.errstate(divide="ignore", invalid="ignore"):
            num = a * d - b * c
            den = np.sqrt((a + b) * (c + d) * (a + c) * (b + d))
            return np.nan_to_num(num / den, nan=0.0, posinf=0.0, neginf=0.0)

    correct = phi(n_uce - a - b - c)        # d com nrow (UCEs) -- correto
    buggy = phi(n_forms - a - b - c)        # d com ncol (formas) -- bug original
    off = np.triu_indices_from(a, k=1)
    diff = np.abs(correct[off] - buggy[off])
    n_neg_buggy = int(np.sum((n_forms - a - b - c)[off] < 0))
    return {
        "max_abs_diff_phi": round(float(diff.max()) if diff.size else 0.0, 4),
        "mean_abs_diff_phi": round(float(diff.mean()) if diff.size else 0.0, 4),
        "n_pairs_d_negative_no_bug": n_neg_buggy,
    }
