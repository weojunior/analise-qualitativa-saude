# Requisitos: RN-09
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
from scipy import sparse

from labiialex_pipeline.corpus import Uce
from labiialex_pipeline.errors import MatrixError
from labiialex_pipeline.matrix import (
    DEFAULT_MIN_FREQ,
    MIN_UCES,
    NOME_DTM,
    NOME_DTM_CONTAGENS,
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


def test_build_dtm_counts_hold_the_occurrences_per_uce() -> None:
    """RN-09 A matriz de contagens soma as ocorrências de cada forma na UCE."""
    # Arrange
    uces = _uces(
        ["dor", "dor", "febre"],
        ["dor", "sono"],
        ["febre", "sono"],
        ["dor", "febre", "febre", "febre"],
    )

    # Act
    dtm = build_dtm(uces, min_freq=2)

    # Assert
    assert dtm.contagens.toarray().tolist() == [
        [2, 1, 0],
        [1, 0, 1],
        [0, 1, 1],
        [1, 3, 0],
    ]
    assert dtm.contagens.shape == dtm.matrix.shape


def test_build_dtm_counts_sum_to_the_global_frequency() -> None:
    """RN-09 A soma de cada coluna de contagens é a frequência global da forma."""
    # Arrange: "eco" aparece 3 vezes na mesma UCE
    uces = _uces(["eco", "eco", "eco", "dor"], ["dor"], ["dor", "dor"], ["dor"])

    # Act
    dtm = build_dtm(uces, min_freq=3)

    # Assert
    somas = np.asarray(dtm.contagens.sum(axis=0)).ravel().tolist()
    assert dict(zip(dtm.forms, somas)) == dtm.form_freq == {"dor": 5, "eco": 3}


def test_build_dtm_counts_ignore_forms_below_min_freq() -> None:
    """RN-09 A forma fora da matriz binária também fica fora das contagens."""
    # Arrange: "raro" aparece duas vezes, abaixo do min_freq 3
    uces = _uces(["dor", "raro", "raro"], ["dor"], ["dor"], ["dor"])

    # Act
    dtm = build_dtm(uces, min_freq=3)

    # Assert
    assert dtm.forms == ["dor"]
    assert dtm.contagens.toarray().tolist() == [[1], [1], [1], [1]]


def test_build_dtm_counts_drop_the_same_empty_uces() -> None:
    """RN-09 As contagens têm as mesmas linhas da binária depois do corte."""
    # Arrange: a UCE 1 só tem forma rara, a 3 não tem nenhuma
    uces = _uces(["dor", "dor"], ["raro"], ["dor"], [], ["dor"], ["dor", "dor", "dor"])

    # Act
    dtm = build_dtm(uces, min_freq=3)

    # Assert
    assert dtm.uce_ids == ["g1__uce0000", "g1__uce0002", "g1__uce0004", "g1__uce0005"]
    assert dtm.contagens.toarray().tolist() == [[2], [1], [1], [3]]


def test_build_dtm_binary_is_the_presence_of_the_counts() -> None:
    """RN-09 A binária continua 0/1 em int8 e é a presença das contagens."""
    # Arrange
    uces = _uces(["dor", "dor", "febre"], ["dor"], ["febre", "febre"], ["dor"])

    # Act
    dtm = build_dtm(uces, min_freq=1)

    # Assert
    assert dtm.matrix.dtype == np.int8
    assert dtm.matrix.toarray().tolist() == [[1, 1], [1, 0], [0, 1], [1, 0]]
    assert (dtm.contagens.toarray() > 0).astype(int).tolist() == (
        dtm.matrix.toarray().tolist()
    )


def test_build_dtm_counts_match_build_count_matrix_per_uce() -> None:
    """RN-09 As contagens batem com o ``build_count_matrix`` por UCE."""
    # Arrange
    uces = _uces(
        ["dor", "dor", "febre", "sono"], ["sono", "sono"], ["febre"], ["dor"],
        ["febre", "dor", "dor", "dor"],
    )
    dtm = build_dtm(uces, min_freq=2)

    # Act
    esperada, ordem = build_count_matrix(uces, dtm.forms, level="uce")

    # Assert
    assert ordem == dtm.uce_ids
    assert dtm.contagens.toarray().tolist() == esperada.tolist()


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


def test_export_for_r_writes_the_counts_with_the_binary_layout(
    tmp_path: Path,
) -> None:
    """RN-09 O dtm_contagens.csv tem as linhas e colunas do dtm.csv."""
    # Arrange
    uces = _uces(
        ["dor", "ação", "ação"], ["ação"], ["dor", "dor", "ação"], ["dor"])
    dtm = build_dtm(uces, min_freq=1)

    # Act
    paths = export_for_r(dtm, tmp_path)

    # Assert
    assert paths["dtm_contagens"] == tmp_path / NOME_DTM_CONTAGENS
    assert paths["dtm"] == tmp_path / NOME_DTM
    assert paths["dtm_contagens"].read_text(encoding="utf-8") == (
        "uce_id;ação;dor\n"
        "g1__uce0000;2;1\n"
        "g1__uce0001;1;0\n"
        "g1__uce0002;1;2\n"
        "g1__uce0003;0;1\n"
    )
    assert paths["dtm"].read_text(encoding="utf-8") == (
        "uce_id;ação;dor\n"
        "g1__uce0000;1;1\n"
        "g1__uce0001;1;0\n"
        "g1__uce0002;1;1\n"
        "g1__uce0003;0;1\n"
    )


def test_export_for_r_lists_the_outputs_in_order(tmp_path: Path) -> None:
    """O dicionário de saídas traz a binária, as contagens e as formas."""
    # Arrange
    dtm = build_dtm(_uces(["dor"], ["dor"], ["dor"], ["dor"]), min_freq=1)

    # Act
    paths = export_for_r(dtm, tmp_path)

    # Assert
    assert list(paths) == ["dtm", "dtm_contagens", "forms"]


class _EsparsaSemDensificar(sparse.csr_matrix):
    """csr que falha se alguém pedir a matriz densa inteira."""

    def toarray(self, *args: object, **kwargs: object) -> np.ndarray:
        """Falha: a exportação deve ler linha a linha."""
        raise AssertionError("a exportação densificou a matriz inteira")


def test_export_for_r_writes_row_by_row_without_densifying(tmp_path: Path) -> None:
    """As duas matrizes saem linha a linha da esparsa, com os mesmos bytes."""
    # Arrange
    uces = _uces(
        ["dor", "ação", "ação"], ["ação"], ["dor", "dor", "ação"], ["dor"])
    dtm = build_dtm(uces, min_freq=1)
    esperado = export_for_r(dtm, tmp_path / "densa")
    dtm.matrix = _EsparsaSemDensificar(dtm.matrix)
    dtm.contagens = _EsparsaSemDensificar(dtm.contagens)

    # Act
    paths = export_for_r(dtm, tmp_path / "esparsa")

    # Assert
    for nome in ("dtm", "dtm_contagens", "forms"):
        assert paths[nome].read_bytes() == esperado[nome].read_bytes()
