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


# ------------------------------------------------- empate do maior autovalor
#: Medidas que não dependem do autovetor, iguais ao igraph também no empate.
MEDIDAS_SEM_AUTOVETOR = ("grau", "forca", "intermediacao", "proximidade")
#: Autovetor da regra do empate: 1 nos componentes empatados no maior
#: autovalor (cada um escalado para máximo 1), 0 nos demais.
AUTOVETOR_DO_EMPATE = {
    "empate_triangulos": [1.0] * 6,
    "empate_componentes": [1.0] * 7 + [0.0] * 3,
}
#: Diferença entre sementes do igraph acima da qual o autovetor muda de fato.
DIFERENCA_ENTRE_SEMENTES = 0.5


def _nomes_dos_empates() -> list[str]:
    """Nomes dos grafos com empate do fixture (cent_empate_grafos.csv)."""
    return pd.read_csv(FIXTURES / "cent_empate_grafos.csv", sep=";",
                       encoding="utf-8")["nome"].tolist()


@pytest.mark.parametrize("nome", _nomes_dos_empates())
def test_calcular_centralidades_with_tie_keeps_other_measures_equal_to_igraph(
    nome: str,
) -> None:
    """RN-23 No empate, grau, força, intermediação e proximidade seguem o igraph."""
    # Arrange
    formas, arestas = _grafo(nome)
    referencia = pd.read_csv(FIXTURES / f"cent_{nome}_centralidades.csv",
                             sep=";", encoding="utf-8", dtype={"forma": str})

    # Act
    resultado = calcular_centralidades(len(formas), arestas)

    # Assert
    for medida in MEDIDAS_SEM_AUTOVETOR:
        np.testing.assert_allclose(
            getattr(resultado, medida), referencia[medida].to_numpy(dtype=float),
            rtol=0, atol=TOLERANCIA, equal_nan=True, err_msg=medida)


@pytest.mark.parametrize("nome", _nomes_dos_empates())
def test_calcular_centralidades_with_tie_scales_each_tied_component(
    nome: str,
) -> None:
    """RN-23 Empate do maior autovalor: cada componente empatado com máximo 1.

    Os demais componentes e as formas isoladas ficam com 0. No grafo
    ``empate_triangulos`` os dois triângulos se intercalam na ordem das
    formas, o caso em que o cálculo anterior dava valores negativos.
    """
    # Arrange
    formas, arestas = _grafo(nome)

    # Act
    autovetor = calcular_centralidades(len(formas), arestas).autovetor

    # Assert
    np.testing.assert_allclose(autovetor, AUTOVETOR_DO_EMPATE[nome], rtol=0,
                               atol=TOLERANCIA)


@pytest.mark.parametrize("nome", _nomes_dos_empates())
def test_igraph_eigenvector_with_tie_depends_on_seed(nome: str) -> None:
    """RN-23 No empate o igraph muda com a semente: não há valor a imitar.

    O arquivo de sementes do fixture traz o autovetor do igraph 2.3.1 para
    cinco sementes. Alguma forma muda de quase 1 para 0 entre elas, e a regra
    do pipeline fica com o resultado simétrico.
    """
    # Arrange
    sementes = pd.read_csv(FIXTURES / f"cent_{nome}_autovetor_sementes.csv",
                           sep=";", encoding="utf-8", index_col="forma")

    # Act
    amplitude = (sementes.max(axis=1) - sementes.min(axis=1)).max()

    # Assert
    assert amplitude > DIFERENCA_ENTRE_SEMENTES


def test_calcular_centralidades_with_two_equal_stars_is_symmetric() -> None:
    """RN-23 Duas estrelas iguais: centro 1 e folhas 1/raiz(2) nas duas."""
    # Arrange
    arestas = [(0, 1, 1.0), (0, 2, 1.0), (3, 4, 1.0), (3, 5, 1.0)]

    # Act
    autovetor = calcular_centralidades(6, arestas).autovetor

    # Assert
    folha = 1 / math.sqrt(2)
    np.testing.assert_allclose(autovetor, [1, folha, folha, 1, folha, folha],
                               rtol=0, atol=TOLERANCIA)


@pytest.mark.parametrize("semente", range(30))
def test_calcular_centralidades_with_tied_forests_has_no_negative(
    semente: int,
) -> None:
    """RN-23 Florestas de cópias da mesma árvore, formas embaralhadas.

    Toda cópia empata no maior autovalor. O autovetor não tem negativo, e
    cada cópia tem máximo 1.
    """
    # Arrange: três cópias de uma árvore aleatória de 4 formas
    gerador = np.random.default_rng(semente)
    arvore = [(k, int(gerador.integers(0, k)), float(gerador.integers(1, 4)))
              for k in range(1, 4)]
    rotulos = gerador.permutation(12)
    arestas = [(int(rotulos[4 * c + i]), int(rotulos[4 * c + j]), w)
               for c in range(3) for i, j, w in arvore]

    # Act
    autovetor = calcular_centralidades(12, arestas).autovetor

    # Assert
    assert (autovetor >= 0).all()
    for c in range(3):
        copia = autovetor[rotulos[4 * c: 4 * c + 4]]
        assert copia.max() == pytest.approx(1.0, abs=TOLERANCIA)
