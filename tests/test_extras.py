# Requisitos: RN-15, RN-17
"""Testes das análises complementares (labiialex_pipeline/extras.py)."""

from __future__ import annotations

import unicodedata

import numpy as np
import pytest

from labiialex_pipeline.corpus import Uce, Uci
from labiialex_pipeline.extras import (
    form_class_proportions,
    ngram_counts,
    render_word_tree,
    word_tree,
    yake_keyphrases,
)
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "o": ("o", "art_def"),
    "remédio": ("remédio", "nom"),
    "remédios": ("remédio", "nom"),
    "filho": ("filho", "nom"),
    "tomou": ("tomar", "ver"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"art_def": 2, "nom": 1, "ver": 1}


@pytest.fixture
def processor() -> Preprocessor:
    """Pré-processador com o léxico sintético e a configuração padrão."""
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}))


@pytest.fixture
def ucis() -> list[Uci]:
    """Um documento com as formas do léxico sintético."""
    return [Uci("ENT01", {}, "o filho tomou o remédio e o filho tomou os remédios")]


@pytest.mark.parametrize(
    ("query", "expected"),
    [("remédio", 2), ("ﬁlho", 2)],
    ids=["nfd", "ligadura"],
)
def test_word_tree_normalizes_query_like_text(
    ucis: list[Uci], processor: Preprocessor, query: str, expected: int,
) -> None:
    # Act
    tree = word_tree(ucis, processor, query)

    # Assert
    assert tree.count == expected


def _uce(index: int, lemmas: list[str]) -> Uce:
    """UCE só com as formas ativas, que é o que o n-grama lê."""
    return Uce(uci_id="ENT01", index=index, text="", active_lemmas=lemmas)


# ----------------------------------------------------------------- n-gramas


def test_ngram_counts_counts_bigrams_in_the_order_of_the_text() -> None:
    # Arrange
    uces = [_uce(0, ["a", "b", "a", "b"])]

    # Act
    counts = ngram_counts(uces, n=2)

    # Assert
    assert dict(counts) == {("a", "b"): 2, ("b", "a"): 1}


def test_ngram_counts_does_not_cross_the_limit_of_the_uce() -> None:
    # Arrange
    uces = [_uce(0, ["a", "b", "c"]), _uce(1, ["c", "d"])]

    # Act
    counts = ngram_counts(uces, n=2)

    # Assert
    assert dict(counts) == {("a", "b"): 1, ("b", "c"): 1, ("c", "d"): 1}


def test_ngram_counts_counts_trigrams_and_skips_short_uces() -> None:
    # Arrange
    uces = [_uce(0, ["a", "b", "c", "d"]), _uce(1, ["x", "y"])]

    # Act
    counts = ngram_counts(uces, n=3)

    # Assert
    assert dict(counts) == {("a", "b", "c"): 1, ("b", "c", "d"): 1}


# ------------------------------------------------------- árvore de palavras


