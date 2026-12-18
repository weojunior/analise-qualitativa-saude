# Requisitos: RN-05, RN-13
"""Testes do variaveis.py: a regra da UCE sem valor numa variável."""

from __future__ import annotations

import io

import pandas as pd
import pytest

from labiialex_pipeline import variaveis


@pytest.mark.parametrize(
    "ausente", ["", "   ", "\t", None, float("nan"), pd.NA],
    ids=["vazio", "espaco", "tab", "none", "nan", "pd_na"],
)
def test_uces_com_valor_treats_empty_space_and_nan_as_missing(
    ausente: object,
) -> None:
    """RN-05 Vazio, só espaço e NaN contam como UCE sem valor."""
    # Arrange
    coluna = pd.Series(["A", ausente, "B"], dtype=object)

    # Act
    mascara, rotulos = variaveis.uces_com_valor(coluna)

    # Assert
    assert mascara.tolist() == [True, False, True]
    assert rotulos == ["A", "B"]


def test_uces_com_valor_keeps_the_spaces_around_a_value() -> None:
    """RN-05 O valor com espaço em volta conta como valor e não é aparado."""
    # Act
    mascara, rotulos = variaveis.uces_com_valor(pd.Series([" A ", "B"]))

    # Assert
    assert mascara.tolist() == [True, True]
    assert rotulos == [" A ", "B"]


@pytest.mark.parametrize("texto", ["NA", "N/A", "null", "None", "nan", "<NA>"])
def test_uces_com_valor_counts_the_pandas_na_texts_read_from_csv(texto: str) -> None:
    """RN-05 O texto que o read_csv lê como NA por padrão conta como sem valor."""
    # Arrange
    coluna = pd.read_csv(io.StringIO(f"v\nA\n{texto}\n"), dtype=str)["v"]

    # Act
    mascara, _ = variaveis.uces_com_valor(coluna)

    # Assert
    assert mascara.tolist() == [True, False]


@pytest.mark.parametrize("texto", ["none", "NONE", "Nan", "NAN", "nOnE", "?"])
def test_uces_com_valor_keeps_a_text_that_pandas_does_not_read_as_na(
    texto: str,
) -> None:
    """RN-05 Fora da lista de NA do pandas, o texto é valor."""
    # Arrange
    coluna = pd.read_csv(io.StringIO(f"v\n{texto}\n"), dtype=str)["v"]

    # Act
    mascara, rotulos = variaveis.uces_com_valor(coluna)

    # Assert
    assert mascara.tolist() == [True]
    assert rotulos == [texto]


def test_uces_com_valor_of_a_column_without_any_value_is_all_false() -> None:
    """RN-05 A coluna lida toda vazia (float no pandas 3) não tem valor."""
    # Arrange
    coluna = pd.read_csv(io.StringIO("v;w\n;1\n;2\n"), sep=";", dtype=str)["v"]

    # Act
    mascara, rotulos = variaveis.uces_com_valor(coluna)

    # Assert
    assert mascara.tolist() == [False, False]
    assert rotulos == []


def test_contar_uces_sem_valor_counts_each_variable_zero_included() -> None:
    # Arrange
    meta = pd.DataFrame({"a": ["x", "", None], "b": ["y", "z", "w"]})

    # Act
    contagem = variaveis.contar_uces_sem_valor(meta, ["a", "b"])

    # Assert
    assert contagem == {"a": 2, "b": 0}
