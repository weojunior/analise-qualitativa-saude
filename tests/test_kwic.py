"""Testes das concordâncias KWIC (labiialex_pipeline/kwic.py)."""

from __future__ import annotations

import pytest

from labiialex_pipeline.corpus import Uci
from labiialex_pipeline.kwic import concordance
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor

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
