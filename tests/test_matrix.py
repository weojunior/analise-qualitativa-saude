"""Testes de caracterização da matriz UCE x forma e da exportação (matrix.py).

As UCEs são montadas à mão, com os lemas ativos já definidos, para isolar a
matriz da tokenização e do léxico.

O caso marcado com ``xfail`` estrito descreve o comportamento desejado para o
defeito achado em 16/10/2026. A correção remove a marca.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline.corpus import Uce
from labiialex_pipeline.errors import MatrixError
from labiialex_pipeline.matrix import (
    DEFAULT_MIN_FREQ,
    MIN_UCES,
    build_count_matrix,
    build_dtm,
    export_for_r,
)



def _uces(*lemmas: list[str], uci_id: str = "g1") -> list[Uce]:
    """Uma UCE por lista de lemas ativos, na ordem dada."""
    return [
        Uce(uci_id=uci_id, index=i, text="", tokens=list(lem), active_lemmas=list(lem))
        for i, lem in enumerate(lemmas)
    ]


# ---------------------------------------------------------------- build_dtm


def test_build_dtm_is_binary_with_frequencies() -> None:
    # Arrange
    uces = _uces(
        ["dor", "dor", "febre"],
        ["dor", "sono"],
        ["febre", "sono"],
        ["dor", "febre", "febre"],
    )

    # Act
    dtm = build_dtm(uces, min_freq=2)

    # Assert
    assert dtm.forms == ["dor", "febre", "sono"]
    assert dtm.uce_ids == [f"g1__uce{i:04d}" for i in range(4)]
    assert dtm.matrix.toarray().tolist() == [
        [1, 1, 0],
        [1, 0, 1],
        [0, 1, 1],
        [1, 1, 0],
    ]
    assert dtm.form_freq == {"dor": 4, "febre": 4, "sono": 2}
    assert dtm.form_nuce == {"dor": 3, "febre": 3, "sono": 2}
    assert dtm.shape == (4, 3)
    assert dtm.matrix.dtype == np.int8


def test_build_dtm_min_freq_counts_occurrences_not_uces() -> None:
    # Arrange: "eco" aparece 3 vezes, todas na mesma UCE
    uces = _uces(["eco", "eco", "eco", "dor"], ["dor"], ["dor"], ["dor"])

    # Act
    dtm = build_dtm(uces, min_freq=3)

    # Assert
    assert dtm.forms == ["dor", "eco"]
    assert dtm.form_nuce["eco"] == 1


def test_build_dtm_sorts_forms_by_code_point() -> None:
    # Arrange
    forms = ["água", "zebra", "Ábaco", "ábaco", "abacate"]
    uces = _uces(forms, forms, forms, forms)

    # Act
    dtm = build_dtm(uces, min_freq=1)

    # Assert: acento e maiúscula fora da ordem alfabética do R
    assert dtm.forms == ["abacate", "zebra", "Ábaco", "ábaco", "água"]


def test_build_dtm_drops_empty_uces_and_keeps_ids_aligned() -> None:
    # Arrange: a UCE 1 só tem forma rara, a 3 não tem nenhuma
    uces = _uces(["dor"], ["raro"], ["dor"], [], ["dor"], ["dor"])

    # Act
    dtm = build_dtm(uces, min_freq=3)

    # Assert
    assert dtm.uce_ids == ["g1__uce0000", "g1__uce0002", "g1__uce0004", "g1__uce0005"]
    assert dtm.matrix.toarray().tolist() == [[1], [1], [1], [1]]


def test_build_dtm_too_few_uces_raises() -> None:
    # Arrange
    uces = _uces(*[["dor"]] * (MIN_UCES - 1))

    # Act / Assert
    with pytest.raises(MatrixError, match="mínimo 4"):
        build_dtm(uces)


def test_build_dtm_without_frequent_form_raises() -> None:
    # Arrange
    uces = _uces(["a"], ["b"], ["c"], ["d"])

    # Act / Assert
    with pytest.raises(MatrixError, match="frequência >= 3"):
        build_dtm(uces)


def test_build_dtm_defaults() -> None:
    # Assert
    assert (DEFAULT_MIN_FREQ, MIN_UCES) == (3, 4)


def test_build_dtm_checks_minimum_after_dropping_empty_uces() -> None:
    # Arrange: quatro UCEs, duas sem forma ativa
    uces = _uces(["dor", "dor"], ["dor"], [], [])

    # Act / Assert
    with pytest.raises(MatrixError, match="mínimo 4"):
        build_dtm(uces, min_freq=3)


def test_build_dtm_minimum_counts_uces_without_retained_form() -> None:
    # Arrange: a forma "rara" não chega a min_freq e deixa a UCE vazia
    uces = _uces(["dor"], ["dor"], ["dor"], ["rara"], ["rara"])

    # Act / Assert
    with pytest.raises(MatrixError, match=r"Apenas 3 UCEs com forma retida \(de 5\)"):
        build_dtm(uces, min_freq=3)


# ------------------------------------------------------- build_count_matrix


def test_build_count_matrix_aggregates_by_document() -> None:
    # Arrange
    uces = _uces(["dor", "dor"], ["febre"], uci_id="g2") + _uces(["dor", "fora"])

    # Act
    matrix, order = build_count_matrix(uces, ["dor", "febre"])

    # Assert: ordem de aparição, forma fora do vocabulário ignorada
    assert order == ["g2", "g1"]
    assert matrix.tolist() == [[2, 1], [1, 0]]


@pytest.mark.parametrize("level", ["uce", "UCI", "qualquer"])
def test_build_count_matrix_any_other_level_is_per_uce(level: str) -> None:
    # Arrange
    uces = _uces(["dor"], ["dor", "dor"])

    # Act
    matrix, order = build_count_matrix(uces, ["dor"], level=level)

    # Assert
    assert order == ["g1__uce0000", "g1__uce0001"]
    assert matrix.tolist() == [[1], [2]]


# ------------------------------------------------------------- export_for_r


def test_export_for_r_writes_semicolon_files(tmp_path: Path) -> None:
    # Arrange
    uces = _uces(["dor", "ação"], ["ação"], ["dor", "ação"], ["dor"])
    dtm = build_dtm(uces, min_freq=1)

    # Act
    paths = export_for_r(dtm, tmp_path / "saida" / "prep")

    # Assert
    assert paths["dtm"].read_text(encoding="utf-8") == (
        "uce_id;ação;dor\n"
        "g1__uce0000;1;1\n"
        "g1__uce0001;1;0\n"
        "g1__uce0002;1;1\n"
        "g1__uce0003;0;1\n"
    )
    assert paths["forms"].read_text(encoding="utf-8") == (
        "forme;frequencia;n_uce\nação;3;3\ndor;3;3\n"
    )


def test_export_for_r_round_trips_through_pandas(tmp_path: Path) -> None:
    # Arrange
    uces = _uces(["dor", "febre"], ["febre"], ["dor"], ["dor", "febre"])
    dtm = build_dtm(uces, min_freq=1)

    # Act
    paths = export_for_r(dtm, tmp_path)
    frame = pd.read_csv(paths["dtm"], sep=";", index_col=0, encoding="utf-8")

    # Assert
    assert frame.index.tolist() == dtm.uce_ids
    assert frame.to_numpy().tolist() == dtm.matrix.toarray().tolist()
