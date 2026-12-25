# Requisitos: RN-03, RN-26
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

A seleção de classes do modo padrão do IRaMuTeQ tem testes de cada ramo do
``find.terminales`` em árvores montadas à mão, a comparação com a seleção do
CHD.R gravada para as matrizes sintética e aleatória, a equivalência do modo K
(``nbcl_p1 = K`` e ``mincl = 1`` dão a CHD com K classes) e o caso em que a CHD
não completa as divisões, como na p35.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from scipy.special import comb
from scipy.stats import chi2_contingency

from labiialex_pipeline import reinert
from labiialex_pipeline.errors import ChdError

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
#: Número de formas características de sinal + (qui-quadrado >= 3,84) de cada
#: classe, iguais às da main c0c863c, antes do antiperfil.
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
    """RN-03 A partição coincide com a do CHD.R no corpus sintético."""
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
    """RN-03 A partição coincide com a do CHD.R na matriz aleatória."""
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
    """RN-03 Os números de classe coincidem com os do CHD.R na matriz de empates."""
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
    counts = {
        k: sum(1 for t in v if t.sign == "+")
        for k, v in result.characteristic_terms.items()
    }
    assert top == TOP_TERMS_THREE_CLASSES
    assert counts == N_TERMS_THREE_CLASSES


def test_run_chd_synth_three_classes_terms_have_sign_of_expected_count(
    synth_dtm: tuple,
) -> None:
    # Act
    result = _run(synth_dtm, 3)

    # Assert: + quando a forma aparece na classe ao menos o esperado, - abaixo
    n_classified = sum(result.class_sizes.values())
    signs = set()
    for class_id, terms in result.characteristic_terms.items():
        share = result.class_sizes[class_id] / n_classified
        for t in terms:
            assert t.chi2 >= reinert.CHI2_THRESHOLD
            assert t.sign == ("+" if t.n_in_class >= t.n_total * share else "-")
            signs.add(t.sign)
    assert signs == {"+", "-"}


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
    """RN-03 Cortes empatados na aritmética exata recebem o mesmo valor."""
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
    """RN-03 Em corte empatado vale o primeiro, como o ``find.max`` do R."""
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

    # Assert: o valor de cada forma listada e a lista completa acima do corte
    assert sum(1 for t in terms if t.sign == "+") == N_TERMS_THREE_CLASSES[1]
    scipy_chi2 = {}
    for j, form in enumerate(forms):
        a = int(present[in_class, j].sum())
        b = int(present[~in_class, j].sum())
        if a + b in (0, len(in_class)):
            continue
        table = [[a, int(in_class.sum()) - a], [b, int((~in_class).sum()) - b]]
        scipy_chi2[form] = chi2_contingency(table, correction=False)[0]
    for term in terms:
        assert term.chi2 == pytest.approx(scipy_chi2[term.form])
    above = {f for f, v in scipy_chi2.items() if v >= reinert.CHI2_THRESHOLD}
    assert {t.form for t in terms} == above


def test_signed_chi2_terms_with_zero_threshold_leaves_out_form_without_uce() -> None:
    # Arrange: a terceira forma não aparece em nenhuma UCE da população
    matrix = np.column_stack([TWO_BLOCKS, np.zeros(6, dtype=int)])
    in_class = np.array([True, True, True, False, False, False])

    # Act
    terms = reinert._signed_chi2_terms(matrix, in_class, ["f0", "f1", "zero"], 0.0)

    # Assert
    assert [(t.form, t.sign) for t in terms] == [("f0", "+"), ("f1", "-")]


def test_signed_chi2_terms_lists_form_absent_from_class_with_negative_sign() -> None:
    # Arrange: f1 falta nas 3 UCEs da classe e está nas 3 de fora (qui2 6)
    in_class = np.array([True, True, True, False, False, False])

    # Act
    terms = reinert._signed_chi2_terms(
        TWO_BLOCKS, in_class, ["f0", "f1"], reinert.CHI2_THRESHOLD
    )

    # Assert: o empate mantém a ordem das colunas
    assert terms == [
        reinert.CharacteristicTerm(form="f0", chi2=pytest.approx(6.0), sign="+",
                                   n_in_class=3, n_total=3, min_expected=1.5),
        reinert.CharacteristicTerm(form="f1", chi2=pytest.approx(6.0), sign="-",
                                   n_in_class=0, n_total=3, min_expected=1.5),
    ]


