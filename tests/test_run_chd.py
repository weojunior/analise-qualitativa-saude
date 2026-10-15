"""Testes do run_chd.py: Rscripts, referência R ausente e CHD sem divisão."""

from __future__ import annotations

import importlib
import sys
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


def test_main_with_single_class_writes_characteristic_terms_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: 6 UCEs que a CHD não divide com o tamanho mínimo pedido
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(6)]
    (tmp_path / "dtm.csv").write_text(
        "uce_id;comida;enjoo\n"
        + "".join(f"{u};1;{i % 2}\n" for i, u in enumerate(uce_ids)),
        encoding="utf-8")
    (tmp_path / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in uce_ids),
        encoding="utf-8")
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(tmp_path), "--min-class-size", "1000",
    ])

    # Act
    code = run_chd.main()

    # Assert
    csv_path = tmp_path / "chd" / "characteristic_terms.csv"
    assert code == 0
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "classe;forma;qui2;sinal;n_classe;n_total",
    ]
