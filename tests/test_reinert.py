"""Testes de caracterização da CHD de Reinert (labiialex_pipeline.reinert).

Três entradas congeladas. A matriz do corpus sintético (60 UCEs, 50 formas,
três temas plantados de 20 UCEs), uma matriz aleatória com temas plantados
(59 UCEs, 47 formas, ``gerar_aleat.py``) e a matriz pequena p35 (22 UCEs, 43
formas), que tem um empate exato de qui-quadrado no ``find.max``. A referência é
a partição do CHD.R do IRaMuTeQ gravada em ``fixtures/synth``, de 2 a 6 classes.

A CHD em Python replica oito comportamentos do CHD.R, cada um com teste
próprio abaixo: limiar de colunas no subconjunto, raiz só sem colunas vazias,
eliminação das formas sub-representadas da linhagem, corte livre do
``find.max``, realocação, UCE vazia como classe 0, desempate pela ordem de texto
dos rótulos e eixo calculado como o ``boostana``. No fixture sintético o
limiar, o corte livre, o desempate e o eixo mudam a partição. Na matriz
aleatória, o limiar, a raiz, a linhagem, a realocação e a UCE vazia.

Os valores em Python que o R não devolve (qui-quadrado das divisões, termos
característicos, árvore e estabilidade) fixam o comportamento da porta.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from scipy.special import comb
from scipy.stats import chi2_contingency

from labiialex_pipeline import reinert

#: Alvos comparados com o CHD.R nos dois fixtures.
TARGETS = [2, 3, 4, 5, 6]

#: Tamanhos das classes por alvo no fixture sintético, iguais aos do CHD.R.
CLASS_SIZES_BY_TARGET = {
    2: {1: 40, 2: 20},
    3: {1: 20, 2: 20, 3: 20},
    4: {1: 20, 2: 20, 3: 13, 4: 7},
    5: {1: 20, 2: 16, 3: 13, 4: 7, 5: 4},
    6: {1: 16, 2: 14, 3: 13, 4: 7, 5: 6, 6: 4},
}
#: Qui-quadrado de inércia de cada divisão, na ordem em que aconteceram.
SPLIT_CHI2_SIX_CLASSES = [562.0650, 370.4045, 37.8428, 26.7041, 30.0650]
#: Tema plantado que cada classe recupera na CHD em 3 classes.
THEME_BY_CLASS = {1: "alimentacao", 2: "familia", 3: "sintomas"}
#: Três primeiras formas características de cada classe, com o qui-quadrado.
TOP_TERMS_THREE_CLASSES = {
    1: [("apetite", 55.6098), ("nutrição", 55.6098), ("alimentar", 51.4286)],
    2: [("mãe", 55.6098), ("união", 51.4286), ("amor", 47.4419)],
    3: [("dose", 55.6098), ("cansaço", 47.4419), ("enjoo", 47.4419)],
}
#: Número de formas características (qui-quadrado >= 3,84) de cada classe.
N_TERMS_THREE_CLASSES = {1: 12, 2: 14, 3: 12}

#: Blocos ordenados pelo fator 1: três UCEs só com a forma A, três só com a B.
TWO_BLOCKS = np.array([[1, 0], [1, 0], [1, 0], [0, 1], [0, 1], [0, 1]])
#: Uma UCE com a forma A e cinco com a B: o melhor corte livre isola a primeira.
ONE_AGAINST_FIVE = np.array([[1, 0], [0, 1], [0, 1], [0, 1], [0, 1], [0, 1]])
#: Somas das formas numa classe: vazia, 1, 3 (até o limiar), 4 e 7.
FORM_SUMS = np.array([0, 1, 3, 4, 7])
#: Divisão 5 da matriz p35 (rótulo 4): UCEs u019, u016, u015, u017, u011 e
#: u020 na ordem do 1.º fator, formas f15, f17, f22, f30 e f38. Os cortes 2 e 4
#: empatam em 3,225 e o ``find.max`` do CHD.R fica com o 2.
P35_DIVISION_FIVE = np.array([
    [1, 1, 0, 1, 0],
    [1, 1, 1, 1, 0],
    [0, 1, 1, 1, 1],
    [1, 1, 0, 0, 1],
    [1, 0, 1, 1, 1],
    [1, 0, 1, 0, 1],
])
#: Qui-quadrado de inércia dos dois cortes empatados da divisão 5 da p35.
P35_TIED_CHI2 = 3.225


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
    dtm: tuple[np.ndarray, list[str], list[str]], n_classes: int, **kwargs: object
) -> reinert.ChdResult:
    """Roda a CHD sobre uma matriz congelada."""
    matrix, forms, uce_ids = dtm
    return reinert.run_chd(
        sparse.csr_matrix(matrix), forms, uce_ids, n_classes=n_classes, **kwargs
    )


def _run_matrix(matrix: np.ndarray, n_classes: int) -> reinert.ChdResult:
    """Roda a CHD sobre uma matriz montada no teste."""
    forms = [f"f{j}" for j in range(matrix.shape[1])]
    uce_ids = [f"u{i}" for i in range(matrix.shape[0])]
    return reinert.run_chd(
        sparse.csr_matrix(matrix), forms, uce_ids, n_classes=n_classes
    )


# ----------------------------------------------------------- partição do R
@pytest.mark.parametrize("n_classes", TARGETS)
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


@pytest.mark.parametrize("n_classes", TARGETS)
def test_run_chd_synth_class_numbers_match_r_driver(
    synth_dtm: tuple, synth_r_partitions: pd.DataFrame, n_classes: int
) -> None:
    # Arrange: o chd_reference.R numera por tamanho e, no empate, pelo rótulo.
    _, _, uce_ids = synth_dtm
    r_partition = synth_r_partitions.set_index("uce_id")[f"k{n_classes}"]

    # Act
    result = _run(synth_dtm, n_classes)

    # Assert
    assert result.assignments.tolist() == r_partition[uce_ids].tolist()


@pytest.mark.parametrize("n_classes", TARGETS)
def test_run_chd_aleat_class_numbers_match_r_driver(
    aleat_dtm: tuple, aleat_r_partitions: pd.DataFrame, n_classes: int
) -> None:
    # Arrange
    _, _, uce_ids = aleat_dtm
    r_partition = aleat_r_partitions.set_index("uce_id")[f"k{n_classes}"]

    # Act
    result = _run(aleat_dtm, n_classes)

    # Assert
    assert result.assignments.tolist() == r_partition[uce_ids].tolist()


@pytest.mark.parametrize("n_classes", TARGETS)
def test_run_chd_aleat_matches_chd_r_partition(
    aleat_dtm: tuple, aleat_r_partitions: pd.DataFrame, n_classes: int
) -> None:
    # Arrange
    _, _, uce_ids = aleat_dtm
    r_partition = aleat_r_partitions.set_index("uce_id")[f"k{n_classes}"]

    # Act
    result = _run(aleat_dtm, n_classes)

    # Assert
    ari = _adjusted_rand_index(list(result.assignments), r_partition[uce_ids].tolist())
    assert ari == pytest.approx(1.0)


def test_run_chd_aleat_six_classes_unclassifies_same_uce_as_chd_r(
    aleat_dtm: tuple, aleat_r_partitions: pd.DataFrame
) -> None:
    # Arrange
    _, _, uce_ids = aleat_dtm
    r_partition = aleat_r_partitions.set_index("uce_id")["k6"]
    r_unclassified = set(r_partition.index[r_partition == 0])

    # Act
    result = _run(aleat_dtm, 6)

    # Assert
    py_unclassified = {u for u, c in zip(uce_ids, result.assignments) if c == 0}
    assert py_unclassified == r_unclassified == {"u057"}
    assert result.n_classes == 6


@pytest.mark.parametrize("n_classes", TARGETS)
def test_run_chd_p35_class_numbers_match_r_driver(
    p35_dtm: tuple, p35_r_partitions: pd.DataFrame, n_classes: int
) -> None:
    # Arrange: em 6 classes a divisão 5 tem dois cortes com o mesmo
    # qui-quadrado, e o CHD.R fica com o primeiro.
    _, _, uce_ids = p35_dtm
    r_partition = p35_r_partitions.set_index("uce_id")[f"k{n_classes}"]

    # Act
    result = _run(p35_dtm, n_classes)

    # Assert
    assert result.assignments.tolist() == r_partition[uce_ids].tolist()


# ------------------------------------------------- resultado no fixture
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


def test_run_chd_synth_without_unclassified_uce_has_no_warning(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 6)

    # Assert
    assert result.warnings == []
    assert int((result.assignments == 0).sum()) == 0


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


@pytest.mark.parametrize(
    ("reference", "subsample_labels"),
    [
        ([1, 1, 2, 2, 0, 0], [1, 1, 2, 2, 1, 2]),
        ([1, 1, 1, 2, 2, 2], [1, 1, 0, 2, 2, 0]),
    ],
    ids=["classe-0-na-referencia", "classe-0-na-subamostra"],
)
def test_chd_stability_leaves_class_zero_out_of_pairs(
    monkeypatch: pytest.MonkeyPatch, reference: list[int],
    subsample_labels: list[int],
) -> None:
    # Arrange: com 6 UCEs a subamostra tem todas (piso de 11), e a CHD de cada
    # rodada devolve as classes fixadas no teste. Entre as UCEs classificadas
    # nas duas partições, as classes coincidem.
    def fake_run_chd(dtm, forms, uce_ids, **kwargs) -> reinert.ChdResult:
        labels = np.array(subsample_labels)
        return reinert.ChdResult(
            n_classes=2, assignments=labels, uce_ids=list(uce_ids),
            class_sizes={1: int((labels == 1).sum()), 2: int((labels == 2).sum())},
            characteristic_terms={1: [], 2: []},
        )

    monkeypatch.setattr(reinert, "run_chd", fake_run_chd)
    forms = ["f0", "f1"]
    uce_ids = [f"u{i}" for i in range(6)]

    # Act
    stability = reinert.chd_stability(
        sparse.csr_matrix(np.ones((6, 2))), forms, uce_ids, np.array(reference),
        n_classes=2, n_runs=2,
    )

    # Assert
    assert stability == {
        "n_runs": 2,
        "subsample": 0.85,
        "within_class_coassoc": 1.0,
        "between_class_coassoc": 0.0,
        "stability": 1.0,
    }


# ------------------------------------- comportamento 1: limiar no subconjunto
def test_split_columns_in_subset_drops_forms_with_sum_up_to_three() -> None:
    # Act
    columns = reinert._split_columns(FORM_SUMS, frozenset(), is_root=False)

    # Assert
    assert columns.tolist() == [3, 4]


# ---------------------------------- comportamento 2: raiz só sem colunas vazias
def test_split_columns_at_root_drops_only_empty_forms() -> None:
    # Act
    columns = reinert._split_columns(FORM_SUMS, frozenset(), is_root=True)

    # Assert
    assert columns.tolist() == [1, 2, 3, 4]


# --------------------------------------- comportamento 3: linhagem (listcol)
def test_split_columns_drops_forms_eliminated_in_lineage() -> None:
    # Act
    columns = reinert._split_columns(
        np.array([5, 5, 5]), frozenset({1}), is_root=False
    )

    # Assert
    assert columns.tolist() == [0, 2]


@pytest.mark.parametrize(
    ("n_low", "n_high", "expected"), [(10, 10, 3.8), (10, 30, 7.6), (30, 10, 7.6)]
)
def test_elimination_threshold_grows_with_size_ratio(
    n_low: int, n_high: int, expected: float
) -> None:
    # Act
    threshold = reinert._elimination_threshold(n_low, n_high)

    # Assert
    assert threshold == pytest.approx(expected)


def test_eliminated_forms_uses_yates_and_absence_rules() -> None:
    # Arrange: 10 UCEs no lado baixo e 10 no alto; colunas globais 10 a 13.
    # A: ausente no baixo, em 6 do alto. B: em 8 do baixo e 2 do alto.
    # C: em 7 do baixo e 2 do alto (5,05 sem Yates, 3,23 com Yates, limiar 3,8).
    # D: presente em todas.
    low = np.arange(20) < 10
    sub = np.zeros((20, 4), dtype=int)
    sub[10:16, 0] = 1
    sub[:8, 1] = 1
    sub[10:12, 1] = 1
    sub[:7, 2] = 1
    sub[10:12, 2] = 1
    sub[:, 3] = 1

    # Act
    eliminated_low, eliminated_high = reinert._eliminated_forms(
        sub, np.array([10, 11, 12, 13]), low
    )

    # Assert
    assert eliminated_low == [10]
    assert eliminated_high == [11]


def test_eliminated_forms_keeps_form_below_adaptive_threshold() -> None:
    # Arrange: 20 UCEs no baixo e 60 no alto, limiar 7,6. A forma está em 10 do
    # baixo e 15 do alto: qui-quadrado 4,36, que passaria do 3,84 fixo.
    low = np.arange(80) < 20
    sub = np.zeros((80, 1), dtype=int)
    sub[:10, 0] = 1
    sub[20:35, 0] = 1

    # Act
    eliminated = reinert._eliminated_forms(sub, np.array([0]), low)

    # Assert
    assert eliminated == ([], [])


# ----------------------------------------- comportamento 4: corte livre
def test_best_inertia_cut_separates_two_blocks() -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(TWO_BLOCKS)

    # Assert
    assert cut == 3
    assert chi2 == pytest.approx(6.0)


def test_best_inertia_cut_is_free_and_may_isolate_one_uce() -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(ONE_AGAINST_FIVE)

    # Assert
    assert cut == 1
    assert chi2 == pytest.approx(6.0)


def test_best_inertia_cut_without_positive_chi2_returns_no_cut() -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(np.ones((4, 2), dtype=int))

    # Assert
    assert (cut, chi2) == (0, 0.0)


def test_chi2_2xV_gives_same_double_to_cuts_tied_in_exact_arithmetic() -> None:
    # Arrange: lado baixo dos cortes 2 e 4 da divisão 5 da p35.
    ordered = P35_DIVISION_FIVE.astype(float)
    col_tot = ordered.sum(axis=0)
    left_two, left_four = ordered[:2].sum(axis=0), ordered[:4].sum(axis=0)

    # Act
    chi2_two = reinert._chi2_2xV(left_two, col_tot - left_two, col_tot, col_tot.sum())
    chi2_four = reinert._chi2_2xV(
        left_four, col_tot - left_four, col_tot, col_tot.sum()
    )

    # Assert
    assert chi2_two == chi2_four == P35_TIED_CHI2


def test_best_inertia_cut_keeps_first_of_tied_cuts_like_find_max() -> None:
    # Act
    cut, chi2 = reinert._best_inertia_cut(P35_DIVISION_FIVE)

    # Assert
    assert cut == 2
    assert chi2 == P35_TIED_CHI2


def test_run_chd_synth_five_classes_accepts_class_below_five_uces(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 5)

    # Assert
    assert min(result.class_sizes.values()) == 4


# ------------------------------------------- comportamento 5: realocação
def test_relocate_skips_when_one_side_has_fewer_than_five_uces() -> None:
    # Arrange: a 4.ª UCE do lado baixo tem a forma do lado alto.
    sub = np.array([[1, 0]] * 3 + [[0, 1]] * 7)
    low = np.arange(10) < 4

    # Act
    relocated = reinert._relocate(sub, low)

    # Assert
    assert relocated.tolist() == low.tolist()


def test_relocate_moves_uce_even_below_five_uces() -> None:
    # Arrange: 5 UCEs no lado baixo, a 5.ª com a forma do lado alto.
    sub = np.array([[1, 0]] * 4 + [[0, 1]] * 7)
    low = np.arange(11) < 5

    # Act
    relocated = reinert._relocate(sub, low)

    # Assert
    assert relocated.tolist() == (np.arange(11) < 4).tolist()


# ------------------------------------------ comportamento 6: UCE vazia
def test_run_chd_uce_without_forms_gets_class_zero() -> None:
    # Arrange: dois blocos de 6 UCEs e uma UCE sem forma no fim.
    matrix = np.array([[1, 0]] * 6 + [[0, 1]] * 6 + [[0, 0]])

    # Act
    result = _run_matrix(matrix, 2)

    # Assert
    assert result.assignments[-1] == 0
    assert result.n_classes == 2
    assert result.class_sizes == {1: 6, 2: 6}


def test_run_chd_characteristic_terms_leave_out_class_zero() -> None:
    # Arrange: sem a UCE vazia, a tabela 2x2 da forma f0 é [[6, 0], [0, 6]].
    matrix = np.array([[1, 0]] * 6 + [[0, 1]] * 6 + [[0, 0]])

    # Act
    result = _run_matrix(matrix, 2)

    # Assert
    chi2 = {t.form: t.chi2 for terms in result.characteristic_terms.values()
            for t in terms}
    assert chi2 == {"f0": pytest.approx(12.0), "f1": pytest.approx(12.0)}


def test_run_chd_warns_about_unclassified_uce() -> None:
    # Arrange
    matrix = np.array([[1, 0]] * 6 + [[0, 1]] * 6 + [[0, 0]])

    # Act
    result = _run_matrix(matrix, 2)

    # Assert
    assert len(result.warnings) == 1


# ------------------------------------------ comportamento 7: desempate
@pytest.mark.parametrize(
    ("sizes", "expected"),
    [
        ({2: 13, 3: 46}, 3),
        ({4: 20, 5: 20}, 4),
        ({3: 20, 10: 20}, 10),
    ],
    ids=["maior", "empate-numerico", "empate-texto"],
)
def test_pick_class_to_split_breaks_ties_by_label_text(
    sizes: dict[int, int], expected: int
) -> None:
    # Act
    label = reinert._pick_class_to_split(sizes)

    # Assert
    assert label == expected


# ------------------------------------------ comportamento 8: eixo boostana
def test_boostana_first_axis_equals_correspondence_first_axis(
    synth_dtm: tuple,
) -> None:
    # Arrange: coordenada principal das linhas no 1.º eixo da AFC clássica.
    matrix = synth_dtm[0].astype(float)
    p = matrix / matrix.sum()
    r, c = p.sum(axis=1), p.sum(axis=0)
    residual = (p - np.outer(r, c)) / np.sqrt(np.outer(r, c))
    u, s, _ = np.linalg.svd(residual, full_matrices=False)
    classic = u[:, 0] * s[0] / np.sqrt(r)

    # Act
    axis = reinert._boostana_first_axis(matrix)

    # Assert
    assert np.abs(axis) == pytest.approx(np.abs(classic), abs=1e-9)


# ----------------------------- regra própria: classe que o CHD.R não divide
def test_run_chd_cut_isolating_one_uce_keeps_class_undivided() -> None:
    # Act
    result = _run_matrix(ONE_AGAINST_FIVE, 2)

    # Assert
    assert result.n_classes == 1
    assert result.class_sizes == {1: 6}
    assert result.split_chi2 == []


def test_run_chd_cut_isolating_one_uce_warns() -> None:
    # Act
    result = _run_matrix(ONE_AGAINST_FIVE, 2)

    # Assert
    assert len(result.warnings) == 1


def test_run_chd_undivisible_class_lets_next_largest_split() -> None:
    # Arrange: 8 UCEs só com f0, que não se dividem, e 6 UCEs com f1 e mais
    # f2 nas 4 primeiras e f3 nas 4 últimas.
    block_a = [[1, 0, 0, 0]] * 8
    block_b = [[0, 1, 1, 0]] * 2 + [[0, 1, 1, 1]] * 2 + [[0, 1, 0, 1]] * 2
    matrix = np.array(block_a + block_b)

    # Act
    result = _run_matrix(matrix, 3)

    # Assert
    assert result.class_sizes == {1: 8, 2: 4, 3: 2}
    assert len(result.warnings) == 1


# --------------------------------------------- formas características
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
