"""Testes da etapa de Labbé (run_labbe.py) sem os Rscripts do IRaMuTeQ."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

import run_labbe

DTM_CSV = "uce_id;forma_a;forma_b\n1;2;0\n2;0;3\n"
META_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_b\n"


def _write_prepared(folder: Path) -> Path:
    folder.mkdir()
    (folder / "dtm.csv").write_text(DTM_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(META_CSV, encoding="utf-8")
    return folder


def test_main_without_distance_labbe_skips_with_warning(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    rscripts = tmp_path / "sem_rscripts"
    monkeypatch.setattr(sys, "argv", [
        "run_labbe.py", "--prepared", str(prepared), "--rscripts", str(rscripts),
    ])

    # Act
    code = run_labbe.main()

    # Assert
    assert code == 0
    assert "[pulado]" in capsys.readouterr().out