# ------------------------------------- seleção de classes do modo padrão do IRaMuTeQ
#: Matrizes congeladas com a seleção do CHD.R gravada (nbcl_p1 10, mincl 6).
SELECTION_FIXTURES = [
    ("synth_dtm", "synth_r_selection"),
    ("aleat_dtm", "aleat_r_selection"),
]
#: Matrizes usadas na equivalência do modo K (nbcl_p1 = K e mincl = 1).
EQUIVALENCE_MATRICES = ["synth_dtm", "aleat_dtm"]
#: Classes da seleção em cada uma das 8 subamostras do corpus sintético.
SELECTION_CLASSES_BY_RUN = [7, 6, 7, 6, 7, 6, 7, 6]
#: Índice de estabilidade da seleção no corpus sintético (0,70 no relatório da
#: investigação de 16/10/2026).
SELECTION_STABILITY = 0.7011


def _hand_tree(
    daughters: dict[int, list[int]], leaf_sizes: dict[int, int]
) -> tuple[np.ndarray, dict[int, int], dict[int, int], dict[int, list[int]]]:
    """Árvore do CHD.R montada à mão, sem classe 0.

    Args:
        daughters: filhas de cada rótulo dividido.
        leaf_sizes: UCEs de cada classe final.

    Returns:
        O rótulo da classe final de cada UCE, o tamanho de cada rótulo ao
        nascer, a mãe de cada rótulo e as filhas de cada rótulo dividido.
    """
    mothers = {child: mother for mother, pair in daughters.items() for child in pair}

    def size(label: int) -> int:
        if label in leaf_sizes:
            return leaf_sizes[label]
        return sum(size(child) for child in daughters[label])

    sizes = {label: size(label) for label in [reinert.ROOT_LABEL, *mothers]}
    leaf_of_uce = np.repeat(list(leaf_sizes), list(leaf_sizes.values()))
    return leaf_of_uce, sizes, mothers, daughters


def _select(
    dtm: tuple[np.ndarray, list[str], list[str]], **kwargs: object
) -> reinert.ClassSelection:
    """Roda a seleção sobre uma matriz congelada, com a base do mincl nas linhas."""
    matrix, forms, uce_ids = dtm
    kwargs.setdefault("n_uce_total", matrix.shape[0])
    return reinert.select_classes(
        sparse.csr_matrix(matrix), forms, uce_ids, **kwargs
    )


@pytest.mark.parametrize(
    ("n_uce_total", "expected"),
    [(60, 6), (59, 6), (381, 38), (555, 56), (545, 54)],
    ids=["synth", "aleat", "estudo7", "meio_para_cima", "meio_para_baixo"],
)
def test_mincl_auto_rounds_half_to_even_like_r(n_uce_total: int, expected: int) -> None:
    # Act
    mincl = reinert.mincl_auto(n_uce_total, reinert.NBCL_P1)

    # Assert
    assert mincl == expected


def test_find_terminals_keeps_classes_with_at_least_mincl() -> None:
    # Arrange
    tree = _hand_tree({1: [2, 3]}, {2: 6, 3: 5})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=5)

    # Assert
    assert terminals == [2, 3]


def test_find_terminals_small_daughter_of_root_leaves() -> None:
    # Arrange
    tree = _hand_tree({1: [2, 3]}, {2: 10, 3: 3})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=5)

    # Assert
    assert terminals == [2]


def test_find_terminals_small_class_with_terminal_sister_leaves() -> None:
    # Arrange: a classe 5 é pequena e a irmã 4 já é terminal
    tree = _hand_tree({1: [2, 3], 2: [4, 5]}, {4: 8, 5: 2, 3: 10})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=5)

    # Assert
    assert terminals == [3, 4]


