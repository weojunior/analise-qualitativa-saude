"""Testes do run_kwic.py: CSV de termo com e sem ocorrências."""

from __future__ import annotations

import csv
import json
import sys
import unicodedata
from pathlib import Path

import pytest

import run_kwic
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor

HEADER = "uci_id;tema;esquerda;palavra;direita"


class _FakeLexique:
    """Substitui o léxico, que exige os dicionários externos do IRaMuTeQ."""

    @classmethod
    def load(cls, path: Path, lang: str = "pt") -> None:
        return None


@pytest.fixture
def prepared(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Corpus de um documento com variável 'tema' e o prepared.json dele."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "ALI01.txt").write_text("a comida chegou fria", encoding="utf-8")
    (corpus / "metadata.csv").write_text(
        "file,tema\nALI01.txt,alimentacao\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "prepared.json").write_text(json.dumps({
        "dictionaries": str(tmp_path / "dicionarios"),
        "corpus_dir": str(corpus),
    }), encoding="utf-8")
    monkeypatch.setattr(run_kwic, "Lexique", _FakeLexique)
    monkeypatch.setattr(run_kwic, "load_preprocessor",
                        lambda info, lexique: Preprocessor(lexique))
    return out


def _run(monkeypatch: pytest.MonkeyPatch, out: Path, query: str) -> list[str]:
    monkeypatch.setattr(sys, "argv", [
        "run_kwic.py", "--prepared", str(out), "--query", query,
        "--mode", "exact",
    ])
    assert run_kwic.main() == 0
    csv_path = out / "kwic" / f"kwic_{query}.csv"
    return csv_path.read_text(encoding="utf-8").splitlines()


def test_main_without_occurrences_writes_header(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
) -> None:
    # Act
    lines = _run(monkeypatch, prepared, "sonda")

    # Assert
    assert lines == [HEADER]


def test_main_with_occurrence_writes_same_columns(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
) -> None:
    # Act
    lines = _run(monkeypatch, prepared, "comida")

    # Assert
    assert lines == [HEADER, "ALI01;alimentacao;a;comida;chegou fria"]


# ------------------------------------------------- caracterização do script

#: Léxico sintético: "comidas" tem o lema "comida", e "alimentação" é nome.
LEXIQUE_FORMS: dict[str, tuple[str, str]] = {
    "comida": ("comida", "nom"),
    "comidas": ("comida", "nom"),
    "alimentação": ("alimentação", "nom"),
}


class _LexiqueSintetico:
    """Troca a classe ``Lexique`` do script: ``load`` devolve o léxico dado."""

    def __init__(self, lexique: Lexique) -> None:
        self._lexique = lexique

    def load(self, path: Path, lang: str = "pt") -> Lexique:
        return self._lexique


def _make_study(
    monkeypatch: pytest.MonkeyPatch, root: Path, text: str,
    variables: dict[str, str] | None = None,
) -> Path:
    """Grava um corpus de um documento (ALI01) e o prepared.json dele.

    Args:
        monkeypatch: troca o léxico do script por um sintético.
        root: pasta de trabalho do teste.
        text: texto do documento.
        variables: variáveis do documento, ou None para um corpus sem
            ``metadata.csv``.

    Returns:
        A pasta preparada (``--prepared``).
    """
    corpus = root / "corpus"
    corpus.mkdir()
    (corpus / "ALI01.txt").write_text(text, encoding="utf-8")
    if variables:
        (corpus / "metadata.csv").write_text(
            "file," + ",".join(variables) + "\nALI01.txt,"
            + ",".join(variables.values()) + "\n", encoding="utf-8")
    out = root / "out"
    out.mkdir()
    (out / "prepared.json").write_text(json.dumps({
        "dictionaries": str(root / "dicionarios"), "corpus_dir": str(corpus),
    }), encoding="utf-8")
    lexique = Lexique(dict(LEXIQUE_FORMS), {"nom": 1}, {})
    monkeypatch.setattr(run_kwic, "Lexique", _LexiqueSintetico(lexique))
    monkeypatch.setattr(run_kwic, "load_preprocessor",
                        lambda info, lexique: Preprocessor(lexique))
    return out