def test_word_tree_right_counts_the_words_after_the_keyword(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    tree = word_tree(ucis, processor, "filho", direction="right", depth=2)

    # Assert
    assert tree.word == "filho"
    assert tree.count == 2
    assert {w: c.count for w, c in tree.children.items()} == {"tomou": 2}
    second = tree.children["tomou"].children
    assert {w: c.count for w, c in second.items()} == {"o": 1, "os": 1}


def test_word_tree_left_counts_the_words_before_the_keyword(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    tree = word_tree(ucis, processor, "filho", direction="left", depth=2)

    # Assert
    assert tree.count == 2
    assert {w: c.count for w, c in tree.children.items()} == {"o": 2}
    assert {w: c.count for w, c in tree.children["o"].children.items()} == {"e": 1}


def test_word_tree_depth_limits_the_levels(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    tree = word_tree(ucis, processor, "filho", direction="right", depth=1)

    # Assert
    assert tree.children["tomou"].children == {}


def test_word_tree_without_occurrence_has_count_zero(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    tree = word_tree(ucis, processor, "sonda")

    # Assert
    assert tree.count == 0
    assert tree.children == {}


def test_render_word_tree_indents_by_level_and_brackets_the_root(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Arrange
    tree = word_tree(ucis, processor, "filho", direction="right", depth=2)

    # Act
    lines = render_word_tree(tree)

    # Assert
    assert lines == ["[filho] (2)", "  tomou (2)", "    o (1)", "    os (1)"]


def test_render_word_tree_lists_the_most_frequent_child_first() -> None:
    # Arrange
    uci = Uci("ENT01", {}, "sonda azul sonda verde sonda verde")
    pre = Preprocessor(Lexique({}, {}, {}))

    # Act
    lines = render_word_tree(word_tree([uci], pre, "sonda", depth=1))

    # Assert
    assert lines == ["[sonda] (3)", "  verde (2)", "  azul (1)"]


# -------------------------------------------------------------- heatmap


def test_form_class_proportions_gives_the_share_of_uces_of_each_class() -> None:
    # Arrange: formas a, b, c e 5 UCEs, 2 na classe 1 e 3 na classe 2
    dtm = np.array([[1, 1, 0], [2, 0, 0], [0, 1, 1], [0, 0, 1], [1, 0, 1]], float)
    assignments = np.array([1, 1, 2, 2, 2])

    # Act
    mat, rows, cols = form_class_proportions(dtm, assignments, ["a", "b", "c"], 2)

    # Assert
    assert rows == ["a", "b", "c"]
    assert cols == ["classe1", "classe2"]
    assert mat == pytest.approx(np.array([
        [1.0, 1 / 3], [0.5, 1 / 3], [0.0, 1.0],
    ]))


def test_form_class_proportions_with_an_empty_class_gives_zeros() -> None:
    # Arrange
    dtm = np.array([[1, 0], [1, 1]], float)

    # Act
    mat, _, cols = form_class_proportions(
        dtm, np.array([1, 1]), ["a", "b"], 2,
    )

    # Assert
    assert cols == ["classe1", "classe2"]
    assert mat[:, 1].tolist() == [0.0, 0.0]


def test_form_class_proportions_keeps_the_top_forms_in_alphabetical_order() -> None:
    # Arrange: frequências 1, 2 e 3 para a, b e c
    dtm = np.array([[0, 0, 1], [0, 1, 1], [1, 1, 1]], float)

    # Act
    _, rows, _ = form_class_proportions(
        dtm, np.array([1, 1, 1]), ["a", "b", "c"], 1, top=2,
    )

    # Assert
    assert rows == ["b", "c"]


# -------------------------------------------------------------------- YAKE


def test_yake_keyphrases_joins_the_given_stopwords_to_the_builtin_ones() -> None:
    # Arrange
    pytest.importorskip("yake")
    text = "comida comida muito boa na casa. comida fria na casa do filho."

    # Act
    plain = yake_keyphrases(text, n=2, top=5)
    filtered = yake_keyphrases(text, n=2, top=5, stopwords={"comida"})

    # Assert
    assert any("comida" in phrase for phrase, _ in plain)
    assert not any("comida" in phrase for phrase, _ in filtered)


# --------------------------------------------- D13: expressões multipalavra


@pytest.mark.parametrize(
    ("query", "expected"),
    [("plano de saúde", 1), ("plano_de_saúde", 1), ("plano", 1)],
    ids=["consulta-com-espacos", "consulta-com-sublinhado",
         "palavra-de-dentro-nao-conta"],
)
def test_word_tree_matches_the_multiword_expression_as_one_form(
    query: str, expected: int,
) -> None:
    """RN-15 A árvore acha a expressão, e a palavra de dentro não conta."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano de saúde cobre. o plano é bom.")]

    # Act
    tree = word_tree(ucis, processor, query, direction="right", depth=1)

    # Assert
    assert tree.count == expected


# ------------------------------------------------------- D18: API inválida


@pytest.mark.parametrize("n", [0, -1])
def test_ngram_counts_with_n_below_one_raises_value_error(n: int) -> None:
    # Arrange
    uces = [_uce(0, ["a", "b", "c"])]

    # Act
    with pytest.raises(ValueError, match="n"):
        ngram_counts(uces, n=n)


def test_word_tree_with_unknown_direction_raises_value_error(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    with pytest.raises(ValueError, match="direita"):
        word_tree(ucis, processor, "filho", direction="direita")


# ------------------------------------------------- D20: empate no heatmap


def test_form_class_proportions_breaks_a_tie_by_the_form_alphabetically() -> None:
    """RN-17 O empate do corte é decidido pela forma em ordem alfabética."""
    # Arrange: as quatro formas aparecem em duas UCEs cada uma, e as colunas
    # ficam numa ordem em que nem o índice crescente nem o decrescente dá a, b
    dtm = np.array([
        [1, 0, 0, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 1, 0, 0],
        [0, 0, 1, 0], [0, 0, 1, 0], [0, 0, 0, 1], [0, 0, 0, 1],
    ], float)
    assignments = np.array([1, 1, 1, 1, 2, 2, 2, 2])

    # Act
    _, rows, _ = form_class_proportions(
        dtm, assignments, ["c", "a", "d", "b"], 2, top=2,
    )

    # Assert
    assert rows == ["a", "b"]


def test_form_class_proportions_compares_the_tied_forms_in_nfc() -> None:
    """RN-17 A ordem alfabética do empate compara as formas em NFC."""
    # Arrange: em NFD, "é" começa por "e" e viria antes de "f"; em NFC, depois
    dtm = np.array([[1, 1], [1, 1]], float)
    forms = [unicodedata.normalize("NFD", "é"), "f"]

    # Act
    _, rows, _ = form_class_proportions(dtm, np.array([1, 1]), forms, 1, top=1)

    # Assert
    assert rows == ["f"]
