"""Testes do run_afc_spec.py: especificidades sem forma específica e AFC pulada.

A AFC é pulada quando a CHD fica com uma classe.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_afc_spec

FORMS = ["comida", "enjoo", "sonda"]
DTM_ROWS = [[1, 0, 1], [1, 1, 0], [0, 1, 1], [1, 1, 1]]
TEMAS = ["alimentacao", "alimentacao", "sintomas", "sintomas"]
#: Saída do pacote ca do R para a tabela de uma classe: um eixo nulo, % NA.
R_EIG_ONE_CLASS = "eixo;autovalor;inercia_pct\n1;0;NA\n"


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


def _fake_run_r_ca_one_class(
    script: str, *script_args: str,
) -> subprocess.CompletedProcess:
    """Imita o R: grava o eixo nulo do ca e não roda o textometry."""
    if script == "afc_reference.R":
        Path(script_args[1]).write_text(R_EIG_ONE_CLASS, encoding="utf-8")
        return subprocess.CompletedProcess([script], 0, "AFC_REFERENCE_OK", "")
    return subprocess.CompletedProcess([script], 127, "", "")


def _write_prepared(prepared: Path, classes: list[int]) -> None:
    """Grava o dtm.csv e o chd/chd_classes.csv de um estudo mínimo."""
    uce_ids = [f"G{i:02d}__uce0000" for i in range(len(DTM_ROWS))]
    lines = [";".join(["uce_id", *FORMS])]
    lines += [";".join([u, *map(str, row)]) for u, row in zip(uce_ids, DTM_ROWS)]
    (prepared / "dtm.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    chd = prepared / "chd"
    chd.mkdir()
    meta = ["uce_id;uci_id;tema;n_tokens;n_active;classe_py;classe_r"]
    meta += [f"{u};{u[:3]};{t};10;5;{c};{c}"
             for u, t, c in zip(uce_ids, TEMAS, classes)]
    (chd / "chd_classes.csv").write_text("\n".join(meta) + "\n", encoding="utf-8")


@pytest.fixture
def one_class_prepared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> Path:
    """Estudo com todas as UCEs na classe 1 e o R imitado."""
    _write_prepared(tmp_path, classes=[1, 1, 1, 1])
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_one_class)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    return tmp_path


def test_main_with_one_class_writes_specificities(one_class_prepared: Path) -> None:
    # Act
    code = run_afc_spec.main()

    # Assert
    assert code == 0
    assert (one_class_prepared / "afc_spec" / "specificities_tema.csv").exists()


def test_main_with_one_class_records_skipped_afc(one_class_prepared: Path) -> None:
    # Act
    run_afc_spec.main()

    # Assert
    out_dir = one_class_prepared / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert cmp["afc"]["pulada"] is True
    assert "1 classe" in cmp["afc"]["motivo"]
    assert not (out_dir / "afc_inertia.csv").exists()


@pytest.mark.parametrize(
    "classes", [[1, 1, 1, 1], [2, 2, 2, 2]], ids=["classe_1", "classe_2"],
)
def test_afc_skip_reason_with_one_class_returns_reason(classes: list[int]) -> None:
    # Act
    reason = run_afc_spec.afc_skip_reason(np.array(classes))

    # Assert
    assert reason is not None
    assert "pelo menos 2" in reason


def test_afc_skip_reason_with_two_classes_returns_none() -> None:
    # Act
    reason = run_afc_spec.afc_skip_reason(np.array([1, 1, 2, 2]))

    # Assert
    assert reason is None


#: Saída do pacote ca do R para uma tabela de três colunas: dois eixos.
R_EIG_TWO_AXES = "eixo;autovalor;inercia_pct\n1;0.2;60\n2;0.1333;40\n"
#: Arquivos que a AFC das classes grava em afc_spec/.
CLASS_AFC_FILES = {
    "_afc_table.csv", "afc_coords_forms.csv", "afc_coords_classes.csv",
    "afc_inertia.csv", "afc_inertia_r.csv", "afc_plane.png",
}


def _fake_run_r_ca_two_axes(
    script: str, *script_args: str,
) -> subprocess.CompletedProcess:
    """Imita o R: grava dois eixos do ca e não roda o textometry."""
    if script == "afc_reference.R":
        Path(script_args[1]).write_text(R_EIG_TWO_AXES, encoding="utf-8")
        return subprocess.CompletedProcess([script], 0, "AFC_REFERENCE_OK", "")
    return subprocess.CompletedProcess([script], 127, "", "")


def _do_afc_three_classes(monkeypatch: pytest.MonkeyPatch, out_dir: Path) -> dict:
    """Roda o do_afc sobre o estudo mínimo com três classes e o R imitado."""
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    dtm = np.array(DTM_ROWS, dtype=np.int8)
    return run_afc_spec.do_afc(dtm, FORMS, np.array([1, 2, 3, 3]), 3, out_dir)


def test_do_afc_with_three_classes_writes_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _do_afc_three_classes(monkeypatch, tmp_path)

    # Assert
    assert {p.name for p in tmp_path.iterdir()} == CLASS_AFC_FILES


def test_do_afc_with_r_reference_merges_r_inertia(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    afc_cmp = _do_afc_three_classes(monkeypatch, tmp_path)

    # Assert
    inertia = pd.read_csv(tmp_path / "afc_inertia.csv", sep=";")
    assert list(inertia.columns) == [
        "eixo", "autovalor_py", "inercia_pct_py", "autovalor_r", "inercia_pct_r",
    ]
    assert afc_cmp["inertia_pct_r"] == [60.0, 40.0]
