"""Testes do run_afc_spec.py: especificidades de variável sem forma específica."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_afc_spec


def _fake_run_r(script: str, *script_args: str) -> subprocess.CompletedProcess:
    """Substitui o R: devolve "Rscript não encontrado" sem gravar a saída."""
    return subprocess.CompletedProcess(
        args=[script], returncode=127, stdout="", stderr="")


def test_do_specificities_without_specific_form_writes_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: as duas partes da variável têm contagens idênticas
    dtm = np.array([[1, 1], [1, 0], [1, 1], [1, 0]], dtype=np.int8)
    meta = pd.DataFrame({"lote": ["A", "A", "B", "B"]})
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)

    # Act
    run_afc_spec.do_specificities(dtm, ["comida", "enjoo"], meta, ["lote"], tmp_path)

    # Assert
    csv_path = tmp_path / "specificities_lote.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "form;part;score;sign;observed;expected",
    ]