def test_find_terminals_small_class_with_small_mother_leaves() -> None:
    # Arrange: as filhas 4 e 5 são pequenas, e a mãe 2 nasceu com 6 UCEs
    tree = _hand_tree({1: [2, 3], 2: [4, 5]}, {4: 3, 5: 3, 3: 20})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=7)

    # Assert
    assert terminals == [3]


def test_find_terminals_two_small_daughters_turn_mother_terminal() -> None:
    # Arrange: a filha 4 põe a mãe na fila, e a irmã 5 a torna terminal
    tree = _hand_tree({1: [2, 3], 2: [4, 5]}, {4: 4, 5: 6, 3: 12})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=7)

    # Assert
    assert terminals == [3, 2]


def test_find_terminals_mother_in_queue_is_checked_on_next_pass() -> None:
    # Arrange: a classe 6 põe a mãe 3 na fila, as netas 14 e 15 tornam a 7
    # terminal, e a 3 sai na volta seguinte porque é filha da raiz
    tree = _hand_tree(
        {1: [2, 3], 3: [6, 7], 7: [14, 15]}, {2: 20, 6: 3, 14: 4, 15: 5}
    )

    # Act
    terminals = reinert._find_terminals(*tree, mincl=8)

    # Assert
    assert terminals == [2, 7]


def test_find_terminals_without_class_reaching_mincl_returns_empty() -> None:
    # Arrange
    tree = _hand_tree({1: [2, 3]}, {2: 4, 3: 4})

    # Act
    terminals = reinert._find_terminals(*tree, mincl=5)

    # Assert
    assert terminals == []


def test_find_terminals_leaves_class_zero_out() -> None:
    # Arrange: 9 UCEs na classe 0, acima do mincl
    leaf_of_uce, sizes, mothers, daughters = _hand_tree({1: [2, 3]}, {2: 6, 3: 6})
    leaf_of_uce = np.concatenate([leaf_of_uce, np.zeros(9, dtype=int)])

    # Act
    terminals = reinert._find_terminals(leaf_of_uce, sizes, mothers, daughters, mincl=5)

    # Assert
    assert terminals == [2, 3]


def test_make_classes_numbers_terminals_and_merges_daughters() -> None:
    # Arrange
    leaf_of_uce, _, _, daughters = _hand_tree(
        {1: [2, 3], 2: [4, 5]}, {4: 4, 5: 6, 3: 12}
    )

    # Act
    classes = reinert._make_classes([3, 2], leaf_of_uce, daughters)

    # Assert
    assert classes.tolist() == [2] * 10 + [1] * 12


def test_make_classes_leaves_unselected_uces_in_class_zero() -> None:
    # Arrange
    leaf_of_uce, _, _, daughters = _hand_tree(
        {1: [2, 3], 3: [6, 7], 7: [14, 15]}, {2: 20, 6: 3, 14: 4, 15: 5}
    )

    # Act
    classes = reinert._make_classes([2, 7], leaf_of_uce, daughters)

    # Assert
    assert classes.tolist() == [1] * 20 + [0] * 3 + [2] * 9


def test_chd_r_tree_labels_daughters_of_division_i_as_2i_and_2i_plus_1(
    synth_dtm: tuple,
) -> None:
    # Arrange
    phase1 = _run(synth_dtm, reinert.NBCL_P1)

    # Act
    leaf_of_uce, sizes, mothers, daughters = reinert._chd_r_tree(phase1)

    # Assert
    assert sorted(daughters) == sorted(set(mothers.values()))
    for mother, pair in daughters.items():
        division = pair[0] // 2
        assert pair == [2 * division, 2 * division + 1]
        assert sizes[mother] == sizes[pair[0]] + sizes[pair[1]]
    assert len(set(leaf_of_uce.tolist())) == reinert.NBCL_P1


@pytest.mark.parametrize(("dtm_name", "r_name"), SELECTION_FIXTURES)
def test_select_classes_matches_chd_r_selection(
    request: pytest.FixtureRequest, dtm_name: str, r_name: str
) -> None:
    """RN-03 A seleção de classes coincide com o find.terminales do CHD.R."""
    # Arrange
    dtm = request.getfixturevalue(dtm_name)
    r_selection = request.getfixturevalue(r_name).set_index("uce_id")["classe"]
    r_classes = r_selection[dtm[2]].tolist()

    # Act
    selection = _select(dtm)

    # Assert
    classes = selection.result.assignments.tolist()
    assert selection.mincl == 6
    assert _adjusted_rand_index(classes, r_classes) == pytest.approx(1.0)
    assert [c == 0 for c in classes] == [c == 0 for c in r_classes]


