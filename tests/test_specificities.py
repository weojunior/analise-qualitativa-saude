# Requisitos: RN-05
"""Testes de caracterização das especificidades de Lafon contra o textometry.

O escore do textometry é assinado: positivo quando a forma é sobre-representada
na parte, negativo quando é sub-representada. O Python devolve o módulo em
``score`` e o sinal em ``sign``, arredondado em 3 casas. A tabela pequena
(5 formas x 4 partes) foi conferida com o ``textometry`` 0.1.7 no R 4.4.3 em
15/10/2026. As tabelas do corpus sintético (formas x tema e formas x 12
entrevistas) trazem a saída do ``r/specif_reference.R`` gravada em
``fixtures/synth``.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.specificities import (
    Specificity,
    build_form_part_table,
    specificities,
)

SMALL_TABLE = np.array(
    [
        [12, 3, 1, 4],
        [2, 9, 3, 1],
        [1, 2, 11, 3],
        [5, 4, 3, 6],
        [0, 1, 2, 9],
    ],
    dtype=float,
)
SMALL_FORMS = ["fome", "dor", "fe", "casa", "sonda"]
SMALL_PARTS = ["p1", "p2", "p3", "p4"]

#: round(specificities(m), 4) do textometry para SMALL_TABLE (formas x partes).
TEXTOMETRY_SMALL = [
    [4.1241, -0.6015, -1.8160, -0.5724],
    [-0.6458, 3.1552, -0.3250, -1.4598],
    [-1.4168, -0.7493, 4.1610, -0.6480],
    [0.3365, -0.2260, -0.5251, 0.4136],
    [-1.5838, -0.7609, -0.4030, 3.4618],
]
#: O R arredonda em 4 casas e o Python em 3: a diferença fica abaixo de 0,00055.
ROUNDING_TOLERANCE = 1e-3

#: Células com escore >= 2 (min_score padrão) na tabela pequena, em ordem.
STRONG_CELLS = [("fome", "p1"), ("dor", "p2"), ("fe", "p3"), ("sonda", "p4")]

#: Variável do uce_meta e a tabela formas x partes entregue ao R.
SYNTH_TABLES = [("tema", "table_tema.csv"), ("uci_id", "table_uci.csv")]
#: Tabela entregue ao R e a saída do textometry para ela.
SYNTH_SCORES = [
    ("table_tema.csv", "spec_tema_r.csv"),
    ("table_uci.csv", "spec_uci_r.csv"),
]


def _signed(results: list[Specificity]) -> dict[tuple[str, str], float]:
    """Escore assinado por (forma, parte), no formato do textometry."""
    return {
        (s.form, s.part): s.score if s.sign == "+" else -s.score for s in results
    }


def test_specificities_small_table_matches_textometry_scores() -> None:
    """RN-05 Os escores coincidem com os do pacote textometry."""
    # Act
    results = specificities(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS, min_score=0.0)

    # Assert
    signed = _signed(results)
    expected = {
        (form, part): TEXTOMETRY_SMALL[i][j]
        for i, form in enumerate(SMALL_FORMS)
        for j, part in enumerate(SMALL_PARTS)
    }
    assert signed.keys() == expected.keys()
    for cell, score in expected.items():
        assert signed[cell] == pytest.approx(score, abs=ROUNDING_TOLERANCE), cell


def test_specificities_small_table_reports_observed_and_expected() -> None:
    # Act
    results = specificities(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS, min_score=0.0)

    # Assert
    first = next(s for s in results if (s.form, s.part) == ("fome", "p1"))
    assert first == Specificity(
        form="fome", part="p1", score=4.124, sign="+", observed=12, expected=4.878
    )


def test_specificities_default_min_score_keeps_only_strong_cells() -> None:
    # Act
    results = specificities(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS)

    # Assert
    assert [(s.form, s.part) for s in results] == STRONG_CELLS
    assert all(s.score >= 2.0 and s.sign == "+" for s in results)


def test_specificities_sorts_by_part_then_descending_score() -> None:
    # Act
    results = specificities(SMALL_TABLE, SMALL_FORMS, SMALL_PARTS, min_score=0.0)

    # Assert
    keys = [(s.part, -s.score) for s in results]
    assert keys == sorted(keys)


def test_specificities_skips_form_without_occurrences() -> None:
    # Arrange
    table = np.vstack([SMALL_TABLE, np.zeros(4)])
    forms = [*SMALL_FORMS, "ausente"]

    # Act
    results = specificities(table, forms, SMALL_PARTS, min_score=0.0)

    # Assert
    assert "ausente" not in {s.form for s in results}
    assert len(results) == SMALL_TABLE.size


def test_specificities_empty_table_returns_empty_list() -> None:
    # Act
    results = specificities(np.zeros((2, 3)), ["a", "b"], ["p1", "p2", "p3"])

    # Assert
    assert results == []


@pytest.mark.parametrize(("variable", "table_name"), SYNTH_TABLES)
def test_build_form_part_table_synth_matches_r_input_table(
    synth_dtm: tuple,
    synth_meta: pd.DataFrame,
    synth_table: Callable,
    variable: str,
    table_name: str,
) -> None:
    # Arrange
    matrix, forms, uce_ids = synth_dtm
    labels = synth_meta.set_index("uce_id").loc[uce_ids, variable].tolist()
    expected, expected_forms, expected_parts = synth_table(table_name)

    # Act
    table, parts = build_form_part_table(matrix, labels, forms)

    # Assert
    assert parts == expected_parts
    assert forms == expected_forms
    assert np.array_equal(table, expected)


@pytest.mark.parametrize(("table_name", "r_name"), SYNTH_SCORES)
def test_specificities_synth_table_matches_textometry_scores(
    synth_table: Callable,
    synth_r_output: Callable[[str], pd.DataFrame],
    table_name: str,
    r_name: str,
) -> None:
    """RN-05 Os escores da tabela sintética coincidem com os do textometry."""
    # Arrange
    table, forms, parts = synth_table(table_name)
    reference = synth_r_output(r_name)

    # Act
    results = specificities(table, forms, parts, min_score=0.0)

    # Assert
    signed = _signed(results)
    assert len(signed) == len(reference) == table.size
    diffs = [
        abs(signed[(row.forma, row.parte)] - row.score)
        for row in reference.itertuples(index=False)
    ]
    assert max(diffs) <= ROUNDING_TOLERANCE
    assert all(
        np.sign(signed[(row.forma, row.parte)]) == np.sign(row.score)
        for row in reference.itertuples(index=False)
    )
