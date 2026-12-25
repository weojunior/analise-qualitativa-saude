# Requisitos: RN-04, RN-05, RNF-08
"""Testes do run_afc_spec.py: especificidades, AFC das classes e AFC por variável.

A AFC das classes é pulada quando a CHD fica com uma classe. A AFC por
variável roda sempre e pula a variável com menos de 3 modalidades.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_afc_spec
from labiialex_pipeline import figuras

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


def _completar_pasta(prepared: Path) -> None:
    """Grava o que falta para o chd_classes.csv ser da preparação da pasta.

    O uce_meta.csv sai do chd_classes.csv, sem as colunas da classe, e o
    comparison.json traz o número de formas do dtm.csv.

    Args:
        prepared: pasta com o ``dtm.csv`` e o ``chd/chd_classes.csv``.
    """
    meta = pd.read_csv(prepared / "chd" / "chd_classes.csv", sep=";", dtype=str,
                       keep_default_na=False)
    meta.drop(columns=["classe_py", "classe_r"]).to_csv(
        prepared / "uce_meta.csv", sep=";", index=False, encoding="utf-8")
    header = (prepared / "dtm.csv").read_text(encoding="utf-8").splitlines()[0]
    (prepared / "chd" / "comparison.json").write_text(
        json.dumps({"n_forms": header.count(";")}), encoding="utf-8")
    (prepared / "prepared.json").write_text("{}", encoding="utf-8")


def _write_prepared(
    prepared: Path,
    classes: list[int],
    forms: list[str] = FORMS,
    rows: list[list[int]] = DTM_ROWS,
    temas: list[str] = TEMAS,
) -> None:
    """Grava o dtm.csv e o chd/chd_classes.csv de um estudo mínimo."""
    uce_ids = [f"G{i:02d}__uce0000" for i in range(len(rows))]
    lines = [";".join(["uce_id", *forms])]
    lines += [";".join([u, *map(str, row)]) for u, row in zip(uce_ids, rows)]
    (prepared / "dtm.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    chd = prepared / "chd"
    chd.mkdir(exist_ok=True)
    meta = ["uce_id;uci_id;tema;n_tokens;n_active;classe_py;classe_r"]
    meta += [f"{u};{u[:3]};{t};10;5;{c};{c}"
             for u, t, c in zip(uce_ids, temas, classes)]
    (chd / "chd_classes.csv").write_text("\n".join(meta) + "\n", encoding="utf-8")
    _completar_pasta(prepared)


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


def test_afc_skip_reason_ignores_unclassified_uces() -> None:
    # Arrange: uma classe e duas UCEs sem classe (classe 0 da CHD)
    classes = np.array([1, 1, 1, 0, 0])

    # Act
    reason = run_afc_spec.afc_skip_reason(classes)

    # Assert
    assert reason is not None
    assert "1 classe" in reason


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


#: Estudo mínimo com a variável tema em três modalidades.
VAR_FORMS = ["comida", "enjoo", "sonda", "familia"]
VAR_DTM_ROWS = [
    [1, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0],
    [0, 1, 1, 0], [0, 0, 0, 1], [1, 0, 0, 1],
]
VAR_TEMAS = ["alimentacao", "alimentacao", "sintomas", "sintomas",
             "familia", "familia"]
FULL_PLANE_WARNING = "o plano explica 100% por construção (3 modalidades)"
#: Arquivos que a AFC por variável grava em afc_spec/ para a variável tema.
VAR_AFC_FILES = {
    "_afc_var_tema_table.csv", "afc_var_tema_coords_forms.csv",
    "afc_var_tema_coords_modalidades.csv", "afc_var_tema_inertia.csv",
    "afc_var_tema_inertia_r.csv", "afc_var_tema_plane.png",
}


def test_afc_var_skip_reason_with_two_modalities_returns_reason() -> None:
    # Act
    reason = run_afc_spec.afc_var_skip_reason(["A", "A", "B", "B"])

    # Assert
    assert reason is not None
    assert "pelo menos 3" in reason


def test_afc_var_skip_reason_with_three_modalities_returns_none() -> None:
    # Act
    reason = run_afc_spec.afc_var_skip_reason(VAR_TEMAS)

    # Assert
    assert reason is None


@pytest.mark.parametrize(
    ("n_modalities", "expected"), [(3, FULL_PLANE_WARNING), (4, None)],
    ids=["tres_modalidades", "quatro_modalidades"],
)
def test_afc_var_warning_flags_only_three_modalities(
    n_modalities: int, expected: str | None,
) -> None:
    # Act
    warning = run_afc_spec.afc_var_warning(n_modalities)

    # Assert
    assert warning == expected


def _do_afc_by_variable(
    monkeypatch: pytest.MonkeyPatch, out_dir: Path, meta: pd.DataFrame,
) -> dict:
    """Roda o do_afc_by_variable sobre o estudo de três modalidades."""
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    dtm = np.array(VAR_DTM_ROWS, dtype=np.int8)
    return run_afc_spec.do_afc_by_variable(
        dtm, VAR_FORMS, meta, list(meta.columns), out_dir)


def test_do_afc_by_variable_with_three_modalities_writes_outputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _do_afc_by_variable(monkeypatch, tmp_path, pd.DataFrame({"tema": VAR_TEMAS}))

    # Assert
    assert {p.name for p in tmp_path.iterdir()} == VAR_AFC_FILES


def test_do_afc_by_variable_writes_modality_coordinates(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _do_afc_by_variable(monkeypatch, tmp_path, pd.DataFrame({"tema": VAR_TEMAS}))

    # Assert
    coords = pd.read_csv(tmp_path / "afc_var_tema_coords_modalidades.csv",
                         sep=";", index_col=0)
    assert sorted(coords.index) == ["alimentacao", "familia", "sintomas"]


def test_do_afc_by_variable_compares_inertia_with_r(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _do_afc_by_variable(
        monkeypatch, tmp_path, pd.DataFrame({"tema": VAR_TEMAS}))

    # Assert
    assert cmp["tema"]["inertia_pct_r"] == [60.0, 40.0]


def test_do_afc_by_variable_with_three_modalities_records_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    cmp = _do_afc_by_variable(
        monkeypatch, tmp_path, pd.DataFrame({"tema": VAR_TEMAS}))

    # Assert
    assert cmp["tema"]["aviso"] == FULL_PLANE_WARNING


def test_do_afc_by_variable_with_two_modalities_records_skip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    meta = pd.DataFrame({"lote": ["A", "A", "A", "B", "B", "B"]})

    # Act
    cmp = _do_afc_by_variable(monkeypatch, tmp_path, meta)

    # Assert
    assert cmp["lote"]["pulada"] is True
    assert "2 modalidades" in cmp["lote"]["motivo"]


def test_do_afc_by_variable_with_two_modalities_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    meta = pd.DataFrame({"lote": ["A", "A", "A", "B", "B", "B"]})

    # Act
    _do_afc_by_variable(monkeypatch, tmp_path, meta)

    # Assert
    assert list(tmp_path.iterdir()) == []


@pytest.fixture
def one_class_three_modalities(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> Path:
    """Estudo de uma classe na CHD, tema com três modalidades e o R imitado."""
    _write_prepared(tmp_path, classes=[1] * len(VAR_DTM_ROWS), forms=VAR_FORMS,
                    rows=VAR_DTM_ROWS, temas=VAR_TEMAS)
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    return tmp_path


def test_main_with_one_class_runs_afc_by_variable(
    one_class_three_modalities: Path,
) -> None:
    # Act
    run_afc_spec.main()

    # Assert
    out_dir = one_class_three_modalities / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert "inertia_pct_py" in cmp["afc_por_variavel"]["tema"]


def test_main_with_three_modalities_prints_full_plane_warning(
    one_class_three_modalities: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    run_afc_spec.main()

    # Assert
    assert FULL_PLANE_WARNING in capsys.readouterr().out


@pytest.fixture
def three_classes_prepared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> Path:
    """Estudo de três classes na CHD com o R imitado."""
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    return tmp_path


def test_main_with_r_reference_prints_single_percent_sign(
    three_classes_prepared: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    run_afc_spec.main()

    # Assert
    out = capsys.readouterr().out
    assert "Inércia % Python:" in out
    assert "Inércia % R(ca):" in out
    assert "%%" not in out


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [("--n-classes", "-1"), ("--n-classes", "abc")],
)
def test_main_with_invalid_number_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RNF-08 número fora do intervalo para no argparse, com código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_afc_spec.py", "--prepared", str(tmp_path / "nao_existe"), opcao, valor,
    ])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_afc_spec.main()

    # Assert
    err = capsys.readouterr().err
    assert stop.value.code == 2
    assert opcao in err
    assert "Traceback" not in err


#: Estudo em que a variável tema falta em parte das UCEs (documento sem a
#: variável no metadata.csv ou planilha sem a coluna): o CSV da CHD traz o
#: campo vazio, e uma UCE traz só espaço.
MISSING_FORMS = ["comida", "enjoo", "sonda", "familia"]
MISSING_DTM_ROWS = [
    [1, 0, 1, 0], [1, 0, 0, 0], [0, 1, 0, 0], [0, 1, 1, 0],
    [0, 0, 0, 1], [1, 0, 0, 1], [1, 1, 1, 1], [0, 0, 1, 1],
]
MISSING_TEMAS = ["alimentacao", "alimentacao", "sintomas", "sintomas",
                 "familia", "familia", "", " "]
#: UCEs com valor em tema, na ordem das linhas do estudo acima.
WITH_VALUE_ROWS = 6


def _fake_run_r_recording(calls: list[str]):
    """Imita o R como o ``_fake_run_r_ca_two_axes`` e anota os scripts chamados."""
    def fake(script: str, *script_args: str) -> subprocess.CompletedProcess:
        calls.append(script)
        return _fake_run_r_ca_two_axes(script, *script_args)
    return fake


@pytest.fixture
def missing_value_prepared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> Path:
    """Estudo de uma classe com tema vazio em duas das oito UCEs, R imitado."""
    _write_prepared(tmp_path, classes=[1] * len(MISSING_DTM_ROWS),
                    forms=MISSING_FORMS, rows=MISSING_DTM_ROWS,
                    temas=MISSING_TEMAS)
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    return tmp_path


def test_main_with_variable_missing_in_some_uces_finishes(
    missing_value_prepared: Path,
) -> None:
    """RN-05 variável que falta em parte das UCEs não derruba a etapa."""
    # Act
    code = run_afc_spec.main()

    # Assert
    assert code == 0


@pytest.mark.parametrize(
    "missing", ["", "   ", None, float("nan")],
    ids=["vazio", "so_espaco", "none", "nan"],
)
def test_uces_com_valor_treats_empty_and_nan_as_missing(missing: object) -> None:
    """RN-05 vazio, só espaço e NaN contam como UCE sem valor."""
    # Arrange
    column = pd.Series(["A", missing, "B"], dtype=object)

    # Act
    mask, labels = run_afc_spec.uces_com_valor(column)

    # Assert
    assert mask.tolist() == [True, False, True]
    assert labels == ["A", "B"]


def test_uces_com_valor_keeps_value_with_spaces_unchanged() -> None:
    """RN-05 valor com espaço em volta conta como valor, sem ser aparado."""
    # Act
    mask, labels = run_afc_spec.uces_com_valor(pd.Series([" A ", "B"]))

    # Assert
    assert mask.tolist() == [True, True]
    assert labels == [" A ", "B"]


def test_do_specificities_with_missing_value_counts_only_uces_with_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 a tabela forma x parte das especificidades usa só UCE com valor."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)
    dtm = np.array(MISSING_DTM_ROWS, dtype=np.int8)
    meta = pd.DataFrame({"tema": MISSING_TEMAS})

    # Act
    run_afc_spec.do_specificities(dtm, MISSING_FORMS, meta, ["tema"], tmp_path)

    # Assert
    table = pd.read_csv(tmp_path / "_spec_table_tema.csv", sep=";", index_col=0)
    expected, _ = run_afc_spec.build_form_part_table(
        dtm[:WITH_VALUE_ROWS].astype(float), MISSING_TEMAS[:WITH_VALUE_ROWS],
        MISSING_FORMS)
    assert list(table.columns) == ["alimentacao", "familia", "sintomas"]
    assert table.to_numpy().tolist() == expected.tolist()


def test_do_afc_by_variable_with_missing_value_uses_only_uces_with_value(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 a AFC por variável usa só as UCEs com valor na variável."""
    # Arrange
    dtm = np.array(MISSING_DTM_ROWS, dtype=np.int8)
    meta = pd.DataFrame({"tema": MISSING_TEMAS})
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)

    # Act
    cmp = run_afc_spec.do_afc_by_variable(
        dtm, MISSING_FORMS, meta, ["tema"], tmp_path)

    # Assert
    table = pd.read_csv(tmp_path / "_afc_var_tema_table.csv", sep=";", index_col=0)
    expected, _ = run_afc_spec.build_form_part_table(
        dtm[:WITH_VALUE_ROWS].astype(float), MISSING_TEMAS[:WITH_VALUE_ROWS],
        MISSING_FORMS)
    assert list(table.columns) == ["alimentacao", "familia", "sintomas"]
    assert table.to_numpy().tolist() == expected.tolist()
    assert cmp["tema"]["n_modalidades"] == 3


