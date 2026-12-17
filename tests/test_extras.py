# Requisitos: RN-15, RN-17, RN-39
"""Testes das análises complementares (labiialex_pipeline/extras.py)."""

from __future__ import annotations

import unicodedata

import numpy as np
import pytest

from labiialex_pipeline.corpus import Uce, Uci
from labiialex_pipeline.extras import (
    WORD_TREE_BOTH_HEADERS,
    WORD_TREE_DIRECTIONS,
    WORD_TREE_SIDES,
    form_class_proportions,
    ngram_counts,
    render_word_tree,
    render_word_tree_both,
    word_tree,
    word_tree_both,
    word_tree_both_edges,
    word_tree_query_form,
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


# --------------------------------------- B5-9: árvore dos dois lados (both)


def test_word_tree_directions_add_both_to_the_two_sides() -> None:
    """RN-39 A linha de comando aceita right, left e both."""
    # Assert
    assert WORD_TREE_SIDES == ("right", "left")
    assert WORD_TREE_DIRECTIONS == ("right", "left", "both")


def test_word_tree_with_direction_both_raises_value_error(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    """RN-39 O word_tree monta um lado só; o both é do word_tree_both."""
    # Act
    with pytest.raises(ValueError, match="both"):
        word_tree(ucis, processor, "filho", direction="both")


@pytest.mark.parametrize("depth", [1, 2, 3])
def test_word_tree_both_gives_the_left_and_the_right_trees(
    ucis: list[Uci], processor: Preprocessor, depth: int,
) -> None:
    """RN-39 Cada lado é a árvore do word_tree daquela direção."""
    # Act
    trees = word_tree_both(ucis, processor, "filho", depth=depth)

    # Assert
    assert list(trees) == ["esquerda", "direita"]
    assert render_word_tree(trees["esquerda"]) == render_word_tree(
        word_tree(ucis, processor, "filho", direction="left", depth=depth))
    assert render_word_tree(trees["direita"]) == render_word_tree(
        word_tree(ucis, processor, "filho", direction="right", depth=depth))


def test_word_tree_both_puts_the_query_in_nfc_at_the_root(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    """RN-39 A consulta entra em NFC na raiz dos dois lados."""
    # Arrange
    query = unicodedata.normalize("NFD", "remédio")

    # Act
    trees = word_tree_both(ucis, processor, query, depth=1)

    # Assert
    for tree in trees.values():
        assert tree.word == unicodedata.normalize("NFC", "remédio")
        assert tree.count == 2


def test_render_word_tree_both_writes_left_then_right_with_a_header_each(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    """RN-39 O TXT traz a esquerda e depois a direita, cada uma com cabeçalho."""
    # Arrange
    trees = word_tree_both(ucis, processor, "filho", depth=2)

    # Act
    lines = render_word_tree_both(trees)

    # Assert
    assert lines == [
        WORD_TREE_BOTH_HEADERS["esquerda"],
        "[filho] (2)", "  o (2)", "    e (1)",
        "",
        WORD_TREE_BOTH_HEADERS["direita"],
        "[filho] (2)", "  tomou (2)", "    o (1)", "    os (1)",
    ]


def test_word_tree_both_edges_list_side_depth_parent_path_child_and_count(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    """RN-39 Cada aresta traz lado, profundidade, caminho do pai, filho e contagem."""
    # Arrange
    trees = word_tree_both(ucis, processor, "filho", depth=2)

    # Act
    edges = word_tree_both_edges(trees, "filho")

    # Assert
    assert edges == [
        ("esquerda", 1, "filho", "o", 2),
        ("esquerda", 2, "filho o", "e", 1),
        ("direita", 1, "filho", "tomou", 2),
        ("direita", 2, "filho tomou", "o", 1),
        ("direita", 2, "filho tomou", "os", 1),
    ]


def test_tied_branches_keep_the_order_of_first_occurrence_in_txt_and_edges() -> None:
    """RN-39 Empate de contagem: vale a primeira ocorrência, nos dois arquivos."""
    # Arrange: à direita, verde e azul têm 1 cada e verde aparece antes, fora
    # da ordem alfabética, e zebra (2) vem antes das duas; à esquerda, as três
    # têm 1 e saem na ordem do texto
    uci = Uci("ENT01", {}, "sonda verde sonda azul sonda zebra sonda zebra")
    pre = Preprocessor(Lexique({}, {}, {}))
    trees = word_tree_both([uci], pre, "sonda", depth=1)

    # Act
    lines = render_word_tree_both(trees)
    edges = word_tree_both_edges(trees, "sonda")

    # Assert
    direita = lines[lines.index(WORD_TREE_BOTH_HEADERS["direita"]) + 1:]
    assert direita == ["[sonda] (4)", "  zebra (2)", "  verde (1)", "  azul (1)"]
    assert [e[3] for e in edges if e[0] == "direita"] == ["zebra", "verde", "azul"]
    assert [e[3] for e in edges if e[0] == "esquerda"] == ["verde", "azul", "zebra"]


def test_word_tree_both_edges_follow_the_txt_line_by_line() -> None:
    """RN-39 A ordem do CSV é a do TXT, ramo a ramo, nos dois lados."""
    # Arrange
    ucis = [Uci("ENT01", {}, "a b x c d. e b x c f. a g x h d. b x c d")]
    pre = Preprocessor(Lexique({}, {}, {}))
    trees = word_tree_both(ucis, pre, "x", depth=2)

    # Act
    lines = render_word_tree_both(trees)
    edges = word_tree_both_edges(trees, "x")

    # Assert: cada linha da árvore, fora a raiz, é uma aresta, na mesma ordem
    ramos = [linha.strip() for linha in lines
             if linha.startswith("  ")]
    assert ramos == [f"{e[3]} ({e[4]})" for e in edges]
    assert [e[1] for e in edges] == [
        (len(linha) - len(linha.lstrip(" "))) // 2 for linha in lines
        if linha.startswith("  ")]


def test_word_tree_both_does_not_cross_the_border_of_the_document() -> None:
    """RN-39 O contexto para no começo e no fim da UCI, sem passar para a vizinha."""
    # Arrange
    ucis = [Uci("A", {}, "sonda azul"), Uci("B", {}, "verde sonda")]
    pre = Preprocessor(Lexique({}, {}, {}))

    # Act
    edges = word_tree_both_edges(
        word_tree_both(ucis, pre, "sonda", depth=2), "sonda")

    # Assert
    assert edges == [
        ("esquerda", 1, "sonda", "verde", 1),
        ("direita", 1, "sonda", "azul", 1),
    ]


def test_word_tree_both_keeps_the_merged_expression_as_one_token() -> None:
    """RN-39 RN-15 A expressão é um token no ramo e na raiz dos dois lados."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano de saúde cobre o remédio")]

    # Act
    raiz = word_tree_both_edges(
        word_tree_both(ucis, processor, "plano de saúde", depth=2),
        word_tree_query_form(processor, "plano de saúde"))
    ramo = word_tree_both_edges(
        word_tree_both(ucis, processor, "cobre", depth=2), "cobre")

    # Assert
    assert raiz == [
        ("esquerda", 1, "plano_de_saúde", "o", 1),
        ("direita", 1, "plano_de_saúde", "cobre", 1),
        ("direita", 2, "plano_de_saúde cobre", "o", 1),
    ]
    assert ramo[:2] == [
        ("esquerda", 1, "cobre", "plano_de_saúde", 1),
        ("esquerda", 2, "cobre plano_de_saúde", "o", 1),
    ]


def test_word_tree_both_without_occurrence_gives_two_empty_trees(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    """RN-39 Sem ocorrência, as duas árvores ficam vazias e sem aresta."""
    # Act
    trees = word_tree_both(ucis, processor, "sonda", depth=2)

    # Assert
    assert [(t.count, t.children) for t in trees.values()] == [(0, {}), (0, {})]
    assert word_tree_both_edges(trees, "sonda") == []


@pytest.mark.parametrize(
    ("query", "expected"),
    [("plano de saúde", "plano_de_saúde"), ("Plano_de_Saúde", "plano_de_saúde"),
     (unicodedata.normalize("NFD", "Remédio"), "remédio"), ("ﬁlho", "filho")],
    ids=["expressao-com-espacos", "expressao-com-sublinhado", "nfd", "ligadura"],
)
def test_word_tree_query_form_gives_the_merged_token_of_the_query(
    query: str, expected: str,
) -> None:
    """RN-39 A raiz do caminho no CSV é a forma de busca, sem espaço."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)

    # Act
    forma = word_tree_query_form(processor, query)

    # Assert
    assert forma == expected
    assert unicodedata.is_normalized("NFC", forma)
