# Requisitos: RN-14
"""Testes do sentimento por léxico e negação (labiialex_pipeline/sentiment.py).

O léxico é o sintético de ``Lexique(formas, chaves, {})``. O ``score_text``
devolve ``(escore, n_positivos, n_negativos)``, com o positivo invertido pela
negação contado como negativo e o contrário também.
"""

from __future__ import annotations

import pytest

from labiialex_pipeline import sentiment
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor
from labiialex_pipeline.sentiment import label_for, score_text

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "bom": ("bom", "adj"),
    "ruim": ("ruim", "adj"),
    "foi": ("ser", "ver"),
    "muito": ("muito", "adv"),
    "dia": ("dia", "nom"),
    "boa": ("bom", "adj"),
    "vontade": ("vontade", "nom"),
    "plano": ("plano", "nom"),
    "de": ("de", "pre"),
    "saúde": ("saúde", "nom"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"adj": 1, "ver": 1, "adv": 1, "nom": 1, "pre": 2}


@pytest.fixture
def processor() -> Preprocessor:
    """Pré-processador com o léxico sintético e a configuração padrão."""
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}))


# ----------------------------------------------------------------- negação


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("É bom.", (1, 1, 0)),
        ("É ruim.", (-1, 0, 1)),
        ("Não é bom.", (-1, 0, 1)),
        ("Não é ruim.", (1, 1, 0)),
        ("Foi bom e ruim", (0, 1, 1)),
        ("", (0, 0, 0)),
    ],
    ids=["positivo", "negativo", "nega-positivo", "nega-negativo", "misto", "vazio"],
)
def test_score_text_negation_inverts_polarity_inside_the_sentence(
    processor: Preprocessor, text: str, expected: tuple[int, int, int],
) -> None:
    # Act
    result = score_text(text, processor)

    # Assert
    assert result == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Não foi muito bom.", (-1, 0, 1)),
        ("Não foi um dia muito bom.", (1, 1, 0)),
    ],
    ids=["dentro-do-escopo", "fora-do-escopo"],
)
def test_score_text_negation_reaches_only_three_tokens(
    processor: Preprocessor, text: str, expected: tuple[int, int, int],
) -> None:
    # Act
    result = score_text(text, processor)

    # Assert
    assert sentiment.NEGATION_SCOPE == 3
    assert result == expected


def test_score_text_negation_does_not_cross_the_full_stop(
    processor: Preprocessor,
) -> None:
    # Act
    result = score_text("Não. Foi bom.", processor)

    # Assert
    assert result == (1, 1, 0)


def test_score_text_negation_does_not_cross_the_semicolon(
    processor: Preprocessor,
) -> None:
    # Act
    result = score_text("Não; bom", processor)

    # Assert
    assert result == (1, 1, 0)


@pytest.mark.parametrize(
    "negation", sorted(sentiment.NEGATIONS), ids=sorted(sentiment.NEGATIONS),
)
def test_score_text_every_negation_word_inverts(
    processor: Preprocessor, negation: str,
) -> None:
    # Act
    result = score_text(f"{negation} bom", processor)

    # Assert
    assert result == (-1, 0, 1)


def test_score_text_sums_independent_sentences(processor: Preprocessor) -> None:
    # Act
    result = score_text("É bom. Não é ruim.", processor)

    # Assert
    assert result == (2, 2, 0)


# --------------------------------------------------------------- sementes


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("sem esperança", (-1, 0, 1)),
        ("sem esperanca", (-1, 0, 1)),
        ("esperança", (1, 1, 0)),
        ("esperanca", (1, 1, 0)),
        ("dor, medo", (-2, 0, 2)),
    ],
    ids=["acento-negada", "sem-acento-negada", "acento", "sem-acento",
         "dois-negativos"],
)
def test_score_text_seed_lexicon_has_forms_with_and_without_accent(
    processor: Preprocessor, text: str, expected: tuple[int, int, int],
) -> None:
    # Act
    result = score_text(text, processor)

    # Assert
    assert result == expected


def test_score_text_uses_the_given_lexicon_instead_of_the_seed(
    processor: Preprocessor,
) -> None:
    # Act
    result = score_text("É bom e ruim", processor, frozenset({"ruim"}), frozenset())

    # Assert
    assert result == (1, 1, 0)


