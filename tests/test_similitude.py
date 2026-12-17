# Requisitos: RN-07, RN-19, RN-21, RN-22, RNF-01
"""Testes da similitude: Louvain com reinícios fixos e partição reprodutível.

Sem o igraph, as comunidades ficam marcadas como ausentes, nunca como 0.

O igraph fica fora do teste. O módulo falso imita o que importa do original:
sem gerador definido, sorteia pelo ``random`` global do Python, e com
``set_random_number_generator`` passa a sortear pelo gerador recebido.
"""

from __future__ import annotations

import random
import sys
import types
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import extras, similitude
from labiialex_pipeline.errors import SimilitudeError

HIGH = [0, 0, 1, 1, 2, 2]
HIGH_RELABELED = [2, 2, 0, 0, 1, 1]
LOW = [0, 0, 1, 1, 1, 2]
TIE = [0, 1, 1, 2, 2, 2]
CHAIN_EDGES = [(0, 1, 1.0), (1, 2, 1.0), (2, 3, 1.0), (3, 4, 1.0), (4, 5, 1.0)]


def _install_fake_igraph(
    monkeypatch: pytest.MonkeyPatch,
    options: list[list[int]],
    scores: dict[tuple[int, ...], float],
) -> None:
    """Põe um igraph falso em sys.modules.

    Cada chamada ao Louvain sorteia um número do gerador corrente e devolve
    ``options[0]`` se ele for menor que 0,5, senão ``options[1]``.
    """
    fake = types.ModuleType("igraph")
    fake.rng = random

    def set_random_number_generator(generator: object) -> None:
        fake.rng = generator

    class _Clustering:
        def __init__(self, membership: list[int]) -> None:
            self.membership = list(membership)

    class Graph:
        def __init__(self, n: int, edges: list[tuple[int, int]]) -> None:
            self.n = n
            self.edges = list(edges)
            self.es: dict[str, list[float]] = {}

        def ecount(self) -> int:
            return len(self.edges)

        def community_multilevel(self, weights: str | None = None) -> _Clustering:
            chosen = options[0] if fake.rng.random() < 0.5 else options[1]
            return _Clustering(chosen)

        def modularity(
            self, membership: list[int], weights: str | None = None,
        ) -> float:
            return scores[tuple(membership)]

    fake.Graph = Graph
    fake.set_random_number_generator = set_random_number_generator
    monkeypatch.setitem(sys.modules, "igraph", fake)


def test_build_similitude_ignores_global_random_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-07 e RNF-01 O sorteio do Louvain não depende do estado global do random."""
    # Arrange: com o random global em 0 o sorteio dá LOW, em 1 dá HIGH
    _install_fake_igraph(monkeypatch, [HIGH, LOW],
                         {tuple(HIGH): 0.5, tuple(LOW): 0.4})
    binary = np.array([
        [1, 1, 0, 0, 0, 0],
        [0, 1, 1, 0, 0, 0],
        [0, 0, 1, 1, 0, 0],
        [0, 0, 0, 1, 1, 0],
        [0, 0, 0, 0, 1, 1],
    ])
    forms = ["a", "b", "c", "d", "e", "f"]

    # Act
    random.seed(0)
    first = similitude.build_similitude(binary, forms, n_uce=5).communities
    random.seed(1)
    second = similitude.build_similitude(binary, forms, n_uce=5).communities

    # Assert
    assert first.tolist() == second.tolist()


def test_detect_communities_picks_highest_modularity_partition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-07 Vale a partição de maior modularidade entre os reinícios."""
    # Arrange: o 1º reinício (semente 0) cai em LOW; 12 dos 20 caem em HIGH
    _install_fake_igraph(monkeypatch, [HIGH, LOW],
                         {tuple(HIGH): 0.5, tuple(LOW): 0.4})

    # Act
    detection = similitude.detect_communities(6, CHAIN_EDGES)

    # Assert
    assert detection.membership.tolist() == HIGH
    assert detection.modularity == 0.5
    assert detection.restarts_best == 12


