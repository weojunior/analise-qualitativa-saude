# Requisitos: RN-15
"""Testes das concordâncias KWIC (labiialex_pipeline/kwic.py)."""

from __future__ import annotations

import unicodedata

import pytest

from labiialex_pipeline.corpus import Uci
from labiialex_pipeline.kwic import (
    DEFAULT_WINDOW,
    concordance,
    kwic_file_name,
    query_file_stem,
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
    "plano": ("plano", "nom"),
    "de": ("de", "pre"),
    "saúde": ("saúde", "nom"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"art_def": 2, "nom": 1, "ver": 1, "pre": 2}


@pytest.fixture
def processor() -> Preprocessor:
    """Pré-processador com o léxico sintético e a configuração padrão."""
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}))


@pytest.fixture
def ucis() -> list[Uci]:
    """Um documento com as formas do léxico sintético."""
    return [Uci("ENT01", {}, "o filho tomou o remédio e os remédios")]


@pytest.mark.parametrize(
    ("query", "mode", "expected"),
    [
        ("remédio", "exact", ["remédio"]),
        ("remédio", "lemma", ["remédio", "remédios"]),
        ("ﬁlho", "exact", ["filho"]),
        ("ﬁlho", "lemma", ["filho"]),
    ],
    ids=["nfd-exata", "nfd-lema", "ligadura-exata", "ligadura-lema"],
)
def test_concordance_normalizes_query_like_text(
    ucis: list[Uci], processor: Preprocessor, query: str, mode: str,
    expected: list[str],
) -> None:
    # Act
    lines = concordance(ucis, processor, query, mode=mode)

    # Assert
    assert [line.keyword for line in lines] == expected


# --------------------------------------------------- caracterização do KWIC


def test_concordance_window_limits_the_context_on_both_sides(
    processor: Preprocessor,
) -> None:
    # Arrange
    ucis = [Uci("ENT01", {}, "um dois três quatro cinco seis sete")]

    # Act
    lines = concordance(ucis, processor, "quatro", window=2, mode="exact")

    # Assert
    assert [(line.left, line.keyword, line.right) for line in lines] == [
        ("dois três", "quatro", "cinco seis"),
    ]


def test_concordance_context_stops_at_the_edges_of_the_text(
    processor: Preprocessor,
) -> None:
    # Arrange
    ucis = [Uci("ENT01", {}, "um dois três")]

    # Act
    lines = concordance(ucis, processor, "um", mode="exact")

    # Assert
    assert [(line.left, line.right) for line in lines] == [("", "dois três")]


def test_concordance_uses_the_default_window_of_six_tokens(
    processor: Preprocessor,
) -> None:
    # Arrange
    ucis = [Uci("ENT01", {}, "a b c d e f g h i j k l m n")]

    # Act
    lines = concordance(ucis, processor, "h", mode="exact")

    # Assert
    assert DEFAULT_WINDOW == 6
    assert lines[0].left == "b c d e f g"
    assert lines[0].right == "i j k l m n"


def test_concordance_records_the_position_of_each_occurrence(
    processor: Preprocessor,
) -> None:
    # Arrange
    ucis = [Uci("ENT01", {}, "o filho tomou o remédio e o filho")]

    # Act
    lines = concordance(ucis, processor, "filho", mode="exact")

    # Assert
    assert [line.position for line in lines] == [1, 7]


def test_concordance_copies_the_variables_of_the_document(
    processor: Preprocessor,
) -> None:
    # Arrange
    uci = Uci("ENT01", {"tema": "alimentacao"}, "o filho tomou o remédio")

    # Act
    lines = concordance([uci], processor, "filho", mode="exact")

    # Assert
    assert lines[0].uci_id == "ENT01"
    assert lines[0].variables == {"tema": "alimentacao"}
    assert lines[0].variables is not uci.variables


