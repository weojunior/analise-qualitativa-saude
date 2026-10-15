"""Testes do run_chd.py: Rscripts, referência R ausente e CHD sem divisão."""

from __future__ import annotations

import importlib
import json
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
    # Arrange: 6 UCEs iguais, que nenhum corte separa
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(6)]
    (tmp_path / "dtm.csv").write_text(
        "uce_id;comida;enjoo\n" + "".join(f"{u};1;1\n" for u in uce_ids),
        encoding="utf-8")
    (tmp_path / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in uce_ids),
        encoding="utf-8")
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", ["run_chd.py", "--prepared", str(tmp_path)])

    # Act
    code = run_chd.main()

    # Assert
    csv_path = tmp_path / "chd" / "characteristic_terms.csv"
    assert code == 0
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "classe;forma;qui2;sinal;n_classe;n_total",
    ]



def test_main_copies_undivided_class_warning_to_comparison(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: 6 UCEs iguais, que a CHD não consegue dividir
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(6)]
    (tmp_path / "dtm.csv").write_text(
        "uce_id;comida;enjoo\n" + "".join(f"{u};1;1\n" for u in uce_ids),
        encoding="utf-8")
    (tmp_path / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in uce_ids),
        encoding="utf-8")
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", ["run_chd.py", "--prepared", str(tmp_path)])

    # Act
    run_chd.main()

    # Assert
    cmp = json.loads(
        (tmp_path / "chd" / "comparison.json").read_text(encoding="utf-8"))
    assert any(w.startswith("Uma classe de 6 UCEs não foi dividida")
               for w in cmp["warnings"])

#: UCEs do estudo mínimo, rodado com alvo de 1 classe.
UCE_IDS = [f"ALI01__uce{i:04d}" for i in range(6)]


def _write_prepared(prepared: Path) -> None:
    """Grava o dtm.csv e o uce_meta.csv de 6 UCEs da mesma UCI."""
    (prepared / "dtm.csv").write_text(
        "uce_id;comida;enjoo\n"
        + "".join(f"{u};1;{i % 2}\n" for i, u in enumerate(UCE_IDS)),
        encoding="utf-8")
    (prepared / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in UCE_IDS),
        encoding="utf-8")


def _fake_r_two_classes(
    rscripts_dir: Path, dtm_path: Path, n_classes: int, out_dir: Path,
) -> dict[str, str]:
    """Imita o CHD.R, que divide o corpus em 2 classes mesmo com alvo 1."""
    return {u: "1" if i < 3 else "2" for i, u in enumerate(UCE_IDS)}


def _run_main(
    monkeypatch: pytest.MonkeyPatch, prepared: Path, *extra: str,
) -> dict:
    """Roda o main do run_chd com o R imitado e devolve o comparison.json."""
    _write_prepared(prepared)
    monkeypatch.setattr(run_chd, "run_r_reference", _fake_r_two_classes)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(prepared), *extra,
    ])
    run_chd.main()
    return json.loads(
        (prepared / "chd" / "comparison.json").read_text(encoding="utf-8"))


def test_main_with_one_class_target_skips_r_reference(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _run_main(monkeypatch, tmp_path, "--n-classes", "1")

    # Assert
    assert cmp["r_reference"] is None


def test_main_with_one_class_target_warns_r_reference_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _run_main(monkeypatch, tmp_path, "--n-classes", "1")

    # Assert
    assert any(w.startswith("Referência R pulada") for w in cmp["warnings"])


def _fake_r_with_unclassified(
    rscripts_dir: Path, dtm_path: Path, n_classes: int, out_dir: Path,
) -> dict[str, str]:
    """Imita o CHD.R com uma UCE na classe 0 e outra ausente da saída."""
    return {u: c for u, c in zip(UCE_IDS[:5], ["0", "1", "2", "1", "2"])}


def test_main_compares_r_class_zero_and_skips_missing_uce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: o Rand ajustado do run_chd vem do scikit-learn
    pytest.importorskip("sklearn")
    _write_prepared(tmp_path)
    monkeypatch.setattr(run_chd, "run_r_reference", _fake_r_with_unclassified)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(tmp_path), "--n-classes", "2",
    ])

    # Act
    run_chd.main()

    # Assert
    cmp = json.loads(
        (tmp_path / "chd" / "comparison.json").read_text(encoding="utf-8"))
    assert cmp["r_reference"]["n_compared"] == 5
    assert cmp["r_reference"]["n_classes"] == 2


def test_r_reference_skip_reason_with_one_class_returns_reason() -> None:
    # Act
    reason = run_chd.r_reference_skip_reason(1)

    # Assert
    assert reason is not None
    assert "pelo menos 2" in reason


def test_r_reference_skip_reason_with_two_classes_returns_none() -> None:
    # Act
    reason = run_chd.r_reference_skip_reason(2)

    # Assert
    assert reason is None


def _reject_constant(name: str) -> None:
    """Recusa NaN e Infinity, que não fazem parte do JSON."""
    raise ValueError(f"{name} não é JSON válido")


def test_main_with_one_class_skips_stability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _run_main(monkeypatch, tmp_path, "--n-classes", "1", "--stability")

    # Assert
    assert cmp["stability"] is None


def test_main_with_one_class_warns_stability_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _run_main(monkeypatch, tmp_path, "--n-classes", "1", "--stability")

    # Assert
    assert any(w.startswith("Estabilidade pulada") for w in cmp["warnings"])


def test_main_with_one_class_and_stability_writes_strict_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_main(monkeypatch, tmp_path, "--n-classes", "1", "--stability")

    # Assert
    text = (tmp_path / "chd" / "comparison.json").read_text(encoding="utf-8")
    json.loads(text, parse_constant=_reject_constant)


def test_stability_skip_reason_with_one_class_returns_reason() -> None:
    # Act
    reason = run_chd.stability_skip_reason(1)

    # Assert
    assert reason is not None
    assert "pelo menos 2" in reason


def test_stability_skip_reason_with_two_classes_returns_none() -> None:
    # Act
    reason = run_chd.stability_skip_reason(2)

    # Assert
    assert reason is None
