# Requisitos: RN-23
"""Testes das centralidades do grafo da similitude, sem o igraph.

A referência é a saída do igraph 2.3.1 do R (``r/simi_centralidades_reference.R``)
sobre dois grafos sintéticos ponderados, um conexo e um desconexo, gravada com
17 algarismos. O cálculo do Python é próprio (numpy), e o teste roda no CI sem
o python-igraph e sem o R.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.errors import SimilitudeError
from labiialex_pipeline.similitude_centralidades import (
    COLUNAS,
    calcular_centralidades,
    tabela_centralidades,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: Tolerância absoluta. No autovetor, os vértices fora do componente principal
#: valem ruído do ARPACK (1e-17) no R e zero aqui.
TOLERANCIA = 1e-10
MEDIDAS = ("grau", "forca", "intermediacao", "proximidade", "autovetor")


def _grafo(nome: str) -> tuple[list[str], list[tuple[int, int, float]]]:
    """Formas e arestas (i, j, peso) de um grafo do fixture."""
    vertices = pd.read_csv(FIXTURES / f"cent_{nome}_vertices.csv", sep=";",
                           encoding="utf-8", dtype=str)["forma"].tolist()
    arestas = pd.read_csv(FIXTURES / f"cent_{nome}_arestas.csv", sep=";",
                          encoding="utf-8", dtype={"forma_i": str, "forma_j": str})
    posicao = {forma: k for k, forma in enumerate(vertices)}
    return vertices, [
        (posicao[i], posicao[j], float(w))
        for i, j, w in zip(arestas["forma_i"], arestas["forma_j"],
                           arestas["peso"])]


def _nomes_dos_grafos() -> list[str]:
    """Nomes dos grafos do fixture (cent_grafos.csv)."""
    return pd.read_csv(FIXTURES / "cent_grafos.csv", sep=";",
                       encoding="utf-8")["nome"].tolist()


@pytest.mark.parametrize("nome", _nomes_dos_grafos())
@pytest.mark.parametrize("medida", MEDIDAS)
def test_calcular_centralidades_equals_igraph(nome: str, medida: str) -> None:
    """RN-23 Cada medida é igual à do igraph 2.3.1 do R, NaN com NaN."""
    # Arrange
    formas, arestas = _grafo(nome)
    referencia = pd.read_csv(FIXTURES / f"cent_{nome}_centralidades.csv",
                             sep=";", encoding="utf-8", dtype={"forma": str})

    # Act
    resultado = calcular_centralidades(len(formas), arestas)

    # Assert
    assert referencia["forma"].tolist() == formas
    np.testing.assert_allclose(
        getattr(resultado, medida), referencia[medida].to_numpy(dtype=float),
        rtol=0, atol=TOLERANCIA, equal_nan=True)


def test_calcular_centralidades_closeness_uses_reachable_vertices_only() -> None:
    """RN-23 Proximidade por componente (r / soma), NaN no vértice isolado.

    No grafo desconexo do fixture, ``ondu`` é o centro de um caminho de 3 e
    vale 1, e ``tavo`` é isolado.
    """
    # Arrange
    formas, arestas = _grafo("desconexo")

    # Act
    proximidade = calcular_centralidades(len(formas), arestas).proximidade

    # Assert
    assert proximidade[formas.index("ondu")] == pytest.approx(1.0, abs=TOLERANCIA)
    assert proximidade[formas.index("sirt")] == pytest.approx(2 / 3,
                                                              abs=TOLERANCIA)
    assert math.isnan(proximidade[formas.index("tavo")])


def test_calcular_centralidades_scales_eigenvector_to_max_one() -> None:
    """RN-23 O autovetor tem máximo 1 e nenhum valor negativo."""
    # Arrange
    formas, arestas = _grafo("conexo")

    # Act
    autovetor = calcular_centralidades(len(formas), arestas).autovetor

    # Assert
    assert autovetor.max() == pytest.approx(1.0, abs=TOLERANCIA)
    assert (autovetor >= 0).all()


@pytest.mark.parametrize(("n_nos", "arestas", "esperado"), [
    # observado no igraph 2.3.1 do R (relatório B3-4 da implementação)
    (1, [], {"intermediacao": [math.nan], "proximidade": [math.nan],
             "autovetor": [1.0]}),
    (2, [(0, 1, 2.0)], {"intermediacao": [math.nan, math.nan],
                        "proximidade": [1.0, 1.0], "autovetor": [1.0, 1.0]}),
    (3, [], {"intermediacao": [0.0, 0.0, 0.0],
             "proximidade": [math.nan] * 3, "autovetor": [1.0, 1.0, 1.0]}),
    (3, [(0, 1, 1.0), (1, 2, 3.0)],
     {"intermediacao": [0.0, 1.0, 0.0],
      "proximidade": [2 / 3, 1.0, 2 / 3],
      "autovetor": [0.31622776601683794, 1.0, 0.9486832980505138]}),
], ids=["um_no", "dois_nos", "sem_arestas", "caminho_de_3"])
def test_calcular_centralidades_small_graphs_follow_igraph(
    n_nos: int, arestas: list[tuple[int, int, float]],
    esperado: dict[str, list[float]],
) -> None:
    """RN-23 Grafos de 1 e 2 formas e sem arestas seguem o igraph do R."""
    # Act
    resultado = calcular_centralidades(n_nos, arestas)

    # Assert
    for medida, valores in esperado.items():
        np.testing.assert_allclose(getattr(resultado, medida), valores,
                                   rtol=0, atol=TOLERANCIA, equal_nan=True,
                                   err_msg=medida)


def test_calcular_centralidades_with_vertex_outside_graph_raises() -> None:
    """RN-23 Aresta com forma fora do grafo para com SimilitudeError."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="aresta"):
        calcular_centralidades(2, [(0, 2, 1.0)])


def test_tabela_centralidades_rounds_and_leaves_isolated_closeness_empty() -> None:
    """RN-23 A tabela tem as colunas na ordem fixa, com NaN no isolado."""
    # Arrange
    formas, arestas = _grafo("desconexo")
    resultado = calcular_centralidades(len(formas), arestas)

    # Act
    tabela = tabela_centralidades(formas, resultado)

    # Assert
    assert list(tabela.columns) == list(COLUNAS)
    assert tabela["forma"].tolist() == formas
    assert tabela.loc[formas.index("korv"), "intermediacao"] == 0.142857
    assert math.isnan(tabela.loc[formas.index("tavo"), "proximidade"])
    assert tabela.loc[formas.index("tavo"), "autovetor"] == 0.0
    assert str(tabela.loc[formas.index("ondu"), "autovetor"]) == "0.0"
