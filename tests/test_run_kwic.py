"""Testes do run_kwic.py: CSV de termo com e sem ocorrências."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import run_kwic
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