@pytest.mark.parametrize(("dtm_name", "r_name"), SELECTION_FIXTURES)
def test_select_classes_numbers_classes_by_size(
    request: pytest.FixtureRequest, dtm_name: str, r_name: str
) -> None:
    # Act
    selection = _select(request.getfixturevalue(dtm_name))

    # Assert
    sizes = selection.result.class_sizes
    assert list(sizes) == list(range(1, len(sizes) + 1))
    assert list(sizes.values()) == sorted(sizes.values(), reverse=True)


@pytest.mark.parametrize("n_classes", TARGETS)
@pytest.mark.parametrize("dtm_name", EQUIVALENCE_MATRICES)
def test_select_classes_with_mincl_one_equals_run_chd_with_k(
    request: pytest.FixtureRequest, dtm_name: str, n_classes: int
) -> None:
    # Arrange
    dtm = request.getfixturevalue(dtm_name)
    expected = _run(dtm, n_classes)

    # Act
    selection = _select(dtm, nbcl_p1=n_classes, mincl=1)

    # Assert
    result = selection.result
    assert result.assignments.tolist() == expected.assignments.tolist()
    assert result.class_sizes == expected.class_sizes
    assert result.characteristic_terms == expected.characteristic_terms


def test_select_classes_characteristic_terms_use_only_classified_uces(
    synth_dtm: tuple,
) -> None:
    # Arrange
    matrix, forms, _ = synth_dtm

    # Act
    selection = _select(synth_dtm)

    # Assert
    assignments = selection.result.assignments
    classified = assignments > 0
    expected = reinert._signed_chi2_terms(
        matrix[classified], assignments[classified] == 1, forms,
        reinert.CHI2_THRESHOLD,
    )
    assert selection.result.characteristic_terms[1] == expected


def test_select_classes_tree_keeps_only_selected_classes(synth_dtm: tuple) -> None:
    # Act
    selection = _select(synth_dtm)

    # Assert
    result = selection.result
    leaves = [node for node in result.tree if node["children"] is None]
    internal = [node for node in result.tree if node["children"] is not None]
    assert {node["label"]: node["size"] for node in leaves} == result.class_sizes
    assert sorted(node["order"] for node in internal) == list(
        range(1, result.n_classes))


def test_select_classes_counts_all_uces_in_mincl_base(synth_dtm: tuple) -> None:
    # Act: 75 UCEs no corpus, 60 delas com forma na matriz
    selection = _select(synth_dtm, n_uce_total=75)

    # Assert
    assert selection.mincl == 8
    assert min(selection.result.class_sizes.values()) >= 8


def test_select_classes_explicit_mincl_replaces_automatic(synth_dtm: tuple) -> None:
    # Act
    selection = _select(synth_dtm, mincl=10)

    # Assert
    assert selection.mincl == 10
    assert min(selection.result.class_sizes.values()) >= 10


def test_select_classes_keeps_phase1_with_nbcl_p1_classes(synth_dtm: tuple) -> None:
    # Act
    selection = _select(synth_dtm)

    # Assert
    assert selection.nbcl_p1 == reinert.NBCL_P1
    assert selection.phase1.n_classes == reinert.NBCL_P1


def test_select_classes_without_class_reaching_mincl_raises(synth_dtm: tuple) -> None:
    # Act / Assert
    with pytest.raises(ChdError, match="mincl"):
        _select(synth_dtm, mincl=100)


def test_select_classes_incomplete_phase1_warns_iramuteq_has_no_result() -> None:
    # Arrange
    forms = ["f0", "f1"]
    uce_ids = [f"u{i}" for i in range(ONE_AGAINST_FIVE.shape[0])]

    # Act
    selection = reinert.select_classes(
        sparse.csr_matrix(ONE_AGAINST_FIVE), forms, uce_ids, n_uce_total=6)

    # Assert
    assert selection.result.class_sizes == {1: 6}
    assert any("O IRaMuTeQ não teria resultado" in w
               for w in selection.result.warnings)


