"""Testes do run_sentiment.py: léxico do usuário (--lexicon)."""

from __future__ import annotations

from pathlib import Path

import pytest

import run_sentiment
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "remédio": ("remédio", "nom"),
    "filho": ("filho", "nom"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"nom": 1}


@pytest.fixture
def processor() -> Preprocessor:
    """Pré-processador com o léxico sintético e a configuração padrão."""
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}))


def test_load_extra_lexicon_normalizes_forms_like_text(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = tmp_path / "lexico.csv"
    path.write_text(
        "forma,polaridade\nremédio,pos\nﬁlho,neg\n", encoding="utf-8",
    )

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "remédio" in positive
    assert "filho" in negative
