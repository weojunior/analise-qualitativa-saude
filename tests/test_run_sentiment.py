# Requisitos: RNF-08, RN-14
"""Testes do run_sentiment.py: léxico do usuário (--lexicon)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

import run_sentiment
from labiialex_pipeline import errors
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor
from labiialex_pipeline.sentiment import SEED_NEGATIVE, SEED_POSITIVE, score_text

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "remédio": ("remédio", "nom"),
    "filho": ("filho", "nom"),
    "dor": ("dor", "nom"),
    "forte": ("forte", "adj"),
    "sonda": ("sonda", "nom"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"nom": 1, "adj": 1}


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


# ------------------------------------------- caracterização do léxico do usuário


def _write_lexicon(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "lexico.csv"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_extra_lexicon_adds_terms_to_the_seed_lexicon(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,pos\nfilho,neg\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert positive == SEED_POSITIVE | {"sonda"}
    assert negative == SEED_NEGATIVE | {"filho"}
    assert isinstance(positive, frozenset) and isinstance(negative, frozenset)


def test_load_extra_lexicon_with_empty_file_keeps_the_seed(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (positive, negative) == (SEED_POSITIVE, SEED_NEGATIVE)


# ------------------------------------------------------- D10: troca de polaridade


def test_load_extra_lexicon_replaces_the_polarity_of_a_seed_term(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 neg do usuário tira o termo da semente positiva."""
    # Arrange: "forte" é semente positiva e o usuário a marca como negativa
    path = _write_lexicon(tmp_path, "forma,polaridade\nforte,neg\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "forte" in negative
    assert "forte" not in positive
    assert score_text("A dor forte.", processor, positive, negative) == (-2, 0, 2)


def test_load_extra_lexicon_moves_a_negative_seed_term_to_positive(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 pos do usuário tira o termo da semente negativa."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\ndor,pos\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "dor" in positive
    assert "dor" not in negative


def test_load_extra_lexicon_neutral_removes_the_term_from_both_sets(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 neu tira o termo dos dois conjuntos."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nforte,neu\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "forte" not in positive
    assert "forte" not in negative


@pytest.mark.parametrize(
    ("content", "esperado_pos", "esperado_neg"),
    [
        pytest.param("forte,neg\nforte,pos\n", True, False, id="neg-depois-pos"),
        pytest.param("sonda,pos\nsonda,neg\n", False, True, id="pos-depois-neg"),
        pytest.param("dor,pos\ndor,neu\n", False, False, id="pos-depois-neu"),
    ],
)
def test_load_extra_lexicon_repeated_term_keeps_the_last_line(
    tmp_path: Path, processor: Preprocessor, content: str,
    esperado_pos: bool, esperado_neg: bool,
) -> None:
    """RN-14 Com o termo repetido, vale a última linha."""
    # Arrange: o mesmo termo aparece duas vezes, com polaridades diferentes
    path = _write_lexicon(tmp_path, "forma,polaridade\n" + content)
    termo = content.split(",", 1)[0]

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (termo in positive, termo in negative) == (esperado_pos, esperado_neg)


# -------------------------------------- D11: separador e polaridade desconhecida


@pytest.mark.parametrize("separator", [";", "\t"], ids=["ponto-e-virgula", "tab"])
def test_load_extra_lexicon_detects_the_separator(
    tmp_path: Path, processor: Preprocessor, separator: str,
) -> None:
    # Arrange
    path = _write_lexicon(
        tmp_path, f"forma{separator}polaridade\nsonda{separator}pos\n"
                  f"filho{separator}neg\n",
    )

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "sonda" in positive
    assert "filho" in negative


@pytest.mark.parametrize("polarity", ["+", "-", "talvez"])
def test_load_extra_lexicon_unknown_polarity_raises_with_the_line_number(
    tmp_path: Path, processor: Preprocessor, polarity: str,
) -> None:
    """RNF-08 polaridade desconhecida para com o número da linha."""
    # Arrange: a linha 1 é o cabeçalho e a linha 2 traz a polaridade inválida
    path = _write_lexicon(tmp_path, f"forma,polaridade\nsonda,{polarity}\n")

    # Act
    with pytest.raises(PipelineError, match=r"linha 2") as caught:
        run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert isinstance(caught.value, errors.ConfigError)


def test_load_extra_lexicon_neutral_term_enters_neither_set(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange: "sonda" não é semente
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,NEU\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (positive, negative) == (SEED_POSITIVE, SEED_NEGATIVE)


def test_load_extra_lexicon_without_the_polarity_column_raises_config_error(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RNF-08 léxico sem a coluna polaridade para com ConfigError."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma;valor\nsonda;pos\n")

    # Act / Assert
    with pytest.raises(errors.ConfigError, match="polaridade"):
        run_sentiment.load_extra_lexicon(path, processor)


# --------------------------------------------------------------- main(): níveis


def test_main_uci_level_writes_one_row_per_document_with_the_variable(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", "uci")

    # Assert
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uci.csv", sep=";")
    meta = pd.read_csv(preparada / "uce_meta.csv", sep=";")
    assert code == 0
    assert list(frame.columns) == [
        "doc_id", "tema", "score", "n_pos", "n_neg", "rotulo",
    ]
    assert set(frame["doc_id"]) == set(meta["uci_id"])
    assert set(frame["rotulo"]) <= {"positivo", "negativo", "neutro"}
    assert "Score médio por 'tema':" in capsys.readouterr().out


def test_main_uce_level_uses_the_uce_ids_of_the_preparation(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", "uce")

    # Assert
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uce.csv", sep=";")
    meta = pd.read_csv(preparada / "uce_meta.csv", sep=";")
    assert code == 0
    assert list(frame.columns)[:3] == ["doc_id", "uci_id", "tema"]
    assert dict(zip(frame["doc_id"], frame["uci_id"])) == dict(
        zip(meta["uce_id"], meta["uci_id"]))


def test_main_lexicon_option_adds_the_terms_of_the_file(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,pos\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada),
                 "--lexicon", str(path))

    # Assert
    assert code == 0
    assert (f"Léxico: {len(SEED_POSITIVE) + 1} positivos, "
            f"{len(SEED_NEGATIVE)} negativos.") in capsys.readouterr().out
