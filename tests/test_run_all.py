"""Testes do código de saída do orquestrador (run_all.py)."""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import pytest

import run_all


def _fake_run_step(
    failing: str | None,
) -> Callable[[str, str, list[str], Path], bool]:
    """Devolve um run_step que só falha na etapa ``failing``."""

    def fake(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        return name != failing

    return fake


@pytest.fixture
def run_all_args(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "argv", [
        "run_all.py", "--corpus", str(tmp_path / "corpus"),
        "--out", str(tmp_path / "out"),
    ])


@pytest.mark.parametrize("failing", ["chd", "labbe", "relatorio"])
def test_main_with_failed_step_returns_1(
    monkeypatch: pytest.MonkeyPatch, run_all_args: None, failing: str,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(failing))

    # Act
    code = run_all.main()

    # Assert
    assert code == 1


def test_main_with_all_steps_ok_returns_0(
    monkeypatch: pytest.MonkeyPatch, run_all_args: None,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    code = run_all.main()

    # Assert
    assert code == 0
