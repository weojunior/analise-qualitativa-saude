"""Testes do run_chd.py: caminho padrão dos Rscripts e referência R ausente."""

from __future__ import annotations

import importlib
from collections.abc import Iterator
from pathlib import Path

import pytest

import run_chd

ENV_RSCRIPTS = "LABIIALEX_RSCRIPTS"


@pytest.fixture
def reload_run_chd(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Recarrega o run_chd no fim do teste, já com o ambiente original."""
    yield
    monkeypatch.undo()
    importlib.reload(run_chd)


def test_default_rscripts_reads_env_var(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, reload_run_chd: None,
) -> None:
    # Arrange
    monkeypatch.setenv(ENV_RSCRIPTS, str(tmp_path))

    # Act
    importlib.reload(run_chd)

    # Assert
    assert run_chd.DEFAULT_RSCRIPTS == tmp_path


def test_default_rscripts_without_env_var_uses_fallback(
    monkeypatch: pytest.MonkeyPatch, reload_run_chd: None,
) -> None:
    # Arrange
    monkeypatch.delenv(ENV_RSCRIPTS, raising=False)
    expected = (
        Path(run_chd.__file__).resolve().parents[1]
        / "extracted" / "internal" / "Rscripts"
    )

    # Act
    importlib.reload(run_chd)

    # Assert
    assert run_chd.DEFAULT_RSCRIPTS == expected


def test_run_r_reference_without_rscript_returns_none(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    monkeypatch.setenv("PATH", str(tmp_path))

    # Act
    r_map = run_chd.run_r_reference(tmp_path, tmp_path / "dtm.csv", 3, tmp_path)

    # Assert
    assert r_map is None
    assert "seguindo só com Python" in capsys.readouterr().out
