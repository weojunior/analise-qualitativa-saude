"""Testes das análises complementares (labiialex_pipeline/extras.py)."""

from __future__ import annotations

import pytest

from labiialex_pipeline.corpus import Uci
from labiialex_pipeline.extras import word_tree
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