def test_main_with_missing_value_records_excluded_count(
    missing_value_prepared: Path,
) -> None:
    """RN-05 o JSON registra as UCEs sem valor de cada variável."""
    # Act
    run_afc_spec.main()

    # Assert
    out_dir = missing_value_prepared / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert cmp["uces_sem_valor"] == {"tema": 2}


def test_main_with_missing_value_prints_excluded_count(
    missing_value_prepared: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 o console avisa quantas UCEs sem valor ficaram fora."""
    # Act
    run_afc_spec.main()

    # Assert
    assert ">>> AVISO: 2 de 8 UCEs sem valor em tema" in capsys.readouterr().out


def test_main_without_missing_value_records_zero_and_prints_nothing(
    one_class_three_modalities: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 sem UCE sem valor, o JSON registra 0 e o console não avisa."""
    # Act
    run_afc_spec.main()

    # Assert
    out_dir = one_class_three_modalities / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert cmp["uces_sem_valor"] == {"tema": 0}
    assert "sem valor" not in capsys.readouterr().out


@pytest.fixture
def all_missing_prepared(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> list[str]:
    """Estudo com tema vazio em todas as UCEs, com as chamadas ao R anotadas."""
    _write_prepared(tmp_path, classes=[1, 1, 1, 1], temas=["", "", " ", ""])
    calls: list[str] = []
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_recording(calls))
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    return calls


def test_main_with_variable_all_missing_skips_with_reason(
    all_missing_prepared: list[str], tmp_path: Path,
) -> None:
    """RN-05 variável sem nenhuma UCE com valor é pulada com motivo."""
    # Act
    code = run_afc_spec.main()

    # Assert
    out_dir = tmp_path / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert code == 0
    assert cmp["uces_sem_valor"] == {"tema": 4}
    for analysis in ("specificities", "afc_por_variavel"):
        assert cmp[analysis]["tema"]["pulada"] is True
        assert "nenhuma UCE tem valor" in cmp[analysis]["tema"]["motivo"]


def test_main_with_variable_all_missing_does_not_call_r(
    all_missing_prepared: list[str], tmp_path: Path,
) -> None:
    """RN-05 variável sem nenhuma UCE com valor não chama o R nem grava CSV."""
    # Act
    run_afc_spec.main()

    # Assert
    assert all_missing_prepared == []
    assert not list((tmp_path / "afc_spec").glob("*tema*"))


#: Textos que o read_csv do pandas lê como NA por padrão, como o run_chd.py lê
#: o uce_meta.csv e o run_afc_spec.py lê o chd_classes.csv.
PANDAS_NA_LITERALS = ["NA", "N/A", "null", "None", "nan", "NULL", "n/a", "#N/A"]


@pytest.mark.parametrize("literal", PANDAS_NA_LITERALS)
def test_main_with_pandas_na_literal_counts_as_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, literal: str,
) -> None:
    """RN-05 modalidade escrita como NA do pandas ("NA", "null") é sem valor."""
    # Arrange: o literal chega ao chd_classes.csv como texto
    _write_prepared(tmp_path, classes=[1, 1, 1, 1],
                    temas=["alimentacao", "sintomas", "familia", literal])
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])

    # Act
    run_afc_spec.main()

    # Assert
    out_dir = tmp_path / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    coords = pd.read_csv(out_dir / "afc_var_tema_coords_modalidades.csv",
                         sep=";", index_col=0, keep_default_na=False)
    assert cmp["uces_sem_valor"] == {"tema": 1}
    assert sorted(coords.index) == ["alimentacao", "familia", "sintomas"]


def test_spec_skip_reason_with_one_modality_returns_reason() -> None:
    """RN-05 com uma modalidade só, as especificidades não rodam."""
    # Act
    reason = run_afc_spec.spec_skip_reason(["A", "A"])

    # Assert
    assert reason is not None
    assert "1 modalidade" in reason
    assert "pelo menos 2" in reason