def test_detect_communities_tie_keeps_first_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-07 No empate de modularidade vale o primeiro reinício."""
    # Arrange: modularidades iguais; o 1º reinício (semente 0) cai em TIE
    _install_fake_igraph(monkeypatch, [HIGH, TIE],
                         {tuple(HIGH): 0.5, tuple(TIE): 0.5})

    # Act
    detection = similitude.detect_communities(6, CHAIN_EDGES)

    # Assert
    assert detection.membership.tolist() == TIE
    assert detection.restarts_best == 8


def test_detect_communities_counts_relabeled_partition_as_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: o igraph pode numerar a mesma partição de outro jeito
    _install_fake_igraph(monkeypatch, [HIGH, HIGH_RELABELED],
                         {tuple(HIGH): 0.5, tuple(HIGH_RELABELED): 0.5})

    # Act
    detection = similitude.detect_communities(6, CHAIN_EDGES)

    # Assert: comunidade 0 é a da primeira forma, e os 20 reinícios concordam
    assert detection.membership.tolist() == HIGH
    assert detection.restarts_best == detection.restarts == 20


def test_detect_communities_keeps_every_louvain_restart(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-21 Cada reinício fica guardado com semente, partição e modularidade."""
    # Arrange: o 1º reinício (semente 0) cai em LOW
    _install_fake_igraph(monkeypatch, [HIGH, LOW],
                         {tuple(HIGH): 0.5, tuple(LOW): 0.4})

    # Act
    detection = similitude.detect_communities(6, CHAIN_EDGES)

    # Assert: sementes 0 a 19, rótulos canônicos, a escolha não muda
    assert [run.seed for run in detection.runs] == list(range(20))
    assert detection.runs[0].membership == tuple(LOW)
    assert detection.runs[0].modularity == 0.4
    assert sum(run.membership == tuple(HIGH) for run in detection.runs) == 12
    assert detection.membership.tolist() == HIGH


def test_detect_communities_summary_ignores_restart_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-21 Os reinícios guardados não entram no simi_comparison.json."""
    # Arrange
    _install_fake_igraph(monkeypatch, [HIGH, LOW],
                         {tuple(HIGH): 0.5, tuple(LOW): 0.4})

    # Act
    summary = similitude.detect_communities(6, CHAIN_EDGES).summary()

    # Assert
    assert set(summary) == {
        "community_algorithm", "community_restarts", "community_restarts_best",
        "community_modularity", "community_stability", "community_warning"}


def test_detect_communities_without_edges_returns_single_community(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _install_fake_igraph(monkeypatch, [HIGH, LOW], {})

    # Act
    detection = similitude.detect_communities(3, [])

    # Assert
    assert detection.membership.tolist() == [0, 0, 0]
    assert (detection.algorithm, detection.restarts, detection.modularity) == (
        "nenhum", 0, None)


def test_detect_communities_without_igraph_marks_communities_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: None em sys.modules faz o import levantar ImportError
    monkeypatch.setitem(sys.modules, "igraph", None)

    # Act
    detection = similitude.detect_communities(3, CHAIN_EDGES[:2])

    # Assert: nenhuma forma recebe uma comunidade 0 que pareça resultado
    assert detection.membership is None
    assert (detection.algorithm, detection.restarts, detection.modularity) == (
        "ausente", 0, None)


def test_build_similitude_without_igraph_leaves_communities_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setitem(sys.modules, "igraph", None)
    binary = np.array([[1, 1, 0], [0, 1, 1], [1, 0, 1]])

    # Act
    graph = similitude.build_similitude(binary, ["a", "b", "c"], n_uce=3)

    # Assert: a árvore máxima sai mesmo sem as comunidades
    assert graph.communities is None
    assert len(graph.mst_edges) == 2


@pytest.mark.parametrize(("fields", "expected"), [
    (
        (np.array([0, 0, 1]), "louvain", 20, 13, 0.677257),
        {"community_algorithm": "louvain", "community_restarts": 20,
         "community_restarts_best": 13, "community_modularity": 0.6773,
         "community_stability": 0.65, "community_warning": None},
    ),
    (
        (np.array([0, 0, 0]), "nenhum", 0, 0, None),
        {"community_algorithm": "nenhum", "community_restarts": 0,
         "community_restarts_best": 0, "community_modularity": None,
         "community_stability": None, "community_warning": None},
    ),
    (
        (None, "ausente", 0, 0, None),
        {"community_algorithm": "ausente", "community_restarts": 0,
         "community_restarts_best": 0, "community_modularity": None,
         "community_stability": None,
         "community_warning": ("python-igraph não instalado; comunidades de "
                               "Louvain não calculadas")},
    ),
], ids=["louvain", "sem_arestas", "sem_igraph"])
def test_community_detection_summary_reports_stability(
    fields: tuple[object, ...], expected: dict[str, object],
) -> None:
    # Arrange
    detection = similitude.CommunityDetection(*fields)

    # Act
    summary = detection.summary()

    # Assert
    assert summary == expected


#: Similaridade de 4 formas: o grafo completo tem 5 arestas positivas, e o par
#: (0, 3) fica de fora por ter valor negativo.
SIMILARITY = np.array([
    [0.0, 0.9, 0.4, -0.2],
    [0.9, 0.0, 0.7, 0.1],
    [0.4, 0.7, 0.0, 0.3],
    [-0.2, 0.1, 0.3, 0.0],
])
#: Matriz binária em que a forma "d" não coocorre com nenhuma outra.
BINARY_WITH_LONE_FORM = np.array([
    [1, 1, 0, 0],
    [1, 1, 1, 0],
    [0, 1, 1, 0],
    [1, 0, 1, 0],
    [0, 0, 0, 1],
])
FOUR_FORMS = ["a", "b", "c", "d"]


def test_complete_graph_edges_keeps_positive_pairs_in_row_order() -> None:
    """RN-19 O grafo completo leva todo par de peso positivo, sem o negativo."""
    # Act
    edges = similitude.complete_graph_edges(SIMILARITY)

    # Assert
    assert edges == [(0, 1, 0.9), (0, 2, 0.4), (1, 2, 0.7), (1, 3, 0.1),
                     (2, 3, 0.3)]


def test_build_similitude_with_complete_graph_uses_every_positive_pair(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 O grafo completo segue para as comunidades, e a árvore continua."""
    # Arrange
    monkeypatch.setitem(sys.modules, "igraph", None)

    # Act
    graph = similitude.build_similitude(
        BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, grafo="completo")

    # Assert: a, b e c coocorrem dois a dois; d fica sem aresta
    assert [(i, j) for i, j, _ in graph.edges] == [(0, 1), (0, 2), (1, 2)]
    assert len(graph.mst_edges) == 2
    assert graph.grafo == "completo"


