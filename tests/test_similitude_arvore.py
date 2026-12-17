# Requisitos: RN-06, RN-19, RNF-03
"""Testes da árvore máxima da similitude contra o ``do.simi`` refeito no R.

O fixture ``arv_*`` (origem e comando no README da pasta) traz matrizes de
índice congeladas e a árvore que o igraph 2.3.1 do R tira delas como o
``do.simi`` do IRaMuTeQ 0.8a7: ``graph.adjacency(mode = "lower")``, peso
trocado por ``1 / w`` (coocorrência) ou ``1 - w`` (demais índices) e
``minimum.spanning.tree``. O teste confere as arestas, uma a uma, e não só o
peso total, inclusive quando há empate de peso. Roda sem R e sem o
python-igraph.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import similitude

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: Índice Python de cada método do script R (decide a troca do peso).
INDICE_DO_METODO = {"cooc": "cooccurrence", "outro": "jaccard"}
CASOS = pd.read_csv(FIXTURE_DIR / "arv_casos.csv", sep=";")
#: Mínimo de matrizes aleatórias de cada índice pedido pelo brief.
MINIMO_ALEATORIAS = 30


def _ler_matriz(caso: str) -> tuple[list[str], np.ndarray]:
    """Formas e matriz do caso, lidas sem perder bit (17 algarismos)."""
    frame = pd.read_csv(FIXTURE_DIR / f"arv_{caso}_matriz.csv", sep=";",
                        index_col=0, dtype=str)
    matriz = np.array([[float(v) for v in linha] for linha in frame.to_numpy()])
    return list(frame.columns), matriz


def _ler_arvore_r(caso: str) -> list[tuple[str, str, float]]:
    """Arestas da árvore do R, na ordem em que o R as guarda."""
    frame = pd.read_csv(FIXTURE_DIR / f"arv_{caso}_arestas.csv", sep=";",
                        dtype=str)
    return [(i, j, float(w))
            for i, j, w in zip(frame["forma_i"], frame["forma_j"], frame["peso"])]


@pytest.mark.parametrize("caso", CASOS["caso"].tolist())
def test_maximum_spanning_tree_matches_do_simi_edges_in_r(caso: str) -> None:
    """RN-06 Mesmas arestas que a árvore do do.simi no R, também no empate.

    A ordem pelo ``edge_order_like_r`` é a ordem em que o R guarda as arestas,
    e o peso desfeito (``tree_weight_as_r``) é igual ao do R bit a bit.
    """
    # Arrange
    metodo = CASOS.loc[CASOS["caso"] == caso, "metodo"].iloc[0]
    indice = INDICE_DO_METODO[metodo]
    formas, matriz = _ler_matriz(caso)
    esperada = _ler_arvore_r(caso)

    # Act
    arvore = similitude.maximum_spanning_tree(matriz, indice)

    # Assert
    desfeito = similitude.tree_weight_as_r(indice)
    recebida = [(formas[i], formas[j], desfeito(w))
                for i, j, w in similitude.edge_order_like_r(arvore)]
    assert recebida == esperada


def test_fixture_covers_random_matrices_of_both_indices() -> None:
    """RN-06 O fixture tem ao menos 30 matrizes aleatórias de cada índice."""
    # Act
    nomes = CASOS["caso"].tolist()

    # Assert
    assert sum(n.startswith("cooc_aleat") for n in nomes) >= MINIMO_ALEATORIAS
    assert sum(n.startswith("jacc_aleat") for n in nomes) >= MINIMO_ALEATORIAS


def test_maximum_spanning_tree_keeps_output_order_and_original_weight() -> None:
    """RN-06 Arestas com i < j, em ordem de (i, j), com o peso da matriz."""
    # Arrange: pesos com empate, como na coocorrência
    matriz = np.array([[0.0, 2.0, 1.0, 2.0],
                       [2.0, 0.0, 2.0, 1.0],
                       [1.0, 2.0, 0.0, 2.0],
                       [2.0, 1.0, 2.0, 0.0]])

    # Act
    arvore = similitude.maximum_spanning_tree(matriz, "cooccurrence")

    # Assert
    pares = [(i, j) for i, j, _ in arvore]
    assert all(i < j for i, j in pares)
    assert pares == sorted(pares)
    assert [w for _, _, w in arvore] == [2.0, 2.0, 2.0]


def test_maximum_spanning_tree_breaks_tie_like_igraph_prim() -> None:
    """RN-06 No empate, vale a aresta que o heap do Prim do igraph tira antes.

    Ciclo de 4 formas com todos os pesos iguais. O Prim parte da forma 0,
    põe (0, 1) e (0, 3) no heap, e a última empilhada sobe no empate. A
    árvore do R neste caso é (0, 3), (2, 3) e (1, 2), sem a aresta (0, 1).
    """
    # Arrange
    matriz = np.zeros((4, 4))
    for i, j in [(0, 1), (1, 2), (2, 3), (0, 3)]:
        matriz[i, j] = matriz[j, i] = 1.0

    # Act
    arvore = similitude.maximum_spanning_tree(matriz, "cooccurrence")

    # Assert
    assert [(i, j) for i, j, _ in arvore] == [(0, 3), (1, 2), (2, 3)]


@pytest.mark.parametrize("chamada", [
    lambda m: similitude.maximum_spanning_tree(m),
    lambda m: similitude.graph_edges(m, "arvore"),
    lambda m: similitude.select_graph(m, "arvore", None),
], ids=["maximum_spanning_tree", "graph_edges", "select_graph"])
def test_tree_functions_require_index(
    chamada: Callable[[np.ndarray], object],
) -> None:
    """RN-06 Sem o índice, a árvore não sai: ele decide o desempate.

    Um padrão silencioso daria à matriz de Jaccard a chave ``1 / w`` da
    coocorrência, e o erro só apareceria no empate criado por arredondamento.
    """
    # Arrange
    matriz = np.array([[0.0, 0.5], [0.5, 0.0]])

    # Act / Assert
    with pytest.raises(TypeError):
        chamada(matriz)