def test_spec_skip_reason_with_two_modalities_returns_none() -> None:
    """RN-05 com duas modalidades, as especificidades rodam."""
    # Act
    reason = run_afc_spec.spec_skip_reason(["A", "B"])

    # Assert
    assert reason is None


def test_do_specificities_with_one_modality_left_records_skip(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 variável com uma modalidade depois da exclusão fica pulada com motivo."""
    # Arrange
    calls: list[str] = []
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_recording(calls))
    dtm = np.array(DTM_ROWS, dtype=np.int8)
    meta = pd.DataFrame({"lote": ["A", "A", "", " "]})

    # Act
    cmp = run_afc_spec.do_specificities(dtm, FORMS, meta, ["lote"], tmp_path)

    # Assert
    assert cmp["lote"]["pulada"] is True
    assert "1 modalidade" in cmp["lote"]["motivo"]
    assert calls == []
    assert list(tmp_path.iterdir()) == []


def _run_main_with_temas(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, temas: list[str],
) -> str:
    """Roda o main() de uma classe com o tema dado e devolve o console."""
    _write_prepared(tmp_path, classes=[1] * len(temas), temas=temas)
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    run_afc_spec.main()
    return (tmp_path / "afc_spec" / "afc_spec_comparison.json").read_text(
        encoding="utf-8")


def test_main_with_one_modality_left_does_not_claim_specificities(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 o console não diz que a variável fica nas especificidades puladas."""
    # Act
    _run_main_with_temas(monkeypatch, tmp_path, ["A", "A", "", ""])

    # Assert
    out = capsys.readouterr().out
    assert (">>> Especificidades puladas em tema: a variável tem 1 modalidade, "
            "e as especificidades precisam de pelo menos 2.") in out
    assert (">>> AFC por variável pulada em tema: a variável tem 1 modalidade, "
            "e a AFC por variável precisa de pelo menos 3.\n") in out
    assert "fica só nas especificidades" not in out


def test_main_with_two_modalities_says_variable_stays_in_specificities(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-04 com 2 modalidades, a AFC pulada remete às especificidades."""
    # Act
    _run_main_with_temas(monkeypatch, tmp_path, TEMAS)

    # Assert
    assert ("pulada em tema: a variável tem 2 modalidades, e a AFC por variável "
            "precisa de pelo menos 3. A variável fica só nas especificidades."
            ) in capsys.readouterr().out


def test_main_with_variable_all_missing_prints_skip_lines(
    all_missing_prepared: list[str], capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 variável toda ausente: uma linha por análise, sem citar a outra."""
    # Act
    run_afc_spec.main()

    # Assert
    out = capsys.readouterr().out
    assert ">>> AVISO: 4 de 4 UCEs sem valor em tema" in out
    assert (">>> Especificidades puladas em tema: "
            "nenhuma UCE tem valor na variável.\n") in out
    assert (">>> AFC por variável pulada em tema: "
            "nenhuma UCE tem valor na variável.\n") in out


#: Estudo com uma forma ("isolada") que só ocorre nas UCEs sem valor.
ISOLATED_FORMS = [*MISSING_FORMS, "isolada"]
ISOLATED_DTM_ROWS = [[*row, 0] for row in MISSING_DTM_ROWS[:WITH_VALUE_ROWS]]
ISOLATED_DTM_ROWS += [[*row, 1] for row in MISSING_DTM_ROWS[WITH_VALUE_ROWS:]]


def test_do_specificities_with_form_only_in_excluded_uces_writes_zero_row(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 forma só de UCE sem valor: linha zerada na tabela e nenhum escore."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)
    dtm = np.array(ISOLATED_DTM_ROWS, dtype=np.int8)
    meta = pd.DataFrame({"tema": MISSING_TEMAS})

    # Act
    run_afc_spec.do_specificities(dtm, ISOLATED_FORMS, meta, ["tema"], tmp_path)

    # Assert
    table = pd.read_csv(tmp_path / "_spec_table_tema.csv", sep=";", index_col=0)
    specs = pd.read_csv(tmp_path / "specificities_tema.csv", sep=";")
    assert table.loc["isolada"].tolist() == [0, 0, 0]
    assert "isolada" not in set(specs["form"])


def test_do_afc_by_variable_with_form_only_in_excluded_uces_drops_form(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 forma só de UCE sem valor fica fora da AFC por variável."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    dtm = np.array(ISOLATED_DTM_ROWS, dtype=np.int8)
    meta = pd.DataFrame({"tema": MISSING_TEMAS})

    # Act
    run_afc_spec.do_afc_by_variable(dtm, ISOLATED_FORMS, meta, ["tema"], tmp_path)

    # Assert
    coords = pd.read_csv(tmp_path / "afc_var_tema_coords_forms.csv",
                         sep=";", index_col=0)
    table = pd.read_csv(tmp_path / "_afc_var_tema_table.csv", sep=";", index_col=0)
    assert "isolada" not in coords.index
    assert "isolada" not in table.index


#: Variável de ambiente que transforma o pulo por falta do R em falha, a mesma
#: do tests/test_r_reference.py.
REQUIRE_R_ENV = "AQS_EXIGIR_R"
#: Estudo maior para o cruzamento com o R: 3 modalidades de 10 UCEs, cada uma
#: com a sua forma marcada, 6 UCEs sem valor e uma forma só nelas.
R_MODALITIES = ["alimentacao", "familia", "sintomas"]
R_UCES_PER_MODALITY = 10
R_MISSING_UCES = 6


@pytest.fixture(scope="module")
def r_available() -> None:
    """Pula sem R, ca ou textometry, ou falha quando ``AQS_EXIGIR_R=1``."""
    from labiialex_pipeline import preflight
    reason = preflight.missing_r_reason(preflight.query_r())
    if not reason:
        return
    reason = f"R, ca ou textometry indisponível: {reason}"
    if os.environ.get(REQUIRE_R_ENV) == "1":
        pytest.fail(reason)
    pytest.skip(reason)


def _study_for_r() -> tuple[np.ndarray, list[str], pd.DataFrame]:
    """Monta o estudo do cruzamento com o R, sem sorteio."""
    forms = [f"marca_{m}" for m in R_MODALITIES] + ["comum", "rara", "isolada"]
    rows, temas = [], []
    for j, modality in enumerate(R_MODALITIES):
        for i in range(R_UCES_PER_MODALITY):
            marks = [1 if (k == j) == (i < 9) else 0 for k in range(3)]
            rows.append([*marks, 1, 1 if i % 4 == j else 0, 0])
            temas.append(modality)
    for i in range(R_MISSING_UCES):
        rows.append([1, 0, 0, 1, 0, 1])
        temas.append("" if i % 2 else "NA")
    return np.array(rows, dtype=np.int8), forms, pd.DataFrame({"tema": temas})


def test_missing_value_python_matches_r(
    r_available: None, tmp_path: Path,
) -> None:
    """RN-04 RN-05 com UCE sem valor, especificidades e AFC batem com o R."""
    # Arrange: a leitura do main() transforma "NA" em NaN
    dtm, forms, meta = _study_for_r()
    meta["tema"] = meta["tema"].replace("NA", np.nan)

    # Act
    spec_cmp = run_afc_spec.do_specificities(dtm, forms, meta, ["tema"], tmp_path)
    afc_cmp = run_afc_spec.do_afc_by_variable(dtm, forms, meta, ["tema"], tmp_path)

    # Assert
    assert spec_cmp["tema"]["n_compared"] >= 3
    assert spec_cmp["tema"]["pearson_py_vs_r"] == pytest.approx(1.0, abs=1e-3)
    assert spec_cmp["tema"]["sign_agreement"] == 1.0
    assert afc_cmp["tema"]["max_abs_diff_inertia_pct"] <= 0.01


# Saídas de rodada anterior de uma variável que passa a ser pulada.

#: Arquivos que as especificidades gravam em afc_spec/ para a variável tema,
#: com o R imitado pelo ``_fake_run_r_spec_and_ca``.
SPEC_FILES = {
    "specificities_tema.csv", "_spec_table_tema.csv", "specificities_tema_r.csv",
}
#: Saída mínima do textometry: três pares forma x parte, para o cruzamento.
R_SPEC_OUT = ("forma;parte;score\ncomida;alimentacao;2.5\nenjoo;sintomas;2.1\n"
              "familia;familia;3.0\n")
#: Tema com uma modalidade só, para a segunda rodada.
ONE_MODALITY_TEMAS = ["alimentacao"] * len(VAR_DTM_ROWS)
#: Tema com duas modalidades: as especificidades rodam e a AFC por variável não.
TWO_MODALITY_TEMAS = ["alimentacao", "alimentacao", "alimentacao",
                      "sintomas", "sintomas", "sintomas"]
#: Tema sem valor em nenhuma UCE.
ALL_MISSING_TEMAS = ["", " ", "", "", " ", ""]


def _fake_run_r_spec_and_ca(
    script: str, *script_args: str,
) -> subprocess.CompletedProcess:
    """Imita o R: grava dois eixos do ca e a saída do textometry."""
    if script == "specif_reference.R":
        Path(script_args[1]).write_text(R_SPEC_OUT, encoding="utf-8")
        return subprocess.CompletedProcess([script], 0, "SPECIF_OK", "")
    return _fake_run_r_ca_two_axes(script, *script_args)


#: O que fazer para ter as variáveis que o --variables deixou de fora.
OTHER_VARIABLES_HINT = "Para ter as outras variáveis, rode de novo sem --variables."


def _write_prepared_vars(prepared: Path, variables: dict[str, list[str]]) -> None:
    """Grava (ou regrava) o estudo de seis UCEs com as variáveis dadas."""
    uce_ids = [f"G{i:02d}__uce0000" for i in range(len(VAR_DTM_ROWS))]
    lines = [";".join(["uce_id", *VAR_FORMS])]
    lines += [";".join([u, *map(str, row)]) for u, row in zip(uce_ids, VAR_DTM_ROWS)]
    (prepared / "dtm.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    chd = prepared / "chd"
    chd.mkdir(exist_ok=True)
    names = list(variables)
    meta = [";".join(["uce_id", "uci_id", *names, "n_tokens", "n_active",
                      "classe_py", "classe_r"])]
    for i, u in enumerate(uce_ids):
        values = [variables[n][i] for n in names]
        meta.append(";".join([u, u[:3], *values, "10", "5", "1", "1"]))
    (chd / "chd_classes.csv").write_text("\n".join(meta) + "\n", encoding="utf-8")
    _completar_pasta(prepared)


def _run_twice(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
    first: dict[str, list[str]], second: dict[str, list[str]],
    second_args: list[str] | None = None,
) -> None:
    """Roda o main() duas vezes na mesma pasta, com as variáveis de cada rodada.

    Args:
        monkeypatch: fixture do pytest.
        prepared: pasta preparada.
        first: variáveis da primeira rodada.
        second: variáveis da segunda rodada.
        second_args: argumentos a mais na segunda rodada (ex.: ``--variables``).
    """
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_spec_and_ca)
    argv = ["run_afc_spec.py", "--prepared", str(prepared)]
    monkeypatch.setattr(sys, "argv", argv)
    _write_prepared_vars(prepared, first)
    assert run_afc_spec.main() == 0
    _write_prepared_vars(prepared, second)
    monkeypatch.setattr(sys, "argv", [*argv, *(second_args or [])])
    assert run_afc_spec.main() == 0


def _names(out_dir: Path) -> set[str]:
    """Nomes dos arquivos da pasta."""
    return {p.name for p in out_dir.iterdir()}


def test_first_run_writes_all_spec_and_afc_var_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 a rodada com 3 modalidades grava os arquivos que a limpeza conhece."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_spec_and_ca)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})

    # Act
    run_afc_spec.main()

    # Assert
    names = {n for n in _names(tmp_path / "afc_spec") if "tema" in n}
    assert names == SPEC_FILES | VAR_AFC_FILES


@pytest.mark.parametrize("temas", [ALL_MISSING_TEMAS, ONE_MODALITY_TEMAS])
def test_main_with_variable_now_skipped_removes_previous_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, temas: list[str],
) -> None:
    """RN-05 variável pulada nesta rodada não deixa arquivo da rodada anterior."""
    # Act
    _run_twice(monkeypatch, tmp_path, {"tema": VAR_TEMAS}, {"tema": temas})

    # Assert
    assert not {n for n in _names(tmp_path / "afc_spec") if "tema" in n}


def test_main_with_two_modalities_now_removes_only_afc_var_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 com 2 modalidades, sai só a AFC da rodada anterior."""
    # Act
    _run_twice(monkeypatch, tmp_path, {"tema": VAR_TEMAS},
               {"tema": TWO_MODALITY_TEMAS})

    # Assert
    names = {n for n in _names(tmp_path / "afc_spec") if "tema" in n}
    assert names == SPEC_FILES


def test_main_with_variable_now_skipped_prints_one_warning_per_analysis(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 a limpeza avisa no console, sem modalidade da variável."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_spec_and_ca)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    run_afc_spec.main()
    capsys.readouterr()
    _write_prepared_vars(tmp_path, {"tema": ALL_MISSING_TEMAS})

    # Act
    run_afc_spec.main()

    # Assert
    lines = [line for line in capsys.readouterr().out.splitlines()
             if "foi pulada" in line and line.startswith(">>> AVISO")]
    assert lines == [
        ">>> AVISO: 3 arquivos das especificidades de tema de uma rodada "
        "anterior foram apagados, porque a variável foi pulada nesta rodada.",
        ">>> AVISO: 6 arquivos da AFC por variável de tema de uma rodada "
        "anterior foram apagados, porque a variável foi pulada nesta rodada.",
    ]
    assert not any(m in line for line in lines
                   for m in ("alimentacao", "sintomas", "familia"))


def test_main_single_run_prints_no_removal_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 sem arquivo de rodada anterior, a limpeza não avisa nada."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": ALL_MISSING_TEMAS})
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_spec_and_ca)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])

    # Act
    run_afc_spec.main()

    # Assert
    assert "rodada anterior" not in capsys.readouterr().out


@pytest.mark.parametrize(("skipped", "kept"), [("tema", "tema_2"),
                                                ("tema_2", "tema")])
def test_main_skipped_variable_removes_only_exact_names_not_same_prefix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, skipped: str, kept: str,
) -> None:
    """RN-05 apagar tema não apaga tema_2, nem o contrário (nome exato, sem glob)."""
    # Act
    _run_twice(monkeypatch, tmp_path,
               {"tema": VAR_TEMAS, "tema_2": VAR_TEMAS},
               {skipped: ALL_MISSING_TEMAS, kept: VAR_TEMAS})

    # Assert
    names = _names(tmp_path / "afc_spec")
    expected = {n.replace("tema", kept) for n in SPEC_FILES | VAR_AFC_FILES}
    gone = {n.replace("tema", skipped) for n in SPEC_FILES | VAR_AFC_FILES}
    assert expected <= names
    assert not gone & names


def test_main_skipped_variable_keeps_output_of_variable_named_with_r_suffix(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 o specificities_tema_r.csv da variável tema_r fica na pasta."""
    # Arrange: tema pulada desde a 1a rodada, tema_r com 3 modalidades
    variables = {"tema_r": VAR_TEMAS, "tema": ALL_MISSING_TEMAS}

    # Act
    _run_twice(monkeypatch, tmp_path, variables, variables)

    # Assert
    spec = pd.read_csv(tmp_path / "afc_spec" / "specificities_tema_r.csv",
                       sep=";")
    assert list(spec.columns) == ["form", "part", "score", "sign", "observed",
                                  "expected"]


def test_afc_output_names_match_files_of_class_afc() -> None:
    """RN-05 os nomes que a limpeza conhece batem com os que a AFC grava."""
    # Act
    names = run_afc_spec.afc_output_names("afc", "classes")

    # Assert
    assert set(names) == CLASS_AFC_FILES


def test_afc_var_output_names_match_files_of_afc_by_variable() -> None:
    """RN-05 os nomes da AFC por variável batem com os do do_afc_by_variable."""
    # Act
    names = run_afc_spec.afc_var_output_names("tema")

    # Assert
    assert set(names) == VAR_AFC_FILES


def test_main_with_variables_option_leaves_only_the_files_of_this_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 com --variables tema, o resultado antigo de servico sai da pasta."""
    # Act: os valores de servico são corrigidos, e só tema é refeita
    _run_twice(monkeypatch, tmp_path,
               {"tema": VAR_TEMAS, "servico": VAR_TEMAS},
               {"tema": VAR_TEMAS, "servico": VAR_TEMAS[::-1]},
               second_args=["--variables", "tema"])

    # Assert
    names = _names(tmp_path / "afc_spec")
    assert not {n for n in names if "servico" in n}
    assert SPEC_FILES | VAR_AFC_FILES <= names
    warnings = [line for line in capsys.readouterr().out.splitlines()
                if line.startswith(">>> AVISO") and "antes desta rodada" in line]
    assert len(warnings) == 1
    assert warnings[0].endswith(OTHER_VARIABLES_HINT)


def test_main_after_a_variables_run_leaves_no_file_of_a_variable_that_left(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 a rodada com --variables não faz a pasta esquecer as outras."""
    # Arrange
    both = {"tema": VAR_TEMAS, "servico": VAR_TEMAS}
    _run_twice(monkeypatch, tmp_path, both, both,
               second_args=["--variables", "tema"])
    capsys.readouterr()

    # Act: servico sai do estudo
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    code = _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)

    # Assert
    assert code == 0
    assert not {n for n in _names(tmp_path / "afc_spec") if "servico" in n}
    assert OTHER_VARIABLES_HINT not in capsys.readouterr().out


def test_main_with_variables_option_removes_what_the_json_does_not_list(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 variável do estudo sai mesmo se o json anterior não a registra."""
    # Arrange: a pasta de uma versão antiga, em que o json só conta tema
    both = {"tema": VAR_TEMAS, "servico": VAR_TEMAS}
    _write_prepared_vars(tmp_path, both)
    _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)
    json_path = tmp_path / "afc_spec" / "afc_spec_comparison.json"
    data = json.loads(json_path.read_text(encoding="utf-8"))
    del data["specificities"]["servico"], data["afc_por_variavel"]["servico"]
    json_path.write_text(json.dumps(data), encoding="utf-8")

    # Act
    _rodar_main(monkeypatch, tmp_path, "--variables", "tema",
                run_r=_fake_run_r_spec_and_ca)

    # Assert
    assert not {n for n in _names(tmp_path / "afc_spec") if "servico" in n}


def test_main_with_both_colliding_variables_skipped_removes_all(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 tema e tema_r puladas juntas: nada delas sobra, um aviso de cada."""
    # Act
    _run_twice(monkeypatch, tmp_path,
               {"tema": VAR_TEMAS, "tema_r": VAR_TEMAS},
               {"tema": ALL_MISSING_TEMAS, "tema_r": ALL_MISSING_TEMAS})

    # Assert
    assert not {n for n in _names(tmp_path / "afc_spec") if "tema" in n}
    lines = [line for line in capsys.readouterr().out.splitlines()
             if "rodada anterior" in line and "especificidades" in line]
    assert lines == [
        ">>> AVISO: 3 arquivos das especificidades de tema de uma rodada "
        "anterior foram apagados, porque a variável foi pulada nesta rodada.",
        ">>> AVISO: 3 arquivos das especificidades de tema_r de uma rodada "
        "anterior foram apagados, porque a variável foi pulada nesta rodada.",
    ]


def test_main_when_previous_file_cannot_be_removed_stops_with_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 arquivo antigo que não sai para a etapa com ERRO: e código 2."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_spec_and_ca)
    monkeypatch.setattr(sys, "argv",
                        ["run_afc_spec.py", "--prepared", str(tmp_path)])
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    run_afc_spec.main()
    _write_prepared_vars(tmp_path, {"tema": ALL_MISSING_TEMAS})
    capsys.readouterr()
    json_path = tmp_path / "afc_spec" / "afc_spec_comparison.json"
    previous_json = json_path.read_bytes()

    def fail(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("sem permissão")

    monkeypatch.setattr(Path, "unlink", fail)

    # Act
    code = run_afc_spec.main()

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "manifesto_afc_spec.json" in err
    assert json_path.read_bytes() == previous_json


# ------------------------------------------------ entrada conferida antes de gravar


def _rodar_main(
    monkeypatch: pytest.MonkeyPatch, prepared: Path, *args: str,
    run_r: object = _fake_run_r_ca_two_axes,
) -> int:
    """Roda o main() sobre a pasta, com o R imitado, e devolve o código."""
    monkeypatch.setattr(run_afc_spec, "run_r", run_r)
    monkeypatch.setattr(sys, "argv", [
        "run_afc_spec.py", "--prepared", str(prepared), *args])
    return run_afc_spec.main()


@pytest.mark.parametrize("ausente", [
    "prepared.json", "dtm.csv", "uce_meta.csv", "chd/chd_classes.csv"])
def test_main_without_a_prepared_file_stops_before_writing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], ausente: str,
) -> None:
    """RNF-08 pasta incompleta para com ERRO: e código 2, sem criar o afc_spec/."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])
    (tmp_path / ausente).unlink()

    # Act
    code = _rodar_main(monkeypatch, tmp_path)

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert ausente in err
    assert not (tmp_path / "afc_spec").exists()


def test_main_with_unknown_variable_lists_the_ones_of_the_study(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --variables Tema, com a variável tema, diz o nome que existe."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])

    # Act
    code = _rodar_main(monkeypatch, tmp_path, "--variables", "Tema")

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "Tema" in err and "Variáveis do estudo: tema" in err
    assert not (tmp_path / "afc_spec").exists()


def test_main_accepts_the_uci_id_in_the_variables_option(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 o uci_id não é variável do estudo, mas pode ser pedido."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])

    # Act
    code = _rodar_main(monkeypatch, tmp_path, "--variables", "uci_id")

    # Assert
    assert code == 0
    assert (tmp_path / "afc_spec" / "specificities_uci_id.csv").exists()


# ------------------------------------------------ saída do R de rodada anterior


def _fake_run_r_writes_and_fails(
    script: str, *script_args: str,
) -> subprocess.CompletedProcess:
    """Imita o R que grava a saída e termina com código 1."""
    _fake_run_r_spec_and_ca(script, *script_args)
    return subprocess.CompletedProcess([script], 1, "", "Error")


def _fake_run_r_empty_output(
    script: str, *script_args: str,
) -> subprocess.CompletedProcess:
    """Imita o R que termina com código 0 e deixa a saída vazia."""
    Path(script_args[1]).write_text("", encoding="utf-8")
    return subprocess.CompletedProcess([script], 0, "", "")


@pytest.mark.parametrize("run_r", [
    _fake_run_r, _fake_run_r_writes_and_fails, _fake_run_r_empty_output,
], ids=["sem_rscript", "grava_e_falha", "saida_vazia"])
def test_main_without_the_r_does_not_read_the_previous_r_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], run_r: object,
) -> None:
    """RN-04 RN-05 Sem o R nesta rodada, nada é comparado com a saída antiga."""
    # Arrange: a primeira rodada tem o R, a segunda não
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)
    capsys.readouterr()

    # Act
    code = _rodar_main(monkeypatch, tmp_path, run_r=run_r)

    # Assert
    out_dir = tmp_path / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    out = capsys.readouterr().out
    spec, afc_var = cmp["specificities"]["tema"], cmp["afc_por_variavel"]["tema"]
    assert code == 0
    assert not list(out_dir.glob("*_r.csv"))
    assert spec["pearson_py_vs_r"] is None and spec["motivo"].startswith("O R ")
    assert "inertia_pct_r" not in afc_var
    assert afc_var["sem_conferencia_r"].startswith("O R ")
    assert "correlação Py x R" not in out
    assert ">>> AVISO: a conferência das especificidades de tema com o R" in out
    assert ">>> AVISO: a conferência da AFC por variável de tema com o R" in out


# ------------------------------------------------ nome da variável nos arquivos


def _cut(begin: str, name: str) -> str:
    """Nome cortado: o começo e letras do hash do nome inteiro."""
    return f"{begin}_{hashlib.sha256(name.encode()).hexdigest()[:6]}"


@pytest.mark.parametrize(
    ("variables", "expected"),
    [
        (["tema", "tema_2"], ["tema", "tema_2"]),
        (["tipo/local", "a:b", "c\\d"], ["tipo_local", "a_b", "c_d"]),
        (["tipo/local", "tipo:local"], ["tipo_local", "tipo_local_2"]),
        (["tipo/local", "tipo_local"], ["tipo_local_2", "tipo_local"]),
        (["Tema", "tema", "tema_2"], ["Tema", "tema_3", "tema_2"]),
        (["regi\u00e3o", "regia\u0303o"], ["regi\u00e3o", "regia\u0303o_2"]),
        (["tema", "tema_r"], ["tema", "tema_r_2"]),
        (["tema_r", "tema"], ["tema_r", "tema_2"]),
        (["a" * 121, "tema"], [_cut("a" * 113, "a" * 121), "tema"]),
        (["a" * 130 + "x", "a" * 130 + "y"],
         [_cut("a" * 113, "a" * 130 + "x"), _cut("a" * 113, "a" * 130 + "y")]),
        (["a" * 112 + "ç" * 5], [_cut("a" * 112, "a" * 112 + "ç" * 5)]),
        (["a" * 112 + "a\u0303" * 5],
         [_cut("a" * 112, "a" * 112 + "a\u0303" * 5)]),
    ],
    ids=["sem_troca", "proibidos", "iguais_depois_da_troca", "limpo_primeiro",
         "caixa", "acento_nfd", "sufixo_r", "sufixo_r_antes",
         "longo", "iguais_ate_o_corte", "nao_parte_letra", "nao_parte_letra_nfd"],
)
def test_output_stems_gives_each_variable_its_own_file_name(
    variables: list[str], expected: list[str],
) -> None:
    """RN-05 Duas variáveis nunca gravam no mesmo arquivo."""
    # Act
    stems = run_afc_spec.output_stems(variables)

    # Assert
    assert list(stems) == variables
    assert list(stems.values()) == expected


def test_main_with_slash_in_a_variable_name_keeps_the_other_variables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 "sexo/gênero" não derruba a etapa, e o json diz o nome no disco."""
    # Arrange
    _write_prepared_vars(tmp_path, {"sexo/gênero": VAR_TEMAS, "tema": VAR_TEMAS})

    # Act
    code = _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)

    # Assert
    out_dir = tmp_path / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    assert code == 0
    assert SPEC_FILES | VAR_AFC_FILES <= _names(out_dir)
    assert (out_dir / "specificities_sexo_gênero.csv").exists()
    assert (out_dir / "afc_var_sexo_gênero_plane.png").exists()
    assert cmp["nomes_de_arquivo"] == {"sexo/gênero": "sexo_gênero"}
    assert ">>> AVISO: os arquivos de sexo/gênero saem com o nome sexo_gênero" in (
        capsys.readouterr().out)


def test_main_with_a_long_question_as_variable_keeps_the_other_variables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 A pergunta do formulário no cabeçalho não derruba a AFC de tema."""
    # Arrange: 270 bytes, mais do que o disco aceita num nome de arquivo
    question = "Por que veio ao serviço hoje? " * 8 + "x" * 22
    assert len(question.encode()) == 270
    _write_prepared_vars(tmp_path, {question: VAR_TEMAS, "tema": VAR_TEMAS})

    # Act
    code = _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)

    # Assert
    out_dir = tmp_path / "afc_spec"
    cmp = json.loads((out_dir / "afc_spec_comparison.json").read_text(encoding="utf-8"))
    stem = cmp["nomes_de_arquivo"][question]
    assert code == 0
    assert SPEC_FILES | VAR_AFC_FILES <= _names(out_dir)
    assert len(stem.encode()) <= 120
    assert (out_dir / f"afc_var_{stem}_plane.png").exists()
    assert f"saem com o nome {stem}" in capsys.readouterr().out


def test_main_without_renamed_variable_records_no_file_names(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 Sem troca de nome, o json não ganha chave."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})

    # Act
    _rodar_main(monkeypatch, tmp_path)

    # Assert
    cmp = json.loads((tmp_path / "afc_spec" / "afc_spec_comparison.json").read_text(
        encoding="utf-8"))
    assert set(cmp) == {"afc", "specificities", "afc_por_variavel", "uces_sem_valor"}


def test_specificities_with_separator_and_quotes_in_the_values_match_r(
    r_available: None, tmp_path: Path,
) -> None:
    """RN-05 Modalidade com ponto e vírgula ou aspas volta inteira do R."""
    # Arrange
    dtm, forms, meta = _study_for_r()
    troca = dict(zip(R_MODALITIES, ["x;y", 'z"w', "v"]))
    meta["tema"] = meta["tema"].replace("NA", np.nan).replace(troca)

    # Act
    cmp = run_afc_spec.do_specificities(dtm, forms, meta, ["tema"], tmp_path)

    # Assert
    r_out = pd.read_csv(tmp_path / "specificities_tema_r.csv", sep=";", dtype=str)
    assert set(r_out["parte"]) == set(troca.values())
    assert cmp["tema"]["pearson_py_vs_r"] == pytest.approx(1.0, abs=1e-3)


# ------------------------------------------------ a pasta só tem a rodada atual


def _comparison(prepared: Path) -> dict:
    """Lê o ``afc_spec_comparison.json`` da pasta."""
    return json.loads((prepared / "afc_spec" / "afc_spec_comparison.json").read_text(
        encoding="utf-8"))


def test_main_with_afc_now_skipped_leaves_no_class_plane(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-04 A CHD passou a ter 1 classe: a AFC das classes antiga sai."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])
    _rodar_main(monkeypatch, tmp_path)
    assert CLASS_AFC_FILES <= _names(tmp_path / "afc_spec")
    _write_prepared(tmp_path, classes=[1, 1, 1, 1])
    capsys.readouterr()

    # Act
    code = _rodar_main(monkeypatch, tmp_path)

    # Assert
    assert code == 0
    assert not CLASS_AFC_FILES & _names(tmp_path / "afc_spec")
    assert "de uma rodada anterior foram apagados de afc_spec/" in (
        capsys.readouterr().out)


def test_main_removes_the_files_of_a_variable_that_left_the_study(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 A variável que saiu do metadata.csv não deixa arquivo na pasta."""
    # Act
    _run_twice(monkeypatch, tmp_path, {"tema": VAR_TEMAS, "a/b": VAR_TEMAS},
               {"tema": VAR_TEMAS})

    # Assert
    names = _names(tmp_path / "afc_spec")
    assert SPEC_FILES | VAR_AFC_FILES <= names
    assert not {n for n in names if "a_b" in n}


def test_main_keeps_files_that_the_stage_does_not_write(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 Só saem os nomes exatos que a etapa grava."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path)
    nota = tmp_path / "afc_spec" / "specificities_minha_nota.csv"
    nota.write_text("x", encoding="utf-8")

    # Act
    _rodar_main(monkeypatch, tmp_path)

    # Assert
    assert nota.exists()


def test_main_that_breaks_in_the_middle_leaves_no_previous_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-08 A rodada que para no meio não deixa o json nem o manifesto antigos."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path)
    out_dir = tmp_path / "afc_spec"
    assert (out_dir / "manifesto_afc_spec.json").exists()

    def falhar(*args: object) -> dict:
        raise run_afc_spec.PipelineError("falha simulada")

    monkeypatch.setattr(run_afc_spec, "do_specificities", falhar)

    # Act
    code = _rodar_main(monkeypatch, tmp_path)

    # Assert
    assert code == 2
    assert not list(out_dir.glob("*.json"))
    assert not list(out_dir.glob("*.png"))


def test_main_with_typo_in_the_variables_keeps_the_previous_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-08 Erro de digitação para antes de apagar."""
    # Arrange
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path)
    antes = _names(tmp_path / "afc_spec")

    # Act
    code = _rodar_main(monkeypatch, tmp_path, "--variables", "Tema")

    # Assert
    assert code == 2
    assert _names(tmp_path / "afc_spec") == antes


def test_main_with_the_chd_of_another_preparation_stops_and_keeps_the_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-04 CHD de outra preparação: ERRO e código 2, sem tocar na pasta.

    Quem volta ao primeiro corpus recupera a AFC dele, como as outras etapas.
    """
    # Arrange: a preparação nova corta uma forma, e a CHD é a de antes
    _write_prepared_vars(tmp_path, {"tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path)
    dtm = pd.read_csv(tmp_path / "dtm.csv", sep=";", dtype=str)
    dtm.iloc[:, :-1].to_csv(tmp_path / "dtm.csv", sep=";", index=False)
    antes = {p.name: p.read_bytes() for p in (tmp_path / "afc_spec").iterdir()}
    capsys.readouterr()

    # Act
    code = _rodar_main(monkeypatch, tmp_path)

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "run_chd.py" in err
    assert antes == {
        p.name: p.read_bytes() for p in (tmp_path / "afc_spec").iterdir()}


# ------------------------------------------------ número de classes e tabela sem eixo

#: Seis UCEs com as mesmas contagens: a tabela de qualquer variável não tem eixo.
NO_AXIS_ROWS = [[1, 1, 1, 1]] * len(VAR_DTM_ROWS)


@pytest.mark.parametrize("n_classes", ["1", "2", "6"])
def test_main_with_n_classes_different_from_the_chd_stops(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], n_classes: str,
) -> None:
    """RN-04 --n-classes não tira nem inventa classe da CHD."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])
    _rodar_main(monkeypatch, tmp_path)
    antes = _names(tmp_path / "afc_spec")
    capsys.readouterr()

    # Act
    code = _rodar_main(monkeypatch, tmp_path, "--n-classes", n_classes)

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "--n-classes" in err and "3 classes" in err
    assert _names(tmp_path / "afc_spec") == antes


def test_main_with_the_n_classes_of_the_chd_runs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    _write_prepared(tmp_path, classes=[1, 2, 3, 3])

    # Act / Assert
    assert _rodar_main(monkeypatch, tmp_path, "--n-classes", "3") == 0


def test_afc_by_variable_without_axis_is_skipped_with_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 Modalidades com as mesmas proporções não derrubam a etapa."""
    # Arrange
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)
    meta = pd.DataFrame({"tema": VAR_TEMAS})

    # Act
    cmp = run_afc_spec.do_afc_by_variable(
        np.array(NO_AXIS_ROWS), VAR_FORMS, meta, ["tema"], tmp_path)

    # Assert
    assert cmp["tema"] == {"pulada": True, "motivo": run_afc_spec.NO_AXIS_REASON}
    assert _names(tmp_path) == set()


def test_afc_by_variable_without_any_count_is_skipped_with_reason(
    tmp_path: Path,
) -> None:
    """RN-04 UCEs com valor e sem nenhuma forma: pulada, sem traceback."""
    # Arrange
    meta = pd.DataFrame({"tema": VAR_TEMAS})

    # Act
    cmp = run_afc_spec.do_afc_by_variable(
        np.zeros((len(VAR_TEMAS), len(VAR_FORMS)), dtype=int), VAR_FORMS, meta,
        ["tema"], tmp_path)

    # Assert
    assert cmp["tema"] == {"pulada": True, "motivo": run_afc_spec.NO_AXIS_REASON}


def test_main_with_class_table_without_axis_continues(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-04 A AFC das classes sem eixo é pulada, e as especificidades saem."""
    # Arrange
    _write_prepared(tmp_path, classes=[1, 1, 2, 2], rows=[[1, 1, 1]] * 4)

    # Act
    code = _rodar_main(monkeypatch, tmp_path)

    # Assert
    assert code == 0
    assert _comparison(tmp_path)["afc"] == {
        "pulada": True, "motivo": run_afc_spec.NO_AXIS_REASON}
    assert f">>> AFC pulada: {run_afc_spec.NO_AXIS_REASON}" in capsys.readouterr().out
    assert not CLASS_AFC_FILES & _names(tmp_path / "afc_spec")


def test_afc_by_variable_with_one_axis_does_not_warn_about_the_plane(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 Sem o segundo eixo não há plano, nem o aviso de 100%."""
    # Arrange: três modalidades, e a tabela só varia em uma direção
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)
    dtm = np.array([[1, 0], [1, 1], [0, 1]])
    meta = pd.DataFrame({"tema": ["a", "b", "c"]})

    # Act
    cmp = run_afc_spec.do_afc_by_variable(dtm, ["x", "y"], meta, ["tema"], tmp_path)

    # Assert
    assert len(cmp["tema"]["inertia_pct_py"]) == 1
    assert "aviso" not in cmp["tema"]
    assert not list(tmp_path.glob("*_plane.png"))


# ------------------------------------------------ conferência das especificidades


def _run_r_writing(text: str) -> Callable[..., subprocess.CompletedProcess]:
    """Imita o R das especificidades com a saída dada."""
    def fake(script: str, *script_args: str) -> subprocess.CompletedProcess:
        if script == "specif_reference.R":
            Path(script_args[1]).write_text(text, encoding="utf-8")
            return subprocess.CompletedProcess([script], 0, "SPECIF_OK", "")
        return _fake_run_r_ca_two_axes(script, *script_args)

    return fake


#: Tema com valores que o pandas leria como número.
CODE_TEMAS = ["01", "01", "02", "02", "03", "03"]


def _spec_dtm() -> tuple[np.ndarray, list[str]]:
    """Matriz com escores acima do corte: cada forma só ocorre num tema."""
    return np.repeat(np.eye(3, dtype=int), 20, axis=0), ["a", "b", "c"]


def test_do_specificities_compares_codes_with_leading_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 A modalidade "01" casa com a "01" do R."""
    # Arrange
    dtm, forms = _spec_dtm()
    meta = pd.DataFrame({"tema": np.repeat(["01", "02", "03"], 20)})
    r_out = "forma;parte;score\n" + "".join(
        f'"{f}";"{p}";{s}\n' for f, p, s in
        [("a", "01", 9.1), ("b", "02", 9.2), ("c", "03", 9.4), ("a", "02", -4.0)])
    monkeypatch.setattr(run_afc_spec, "run_r", _run_r_writing(r_out))

    # Act
    cmp = run_afc_spec.do_specificities(dtm, forms, meta, ["tema"], tmp_path)

    # Assert
    assert cmp["tema"]["n_compared"] == 4
    assert cmp["tema"]["pearson_py_vs_r"] is not None


def test_do_specificities_with_few_pairs_records_count_and_reason(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-05 Variável analisada e não comparada traz o motivo, e não some."""
    # Arrange
    dtm, forms = _spec_dtm()
    meta = pd.DataFrame({"tema": np.repeat(["x", "y", "z"], 20)})
    monkeypatch.setattr(run_afc_spec, "run_r", _run_r_writing(
        'forma;parte;score\n"a";"x";9.1\n"b";"y";9.1\n'))

    # Act
    cmp = run_afc_spec.do_specificities(dtm, forms, meta, ["tema"], tmp_path)

    # Assert
    assert cmp["tema"]["n_compared"] == 2
    assert cmp["tema"]["pearson_py_vs_r"] is None
    assert cmp["tema"]["sign_agreement"] is None
    assert "2 pares" in cmp["tema"]["motivo"]


def test_main_with_equal_scores_writes_strict_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-05 Escores todos iguais: correlação nula com motivo, sem NaN."""
    # Arrange
    uces = 12
    _write_prepared(tmp_path, classes=[1] * uces,
                    rows=[[int(i // 4 == j) for j in range(3)] for i in range(uces)],
                    temas=[["x", "y", "z"][i // 4] for i in range(uces)])
    r_out = "forma;parte;score\n" + "".join(
        f'"{f}";"{p}";2.7\n' for f, p in zip(FORMS, "xyz"))

    # Act
    code = _rodar_main(monkeypatch, tmp_path, run_r=_run_r_writing(r_out))

    # Assert
    text = (tmp_path / "afc_spec" / "afc_spec_comparison.json").read_text(
        encoding="utf-8")
    spec = json.loads(text)["specificities"]["tema"]
    assert code == 0
    assert "NaN" not in text
    assert spec["n_compared"] == 3
    assert spec["pearson_py_vs_r"] is None
    assert "iguais" in spec["motivo"]
    assert "tema: sem correlação com o R" in capsys.readouterr().out


# ------------------------------------------------ rótulos do plano fatorial


def _plano(
    monkeypatch: pytest.MonkeyPatch, path: Path, table: np.ndarray,
    rows: list[str], cols: list[str], note: str = "AFC.",
) -> object:
    """Desenha o plano da tabela e devolve a figura, sem fechá-la."""
    figures = []
    monkeypatch.setattr(figuras.plt, "close", figures.append)
    res = run_afc_spec.correspondence_analysis(table, rows, cols)
    run_afc_spec._plot_plane(res, path, note)
    return figures[0]


def _nota(fig: object) -> str:
    """Nota da figura, numa linha só."""
    return fig.get_supxlabel().replace("\n", " ")


def _caixas(fig: object) -> dict[str, object]:
    """Retângulo em pixels de cada rótulo do plano."""
    fig.canvas.draw()
    return {t.get_text(): t.get_window_extent() for t in fig.axes[0].texts}


def _tabela_em_blocos(n_cols: int, por_bloco: int) -> np.ndarray:
    """Formas que só ocorrem em um de três blocos de colunas (pontos iguais)."""
    bloco_da_coluna = np.arange(n_cols) % 3
    return np.array([[float(bloco_da_coluna[c] == b) for c in range(n_cols)]
                     for b in range(3) for _ in range(por_bloco)])


@pytest.mark.parametrize(("n_cols", "por_bloco"), [(4, 10), (14, 8), (3, 3)])
def test_plot_plane_labels_never_overlap(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, n_cols: int, por_bloco: int,
) -> None:
    """RN-04 Palavras e nomes no mesmo ponto saem um ao lado do outro."""
    # Arrange
    rows = [f"palavra{i:02d}" for i in range(3 * por_bloco)]
    cols = [f"Grupo {i} da Unidade Básica de Saúde" for i in range(1, n_cols + 1)]

    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png",
                 _tabela_em_blocos(n_cols, por_bloco), rows, cols)

    # Assert
    caixas = _caixas(fig)
    assert not [(a, b) for a, b in combinations(caixas, 2)
                if caixas[a].overlaps(caixas[b])]
    assert {n.replace("\n", " ") for n in caixas} >= set(cols)


def test_plot_plane_keeps_the_label_lines_away_from_every_point(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 A linha do rótulo se afasta de todos os pontos do plano."""
    # Arrange
    chamadas = []
    achar_lugar = run_afc_spec.achar_lugar

    def _achar_lugar(*args: object, **opcoes: object) -> object:
        chamadas.append(opcoes)
        return achar_lugar(*args, **opcoes)

    monkeypatch.setattr(run_afc_spec, "achar_lugar", _achar_lugar)
    rows = [f"palavra{i:02d}" for i in range(12)]

    # Act
    _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 4), rows,
           ["A", "B", "C"])

    # Assert
    assert chamadas
    assert {len(c["evitar"]) for c in chamadas} == {len(rows) + 3}
    folga = run_afc_spec.LEADER_CLEARANCE * figuras.DPI / 72
    assert all(c["raio"] == pytest.approx(folga) for c in chamadas)


