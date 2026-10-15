"""Testes de caracterização da CHD de Reinert (labiialex_pipeline.reinert).

A entrada é a matriz congelada do corpus sintético (60 UCEs, 50 formas, três
temas plantados de 20 UCEs). A referência é a partição do CHD.R do IRaMuTeQ
gravada em ``fixtures/synth/chd_r_partitions.csv``.

O Python coincide com o CHD.R em 2 e 3 classes. De 4 classes em diante a
partição diverge (Rand ajustado 0,9727, 0,7316 e 0,9281 em 4, 5 e 6), e esses
casos ficam como falha esperada estrita: se um dia passarem, o teste avisa para
tirar a marca. As causas observadas estão no README da pasta de fixtures.

Os valores em Python que o R não devolve (qui-quadrado das divisões, termos
característicos, árvore e estabilidade) fixam o comportamento atual da main
06c5739.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from scipy.special import comb
from scipy.stats import chi2_contingency

from labiialex_pipeline import reinert

#: Alvos em que a partição do Python coincide com a do CHD.R.
TARGETS_MATCHING_R = [2, 3]
#: Alvos em que a partição diverge do CHD.R (falha esperada).
TARGETS_DIVERGING_FROM_R = [4, 5, 6]
DIVERGENCE_REASON = (
    "a CHD em Python diverge do CHD.R além dos 3 temas plantados "
    "(limiar de colunas e desempate da maior classe; ver o README dos fixtures)"
)

#: Tamanhos das classes da CHD em Python por alvo, em ordem decrescente.
CLASS_SIZES_BY_TARGET = {
    2: {1: 40, 2: 20},
    3: {1: 20, 2: 20, 3: 20},
    4: {1: 20, 2: 20, 3: 12, 4: 8},
    5: {1: 20, 2: 14, 3: 12, 4: 8, 5: 6},
    6: {1: 15, 2: 14, 3: 12, 4: 8, 5: 6, 6: 5},
}
#: Qui-quadrado de inércia de cada divisão, na ordem em que aconteceram.
SPLIT_CHI2_SIX_CLASSES = [562.0650, 370.4045, 39.1210, 30.7470, 26.6217]
#: Tema plantado que cada classe recupera na CHD em 3 classes.
THEME_BY_CLASS = {1: "alimentacao", 2: "sintomas", 3: "familia"}
#: Três primeiras formas características de cada classe, com o qui-quadrado.
TOP_TERMS_THREE_CLASSES = {
    1: [("apetite", 55.6098), ("nutrição", 55.6098), ("alimentar", 51.4286)],
    2: [("dose", 55.6098), ("cansaço", 47.4419), ("enjoo", 47.4419)],
    3: [("mãe", 55.6098), ("união", 51.4286), ("amor", 47.4419)],
}
#: Número de formas características (qui-quadrado >= 3,84) de cada classe.
N_TERMS_THREE_CLASSES = {1: 12, 2: 12, 3: 14}

#: Blocos ordenados pelo fator 1: três UCEs só com a forma A, três só com a B.
TWO_BLOCKS = np.array([[1, 0], [1, 0], [1, 0], [0, 1], [0, 1], [0, 1]])
#: Uma UCE com a forma A e cinco com a B: o melhor corte livre isola a primeira.
ONE_AGAINST_FIVE = np.array([[1, 0], [0, 1], [0, 1], [0, 1], [0, 1], [0, 1]])


def _adjusted_rand_index(labels_a: list, labels_b: list) -> float:
    """Rand ajustado (Hubert e Arabie) entre duas partições, sem o sklearn.

    Args:
        labels_a: classe de cada elemento na primeira partição.
        labels_b: classe de cada elemento na segunda, na mesma ordem.

    Returns:
        1.0 para partições idênticas a menos dos rótulos.
    """
    _, idx_a = np.unique(np.asarray(labels_a), return_inverse=True)
    _, idx_b = np.unique(np.asarray(labels_b), return_inverse=True)
    table = np.zeros((idx_a.max() + 1, idx_b.max() + 1))
    np.add.at(table, (idx_a, idx_b), 1)
    sum_cells = comb(table, 2).sum()
    sum_rows = comb(table.sum(axis=1), 2).sum()
    sum_cols = comb(table.sum(axis=0), 2).sum()
    expected = sum_rows * sum_cols / comb(len(labels_a), 2)
    maximum = (sum_rows + sum_cols) / 2
    return float((sum_cells - expected) / (maximum - expected))


def _run(
    synth_dtm: tuple[np.ndarray, list[str], list[str]], n_classes: int, **kwargs: object
) -> reinert.ChdResult:
    """Roda a CHD sobre a matriz sintética."""
    matrix, forms, uce_ids = synth_dtm
    return reinert.run_chd(
        sparse.csr_matrix(matrix), forms, uce_ids, n_classes=n_classes, **kwargs
    )


@pytest.mark.parametrize(
    "n_classes",
    TARGETS_MATCHING_R
    + [
        pytest.param(k, marks=pytest.mark.xfail(strict=True, reason=DIVERGENCE_REASON))
        for k in TARGETS_DIVERGING_FROM_R
    ],
)
def test_run_chd_synth_matches_chd_r_partition(
    synth_dtm: tuple, synth_r_partitions: pd.DataFrame, n_classes: int
) -> None:
    # Arrange
    _, _, uce_ids = synth_dtm
    r_partition = synth_r_partitions.set_index("uce_id")[f"k{n_classes}"]

    # Act
    result = _run(synth_dtm, n_classes)

    # Assert
    ari = _adjusted_rand_index(list(result.assignments), r_partition[uce_ids].tolist())
    assert ari == pytest.approx(1.0)


@pytest.mark.parametrize("n_classes", sorted(CLASS_SIZES_BY_TARGET))
def test_run_chd_synth_class_sizes_by_target(synth_dtm: tuple, n_classes: int) -> None:
    # Act
    result = _run(synth_dtm, n_classes)

    # Assert
    assert result.n_classes == n_classes
    assert result.class_sizes == CLASS_SIZES_BY_TARGET[n_classes]


def test_run_chd_synth_split_chi2_in_split_order(synth_dtm: tuple) -> None:
    # Act
    result = _run(synth_dtm, 6)

    # Assert
    assert result.split_chi2 == pytest.approx(SPLIT_CHI2_SIX_CLASSES, abs=1e-4)


def test_run_chd_synth_three_classes_recovers_planted_themes(
    synth_dtm: tuple, synth_meta: pd.DataFrame
) -> None:
    # Arrange
    themes = synth_meta.set_index("uce_id")["tema"]

    # Act
    result = _run(synth_dtm, 3)

    # Assert
    uce_ids = np.asarray(result.uce_ids)
    found = {
        class_id: set(themes[uce_ids[result.assignments == class_id]])
        for class_id in THEME_BY_CLASS
    }
    assert found == {class_id: {theme} for class_id, theme in THEME_BY_CLASS.items()}


def test_run_chd_synth_three_classes_top_characteristic_terms(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 3)

    # Assert
    top = {
        class_id: [(t.form, round(t.chi2, 4)) for t in terms[:3]]
        for class_id, terms in result.characteristic_terms.items()
    }
    counts = {k: len(v) for k, v in result.characteristic_terms.items()}
    assert top == TOP_TERMS_THREE_CLASSES
    assert counts == N_TERMS_THREE_CLASSES


def test_run_chd_synth_three_classes_terms_are_over_represented(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 3)

    # Assert
    terms = [t for v in result.characteristic_terms.values() for t in v]
    assert all(t.chi2 >= reinert.CHI2_THRESHOLD for t in terms)
    assert {t.sign for t in terms} == {"+"}


def test_run_chd_synth_three_classes_tree_topology(synth_dtm: tuple) -> None:
    # Act
    result = _run(synth_dtm, 3)

    # Assert
    shape = [
        (node["children"], node["size"], node["order"], node.get("label"))
        for node in result.tree
    ]
    assert shape == [
        ([1, 2], 60, 1, None),
        (None, 20, 1, 1),
        ([3, 4], 40, 2, None),
        (None, 20, 2, 2),
        (None, 20, 2, 3),
    ]
    assert [result.tree[0]["chi2"], result.tree[2]["chi2"]] == pytest.approx(
        SPLIT_CHI2_SIX_CLASSES[:2], abs=1e-4
    )


def test_run_chd_without_relocation_keeps_three_class_partition(
    synth_dtm: tuple,
) -> None:
    # Arrange
    with_relocation = _run(synth_dtm, 3)

    # Act
    without_relocation = _run(synth_dtm, 3, relocate=False)

    # Assert
    assert np.array_equal(without_relocation.assignments, with_relocation.assignments)


def test_run_chd_with_min_class_size_above_half_keeps_single_class(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 3, min_class_size=31)

    # Assert
    assert result.n_classes == 1
    assert result.class_sizes == {1: 60}
    assert result.split_chi2 == []


def test_chd_stability_synth_three_classes_is_perfect(synth_dtm: tuple) -> None:
    # Arrange
    matrix, forms, uce_ids = synth_dtm
    assignments = _run(synth_dtm, 3).assignments

    # Act
    stability = reinert.chd_stability(
        sparse.csr_matrix(matrix), forms, uce_ids, assignments, n_classes=3
    )

    # Assert
    assert stability == {
        "n_runs": 8,
        "subsample": 0.85,
        "within_class_coassoc": 1.0,
        "between_class_coassoc": 0.0,
        "stability": 1.0,
    }


def test_best_inertia_cut_separates_two_blocks() -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(TWO_BLOCKS)

    # Assert
    assert cut == 3
    assert chi2 == pytest.approx(6.0)


@pytest.mark.parametrize(
    ("min_size", "expected_cut", "expected_chi2"), [(1, 1, 6.0), (2, 2, 2.4)]
)
def test_best_inertia_cut_respects_min_size(
    min_size: int, expected_cut: int, expected_chi2: float
) -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(ONE_AGAINST_FIVE, min_size)

    # Assert
    assert cut == expected_cut
    assert chi2 == pytest.approx(expected_chi2)


def test_signed_chi2_terms_matches_scipy_without_yates(synth_dtm: tuple) -> None:
    # Arrange
    matrix, forms, _ = synth_dtm
    in_class = _run(synth_dtm, 3).assignments == 1
    present = matrix > 0

    # Act
    terms = reinert._signed_chi2_terms(
        matrix, in_class, forms, reinert.CHI2_THRESHOLD
    )

    # Assert
    assert len(terms) == N_TERMS_THREE_CLASSES[1]
    for term in terms:
        j = forms.index(term.form)
        a = int(present[in_class, j].sum())
        b = int(present[~in_class, j].sum())
        table = [[a, int(in_class.sum()) - a], [b, int((~in_class).sum()) - b]]
        expected = chi2_contingency(table, correction=False)[0]
        assert term.chi2 == pytest.approx(expected)