def test_select_classes_p35_warns_where_chd_r_breaks(p35_dtm: tuple) -> None:
    # Act
    selection = _select(p35_dtm)

    # Assert
    assert selection.phase1.n_undivided > 0
    assert any("O IRaMuTeQ não teria resultado" in w
               for w in selection.result.warnings)


def test_select_classes_complete_phase1_has_no_iramuteq_warning(
    synth_dtm: tuple,
) -> None:
    # Act
    selection = _select(synth_dtm)

    # Assert
    assert not any("IRaMuTeQ" in w for w in selection.result.warnings)


def test_run_chd_counts_undivided_classes() -> None:
    # Act
    result = _run_matrix(ONE_AGAINST_FIVE, 2)

    # Assert
    assert result.n_undivided == 1


def test_run_chd_synth_has_no_undivided_class(synth_dtm: tuple) -> None:
    # Act
    result = _run(synth_dtm, 6)

    # Assert
    assert result.n_undivided == 0


# ------------------------------------------- estabilidade com a seleção do IRaMuTeQ
def _fake_selection(labels: list[int]) -> reinert.ClassSelection:
    """Seleção fixada no teste, com as classes dadas por UCE."""
    assignments = np.array(labels)
    n_classes = int(assignments.max())
    result = reinert.ChdResult(
        n_classes=n_classes, assignments=assignments, uce_ids=[],
        class_sizes={c: int((assignments == c).sum()) for c in range(1, n_classes + 1)},
        characteristic_terms={c: [] for c in range(1, n_classes + 1)},
    )
    return reinert.ClassSelection(result, result, reinert.NBCL_P1, 1, [])


def test_chd_stability_with_selection_records_classes_by_run(synth_dtm: tuple) -> None:
    # Arrange
    matrix, forms, uce_ids = synth_dtm
    assignments = _select(synth_dtm).result.assignments

    # Act
    stability = reinert.chd_stability(
        sparse.csr_matrix(matrix), forms, uce_ids, assignments,
        n_classes=reinert.NBCL_P1, selection=True,
    )

    # Assert
    assert stability["n_classes_by_run"] == SELECTION_CLASSES_BY_RUN
    assert stability["stability"] == SELECTION_STABILITY


