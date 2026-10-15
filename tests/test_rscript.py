"""Testes da chamada ao Rscript com o executável ausente do PATH."""

from __future__ import annotations

import ast
import stat
from pathlib import Path

import pytest

from labiialex_pipeline.rscript import MSG_NOT_FOUND, RC_NOT_FOUND, run_rscript

REPO_ROOT = Path(__file__).resolve().parents[1]

#: Etapas que seguem só em Python quando a referência R falha.
R_REFERENCE_SCRIPTS = ("run_chd.py", "run_afc_spec.py", "run_simi.py", "run_lda.py")

#: Rscript falso que devolve os argumentos recebidos, um por espaço.
FAKE_RSCRIPT = '#!/bin/sh\necho "$@"\n'


def _rscript_literal_lines(path: Path) -> list[int]:
    """Devolve as linhas em que o script usa a string literal ``"Rscript"``."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.lineno for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == "Rscript"
    ]


def test_run_rscript_without_rscript_returns_not_found(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    monkeypatch.setenv("PATH", str(tmp_path))

    # Act
    proc = run_rscript("driver.R", tmp_path / "saida.csv")

    # Assert
    assert proc.returncode == RC_NOT_FOUND
    assert proc.stdout == ""
    assert proc.stderr == MSG_NOT_FOUND


def test_run_rscript_passes_args_as_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    fake = tmp_path / "Rscript"
    fake.write_text(FAKE_RSCRIPT, encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", str(tmp_path))

    # Act
    proc = run_rscript("driver.R", tmp_path / "saida.csv")

    # Assert
    assert proc.returncode == 0
    assert proc.stdout.strip() == f"driver.R {tmp_path / 'saida.csv'}"


@pytest.mark.parametrize("script", R_REFERENCE_SCRIPTS)
def test_r_reference_scripts_call_rscript_through_helper(script: str) -> None:
    # Act
    lines = _rscript_literal_lines(REPO_ROOT / script)

    # Assert
    assert lines == [], f"{script} chama o Rscript direto nas linhas {lines}"
