"""Testes de caracterização do tokenizador e da segmentação em sentenças.

Os casos registram o comportamento atual de ``tokenize``, ``split_sentences`` e
``strip_accents``. Onde o pipeline difere do IRaMuTeQ, a referência é a limpeza
do IRaMuTeQ 0.8a7 reproduzida no modo estrito do labiia_lex 1.0.9: hífen e
apóstrofo viram espaço nos dois, mas o IRaMuTeQ mantém dígitos e sublinhado.
A remoção de dígitos é escolha declarada desta reimplementação. O texto
passa por NFKC antes da tokenização.

Os casos marcados com ``xfail`` estrito descrevem o comportamento desejado para
os defeitos achados em 15/10/2026. A correção remove a marca.
"""

from __future__ import annotations

import unicodedata

import pytest

from labiialex_pipeline.tokenize import split_sentences, strip_accents, tokenize

UNDERSCORE_REASON = (
    "Defeito: o sublinhado divide a palavra, mas o IRaMuTeQ e as expressões "
    "do pipeline mantêm 'bem_estar' inteiro."
)

#: Texto e tokens esperados, no comportamento que fica.
TOKENIZE_CASES = [
    ("A Criança COMEU pães", ["a", "criança", "comeu", "pães"]),
    ("ÀÉÎÕÜ Ç", ["àéîõü", "ç"]),
    ("Dr. Silva: está ótimo!", ["dr", "silva", "está", "ótimo"]),
    ("pé-de-moleque", ["pé", "de", "moleque"]),
    ("d'água", ["d", "água"]),
    ("x × y ÷ z", ["x", "y", "z"]),
    ("às 10h, 3x/dia", ["às", "h", "x", "dia"]),
    ("covid19 e covid-19", ["covid", "e", "covid"]),
    ("covid_19", ["covid"]),
    ("mãe\u00a0e\u2009filho", ["mãe", "e", "filho"]),
    ("", []),
    ("  \n\t ", []),
]


def _defect(case_id: str, text: str, expected: list[str], reason: str) -> object:
    """Caso de defeito: o comportamento desejado, marcado como xfail estrito."""
    return pytest.param(
        text,
        expected,
        id=case_id,
        marks=pytest.mark.xfail(strict=True, reason=reason),
    )


#: Texto e tokens desejados para os defeitos, ainda não atendidos.
TOKENIZE_DEFECTS = [
    _defect("sublinhado", "bem_estar", ["bem_estar"], UNDERSCORE_REASON),
    _defect("marcador-sublinhado", "anon_mae falou", ["anon_mae", "falou"],
            UNDERSCORE_REASON),
]

#: Texto e tokens esperados depois da normalização NFKC.
NFKC_CASES = [
    pytest.param("cafe\u0301", ["café"], id="nfd-palavra"),
    pytest.param("e\u0301 e", ["é", "e"], id="nfd-par-minimo"),
    pytest.param("\ufb01lho \ufb02or", ["filho", "flor"], id="ligadura"),
    pytest.param("1ª consulta", ["a", "consulta"], id="ordinal"),
    pytest.param("nº 5", ["no"], id="numero-sinal"),
    pytest.param("10 m²", ["m"], id="sobrescrito"),
    pytest.param("½ copo", ["copo"], id="fracao"),
]

#: Texto e sentenças esperadas.
SENTENCE_CASES = [
    ("Oi. Tudo bem? Sim! Ok; fim", ["Oi.", "Tudo bem?", "Sim!", "Ok;", "fim"]),
    ("linha um\nlinha dois\r\nlinha três", ["linha um", "linha dois", "linha três"]),
    ("Dr. Silva chegou. Ele saiu", ["Dr.", "Silva chegou.", "Ele saiu"]),
    ("3.5 mg. Depois", ["3.", "5 mg.", "Depois"]),
    ("3,5 mg. Depois", ["3,5 mg.", "Depois"]),
    ("sem pontuação final", ["sem pontuação final"]),
    ("a\n\n\nb", ["a", "b"]),
    ("...", []),
    ("", []),
]

#: Texto e resultado esperado de strip_accents.
STRIP_ACCENTS_CASES = [
    ("está esta é e só so pôde pode", "esta esta e e so so pode pode"),
    ("Ç ç ñ ü", "C c n u"),
    ("ø æ", "ø æ"),
]


@pytest.mark.parametrize(("text", "expected"), TOKENIZE_CASES)
def test_tokenize_current_behavior(text: str, expected: list[str]) -> None:
    # Act
    tokens = tokenize(text)

    # Assert
    assert tokens == expected


@pytest.mark.parametrize(("text", "expected"), TOKENIZE_DEFECTS)
def test_tokenize_defects_desired_behavior(text: str, expected: list[str]) -> None:
    # Act
    tokens = tokenize(text)

    # Assert
    assert tokens == expected


@pytest.mark.parametrize(("text", "expected"), NFKC_CASES)
def test_tokenize_normalizes_unicode_nfkc(text: str, expected: list[str]) -> None:
    # Act
    tokens = tokenize(text)

    # Assert
    assert tokens == expected


def test_tokenize_same_tokens_for_composed_and_decomposed_text() -> None:
    # Arrange
    composed = "Está esta, é e, só so, pôde pode"
    decomposed = unicodedata.normalize("NFD", composed)

    # Act
    tokens = tokenize(decomposed)

    # Assert
    assert decomposed != composed
    assert tokens == tokenize(composed)


def test_tokenize_keeps_accented_minimal_pairs_apart() -> None:
    # Act
    tokens = tokenize("Está esta, é e, só so, pôde pode")

    # Assert
    assert tokens == ["está", "esta", "é", "e", "só", "so", "pôde", "pode"]


@pytest.mark.parametrize(("text", "expected"), SENTENCE_CASES)
def test_split_sentences_current_behavior(text: str, expected: list[str]) -> None:
    # Act
    sentences = split_sentences(text)

    # Assert
    assert sentences == expected


def test_split_sentences_keeps_every_token() -> None:
    # Arrange
    text = "Dr. Silva chegou às 10h. Ele disse: comi bem! E depois?\nNada"

    # Act
    sentences = split_sentences(text)

    # Assert
    assert [tok for s in sentences for tok in tokenize(s)] == tokenize(text)


@pytest.mark.parametrize(("text", "expected"), STRIP_ACCENTS_CASES)
def test_strip_accents_current_behavior(text: str, expected: str) -> None:
    # Act
    result = strip_accents(text)

    # Assert
    assert result == expected