def test_chd_stability_with_selection_uses_subsample_as_mincl_base(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: com 6 UCEs a subamostra tem todas (piso de 11)
    calls: list[dict] = []

    def fake_select(dtm, forms, uce_ids, **kwargs) -> reinert.ClassSelection:
        calls.append(kwargs)
        return _fake_selection([1, 1, 1, 2, 2, 2])

    monkeypatch.setattr(reinert, "select_classes", fake_select)

    # Act
    reinert.chd_stability(
        sparse.csr_matrix(np.ones((6, 2))), ["f0", "f1"],
        [f"u{i}" for i in range(6)], np.array([1, 1, 1, 2, 2, 2]),
        n_classes=reinert.NBCL_P1, n_runs=1, selection=True, nbcl_p1=8, mincl=3,
    )

    # Assert
    assert calls == [{"n_uce_total": 6, "nbcl_p1": 8, "mincl": 3,
                      "relocate": True}]


def test_chd_stability_with_selection_counts_run_without_classes_as_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a primeira rodada não tem classe acima do mincl
    outcomes = iter([ChdError("sem classes"), _fake_selection([1, 1, 1, 2, 2, 2])])

    def fake_select(dtm, forms, uce_ids, **kwargs) -> reinert.ClassSelection:
        outcome = next(outcomes)
        if isinstance(outcome, ChdError):
            raise outcome
        return outcome

    monkeypatch.setattr(reinert, "select_classes", fake_select)

    # Act
    stability = reinert.chd_stability(
        sparse.csr_matrix(np.ones((6, 2))), ["f0", "f1"],
        [f"u{i}" for i in range(6)], np.array([1, 1, 1, 2, 2, 2]),
        n_classes=reinert.NBCL_P1, n_runs=2, selection=True,
    )

    # Assert
    assert stability["n_classes_by_run"] == [0, 2]
    assert stability["stability"] == 1.0


# ------------------------------- perfil das classes contra o new.build.prof do R
#: Fixture do perfil gerado pelo ``r/chd_perfil_reference.R`` (IRaMuTeQ 0.8a7).
PERFIL_DIR = Path(__file__).resolve().parent / "fixtures" / "chd_perfil"
#: Tolerância da comparação do qui-quadrado com o R (17 algarismos gravados).
PERFIL_TOLERANCIA = 1e-10
#: Classes do fixture, numeradas de 1 a 3 (a classe 0 fica fora da população).
PERFIL_N_CLASSES = 3
#: Linhas do perfil do R acima de 3,84 com a forma ausente da classe (antiperfil).
PERFIL_N_AUSENTES = 11
#: Formas de sinal + de cada classe do fixture na main ``c0c863c``, em ordem.
PERFIL_POSITIVAS_ANTES = {
    1: ["acolhimento", "atendimento", "_ctx", "dor"],
    2: ["anon_", "enfermeira", "médico", "espera"],
    3: ["remédio", "2024", "plano_saúde", "preço"],
}


def _perfil_python_por_classe() -> dict[int, list[reinert.CharacteristicTerm]]:
    """Roda o ``_class_profiles`` sobre a matriz e a partição do fixture."""
    matriz = pd.read_csv(PERFIL_DIR / "matriz.csv", sep=";", encoding="utf-8")
    particao = pd.read_csv(PERFIL_DIR / "particao.csv", sep=";", encoding="utf-8")
    classes = matriz["uce_id"].map(dict(zip(particao["uce_id"], particao["classe"])))
    forms = list(matriz.columns[1:])
    _, termos = reinert._class_profiles(
        matriz[forms].to_numpy(), classes.to_numpy(), PERFIL_N_CLASSES, forms,
        reinert.CHI2_THRESHOLD,
    )
    return termos


def _perfil_python() -> dict[tuple[int, str], reinert.CharacteristicTerm]:
    """Perfil do fixture indexado por classe e forma."""
    termos = _perfil_python_por_classe()
    return {(c, t.form): t for c, lista in termos.items() for t in lista}


def _perfil_r_acima_do_corte() -> pd.DataFrame:
    """Linhas do perfil do R com qui-quadrado acima do corte de 3,84."""
    perfil = pd.read_csv(
        PERFIL_DIR / "perfil_r.csv", sep=";", encoding="utf-8", dtype={"forma": str}
    )
    return perfil[perfil["qui2"] > reinert.CHI2_THRESHOLD]


def test_class_profiles_chi2_and_sign_match_every_r_row_above_threshold() -> None:
    # Arrange
    perfil_r = _perfil_r_acima_do_corte()

    # Act
    nosso = _perfil_python()

    # Assert: toda linha do R acima do corte está no nosso, com o mesmo valor
    for _, linha in perfil_r.iterrows():
        termo = nosso[(int(linha["classe"]), linha["forma"])]
        assert termo.chi2 == pytest.approx(linha["qui2"], abs=PERFIL_TOLERANCIA)
        assert termo.sign == linha["sinal"]
        assert termo.n_in_class == linha["n_classe"]
        assert termo.n_total == linha["n_total"]


def test_class_profiles_lists_same_forms_as_r_profile_above_threshold() -> None:
    # Arrange
    perfil_r = _perfil_r_acima_do_corte()
    chaves_r = {(int(c), f) for c, f in zip(perfil_r["classe"], perfil_r["forma"])}

    # Act
    nosso = _perfil_python()

    # Assert
    assert set(nosso) == chaves_r


def test_class_profiles_include_negative_forms_absent_from_class() -> None:
    # Arrange: o antiperfil do R traz as formas com n_classe 0
    perfil_r = _perfil_r_acima_do_corte()
    ausentes = perfil_r[perfil_r["n_classe"] == 0]

    # Act
    nosso = _perfil_python()

    # Assert
    assert len(ausentes) == PERFIL_N_AUSENTES
    for c, f in zip(ausentes["classe"], ausentes["forma"]):
        termo = nosso[(int(c), f)]
        assert termo.sign == "-"
        assert termo.n_in_class == 0


def test_class_profiles_keep_positive_forms_and_their_order() -> None:
    # Act
    termos = _perfil_python_por_classe()

    # Assert: as linhas + são as da main c0c863c, na mesma ordem
    positivas = {
        c: [t.form for t in lista if t.sign == "+"] for c, lista in termos.items()
    }
    assert positivas == PERFIL_POSITIVAS_ANTES


@pytest.mark.parametrize("selection", [False, True])
@pytest.mark.parametrize("relocate", [False, True])
def test_chd_stability_passes_the_relocation_to_each_run(
    synth_dtm: tuple, monkeypatch: pytest.MonkeyPatch, selection: bool,
    relocate: bool,
) -> None:
    """RN-03 As subamostras usam a realocação da CHD de referência."""
    # Arrange
    dtm, forms, uce_ids = synth_dtm
    matrix = sparse.csr_matrix(dtm)
    assignments = reinert.run_chd(matrix, forms, uce_ids, n_classes=3).assignments
    seen: list[bool] = []
    name = "select_classes" if selection else "run_chd"
    original = getattr(reinert, name)

    def espiar(*args: object, **kwargs: object) -> object:
        seen.append(bool(kwargs["relocate"]))
        return original(*args, **kwargs)

    monkeypatch.setattr(reinert, name, espiar)

    # Act
    reinert.chd_stability(matrix, forms, uce_ids, assignments, n_classes=3, n_runs=2,
                          selection=selection, relocate=relocate)

    # Assert
    assert seen == [relocate] * 2


# ------------------------------------------------ estabilidade por par de classes


def test_measure_stability_by_pair_shows_what_the_mean_hides(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: as classes 1 e 2 se juntam nas duas rodadas, e a 3 fica sozinha.
    # A UCE da classe 0 não entra em par nenhum.
    reference = np.array([1, 1, 2, 2, 3, 3, 0])

    def fake_run_chd(dtm, forms, uce_ids, **kwargs) -> reinert.ChdResult:
        return reinert.ChdResult(
            n_classes=2, assignments=np.array([1, 1, 1, 1, 2, 2, 1]),
            uce_ids=list(uce_ids), class_sizes={1: 5, 2: 2},
            characteristic_terms={1: [], 2: []})

    monkeypatch.setattr(reinert, "run_chd", fake_run_chd)
    args = (sparse.csr_matrix(np.ones((7, 2))), ["f0", "f1"],
            [f"u{i}" for i in range(7)], reference)

    # Act
    measured = reinert.measure_stability(*args, n_classes=3, n_runs=2)

    # Assert
    assert measured.by_pair == {(1, 1): 1.0, (1, 2): 1.0, (1, 3): 0.0,
                                (2, 2): 1.0, (2, 3): 0.0, (3, 3): 1.0}
    # 4 dos 12 pares de classes diferentes ficaram juntos
    assert measured.summary["between_class_coassoc"] == 0.3333
    assert measured.summary == reinert.chd_stability(*args, n_classes=3, n_runs=2)


def test_measure_stability_by_pair_is_none_for_a_class_of_one_uce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a classe 2 tem uma UCE, e não há par dentro dela
    def fake_run_chd(dtm, forms, uce_ids, **kwargs) -> reinert.ChdResult:
        return reinert.ChdResult(
            n_classes=2, assignments=np.array([1, 1, 2]), uce_ids=list(uce_ids),
            class_sizes={1: 2, 2: 1}, characteristic_terms={1: [], 2: []})

    monkeypatch.setattr(reinert, "run_chd", fake_run_chd)

    # Act
    measured = reinert.measure_stability(
        sparse.csr_matrix(np.ones((3, 2))), ["f0", "f1"], ["a", "b", "c"],
        np.array([1, 1, 2]), n_classes=2, n_runs=1)

    # Assert
    assert measured.by_pair == {(1, 1): 1.0, (1, 2): 0.0, (2, 2): None}