def test_plot_plane_note_counts_the_forms_of_highest_contribution(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 A nota diz quantas das formas estão no plano."""
    # Arrange
    rows = [f"palavra{i:02d}" for i in range(60)]

    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 20), rows,
                 ["a", "b", "c"])

    # Assert
    assert "30 de 60 palavras, as de maior contribuição" in _nota(fig)


def test_plot_plane_without_room_shows_fewer_forms_and_says_so(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 A forma que não cabe fica fora, e a contagem da nota diminui."""
    # Arrange: rótulos mais largos que o gráfico a partir da primeira forma
    rows = ["x" * 200 + str(i) for i in range(9)]

    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 3), rows,
                 ["a", "b", "c"])

    # Assert
    assert "0 de 9 palavras" in _nota(fig)
    assert set(_caixas(fig)) == {"a", "b", "c"}


@pytest.mark.parametrize(("n", "cores"), [(4, 4), (10, 10), (14, 1)])
def test_column_colors_never_repeat_for_some_columns_only(n: int, cores: int) -> None:
    """RN-04 Ou cada coluna tem a sua cor, ou todas têm a mesma."""
    assert len(set(run_afc_spec._column_colors(n))) == cores


def test_plot_plane_breaks_the_note_of_a_long_question(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 A pergunta inteira na nota não passa da borda da figura."""
    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 3),
                 [f"p{i}" for i in range(9)], ["a", "b", "c"],
                 note="AFC por variável: " + "qual foi o motivo da vinda " * 10)

    # Assert
    fig.canvas.draw()
    box = fig._supxlabel.get_window_extent()
    assert 0 <= box.x0 and box.x1 <= fig.bbox.x1
    assert 0 <= box.y0 and box.y1 <= fig.bbox.y1


def test_plot_plane_writes_the_dollar_sign_as_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 "R$ 1.000 a R$ 2.000" sai como está, não como fórmula."""
    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 3),
                 [f"p{i}" for i in range(9)], ["R$ 1.000 a R$ 2.000", "b", "c"],
                 note="Renda de R$ 1 a R$ 2.")

    # Assert
    ax = fig.axes[0]
    name = next(t for t in ax.texts if "1.000" in t.get_text())
    assert not name.get_parse_math()
    assert not fig._supxlabel.get_parse_math()


