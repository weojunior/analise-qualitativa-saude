"""Testes do caminho padrão dos Rscripts do IRaMuTeQ em run_chd.py."""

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