def test_build_similitude_default_graph_is_the_tree(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 Sem opção, o grafo desenhado é a árvore máxima com todas as formas."""
    # Arrange
    monkeypatch.setitem(sys.modules, "igraph", None)

    # Act
    graph = similitude.build_similitude(BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5)

    # Assert
    assert graph.edges == graph.mst_edges
    assert graph.nodes == [0, 1, 2, 3]
    assert graph.grafo == "arvore"


def test_build_similitude_with_unknown_graph_raises_similitude_error() -> None:
    """RN-19 Tipo de grafo desconhecido para com SimilitudeError."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="estrela"):
        similitude.build_similitude(
            BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, grafo="estrela")

CHAIN_WITH_LONE_NODE = [(0, 1, 0.9), (1, 2, 0.3), (2, 3, 0.5)]


def test_apply_threshold_drops_light_edges_and_isolated_forms() -> None:
    """RN-19 O limiar tira as arestas de peso até ele e as formas que ficam soltas."""
    # Act
    result = similitude.apply_threshold(5, CHAIN_WITH_LONE_NODE, 0.3, 0.9)

    # Assert: a forma 4 já estava solta e sai também, como no oficial
    assert result.edges == [(0, 1, 0.9), (2, 3, 0.5)]
    assert result.nodes == [0, 1, 2, 3]
    assert result.ignored is False


def test_apply_threshold_at_or_above_maximum_keeps_every_edge() -> None:
    """RN-19 Limiar igual ou acima do máximo não tira aresta (o -Inf do oficial)."""
    # Act
    result = similitude.apply_threshold(5, CHAIN_WITH_LONE_NODE, 0.9, 0.9)

    # Assert: a forma solta sai mesmo assim
    assert result.edges == CHAIN_WITH_LONE_NODE
    assert result.nodes == [0, 1, 2, 3]
    assert result.ignored is True


def test_apply_threshold_without_value_keeps_graph_intact() -> None:
    """RN-19 Sem limiar, nenhuma aresta e nenhuma forma saem."""
    # Act
    result = similitude.apply_threshold(5, CHAIN_WITH_LONE_NODE, None, 0.9)

    # Assert
    assert result.edges == CHAIN_WITH_LONE_NODE
    assert result.nodes == [0, 1, 2, 3, 4]
    assert result.ignored is False


def test_build_similitude_with_threshold_detects_communities_on_kept_forms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 As comunidades saem do grafo depois do limiar; a forma tirada fica sem."""
    # Arrange
    calls: list[tuple[int, list[tuple[int, int, float]]]] = []

    def fake_detect(n_nodes: int, edges: list[tuple[int, int, float]],
                    algorithm: str = "louvain") -> similitude.CommunityDetection:
        calls.append((n_nodes, edges))
        return similitude.CommunityDetection(
            np.array([0, 0, 1]), "louvain", 20, 20, 0.1)

    monkeypatch.setattr(similitude, "detect_communities", fake_detect)

    # Act: no completo, a, b e c coocorrem; d fica solta e sai
    graph = similitude.build_similitude(
        BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, grafo="completo", seuil=0.0)

    # Assert
    assert graph.nodes == [0, 1, 2]
    assert graph.removed_forms == ["d"]
    assert calls[0][0] == 3
    assert graph.communities.tolist() == [0, 0, 1, -1]


def test_build_similitude_with_threshold_above_maximum_warns() -> None:
    """RN-19 O limiar ignorado deixa um aviso com o limiar e o máximo."""
    # Act
    graph = similitude.build_similitude(
        BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, seuil=100.0)

    # Assert
    assert graph.seuil == 100.0
    assert graph.seuil_warning.startswith("limiar 100.0 maior ou igual")
    assert graph.removed_forms == ["d"]


def test_build_similitude_without_threshold_has_no_warning() -> None:
    """RN-19 Sem limiar não há aviso nem forma tirada."""
    # Act
    graph = similitude.build_similitude(BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5)

    # Assert
    assert graph.seuil is None
    assert graph.seuil_warning is None
    assert graph.removed_forms == []


def test_build_similitude_threshold_leaving_no_form_raises_similitude_error() -> None:
    """RN-19 Se nenhuma forma fica no grafo, a similitude para com SimilitudeError."""
    # Arrange: formas que nunca coocorrem dão índice zero em todo par
    binary = np.eye(3, dtype=int)

    # Act / Assert
    with pytest.raises(SimilitudeError, match="nenhuma forma"):
        similitude.build_similitude(binary, ["a", "b", "c"], n_uce=3, seuil=-1.0)

#: Grafo de 9 formas com três grupos; pesos inteiros, lidos como distância.
RING_EDGES = [(0, 1, 5.0), (1, 2, 1.0), (2, 3, 4.0), (3, 0, 1.0), (2, 4, 3.0),
              (4, 5, 2.0), (5, 6, 6.0), (6, 4, 1.0), (0, 7, 2.0), (7, 8, 3.0)]


def test_edge_betweenness_removal_order_reads_weights_as_distances() -> None:
    """RN-19 A ordem de remoção é a do cluster_edge_betweenness do R com pesos."""
    # Arrange
    igraph = pytest.importorskip("igraph")

    # Act
    order = similitude.edge_betweenness_removals(igraph, 9, RING_EDGES)

    # Assert: igraph 2.3.1 do R, removed.edges menos 1
    assert order == [4, 8, 2, 0, 5, 6, 1, 3, 7, 9]


def test_detect_communities_with_edge_betweenness_cuts_at_highest_modularity() -> None:
    """RN-19 O edge betweenness corta o dendrograma na maior modularidade."""
    # Arrange
    pytest.importorskip("igraph")

    # Act
    detection = similitude.detect_communities(9, RING_EDGES, "edge_betweenness")

    # Assert: partição e modularidade do igraph 2.3.1 do R
    assert detection.membership.tolist() == [0, 0, 0, 0, 1, 1, 1, 2, 2]
    assert detection.modularity == pytest.approx(0.427933673469388, abs=1e-12)
    assert (detection.algorithm, detection.restarts) == ("edge_betweenness", 0)


def test_detect_communities_with_unknown_algorithm_raises_similitude_error() -> None:
    """RN-19 Algoritmo de comunidades desconhecido para com SimilitudeError."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="walktrap"):
        similitude.detect_communities(3, CHAIN_EDGES[:2], "walktrap")


def test_detect_communities_edge_betweenness_without_igraph_names_algorithm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 Sem igraph, o aviso cita o edge betweenness pedido."""
    # Arrange
    monkeypatch.setitem(sys.modules, "igraph", None)

    # Act
    summary = similitude.detect_communities(
        3, CHAIN_EDGES[:2], "edge_betweenness").summary()

    # Assert
    assert summary["community_algorithm"] == "ausente"
    assert summary["community_warning"] == (
        "python-igraph não instalado; comunidades de edge betweenness não "
        "calculadas")


def test_detect_communities_edge_betweenness_without_edges_returns_single_community(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _install_fake_igraph(monkeypatch, [HIGH, LOW], {})

    # Act
    detection = similitude.detect_communities(3, [], "edge_betweenness")

    # Assert
    assert detection.membership.tolist() == [0, 0, 0]
    assert detection.algorithm == "nenhum"


def test_community_detection_summary_of_edge_betweenness_has_no_stability() -> None:
    """RN-19 O edge betweenness não sorteia: sem reinícios nem estabilidade."""
    # Arrange
    detection = similitude.CommunityDetection(
        np.array([0, 1]), "edge_betweenness", 0, 0, 0.427933673)

    # Act
    summary = detection.summary()

    # Assert
    assert summary["community_modularity"] == 0.4279
    assert summary["community_stability"] is None
    assert summary["community_warning"] is None


def test_build_similitude_passes_community_algorithm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-19 O algoritmo pedido chega à detecção de comunidades."""
    # Arrange
    algorithms: list[str] = []

    def fake_detect(n_nodes: int, edges: list[tuple[int, int, float]],
                    algorithm: str = "louvain") -> similitude.CommunityDetection:
        algorithms.append(algorithm)
        return similitude.CommunityDetection(
            np.zeros(n_nodes, dtype=int), "edge_betweenness", 0, 0, 0.0)

    monkeypatch.setattr(similitude, "detect_communities", fake_detect)

    # Act
    graph = similitude.build_similitude(
        BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, comunidades="edge_betweenness")

    # Assert
    assert algorithms == ["edge_betweenness"]
    assert graph.comunidades == "edge_betweenness"


EB_FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: empate_zero e empate_positivo têm dois cortes de mesma modularidade; o R
#: fica com o primeiro, o de mais comunidades.
EB_GRAPHS = ["aneis", "arvore", "desconexo", "completo", "empate_zero",
             "empate_positivo"]
#: Tolerância da modularidade contra o R (17 algarismos no fixture).
EB_MODULARITY_TOLERANCE = 1e-10


def _read_eb_fixture(name: str) -> tuple[int, list[tuple[int, int, float]]]:
    """Número de vértices e arestas de um grafo do fixture do edge betweenness."""
    sizes = pd.read_csv(EB_FIXTURE_DIR / "eb_grafos.csv", sep=";")
    n_nodes = int(sizes.loc[sizes["nome"] == name, "n_vertices"].iloc[0])
    frame = pd.read_csv(EB_FIXTURE_DIR / f"eb_{name}_arestas.csv", sep=";")
    edges = [(int(i), int(j), float(w))
             for i, j, w in zip(frame["i"], frame["j"], frame["peso"])]
    return n_nodes, edges


@pytest.mark.parametrize("name", EB_GRAPHS)
def test_edge_betweenness_removal_order_matches_r_fixture(name: str) -> None:
    """RN-19 A ordem de remoção é a do igraph 2.3.1 do R, sem R no teste."""
    # Arrange
    igraph = pytest.importorskip("igraph")
    n_nodes, edges = _read_eb_fixture(name)
    expected = pd.read_csv(EB_FIXTURE_DIR / f"eb_{name}_remocao.csv", sep=";")

    # Act
    order = similitude.edge_betweenness_removals(igraph, n_nodes, edges)

    # Assert
    assert order == expected["aresta"].tolist()


@pytest.mark.parametrize("name", EB_GRAPHS)
def test_edge_betweenness_partition_matches_r_fixture(name: str) -> None:
    """RN-19 Partição e modularidade iguais às do igraph 2.3.1 do R."""
    # Arrange
    pytest.importorskip("igraph")
    n_nodes, edges = _read_eb_fixture(name)
    partition = pd.read_csv(EB_FIXTURE_DIR / f"eb_{name}_particao.csv", sep=";")
    modularity = pd.read_csv(EB_FIXTURE_DIR / f"eb_{name}_modularidade.csv")

    # Act
    detection = similitude.detect_communities(n_nodes, edges, "edge_betweenness")

    # Assert: rótulos do R renumerados pela ordem da primeira forma
    expected = similitude._canonical_labels(partition["comunidade"].tolist())
    assert tuple(detection.membership.tolist()) == expected
    assert detection.modularity == pytest.approx(
        float(modularity["modularidade"].iloc[0]), abs=EB_MODULARITY_TOLERANCE)


@pytest.mark.parametrize(("frequency", "top", "expected"), [
    ([3, 5, 5, 1, 5, 2], 4, [0, 1, 2, 4]),
    ([3, 5, 5, 1, 5, 2], 3, [1, 2, 4]),
    ([1, 4, 2], 10, [0, 1, 2]),
], ids=["corte_sem_empate", "empatadas_todas_dentro", "top_maior"])
def test_top_form_indices_keeps_most_frequent_without_tie_at_cut(
    frequency: list[int], top: int, expected: list[int],
) -> None:
    """RN-19 Sem empate no corte, o --top fica com as N mais frequentes."""
    # Arrange: formas em ordem alfabética inversa à das colunas
    forms = [f"forma{9 - k}" for k in range(len(frequency))]

    # Act
    selected = similitude.top_form_indices(np.array(frequency), forms, top)

    # Assert: índices em ordem crescente, a ordem das colunas da DTM
    assert selected.tolist() == expected


@pytest.mark.parametrize(("frequency", "forms", "top", "expected"), [
    ([2, 1, 1, 1], ["xarope", "cateter", "agulha", "bolsa"], 2, [0, 2]),
    ([1, 1], ["zinco", "ácido"], 1, [0]),
    ([1, 1], ["acido", "ácido"], 1, [0]),
    ([1, 1], ["zona", unicodedata.normalize("NFD", "ábaco")], 1, [0]),
    ([1, 1], [unicodedata.normalize("NFD", "é"), "é"], 1, [0]),
    ([1, 1], ["é", unicodedata.normalize("NFD", "é")], 1, [0]),
    ([1, 1], ["\ufb01bra", "fibra"], 1, [1]),
], ids=["empate_fora_da_ordem_das_colunas", "acento_depois_do_z",
        "sem_acento_antes_do_acento", "nfd_comparada_em_nfc",
        "mesma_forma_em_nfc_fica_a_coluna_anterior",
        "mesma_forma_em_nfc_com_a_nfd_depois",
        "ligadura_fica_em_nfc_e_nao_em_nfkc"])
def test_top_form_indices_breaks_tie_at_cut_by_nfc_code_point(
    frequency: list[int], forms: list[str], top: int, expected: list[int],
) -> None:
    """RN-19 No empate do corte, entra a forma menor em NFC por ponto de código.

    A comparação é a da ``str`` do Python, sem locale: "ácido" vem depois de
    "zinco". Duas colunas com a mesma forma em NFC ficam na ordem das colunas.
    A normalização é NFC e não NFKC: a ligadura "ﬁ" (U+FB01) continua uma
    letra só, que vem depois de "f", e "ﬁbra" perde para "fibra".
    """
    # Act
    selected = similitude.top_form_indices(np.array(frequency), forms, top)

    # Assert
    assert selected.tolist() == expected


def test_top_form_indices_tie_at_cut_in_long_vector_follows_the_form() -> None:
    """RN-19 Com 300 formas empatadas, entram as 7 primeiras pela forma.

    As formas empatadas estão em ordem alfabética inversa à das colunas, então
    entram as 7 últimas colunas, e não a escolha do ``argsort`` do numpy.
    """
    # Arrange: 3 formas com 2 UCEs e 300 empatadas com 1
    frequency = np.array([2, 2, 2] + [1] * 300)
    forms = ["a", "b", "c"] + [f"w{299 - k:03d}" for k in range(300)]

    # Act
    selected = similitude.top_form_indices(frequency, forms, 10)

    # Assert
    assert selected.tolist() == [0, 1, 2] + list(range(296, 303))


def test_top_form_indices_with_unsigned_frequency_keeps_the_most_frequent(
) -> None:
    """RN-19 Frequência sem sinal (uint8) não põe a forma de 0 UCE na frente.

    Em uint8, ``-0`` vale 0 e ``-3`` vale 253, e a forma ausente iria antes.
    """
    # Arrange
    frequency = np.array([0, 3, 2], dtype=np.uint8)

    # Act
    selected = similitude.top_form_indices(frequency, ["a", "b", "c"], 1)

    # Assert
    assert selected.tolist() == [1]


def test_top_sort_form_is_the_heatmap_sort_form() -> None:
    """RN-19 O desempate do --top usa a mesma normalização do mapa de calor."""
    # Assert
    assert similitude.TOP_SORT_FORM == extras.HEATMAP_SORT_FORM


def test_top_form_indices_picks_the_same_forms_as_the_heatmap() -> None:
    """RN-19 No empate do corte, --top e mapa de calor (RN-17) ficam iguais."""
    # Arrange: 1 forma com 3 UCEs e 6 empatadas com 2, em NFC e em NFD
    forms = ["sonda", "zinco", unicodedata.normalize("NFD", "ácido"), "acido",
             "\ufb01bra", "fibra", "ética"]
    dtm = np.array([
        [1, 1, 1, 1, 1, 1, 1],
        [1, 1, 1, 1, 1, 1, 1],
        [1, 0, 0, 0, 0, 0, 0],
    ], float)
    frequency = (dtm > 0).sum(axis=0)

    # Act
    selected = similitude.top_form_indices(frequency, forms, 4)
    _, rows, _ = extras.form_class_proportions(
        dtm, np.array([1, 1, 1]), forms, 1, top=4)

    # Assert
    assert {forms[k] for k in selected} == set(rows)
    assert set(rows) == {"sonda", "acido", "fibra", "zinco"}


def test_top_form_indices_with_forms_of_other_length_raises() -> None:
    """RN-19 Formas e frequências de tamanhos diferentes param com erro."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="formas"):
        similitude.top_form_indices(np.array([2, 1]), ["dieta"], 1)


#: Casos do fixture que partem de uma matriz de índice, sem limiar.
DO_SIMI_CASES = ["cooc15_arvore", "cooc00_completo", "cooc26_completo",
                 "jacc20_arvore", "jacc26_arvore", "jacc04_completo",
                 "jacc28_completo"]


def _read_do_simi_case(case: str) -> tuple[pd.Series, pd.DataFrame]:
    """Linha do caso em ds_casos.csv e a matriz do índice, com as formas."""
    cases = pd.read_csv(EB_FIXTURE_DIR / "ds_casos.csv", sep=";")
    row = cases.loc[cases["caso"] == case].iloc[0]
    matrix = pd.read_csv(EB_FIXTURE_DIR / f"mat_{row['matriz']}.csv", sep=";",
                         index_col=0)
    return row, matrix


def _r_edge_set(case: str) -> set[frozenset[str]]:
    """Arestas do g.toplot do R para o caso, como pares de formas."""
    edges = pd.read_csv(EB_FIXTURE_DIR / f"ds_{case}_arestas.csv", sep=";")
    return {frozenset(pair) for pair in zip(edges["forma_i"], edges["forma_j"])}


@pytest.mark.parametrize("case", DO_SIMI_CASES)
def test_edge_betweenness_from_index_matrix_matches_do_simi_in_r(case: str) -> None:
    """RN-19 Edge betweenness igual ao do do.simi no R, a partir da matriz.

    O R monta o grafo com graph.adjacency(mode = "lower"), e a ordem das
    arestas decide o desempate da intermediação.
    """
    # Arrange
    pytest.importorskip("igraph")
    row, matrix = _read_do_simi_case(case)
    forms = list(matrix.columns)
    partition = pd.read_csv(EB_FIXTURE_DIR / f"ds_{case}_particao.csv", sep=";")

    # Act
    selection = similitude.select_graph(
        matrix.to_numpy(float), row["grafo"], None,
        R_METHOD_INDEX[row["metodo"]])
    kept = selection.kept
    detection = similitude.detect_communities(
        len(kept.nodes), similitude.community_edges(kept, "edge_betweenness"),
        "edge_betweenness")

    # Assert: mesmo grafo (a árvore não tem empate de peso nestes casos) e
    # mesma partição, com os rótulos renumerados pela ordem das formas
    assert {frozenset((forms[i], forms[j])) for i, j, _ in kept.edges} == (
        _r_edge_set(case))
    assert [forms[k] for k in kept.nodes] == partition["forma"].tolist()
    assert tuple(detection.membership.tolist()) == similitude._canonical_labels(
        partition["comunidade"].tolist())


def test_edge_order_like_r_follows_lower_triangle_by_column() -> None:
    """RN-19 A ordem do graph.adjacency(mode = "lower") vai pela forma maior."""
    # Act
    ordered = similitude.edge_order_like_r(
        [(0, 3, 1.0), (2, 1, 2.0), (0, 1, 3.0), (0, 2, 4.0)])

    # Assert
    assert ordered == [(0, 1, 3.0), (0, 2, 4.0), (1, 2, 2.0), (0, 3, 1.0)]


def test_community_edges_keeps_louvain_order_and_sorts_edge_betweenness() -> None:
    """RN-19 Só o edge betweenness recebe a ordem do R; o Louvain fica igual."""
    # Arrange
    kept = similitude.ThresholdResult(
        [(1, 3, 1.0), (0, 3, 2.0), (0, 1, 3.0)], [0, 1, 3], ignored=False)

    # Act
    louvain = similitude.community_edges(kept, "louvain")
    edge_betweenness = similitude.community_edges(kept, "edge_betweenness")

    # Assert: formas renumeradas 0, 1, 2
    assert louvain == [(1, 2, 1.0), (0, 2, 2.0), (0, 1, 3.0)]
    assert edge_betweenness == [(0, 1, 3.0), (0, 2, 2.0), (1, 2, 1.0)]


#: Casos do fixture com limiar e o índice Python de cada método do R.
THRESHOLD_CASES = ["jacc20_arvore_limiar", "limcooc_arvore_49",
                   "limcooc_completo_49", "limjacc_arvore_03", "limjacc_arvore_01"]
R_METHOD_INDEX = {"cooc": "cooccurrence", "outro": "jaccard"}


@pytest.mark.parametrize("case", THRESHOLD_CASES)
def test_threshold_matches_do_simi_in_r(case: str) -> None:
    """RN-19 O limiar dá as arestas e as formas do do.simi no R.

    Na árvore, o R compara o peso transformado e desfeito: 1/(1/49) fica acima
    de 49, 1-(1-0,3) acima de 0,3 e 1-(1-0,1) abaixo de 0,1.
    """
    # Arrange
    row, matrix = _read_do_simi_case(case)
    forms = list(matrix.columns)
    partition = pd.read_csv(EB_FIXTURE_DIR / f"ds_{case}_particao.csv", sep=";")

    # Act
    kept = similitude.select_graph(
        matrix.to_numpy(float), row["grafo"], float(row["seuil"]),
        R_METHOD_INDEX[row["metodo"]]).kept

    # Assert
    assert {frozenset((forms[i], forms[j])) for i, j, _ in kept.edges} == (
        _r_edge_set(case))
    assert [forms[k] for k in kept.nodes] == partition["forma"].tolist()


@pytest.mark.parametrize(("index", "weight", "expected"), [
    ("cooccurrence", 49.0, 49.000000000000007),
    ("jaccard", 0.3, 0.30000000000000004),
    ("jaccard", 0.1, 0.09999999999999998),
])
def test_tree_weight_as_r_keeps_rounding_of_the_round_trip(
    index: str, weight: float, expected: float,
) -> None:
    """RN-19 O peso da árvore no R passa por 1/(1/w) ou 1-(1-w)."""
    # Act / Assert
    assert similitude.tree_weight_as_r(index)(weight) == expected


@pytest.mark.parametrize(("name", "n_communities"),
                         [("empate_zero", 2), ("empate_positivo", 4)])
def test_edge_betweenness_modularity_tie_keeps_first_cut(
    name: str, n_communities: int,
) -> None:
    """RN-19 No empate de modularidade vale o primeiro corte, como no R."""
    # Arrange
    pytest.importorskip("igraph")
    n_nodes, edges = _read_eb_fixture(name)

    # Act
    detection = similitude.detect_communities(n_nodes, edges, "edge_betweenness")

    # Assert: o corte seguinte tem a mesma modularidade e uma comunidade a menos
    assert detection.n_communities == n_communities


#: Contagem por janela das quatro formas: c e d só se encontram pela janela.
WINDOW_COUNTS = np.array([[0.0, 3.0, 0.0, 0.0],
                          [3.0, 0.0, 1.0, 0.0],
                          [0.0, 1.0, 0.0, 2.0],
                          [0.0, 0.0, 2.0, 0.0]])


def test_build_similitude_with_window_counts_uses_them_as_weights(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-22 A contagem por janela vira o peso; a coocorrência por UCE fica."""
    # Arrange
    monkeypatch.setitem(sys.modules, "igraph", None)

    # Act
    graph = similitude.build_similitude(
        BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, pesos=WINDOW_COUNTS)

    # Assert
    np.testing.assert_array_equal(graph.similarity, WINDOW_COUNTS)
    assert sorted(graph.edges) == [(0, 1, 3.0), (1, 2, 1.0), (2, 3, 2.0)]
    np.testing.assert_array_equal(
        graph.cooccurrence,
        similitude.cooccurrence_matrix(BINARY_WITH_LONE_FORM)[0])


def test_build_similitude_with_window_counts_and_other_index_raises() -> None:
    """RN-22 RNF-08 A contagem por janela só vale com a coocorrência."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="cooccurrence"):
        similitude.build_similitude(
            BINARY_WITH_LONE_FORM, FOUR_FORMS, n_uce=5, index="jaccard",
            pesos=WINDOW_COUNTS)