def test_plot_plane_draws_the_forms_of_highest_contribution_in_the_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 As palavras do plano são as de maior ctr1 + ctr2 da tabela gravada."""
    # Arrange: 60 formas de contribuições diferentes, em três classes
    rng = np.random.default_rng(7)
    forms = [f"palavra{i:02d}" for i in range(60)]
    classes = np.repeat([1, 2, 3], 40)
    rates = rng.uniform(0.02, 0.9, size=(3, len(forms)))
    dtm = (rng.random((len(classes), len(forms))) < rates[classes - 1]).astype(np.int8)
    figures: list = []
    monkeypatch.setattr(figuras.plt, "close", figures.append)
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r_ca_two_axes)

    # Act
    run_afc_spec.do_afc(dtm, forms, classes, 3, tmp_path)

    # Assert
    table = pd.read_csv(tmp_path / "afc_coords_forms.csv", sep=";", index_col=0)
    contribution = (table["ctr1"] + table["ctr2"]).sort_values(ascending=False)
    drawn = {t.get_text() for t in figures[0].axes[0].texts} & set(forms)
    assert 0 < len(drawn) < len(forms)
    assert drawn == set(contribution.index[:len(drawn)])


def test_column_colors_do_not_change_with_the_number_of_columns() -> None:
    """RN-04 A coluna k tem sempre a cor k, a ordem do corpus colorido."""
    # Act
    full = run_afc_spec._column_colors(10)

    # Assert
    assert len(set(full)) == 10
    assert all(run_afc_spec._column_colors(n) == full[:n] for n in range(1, 11))
    assert full == [figuras.cor(k - 1, 10) for k in range(1, 11)]


def test_plot_plane_names_the_classes_in_their_colors(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-04 "classe2" sai "Classe 2", na cor da classe 2 do dendrograma."""
    # Act
    fig = _plano(monkeypatch, tmp_path / "p.png", _tabela_em_blocos(3, 3),
                 [f"p{i}" for i in range(9)], ["classe1", "classe2", "classe3"])

    # Assert
    nomes = {t.get_text(): t.get_color() for t in fig.axes[0].texts
             if t.get_text().startswith("Classe")}
    assert nomes == {f"Classe {k}": figuras.cor(k - 1, 3) for k in (1, 2, 3)}