def _run_args(
    monkeypatch: pytest.MonkeyPatch, out: Path, *args: str,
) -> int:
    monkeypatch.setattr(sys, "argv", ["run_kwic.py", "--prepared", str(out), *args])
    return run_kwic.main()


def _read_rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle, delimiter=";"))


def _read_column(path: Path, column: str) -> list[str]:
    """Valores de uma coluna do CSV, sem o cabeçalho."""
    header, *rows = _read_rows(path)
    return [row[header.index(column)] for row in rows]


def _kwic_csv(out: Path) -> Path:
    """Localiza o único CSV do KWIC de "comida", sem fixar o nome (D14)."""
    found = list((out / "kwic").glob("kwic_comida*.csv"))
    assert len(found) == 1
    return found[0]


def test_main_without_metadata_adds_the_source_variable_as_column(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    rows = _read_rows(_kwic_csv(out))
    assert code == 0
    assert rows == [["uci_id", "source", "esquerda", "palavra", "direita"],
                    ["ALI01", "ALI01", "a", "comida", "chegou fria"]]


def test_main_prints_the_count_and_a_sample_of_the_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    text = capsys.readouterr().out
    assert "'comida' (modo exact): 1 ocorrências em 1 documentos." in text
    assert "[ALI01] ..." in text
    assert "a [ comida ] chegou fria" in text


def test_main_lemma_mode_groups_the_inflected_forms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida e as comidas")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "lemma")

    # Assert
    assert _read_column(_kwic_csv(out), "palavra") == ["comida", "comidas"]


def test_main_window_limits_the_context_of_the_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "um dois comida três quatro")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact",
              "--window", "1")

    # Assert
    path = _kwic_csv(out)
    assert _read_column(path, "esquerda") == ["dois"]
    assert _read_column(path, "direita") == ["três"]


# ------------------------------------------------ D14: nome do arquivo do CSV


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D14: o nome do CSV sai da consulta crua (NFD vira alimentac_a_o)",
)
def test_main_names_the_csv_after_the_query_in_nfc_and_the_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: a consulta chega em NFD, como vem de um teclado ou de um PDF
    out = _make_study(monkeypatch, tmp_path, "a alimentação chegou")
    query = unicodedata.normalize("NFD", "alimentação")

    # Act
    _run_args(monkeypatch, out, "--query", query, "--mode", "lemma")

    # Assert
    files = (out / "kwic").glob("*.csv")
    names = {unicodedata.normalize("NFC", p.name) for p in files}
    assert names == {"kwic_alimentação_lemma.csv"}


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D14: o modo não entra no nome, e --mode exact sobrescreve o lemma",
)
def test_main_writes_one_csv_per_mode_of_the_same_query(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida e as comidas")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "lemma")
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    kwic_dir = out / "kwic"
    assert sorted(p.name for p in kwic_dir.glob("*.csv")) == [
        "kwic_comida_exact.csv", "kwic_comida_lemma.csv",
    ]
    assert len(_read_column(kwic_dir / "kwic_comida_lemma.csv", "palavra")) == 2
    assert len(_read_column(kwic_dir / "kwic_comida_exact.csv", "palavra")) == 1


# ------------------------------------ D22: variável com nome de coluna do KWIC


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D22: variável com nome de coluna do KWIC repete o cabeçalho "
           "e perde o valor",
)
@pytest.mark.parametrize(
    "name", ["uci_id", "esquerda", "palavra", "direita"],
)
def test_main_prefixes_a_variable_named_like_a_kwic_column(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria", {name: "v1"})

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    header, row = _read_rows(next((out / "kwic").glob("kwic_comida*.csv")))
    assert len(set(header)) == len(header)
    assert row[header.index(f"var_{name}")] == "v1"


# ----------------------------------------------- D18: argumento inválido na CLI


@pytest.mark.xfail(
    strict=True, raises=pytest.fail.Exception,
    reason="D18: --window negativo passa sem erro (deveria parar no argparse)",
)
def test_main_with_negative_window_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    with pytest.raises(SystemExit) as stop:
        _run_args(monkeypatch, out, "--query", "comida", "--window", "-1")

    # Assert
    assert stop.value.code == 2
    assert "--window" in capsys.readouterr().err