def test_score_text_accepts_a_lexique_in_place_of_a_preprocessor() -> None:
    # Arrange
    lexique = Lexique(dict(FORMS), dict(KEYS), {})

    # Act
    result = score_text("É bom.", lexique)

    # Assert
    assert result == (1, 1, 0)


def test_score_text_lemmatizes_the_forms_before_matching(
    processor: Preprocessor,
) -> None:
    # Act: "boa" tem o lema "bom", que está na semente positiva
    result = score_text("Foi boa.", processor)

    # Assert
    assert result == (1, 1, 0)


# --------------------------------------------------------------- label_for


@pytest.mark.parametrize(
    ("score", "label"),
    [(3, "positivo"), (1, "positivo"), (0, "neutro"), (-1, "negativo"),
     (-4, "negativo")],
)
def test_label_for_maps_the_sign_of_the_score(score: int, label: str) -> None:
    # Act
    result = label_for(score)

    # Assert
    assert result == label


# ------------------------------------------------- D12: pontuação interna


@pytest.mark.parametrize("text", ["Não, foi bom.", "Não: bom"],
                         ids=["virgula", "dois-pontos"])
def test_score_text_negation_stops_at_comma_and_colon(
    processor: Preprocessor, text: str,
) -> None:
    """RN-14 A negação para na vírgula e nos dois-pontos."""
    # Act
    result = score_text(text, processor)

    # Assert
    assert result == (1, 1, 0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Não bom, ruim", (-2, 0, 2)),
        ("Não foi bom: ruim", (-2, 0, 2)),
        ("Não\uff0c bom", (1, 1, 0)),
    ],
    ids=["antes-da-virgula", "antes-dos-dois-pontos", "virgula-larga-nfkc"],
)
def test_score_text_negation_inverts_only_inside_its_clause(
    processor: Preprocessor, text: str, expected: tuple[int, int, int],
) -> None:
    """RN-14 A negação inverte só dentro do próprio trecho."""
    # Act
    result = score_text(text, processor)

    # Assert
    assert result == expected


def test_score_text_negation_already_stops_at_semicolon(
    processor: Preprocessor,
) -> None:
    """O ponto e vírgula já cortava a negação antes, e a decisão 4a o mantém."""
    # Act
    result = score_text("Não; bom", processor)

    # Assert
    assert result == (1, 1, 0)


# ----------------------------------------------- D13: expressões multipalavra


@pytest.mark.parametrize(
    ("expressions_in", "text", "lexicon"),
    [
        ("usuario", "tem boa vontade", "boa_vontade"),
        ("lexique", "tem plano de saúde", "plano_de_saúde"),
    ],
    ids=["expressao-do-usuario", "expressao-do-lexique"],
)
def test_score_text_counts_a_multiword_expression_as_one_form(
    expressions_in: str, text: str, lexicon: str,
) -> None:
    """RN-14 A expressão do estudo conta como uma forma só."""
    # Arrange
    if expressions_in == "usuario":
        config = PreprocessConfig(user_expressions={("boa", "vontade"): "boa_vontade"})
        processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    else:
        expressions = {("plano", "de", "saúde"): "plano_de_saúde"}
        processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), expressions))

    # Act
    result = score_text(text, processor, frozenset({lexicon}), frozenset())

    # Assert
    assert result == (1, 1, 0)


def test_score_text_expression_counts_as_one_token_in_the_negation_scope() -> None:
    """RN-14 A expressão conta como um token na janela da negação."""
    # Arrange: fundida, a expressão deixa "bom" a 3 tokens da negação
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)

    # Act
    result = score_text("Não tem plano de saúde bom.", processor)

    # Assert
    assert result == (-1, 0, 1)


def test_score_text_comma_interrupts_the_expression_like_the_matrix() -> None:
    """RN-14 A vírgula interrompe a expressão, como na matriz."""
    # Arrange
    config = PreprocessConfig(user_expressions={("boa", "vontade"): "boa_vontade"})
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)

    # Act: com a vírgula no meio, "boa" volta a ser forma do léxico semente
    result = score_text("tem boa, vontade", processor, frozenset({"bom"}), frozenset())

    # Assert
    assert result == (1, 1, 0)
