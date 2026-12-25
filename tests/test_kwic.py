# Requisitos: RN-15, RN-37
"""Testes das concordâncias KWIC (labiialex_pipeline/kwic.py)."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path

import pytest

from labiialex_pipeline import kwic as kwic_module
from labiialex_pipeline.corpus import Uci, text_tokens
from labiialex_pipeline.errors import ConfigError
from labiialex_pipeline.kwic import (
    DEFAULT_WINDOW,
    concordance,
    contar_palavras,
    kwic_figure_name,
    kwic_file_name,
    query_file_stem,
)
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor

#: Corpus sintético do repositório (12 documentos).
CORPUS_SYNTH = Path(__file__).resolve().parent.parent / "corpus_synth"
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
def test_concordance_finds_the_phrase_that_is_not_an_expression(
    mode: str,
) -> None:
    """RN-15 A consulta de várias palavras acha a sequência no texto."""
    # Arrange
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    processor = Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)
    ucis = [Uci("ENT01", {}, "o plano é bom.")]

    # Act
    lines = concordance(ucis, processor, "plano é", mode=mode)

    # Assert
    assert [(line.left, line.keyword, line.right, line.position)
            for line in lines] == [("o", "plano é", "bom", 1)]


def _expressao() -> Preprocessor:
    """Pré-processador com ``plano de saúde`` entre as expressões do estudo."""
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)


#: Três documentos para a contagem à mão. "tomou o remédio" aparece no começo
#: e no meio do D1 e no fim do D2, "tomou os remédios" no D2, e o D3 só a tem
#: partida por ponto final, vírgula ou número.
TRES_DOCUMENTOS = [
    Uci("D1", {}, "tomou o remédio cedo e tomou o remédio tarde"),
    Uci("D2", {}, "ela tomou os remédios. o filho\ntomou o remédio"),
    Uci("D3", {}, "ela tomou. o remédio ficou, tomou, o remédio, tomou 2 o "
                  "remédio"),
]


@pytest.mark.parametrize(
    ("mode", "esperado"),
    [
        ("exact", [("D1", "", "tomou o remédio", "cedo e", 0),
                   ("D1", "cedo e", "tomou o remédio", "tarde", 5),
                   ("D2", "o filho", "tomou o remédio", "", 6)]),
        ("lemma", [("D1", "", "tomou o remédio", "cedo e", 0),
                   ("D1", "cedo e", "tomou o remédio", "tarde", 5),
                   ("D2", "ela", "tomou os remédios", "o filho", 1),
                   ("D2", "o filho", "tomou o remédio", "", 6)]),
    ],
)
def test_concordance_counts_the_phrase_in_three_documents(
    mode: str, esperado: list[tuple[str, str, str, str, int]],
) -> None:
    """RN-15 Começo, meio, fim, flexão e pontuação, com a contagem à mão."""
    # Arrange
    formas = {**FORMS, "os": ("o", "art_def")}
    processor = Preprocessor(Lexique(formas, dict(KEYS), {}))
    query = unicodedata.normalize("NFD", "Tomou o remédio")

    # Act
    lines = concordance(TRES_DOCUMENTOS, processor, query, window=2, mode=mode)

    # Assert
    assert [(li.uci_id, li.left, li.keyword, li.right, li.position)
            for li in lines] == esperado


@pytest.mark.parametrize(
    ("texto", "query", "esperado"),
    [
        pytest.param("usar o plano de saúde", "usar o plano de saúde",
                     ["usar o plano_de_saúde"], id="com-expressao-dentro"),
        pytest.param("usar o plano de saúde", "o plano", [],
                     id="palavra-de-dentro-da-expressao"),
        pytest.param("bem bem bem bem bem", "bem bem", ["bem bem", "bem bem"],
                     id="sem-sobreposicao"),
        pytest.param("senti mal-estar e mal estar", "mal-estar",
                     ["mal estar", "mal estar"], id="hifen"),
        pytest.param("tomou... o remédio", "tomou o remédio",
                     ["tomou o remédio"], id="reticencias-como-nas-expressoes"),
        pytest.param("dor medo", "dor, medo", [], id="virgula-na-consulta"),
        pytest.param("dor medo. dor", "medo dor", [], id="ponto-final"),
    ],
)
@pytest.mark.parametrize("mode", ["exact", "lemma"])
def test_concordance_phrase_follows_the_rule_of_the_expressions(
    mode: str, texto: str, query: str, esperado: list[str],
) -> None:
    """RN-15 A sequência segue as expressões do estudo e não se sobrepõe."""
    # Arrange
    ucis = [Uci("ENT01", {}, texto)]

    # Act
    lines = concordance(ucis, _expressao(), query, mode=mode)

    # Assert
    assert [line.keyword for line in lines] == esperado


@pytest.mark.parametrize(
    ("query", "esperado"),
    [("plano de saude", True), ("Plano  de saude", True),
     ("plano_de_saude", True), ("plano de festa", False)],
)
def test_ocorre_com_outro_acento_reads_the_expression_with_spaces(
    query: str, esperado: bool,
) -> None:
    """RN-15 A expressão sem acento leva espaço, e a do corpus, sublinhado."""
    # Arrange
    ucis = [Uci("ENT01", {}, "o plano de saúde cobre")]

    # Act
    achou = kwic_module.ocorre_com_outro_acento(ucis, _expressao(), query)

    # Assert
    assert achou is esperado


@pytest.mark.parametrize("arvore", [False, True])
@pytest.mark.parametrize(
    ("query", "mode", "fala_de_numero"),
    [
        pytest.param("covid 19", "lemma", True, id="palavra-e-numero"),
        pytest.param("2 anos", "exact", True, id="numero-e-palavra"),
        pytest.param("covid 19", "regex", True, id="regex-com-numero"),
        pytest.param("an{2}os", "regex", False, id="regex-com-repeticao"),
        pytest.param("ajudou_com_o_exame", "lemma", False, id="sublinhado"),
        pytest.param("o plano", "lemma", False, id="dentro-da-expressao"),
    ],
)
def test_aviso_sem_ocorrencia_does_not_say_that_the_text_lacks_the_query(
    query: str, mode: str, fala_de_numero: bool, arvore: bool,
) -> None:
    """RN-15 A consulta está no texto: o aviso só diz que não foi achada."""
    # Arrange
    ucis = [Uci("ENT01", {}, "covid 19 durou 2 anos. O plano de saúde ajudou "
                             "com o exame")]

    # Act
    aviso = kwic_module.aviso_sem_ocorrencia(
        ucis, _expressao(), query, mode, arvore=arvore)

    # Assert
    assert aviso.startswith("a consulta não foi achada")
    assert "não ocorre" not in aviso
    assert ("busque só a palavra" in aviso) is fala_de_numero


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("ajudou com o exame", ["ajudou com o exame"]),
     ("ajudou_com_o_exame e ajudou com o exame", ["ajudou_com_o_exame"])],
    ids=["frase", "palavra-escrita-assim-no-corpus"],
)
def test_concordance_reads_the_underscore_as_space_when_no_word_has_it(
    texto: str, esperado: list[str],
) -> None:
    """RN-15 A palavra com sublinhado do corpus vem antes da frase."""
    # Arrange
    ucis = [Uci("ENT01", {}, texto)]

    # Act
    lines = concordance(ucis, _expressao(), "ajudou_com_o_exame", mode="exact")

    # Assert
    assert [line.keyword for line in lines] == esperado


def test_aviso_sem_ocorrencia_says_what_breaks_the_phrase() -> None:
    """RN-15 Só a consulta de várias palavras fala da pontuação."""
    # Arrange
    processor = _expressao()

    # Act
    frase = kwic_module.aviso_sem_ocorrencia(TRES_DOCUMENTOS, processor, "dor o")
    palavra = kwic_module.aviso_sem_ocorrencia(TRES_DOCUMENTOS, processor, "dor")

    # Assert
    assert "pontuação" in frase and "pontuação" not in palavra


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


# ------------------------------------------------- modo regex (B5-7)


@pytest.fixture
def ucis_regex() -> list[Uci]:
    """Documentos com saúde, saudade e a expressão plano_de_saúde."""
    return [
        Uci("ENT01", {}, "a saúde do filho e a saudade da casa"),
        Uci("ENT02", {}, "o plano de saúde cobre o remédio"),
    ]


@pytest.fixture
def processor_expressao() -> Preprocessor:
    """Pré-processador com a expressão do usuário plano_de_saúde."""
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}), config)


def _keywords(lines: list) -> list[str]:
    return [line.keyword for line in lines]


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [
        ("saud", []),
        ("saúd", []),
        ("saúd.*", ["saúde"]),
        ("sa.d.*", ["saúde", "saudade"]),
        ("saúde|remédio", ["saúde", "remédio"]),
        ("sa[uú]de", ["saúde"]),
        ("SAÚDE", ["saúde"]),
        ("Sa[ÚU]d.*", ["saúde", "saudade"]),
        ("^saúde$", ["saúde"]),
        (r"\bsaúde\b", ["saúde"]),
        ("(sa)(ú)(de)", ["saúde"]),
        ("plano.*", ["plano_de_saúde"]),
        ("plano_de_sa.de", ["plano_de_saúde"]),
        ("  saúde ", ["saúde"]),
    ],
    ids=["ancora-implicita-sem-acento", "ancora-implicita-prefixo",
         "prefixo-com-ponto-estrela", "ponto-casa-acento", "alternancia",
         "classe-com-acento", "maiusculas", "classe-maiuscula",
         "ancoras-redundantes", "fronteira-redundante", "grupos",
         "expressao-fundida", "expressao-com-sublinhado", "espacos-nas-pontas"],
)
def test_concordance_regex_fullmatches_the_token_form(
    ucis_regex: list[Uci], processor_expressao: Preprocessor, pattern: str,
    expected: list[str],
) -> None:
    """RN-37 A expressão casa por fullmatch a forma inteira, sem caixa."""
    # Act
    lines = concordance(ucis_regex, processor_expressao, pattern, mode="regex")

    # Assert
    assert _keywords(lines) == expected


def test_concordance_regex_in_nfd_matches_the_text_in_nfc(
    ucis_regex: list[Uci], processor_expressao: Preprocessor,
) -> None:
    """RN-37 A expressão em NFD casa o texto em NFC."""
    # Arrange
    pattern = unicodedata.normalize("NFD", "saúd.*|sa[ú]dade")

    # Act
    lines = concordance(ucis_regex, processor_expressao, pattern, mode="regex")

    # Assert
    assert _keywords(lines) == ["saúde"]


def test_concordance_regex_text_in_nfd_is_matched_in_nfc(
    processor: Preprocessor,
) -> None:
    # Arrange
    ucis = [Uci("ENT01", {}, unicodedata.normalize("NFD", "a saúde"))]

    # Act
    lines = concordance(ucis, processor, "saúde", mode="regex")

    # Assert
    assert _keywords(lines) == ["saúde"]


def test_concordance_regex_keeps_context_and_position_like_exact(
    ucis_regex: list[Uci], processor_expressao: Preprocessor,
) -> None:
    # Act
    regex = concordance(ucis_regex, processor_expressao, "saúde", mode="regex",
                        window=2)
    exact = concordance(ucis_regex, processor_expressao, "saúde", mode="exact",
                        window=2)

    # Assert
    assert regex == exact
    assert [(kl.left, kl.right, kl.position) for kl in regex] == [
        ("a", "do filho", 1),
    ]


def test_concordance_regex_without_occurrence_returns_an_empty_list(
    ucis_regex: list[Uci], processor_expressao: Preprocessor,
) -> None:
    # Act / Assert
    assert concordance(ucis_regex, processor_expressao, "xyz.*",
                       mode="regex") == []


@pytest.mark.parametrize(
    "pattern", ["(saúde", "[a-", "*saúde", "saúde)", "(?P<x>a)(?P<x>b)"],
    ids=["parentese-aberto", "classe-aberta", "quantificador-sem-alvo",
         "parentese-fechado", "grupo-repetido"],
)
def test_concordance_invalid_regex_raises_config_error(
    ucis_regex: list[Uci], processor_expressao: Preprocessor, pattern: str,
) -> None:
    """RN-37 Expressão inválida para o re para com ConfigError."""
    # Act
    with pytest.raises(ConfigError, match="expressão regular inválida") as erro:
        concordance(ucis_regex, processor_expressao, pattern, mode="regex")

    # Assert
    assert isinstance(erro.value.__cause__, re.error)


@pytest.mark.parametrize(
    ("pattern", "causa"),
    [("a{99999999999}", OverflowError),
     ("(" * 2000 + "a" + ")" * 2000, RecursionError),
     ("sa\udcffde", UnicodeEncodeError)],
    ids=["repeticao-grande-demais", "parenteses-aninhados", "surrogate"],
)
def test_concordance_regex_refused_outside_re_error_raises_config_error(
    ucis_regex: list[Uci], processor_expressao: Preprocessor, pattern: str,
    causa: type[Exception],
) -> None:
    """RN-37 Expressão que o re recusa com outra exceção para com ConfigError."""
    # Act
    with pytest.raises(ConfigError, match="expressão regular inválida") as erro:
        concordance(ucis_regex, processor_expressao, pattern, mode="regex")

    # Assert
    assert isinstance(erro.value.__cause__, causa)


def test_kwic_file_name_of_regex_with_surrogate_raises_config_error() -> None:
    """RN-37 O nome do arquivo não quebra com argumento fora do UTF-8."""
    # Act / Assert
    with pytest.raises(ConfigError, match="expressão regular inválida"):
        kwic_file_name("sa\udcffde", "regex")


@pytest.mark.parametrize(
    ("pattern", "expected"),
    [("sa．de", ["saúde"]), ("ﬁlho", ["filho"])],
    ids=["ponto-de-largura-total", "ligadura"],
)
def test_concordance_regex_is_normalized_by_nfkc(
    ucis_regex: list[Uci], processor_expressao: Preprocessor, pattern: str,
    expected: list[str],
) -> None:
    """RN-37 A expressão passa pela NFKC, como o texto, e não só pela NFC."""
    # Act
    lines = concordance(ucis_regex, processor_expressao, pattern, mode="regex")

    # Assert
    assert _keywords(lines) == expected
    assert kwic_file_name(pattern, "regex") == kwic_file_name(
        unicodedata.normalize("NFKC", pattern), "regex")


@pytest.mark.parametrize(
    "pattern", ["", "   ", ".*", "a*", "saúde|", "(?:)", "x?", "^$"],
    ids=["vazia", "so-espacos", "ponto-estrela", "estrela", "alternativa-vazia",
         "grupo-vazio", "opcional", "ancoras-sozinhas"],
)
def test_concordance_regex_matching_the_empty_string_raises_config_error(
    ucis_regex: list[Uci], processor_expressao: Preprocessor, pattern: str,
) -> None:
    """RN-37 Expressão que casa com a cadeia vazia para com ConfigError."""
    # Act / Assert
    with pytest.raises(ConfigError, match="cadeia vazia"):
        concordance(ucis_regex, processor_expressao, pattern, mode="regex")


def test_concordance_regex_error_message_does_not_repeat_the_expression(
    ucis_regex: list[Uci], processor_expressao: Preprocessor,
) -> None:
    # Act
    with pytest.raises(ConfigError) as erro:
        concordance(ucis_regex, processor_expressao, "(zzsegredo",
                    mode="regex")

    # Assert
    assert "zzsegredo" not in str(erro.value)


def test_concordance_regex_equals_a_manual_fullmatch_over_corpus_synth() -> None:
    """RN-37 Os tokens casados são os de um laço com re.fullmatch."""
    # Arrange: o corpus sintético do repositório, sem dicionário
    processor = Preprocessor(Lexique({}, {}, {}))
    ucis = [Uci(p.stem, {}, p.read_text(encoding="utf-8"))
            for p in sorted(CORPUS_SYNTH.glob("*.txt"))]
    pattern = "com.*|enj[oô].*|[a-z]+ção"
    compiled = re.compile(pattern, re.IGNORECASE)
    expected = [
        (uci.uci_id, pos, token)
        for uci in ucis
        for pos, token in enumerate(text_tokens(uci.text, processor))
        if compiled.fullmatch(token)
    ]

    # Act
    lines = concordance(ucis, processor, pattern, mode="regex")

    # Assert
    assert len(expected) > 10
    assert [(kl.uci_id, kl.position, kl.keyword) for kl in lines] == expected


def test_concordance_regex_matches_each_distinct_form_once(
    monkeypatch: pytest.MonkeyPatch, processor: Preprocessor,
) -> None:
    """RN-37 Cada forma distinta é casada uma vez."""
    # Arrange: o casamento por forma distinta limita o custo ao vocabulário
    ucis = [Uci("ENT01", {}, "filho filho filho remédio filho")]
    calls: list[str] = []
    original = kwic_module._compilar_regex

    def _spy(query: str) -> re.Pattern[str]:
        compiled = original(query)

        class _Contador:
            def fullmatch(self, token: str) -> re.Match[str] | None:
                calls.append(token)
                return compiled.fullmatch(token)

        return _Contador()  # type: ignore[return-value]

    monkeypatch.setattr(kwic_module, "_compilar_regex", _spy)

    # Act
    lines = concordance(ucis, processor, "filho", mode="regex")

    # Assert
    assert len(lines) == 4
    assert sorted(calls) == ["filho", "remédio"]


# ---------------------------------------- modo regex: nome do arquivo (B5-7)


def test_kwic_file_name_of_regex_has_the_stem_and_the_hash() -> None:
    # Arrange
    digest = hashlib.sha256("saúd.*".encode("utf-8")).hexdigest()[:8]

    # Act / Assert
    assert kwic_file_name("saúd.*", "regex") == f"kwic_saúd__regex_{digest}.csv"


def test_kwic_file_name_of_two_regex_with_the_same_stem_differs() -> None:
    """RN-37 O hash separa duas expressões com o mesmo stem."""
    # Arrange: as duas dão o stem "sa_de"
    first, second = "sa.de", "sa-de"

    # Act / Assert
    assert query_file_stem(first) == query_file_stem(second)
    assert kwic_file_name(first, "regex") != kwic_file_name(second, "regex")


@pytest.mark.parametrize(
    "variant",
    [unicodedata.normalize("NFD", "saúd.*"), " saúd.* ", "saúd.*\n"],
    ids=["nfd", "espacos", "quebra-de-linha"],
)
def test_kwic_file_name_of_regex_uses_the_normalized_expression(
    variant: str,
) -> None:
    # Act / Assert
    assert kwic_file_name(variant, "regex") == kwic_file_name("saúd.*", "regex")


@pytest.mark.parametrize(
    "pattern",
    ["../../etc/x", r"a\b/c", "[a-z]{1,3}?", "a" * 300, "ﬁlho|<x>|\"y\""],
    ids=["caminho", "barras", "chaves", "longa", "ligadura-e-sinais"],
)
def test_kwic_file_name_of_regex_is_a_safe_single_file_name(pattern: str) -> None:
    # Act
    name = kwic_file_name(pattern, "regex")

    # Assert
    assert re.fullmatch(r"kwic_\w+_regex_[0-9a-f]{8}\.csv", name)
    assert len(name.encode("utf-8")) <= 255


def test_kwic_file_name_of_lemma_and_exact_does_not_change() -> None:
    # Act / Assert
    assert kwic_file_name("saúde", "lemma") == "kwic_saúde_lemma.csv"
    assert kwic_file_name("plano de saúde", "exact") == (
        "kwic_plano_de_saúde_exact.csv")


# ----------------------------------------- F4-10: consulta vazia, longa, ausente


@pytest.mark.parametrize("mode", ["lemma", "exact"])
@pytest.mark.parametrize("query", ["", "   "])
def test_validar_consulta_refuses_an_empty_query(query: str, mode: str) -> None:
    """RNF-08 Consulta vazia para antes de ler o corpus."""
    # Act / Assert
    with pytest.raises(ConfigError, match="vazia"):
        kwic_module.validar_consulta(query, mode)


def test_kwic_file_name_cuts_a_long_query_and_adds_a_hash() -> None:
    # Arrange
    query = "ação do cuidado " * 20

    # Act
    name = kwic_file_name(query, "lemma")

    # Assert
    assert re.fullmatch(r"kwic_ação_do_cuidado_\w+_[0-9a-f]{6}_lemma\.csv", name)
    assert name == kwic_file_name(unicodedata.normalize("NFD", query), "lemma")
    assert name != kwic_file_name(query + "x", "lemma")


@pytest.mark.parametrize(
    ("query", "expected"),
    [("remedio", True), ("REMEDIO", True), ("remédio", False), ("sonda", False)],
)
def test_ocorre_com_outro_acento_finds_the_form_that_differs_only_in_accent(
    ucis: list[Uci], processor: Preprocessor, query: str, expected: bool,
) -> None:
    # Act / Assert
    assert kwic_module.ocorre_com_outro_acento(ucis, processor, query) is expected


def test_contar_palavras_uses_the_count_of_the_position(
    processor: Preprocessor, ucis: list[Uci],
) -> None:
    """RF-06 A posição da última ocorrência cabe no tamanho do documento."""
    tamanhos = contar_palavras([*ucis, Uci("ENT02", {}, "")], processor)
    achados = concordance(ucis, processor, "remédio", mode="lemma")

    assert tamanhos == {"ENT01": 8, "ENT02": 0}
    assert max(a.position for a in achados) == tamanhos["ENT01"] - 1


@pytest.mark.parametrize("mode", ["lemma", "exact", "regex"])
def test_kwic_figure_name_is_the_csv_with_another_extension(mode: str) -> None:
    """RF-06 A figura fica ao lado do CSV da mesma busca."""
    assert Path(kwic_figure_name("fome.*", mode)).stem == Path(
        kwic_file_name("fome.*", mode)).stem
    assert kwic_figure_name("fome.*", mode).endswith(".png")