def test_main_records_its_warnings_in_the_manifest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Toda linha >>> AVISO da etapa está no manifesto, sem o marcador."""
    # Arrange: arquivo antigo, variável com troca de nome e sem valor, sem o R
    _write_prepared_vars(tmp_path, {"a/b": [""] + VAR_TEMAS[1:], "tema": VAR_TEMAS})
    _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r_spec_and_ca)
    capsys.readouterr()

    # Act
    code = _rodar_main(monkeypatch, tmp_path, run_r=_fake_run_r)

    # Assert
    manifest = json.loads((tmp_path / "afc_spec" / "manifesto_afc_spec.json").read_text(
        encoding="utf-8"))
    printed = [line.removeprefix(">>> AVISO: ")
               for line in capsys.readouterr().out.splitlines()
               if line.startswith(">>> AVISO: ")]
    assert code == 0
    assert manifest["avisos"] == printed
    for part in ("rodada anterior", "saem com o nome a_b", "sem valor em a/b",
                 "com o R ficou de fora"):
        assert any(part in warning for warning in printed)


# ------------------------------------------- figura das especificidades (RF-06)

#: Forma 1 só no grupo a, forma 2 só no b, com trechos que passam do corte.
GRUPOS_FORTES = ["a"] * 12 + ["b"] * 12


def _especificar(out_dir: Path, grupos: list[str]) -> dict:
    """Roda as especificidades de duas formas que separam os grupos."""
    matriz = np.array([[1, 0]] * 12 + [[0, 1]] * 12)
    uce_ids = [f"d{i:02d}" for i in range(24)]
    meta = pd.DataFrame({"uce_id": uce_ids, "grupo/a": grupos})
    return run_afc_spec.do_specificities(
        matriz, ["sonda", "festa"], meta, ["grupo/a"], out_dir,
        {"grupo/a": "grupo_a"})


@pytest.mark.parametrize("vezes", [1, 2])
def test_main_draws_the_specificities_next_to_the_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, vezes: int,
) -> None:
    """RF-06 A figura leva o nome de arquivo da variável, como o CSV."""
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)
    for _ in range(vezes):
        _especificar(tmp_path, GRUPOS_FORTES)
    assert (tmp_path / "specificities_grupo_a.csv").is_file()
    assert (tmp_path / "specificities_grupo_a.png").is_file()


def test_do_specificities_without_specific_form_removes_the_old_figure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-06 Sem forma acima do corte, a figura antiga some e a etapa avisa."""
    monkeypatch.setattr(run_afc_spec, "run_r", _fake_run_r)
    (tmp_path / "specificities_grupo_a.png").write_bytes(b"antiga")
    _especificar(tmp_path, ["a", "b"] * 12)
    assert not (tmp_path / "specificities_grupo_a.png").exists()
    assert ">>> AVISO" in capsys.readouterr().out
