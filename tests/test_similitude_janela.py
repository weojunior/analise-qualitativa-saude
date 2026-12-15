# Requisitos: RN-22, RNF-08
"""Testes da coocorrência por janela deslizante dentro da UCE.

A referência é a matriz de contagem que o ``r/simi_janela_reference.R`` calcula
por laço explícito sobre o corpus sintético ``janela_corpus.csv``, para N = 1
e N = 3. O teste usa a sequência do fixture como pronta e roda sem o R.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.errors import SimilitudeError
from labiialex_pipeline.similitude_janela import (
    descrever_janela,
    matriz_janela,
    validar_janela,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: Tolerância absoluta da comparação com o R (as contagens são inteiras).
TOLERANCIA = 1e-10


def _sequencias() -> tuple[list[list[str]], list[str]]:
    """Sequência de formas de cada UCE do corpus sintético, na ordem do texto.

    Returns:
        As sequências, uma por UCE na ordem do arquivo, e as formas do corpus
        em ordem de bytes, como as linhas da referência do R.
    """
    corpus = pd.read_csv(FIXTURES / "janela_corpus.csv", sep=";",
                         encoding="utf-8", dtype={"forma": str})
    corpus = corpus.sort_values(["uce", "posicao"], kind="stable")
    sequencias = [grupo["forma"].tolist()
                  for _, grupo in corpus.groupby("uce", sort=False)]
    formas = sorted(set(corpus["forma"]), key=lambda forma: forma.encode())
    return sequencias, formas


def _referencia(janela: int) -> pd.DataFrame:
    """Matriz de contagem do R para a janela, com as formas como índice."""
    return pd.read_csv(FIXTURES / f"janela_n{janela}.csv", sep=";",
                       encoding="utf-8", index_col="forma")


@pytest.mark.parametrize("janela", [1, 3])
def test_matriz_janela_equals_r_reference(janela: int) -> None:
    """RN-22 A contagem por janela é igual à do laço explícito do R."""
    # Arrange
    sequencias, formas = _sequencias()
    referencia = _referencia(janela)

    # Act
    matriz = matriz_janela(sequencias, formas, janela)

    # Assert: alinhado pelo nome da forma, nas linhas e nas colunas
    esperado = referencia.loc[formas, formas].to_numpy(dtype=float)
    assert list(referencia.index) == formas
    np.testing.assert_allclose(matriz, esperado, rtol=0, atol=TOLERANCIA)


def test_matriz_janela_does_not_cross_uce() -> None:
    """RN-22 Par que só se encontra atravessando UCE vale 0.

    ``çuma`` é a última forma da u2 e ``rosu`` a primeira da u3. Com as UCEs
    concatenadas o par valeria 3 com N = 3.
    """
    # Arrange
    sequencias, formas = _sequencias()
    i, j = formas.index("çuma"), formas.index("rosu")

    # Act
    por_uce = matriz_janela(sequencias, formas, 3)
    concatenada = matriz_janela([sum(sequencias, [])], formas, 3)

    # Assert
    assert por_uce[i, j] == 0
    assert concatenada[i, j] == 3


def test_matriz_janela_is_symmetric_with_zero_diagonal() -> None:
    """RN-22 Forma consigo mesma fica fora, e cada par conta nos dois sentidos."""
    # Arrange: vemo vemo vemo não conta consigo mesma
    sequencias, formas = _sequencias()

    # Act
    matriz = matriz_janela(sequencias, formas, 3)

    # Assert
    np.testing.assert_array_equal(matriz, matriz.T)
    np.testing.assert_array_equal(np.diag(matriz), np.zeros(len(formas)))


def test_matriz_janela_counts_every_pair_of_occurrences() -> None:
    """RN-22 Cada par de ocorrências conta 1: tilo mura tilo dá 2 com N = 1."""
    # Act
    matriz = matriz_janela([["tilo", "mura", "tilo"]], ["mura", "tilo"], 1)

    # Assert
    assert matriz[0, 1] == 2


@pytest.mark.parametrize(("janela", "esperado"), [(1, 0), (2, 1)])
def test_matriz_janela_keeps_position_of_unselected_forms(
    janela: int, esperado: int,
) -> None:
    """RN-22 Forma fora da seleção ocupa a sua posição e não vira par.

    A distância é medida na sequência de formas ativas da UCE, a mesma que
    entra na matriz, e não muda com o ``--top``.
    """
    # Act
    matriz = matriz_janela([["ana", "fora", "bia"]], ["ana", "bia"], janela)

    # Assert
    assert matriz[0, 1] == esperado
    assert matriz.shape == (2, 2)


def test_matriz_janela_with_short_and_empty_uces_counts_what_fits() -> None:
    """RN-22 UCE vazia, de uma forma ou mais curta que a janela.

    A UCE vazia e a de uma forma não dão par. A UCE de duas formas com
    janela 5 dá o único par que tem, e a janela não passa para a UCE
    seguinte.
    """
    # Arrange
    sequencias = [[], ["ana"], ["ana", "bia"], ["bia"], ["cris", "ana"]]

    # Act
    matriz = matriz_janela(sequencias, ["ana", "bia", "cris"], 5)

    # Assert
    np.testing.assert_array_equal(
        matriz, [[0, 1, 1], [1, 0, 0], [1, 0, 0]])


def test_matriz_janela_with_zero_window_raises_similitude_error() -> None:
    """RN-22 Janela menor que 1 para com SimilitudeError."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="janela"):
        matriz_janela([["ana", "bia"]], ["ana", "bia"], 0)


@pytest.mark.parametrize("indice", ["jaccard", "binomial"])
def test_validar_janela_with_other_index_raises_similitude_error(
    indice: str,
) -> None:
    """RN-22 RNF-08 A janela só aceita a coocorrência."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="cooccurrence"):
        validar_janela(3, indice)


@pytest.mark.parametrize(("janela", "indice"), [
    (3, "cooccurrence"), (None, "jaccard"), (None, "cooccurrence"),
])
def test_validar_janela_accepts_cooccurrence_or_no_window(
    janela: int | None, indice: str,
) -> None:
    """RN-22 Sem janela, qualquer índice segue; com janela, a coocorrência."""
    # Act / Assert: não levanta
    validar_janela(janela, indice)


@pytest.mark.parametrize(("janela", "esperado"), [
    (1, "janela de 1 posição"), (3, "janela de 3 posições"),
])
def test_descrever_janela_uses_singular_for_one(janela: int, esperado: str) -> None:
    """RN-22 O texto da janela concorda em número com N."""
    # Act / Assert
    assert descrever_janela(janela) == esperado