def test_concordance_without_occurrence_returns_an_empty_list(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    lines = concordance(ucis, processor, "sonda")

    # Assert
    assert lines == []


def test_concordance_lemma_mode_finds_the_inflected_form_by_its_lemma(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act: "remédios" tem o lema "remédio", que casa com as duas formas
    lines = concordance(ucis, processor, "remédios", mode="lemma")

    # Assert
    assert [line.keyword for line in lines] == ["remédio", "remédios"]


def test_concordance_exact_mode_does_not_group_inflected_forms(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    lines = concordance(ucis, processor, "remédios", mode="exact")

    # Assert
    assert [line.keyword for line in lines] == ["remédios"]


def test_concordance_ignores_case_and_surrounding_spaces_of_the_query(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    lines = concordance(ucis, processor, "  FILHO ", mode="exact")

    # Assert
    assert [line.keyword for line in lines] == ["filho"]


def test_concordance_walks_the_documents_in_order(processor: Preprocessor) -> None:
    # Arrange
    ucis = [Uci("ENT02", {}, "o filho"), Uci("ENT01", {}, "o filho")]

    # Act
    lines = concordance(ucis, processor, "filho", mode="exact")

    # Assert
    assert [line.uci_id for line in lines] == ["ENT02", "ENT01"]


# ------------------------------------------------ D13: expressões multipalavra


@pytest.mark.parametrize(
    ("query", "mode", "expected"),
    [
        ("plano de saúde", "exact", ["plano_de_saúde"]),
        ("plano_de_saúde", "exact", ["plano_de_saúde"]),
        ("plano de saúde", "lemma", ["plano_de_saúde"]),
        ("plano", "exact", ["plano"]),
    ],
    ids=["consulta-com-espacos", "consulta-com-sublinhado", "lema",
         "palavra-de-dentro-nao-conta"],
)
def test_concordance_matches_the_multiword_expression_as_one_form(
    query: str, mode: str, expected: list[str],
) -> None:
    """RN-15 A consulta acha a expressão, e a palavra de dentro não conta."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano de saúde cobre. o plano é bom.")]

    # Act
    lines = concordance(ucis, processor, query, mode=mode)

    # Assert
    assert [line.keyword for line in lines] == expected


@pytest.mark.parametrize("mode", ["exact", "lemma"])
def test_concordance_multiword_query_without_expression_finds_nothing(
    mode: str,
) -> None:
    """RN-15 Consulta multipalavra que não forma expressão não casa, como antes."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano é bom.")]

    # Act
    lines = concordance(ucis, processor, "plano é", mode=mode)

    # Assert
    assert lines == []


def test_concordance_context_shows_the_expression_as_one_token() -> None:
    """RN-15 A expressão é um token só no contexto e na posição."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano de saúde cobre")]

    # Act
    lines = concordance(ucis, processor, "cobre", mode="exact")

    # Assert
    assert (lines[0].left, lines[0].position) == ("o plano_de_saúde", 2)


# ----------------------------------------------- D18: modo inválido na API


def test_concordance_with_unknown_mode_raises_value_error(
    ucis: list[Uci], processor: Preprocessor,
) -> None:
    # Act
    with pytest.raises(ValueError, match="lema"):
        concordance(ucis, processor, "filho", mode="lema")


# ------------------------------------------------- D14: nome do arquivo


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        (unicodedata.normalize("NFD", "alimentação"), "alimentação"),
        ("plano de saúde", "plano_de_saúde"),
        ("dor/abdominal", "dor_abdominal"),
    ],
    ids=["nfd-vira-nfc", "espacos", "barra"],
)
def test_query_file_stem_is_the_query_in_nfc_with_safe_characters(
    query: str, expected: str,
) -> None:
    # Act / Assert
    assert query_file_stem(query) == expected


def test_kwic_file_name_has_the_query_and_the_mode() -> None:
    # Act / Assert
    assert kwic_file_name("comida", "exact") == "kwic_comida_exact.csv"
