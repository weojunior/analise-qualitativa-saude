# Requisitos: RNF-05
"""Testes do orquestrador (run_all.py): código de saída e checagem do ambiente."""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import run_all
from labiialex_pipeline import doctor, preflight
from labiialex_pipeline.doctor import Check, Level
from labiialex_pipeline.preflight import ParityResult, ParityStatus

VERSIONS = {"R": "4.4.3", "ca": "0.71.1", "textometry": "0.1.7"}
CHECKED_RECORD = {"checagem": "feita", "marca": "registro do teste"}


def _fake_run_step(
    failing: str | None, calls: list[str] | None = None,
) -> Callable[[str, str, list[str], Path], bool]:
    """Devolve um run_step que só falha na etapa ``failing``."""

    def fake(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        if calls is not None:
            calls.append(name)
        return name != failing

    return fake


@pytest.fixture
def out_dir(tmp_path: Path) -> Path:
    return tmp_path / "out"


@pytest.fixture
def run_all_args(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, out_dir: Path,
) -> list[str]:
    argv = [
        "run_all.py", "--corpus", str(tmp_path / "corpus"), "--out", str(out_dir),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    return argv


@pytest.fixture
def preflight_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        run_all, "run_preflight", lambda *args: (True, dict(CHECKED_RECORD)),
    )


@pytest.mark.parametrize("failing", ["chd", "labbe", "relatorio"])
def test_main_with_failed_step_returns_1(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    failing: str,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(failing))

    # Act
    code = run_all.main()

    # Assert
    assert code == 1


def test_main_with_all_steps_ok_returns_0(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    code = run_all.main()

    # Assert
    assert code == 0


# ------------------------------------------------------- checagem no main()


def test_main_with_blocked_check_runs_no_step(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], out_dir: Path,
) -> None:
    """RNF-05 Com a checagem bloqueada nenhuma etapa roda."""
    # Arrange
    calls: list[str] = []
    monkeypatch.setattr(run_all, "run_preflight", lambda *args: (False, {}))
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None, calls))

    # Act
    code = run_all.main()

    # Assert
    assert code == 1
    assert calls == []
    assert not out_dir.exists()


def test_main_writes_check_record_before_steps(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    """RNF-05 O registro da checagem é gravado antes das etapas."""
    # Arrange
    record_path = out_dir / preflight.RECORD_NAME
    seen: list[bool] = []

    def step(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        seen.append(record_path.is_file())
        return True

    monkeypatch.setattr(run_all, "run_step", step)

    # Act
    run_all.main()

    # Assert
    assert seen and all(seen)
    assert json.loads(record_path.read_text(encoding="utf-8")) == CHECKED_RECORD


def test_main_without_check_records_skip(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], out_dir: Path,
) -> None:
    # Arrange
    def fail(*args: object) -> None:
        raise AssertionError("--sem-checagem não roda a checagem")

    monkeypatch.setattr(sys, "argv", [*run_all_args, "--sem-checagem"])
    monkeypatch.setattr(run_all, "run_preflight", fail)
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    code = run_all.main()

    # Assert
    record = json.loads((out_dir / preflight.RECORD_NAME).read_text(encoding="utf-8"))
    assert code == 0
    assert record["checagem"] == "pulada"


# ----------------------------------------------------------- run_preflight()


def _run_preflight(
    monkeypatch: pytest.MonkeyPatch, checks: list[Check], status: ParityStatus,
) -> tuple[bool, dict[str, Any]]:
    problems = ()
    if status is not ParityStatus.OK:
        problems = ("spec_uci_r.csv: coluna score",)
    result = ParityResult(status, dict(VERSIONS), problems)
    monkeypatch.setattr(doctor, "run_checks", lambda **kwargs: checks)
    monkeypatch.setattr(preflight, "run_parity", lambda work_dir: result)
    return run_all.run_preflight("meu corpus", "saida", doctor, preflight)


def test_run_preflight_all_ok_goes_on_and_records(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    checks = [Check("Python", Level.OK, "Python 3.12.13")]

    # Act
    ok, record = _run_preflight(monkeypatch, checks, ParityStatus.OK)

    # Assert
    assert ok is True
    assert record["checagem"] == "feita"
    assert record["paridade_r"]["resultado"] == "OK"
    assert record["versoes"]["R"] == "4.4.3"
    assert "Paridade com o R local: OK" in capsys.readouterr().out


def test_run_preflight_failure_outside_r_stops(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-05 Falha da checagem fora do R interrompe a rodada."""
    # Arrange
    checks = [Check(doctor.GROUP_PACKAGES, Level.FAIL, "scikit-learn não instalado.")]

    # Act
    ok, record = _run_preflight(monkeypatch, checks, ParityStatus.OK)

    # Assert
    out = capsys.readouterr().out
    assert ok is False
    assert "[FALHA] scikit-learn não instalado." in out
    assert "Nenhuma etapa rodou" in out
    assert "run_doctor.py --corpus 'meu corpus' --out saida" in out


def test_run_preflight_without_r_goes_on_with_warning(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    checks = doctor.check_r(doctor.RFacts(None, None, None))

    # Act
    ok, record = _run_preflight(monkeypatch, checks, ParityStatus.UNAVAILABLE)

    # Assert
    assert ok is True
    assert record["paridade_r"]["resultado"] == "NÃO CONFERIDA"
    assert "segue só em Python" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("status", "hint"),
    [
        (ParityStatus.DIVERGENT, "tests/fixtures/synth/README.md"),
        (ParityStatus.ERROR, "run_doctor.py --paridade"),
    ],
)
def test_run_preflight_r_problem_stops(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    status: ParityStatus, hint: str,
) -> None:
    """RNF-05 Problema na paridade com o R interrompe a rodada."""
    # Arrange
    checks = [Check("Python", Level.OK, "Python 3.12.13")]

    # Act
    ok, record = _run_preflight(monkeypatch, checks, status)

    # Assert
    out = capsys.readouterr().out
    assert ok is False
    assert "spec_uci_r.csv: coluna score" in out
    assert "Nenhuma etapa rodou" in out
    assert hint in out


def test_run_preflight_unfinished_diagnosis_stops(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-05 Diagnóstico inacabado interrompe a rodada."""
    # Arrange
    def broken(**kwargs: object) -> list[Check]:
        raise PermissionError("sem permissão para ler a pasta")

    monkeypatch.setattr(doctor, "run_checks", broken)

    # Act
    ok, record = run_all.run_preflight("corpus", "saida", doctor, preflight)

    # Assert
    assert ok is False
    assert "O diagnóstico não terminou" in capsys.readouterr().out


def _capture_chd_args(calls: dict[str, list[str]]) -> Callable[..., bool]:
    """Devolve um run_step que guarda os argumentos de cada etapa."""

    def fake(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        calls[name] = script_args
        return True

    return fake


@pytest.mark.parametrize(
    ("extra", "expected"),
    [([], "k"), (["--selecao", "iramuteq"], "iramuteq")],
    ids=["padrao_k", "iramuteq"],
)
def test_main_passes_selection_to_chd(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    preflight_ok: None, extra: list[str], expected: str,
) -> None:
    # Arrange
    calls: dict[str, list[str]] = {}
    monkeypatch.setattr(sys, "argv", [*run_all_args, *extra])
    monkeypatch.setattr(run_all, "run_step", _capture_chd_args(calls))

    # Act
    run_all.main()

    # Assert
    chd_args = calls["chd"]
    assert chd_args[chd_args.index("--selecao") + 1] == expected
