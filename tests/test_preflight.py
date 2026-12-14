# Requisitos: RNF-05
"""Testes da checagem antes do estudo (labiialex_pipeline/preflight.py).

A paridade roda aqui com um ``runner`` falso, que imita o Rscript copiando ou
alterando as saídas gravadas. A comparação com o R de verdade fica no
``tests/test_r_reference.py``.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from labiialex_pipeline import doctor, preflight
from labiialex_pipeline.preflight import ParityResult, ParityStatus, RQuery, Table

NOW = datetime(2026, 10, 15, 21, 30, 5, tzinfo=timezone(timedelta(hours=-3)))
VERSIONS_OUTPUT = "R\t4.4.3\nca\t0.71.1\ntextometry\t0.1.7\n"
ALL_VERSIONS = {"R": "4.4.3", "ca": "0.71.1", "textometry": "0.1.7"}
AFC_COLUMNS = ("eixo", "autovalor", "inercia_pct")
AFC_KEYS = ("eixo",)

Runner = Callable[..., subprocess.CompletedProcess[str]]


def _afc(*rows: tuple[str, str, str]) -> Table:
    return Table(AFC_COLUMNS, tuple(rows))


def _done(
    code: int, stdout: str = "", stderr: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["Rscript"], code, stdout, stderr)


def _fake_r(
    versions: str = VERSIONS_OUTPUT,
    script_code: int = 0,
    alter: str | None = None,
) -> Runner:
    """Imita o Rscript: responde às versões e copia a saída gravada do caso.

    Args:
        versions: saída da consulta de versões.
        script_code: código de saída dos scripts de referência.
        alter: nome da saída gravada que sai com o último número trocado.
    """
    recorded = {(c.script, c.table): c.recorded for c in preflight.CASES}

    def fake(*args: str | Path) -> subprocess.CompletedProcess[str]:
        if args[0] == "-e":
            return _done(0, versions)
        if script_code:
            return _done(script_code, stderr="Error in library(ca)")
        script, table, out = (Path(a) for a in args)
        name = recorded[(script.name, table.name)]
        text = (preflight.SYNTH_DIR / name).read_text(encoding="utf-8")
        if name == alter:
            lines = text.rstrip("\n").split("\n")
            fields = lines[-1].split(";")
            fields[-1] = str(float(fields[-1]) + 1)
            lines[-1] = ";".join(fields)
            text = "\n".join(lines) + "\n"
        out.write_text(text, encoding="utf-8")
        return _done(0, "OK")

    return fake


# ---------------------------------------------------------- compare_tables


def test_compare_tables_identical_returns_empty() -> None:
    # Arrange
    table = _afc(("1", "0.52681002", "45.6275"), ("2", "0.51102621", "44.2604"))

    # Act
    problems = preflight.compare_tables(table, table, AFC_KEYS)

    # Assert
    assert problems == []


@pytest.mark.parametrize(
    ("column", "fresh", "recorded"),
    [("autovalor", "0.52681003", "0.52681002"), ("inercia_pct", "45.6276", "45.6275")],
)
def test_compare_tables_one_rounding_digit_returns_empty(
    column: str, fresh: str, recorded: str,
) -> None:
    # Arrange
    index = AFC_COLUMNS.index(column)
    base = ["1", "0.52681002", "45.6275"]
    changed = list(base)
    changed[index] = fresh
    base[index] = recorded

    # Act
    problems = preflight.compare_tables(
        _afc(tuple(changed)), _afc(tuple(base)), AFC_KEYS,
    )

    # Assert
    assert problems == []


@pytest.mark.parametrize(
    ("column", "fresh"),
    [("autovalor", "0.52681004"), ("inercia_pct", "45.6277")],
)
def test_compare_tables_beyond_tolerance_names_column(column: str, fresh: str) -> None:
    # Arrange
    recorded = ("1", "0.52681002", "45.6275")
    changed = list(recorded)
    changed[AFC_COLUMNS.index(column)] = fresh

    # Act
    problems = preflight.compare_tables(_afc(tuple(changed)), _afc(recorded), AFC_KEYS)

    # Assert
    assert len(problems) == 1
    assert column in problems[0]


def test_compare_tables_different_key_reports_row() -> None:
    # Arrange
    fresh = _afc(("1", "0.5", "45.0"), ("3", "0.4", "40.0"))
    recorded = _afc(("1", "0.5", "45.0"), ("2", "0.4", "40.0"))

    # Act
    problems = preflight.compare_tables(fresh, recorded, AFC_KEYS)

    # Assert
    assert len(problems) == 1
    assert "eixo" in problems[0] and "linha 2" in problems[0]


def test_compare_tables_different_columns_stops_at_columns() -> None:
    # Arrange
    fresh = Table(("eixo", "autovalor"), (("1", "0.5"),))
    recorded = _afc(("1", "0.5", "45.0"))

    # Act
    problems = preflight.compare_tables(fresh, recorded, AFC_KEYS)

    # Assert
    assert len(problems) == 1
    assert "colunas" in problems[0]


def test_compare_tables_different_row_count_stops_at_count() -> None:
    # Arrange
    fresh = _afc(("1", "0.5", "45.0"))
    recorded = _afc(("1", "0.5", "45.0"), ("2", "0.4", "40.0"))

    # Act
    problems = preflight.compare_tables(fresh, recorded, AFC_KEYS)

    # Assert
    assert problems == ["1 linha(s) contra 2 gravada(s)"]


def test_compare_tables_non_numeric_value_is_reported() -> None:
    # Arrange
    fresh = _afc(("1", "NA", "45.0"))
    recorded = _afc(("1", "0.5", "45.0"))

    # Act
    problems = preflight.compare_tables(fresh, recorded, AFC_KEYS)

    # Assert
    assert len(problems) == 1
    assert "'NA'" in problems[0]


def test_read_table_keeps_form_na_as_text(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "spec.csv"
    path.write_text("forma;parte;score\nna;A;1.5\n", encoding="utf-8")

    # Act
    table = preflight.read_table(path)

    # Assert
    assert table == Table(("forma", "parte", "score"), (("na", "A", "1.5"),))


# --------------------------------------------------------------- versões do R


def test_parse_r_versions_reads_each_line() -> None:
    # Act
    versions = preflight.parse_r_versions(VERSIONS_OUTPUT)

    # Assert
    assert versions == ALL_VERSIONS


@pytest.mark.parametrize(
    "output", ["R\t4.4.3\nca\t0.71.1\ntextometry\tNA\n", "R\t4.4.3\nca\t0.71.1\n"],
    ids=["NA", "linha_ausente"],
)
def test_parse_r_versions_missing_package_is_none(output: str) -> None:
    # Act
    versions = preflight.parse_r_versions(output)

    # Assert
    assert versions["textometry"] is None
    assert versions["ca"] == "0.71.1"


@pytest.mark.parametrize(
    ("result", "found", "error_part"),
    [
        (_done(preflight.RC_NOT_FOUND, stderr=preflight.MSG_NOT_FOUND), False, "PATH"),
        (_done(1, stderr="Fatal error: cannot open file"), True, "código 1"),
    ],
    ids=["sem_rscript", "r_quebrado"],
)
def test_query_r_without_answer_has_no_versions(
    result: subprocess.CompletedProcess[str], found: bool, error_part: str,
) -> None:
    # Act
    query = preflight.query_r(lambda *args: result)

    # Assert
    assert query.found is found
    assert error_part in query.error
    assert set(query.versions.values()) == {None}


@pytest.mark.parametrize(
    ("query", "reason_part"),
    [
        (RQuery(True, dict(ALL_VERSIONS)), ""),
        (RQuery(False, dict.fromkeys(ALL_VERSIONS), "Rscript não encontrado"),
         "Rscript não encontrado"),
        (RQuery(True, {**ALL_VERSIONS, "textometry": None}), "textometry"),
    ],
    ids=["completo", "sem_rscript", "sem_textometry"],
)
def test_missing_r_reason(query: RQuery, reason_part: str) -> None:
    # Act
    reason = preflight.missing_r_reason(query)

    # Assert
    assert reason_part in reason
    assert bool(reason) is bool(reason_part)


# ----------------------------------------------------------------- run_parity


def test_run_parity_same_numbers_is_ok(tmp_path: Path) -> None:
    # Act
    result = preflight.run_parity(tmp_path, _fake_r())

    # Assert
    assert result.status is ParityStatus.OK
    assert result.problems == ()
    assert result.versions == ALL_VERSIONS
    assert not result.blocks


def test_run_parity_changed_number_is_divergent(tmp_path: Path) -> None:
    """RNF-05 Número alterado na paridade com o R é divergência."""
    # Act
    result = preflight.run_parity(tmp_path, _fake_r(alter="spec_uci_r.csv"))

    # Assert
    assert result.status is ParityStatus.DIVERGENT
    assert len(result.problems) == 1
    assert result.problems[0].startswith("spec_uci_r.csv")
    assert result.blocks


def test_run_parity_script_error_blocks(tmp_path: Path) -> None:
    # Act
    result = preflight.run_parity(tmp_path, _fake_r(script_code=1))

    # Assert
    assert result.status is ParityStatus.ERROR
    assert len(result.problems) == len(preflight.CASES)
    assert "Error in library(ca)" in result.problems[0]
    assert result.blocks


@pytest.mark.parametrize(
    ("runner", "reason_part"),
    [
        (lambda *args: _done(preflight.RC_NOT_FOUND, stderr=preflight.MSG_NOT_FOUND),
         "PATH"),
        (_fake_r(versions="R\t4.4.3\nca\t0.71.1\ntextometry\tNA\n"), "textometry"),
    ],
    ids=["sem_rscript", "sem_textometry"],
)
def test_run_parity_without_r_is_unavailable(
    tmp_path: Path, runner: Runner, reason_part: str,
) -> None:
    # Act
    result = preflight.run_parity(tmp_path, runner)

    # Assert
    assert result.status is ParityStatus.UNAVAILABLE
    assert reason_part in result.reason
    assert not result.blocks


def test_run_parity_broken_r_blocks(tmp_path: Path) -> None:
    """RNF-05 R quebrado bloqueia a paridade."""
    # Arrange
    def broken(*args: str | Path) -> subprocess.CompletedProcess[str]:
        return _done(1, stderr="Fatal error: cannot open file")

    # Act
    result = preflight.run_parity(tmp_path, broken)

    # Assert
    assert result.status is ParityStatus.ERROR
    assert "cannot open file" in result.reason
    assert result.blocks


def test_check_case_writes_only_in_work_dir(tmp_path: Path) -> None:
    # Arrange
    case = preflight.CASES[0]

    # Act
    problems = preflight.check_case(case, tmp_path, _fake_r())

    # Assert
    assert problems == []
    assert [p.name for p in tmp_path.iterdir()] == [case.recorded]


def test_format_parity_lists_versions_and_problems() -> None:
    # Arrange
    result = ParityResult(
        ParityStatus.DIVERGENT, dict(ALL_VERSIONS),
        ("spec_uci_r.csv: coluna score: diferença máxima 1.00e+00",),
    )

    # Act
    text = preflight.format_parity(result)

    # Assert
    assert "DIVERGENTE" in text
    assert "R 4.4.3, ca 0.71.1, textometry 0.1.7" in text
    assert "spec_uci_r.csv: coluna score" in text


# ------------------------------------------------------------------- registro


def _doctor_summary(fails: int = 0) -> dict[str, object]:
    return {
        "totais": {"FALHA": fails, "AVISO": 3, "NÃO VERIFICADO": 1, "OK": 28},
        "itens": [],
    }


def _record(
    parity: ParityResult | None = None, fails: int = 0,
) -> dict[str, object]:
    parity = parity or ParityResult(ParityStatus.OK, dict(ALL_VERSIONS))
    return preflight.build_record(NOW, "3.12.13", _doctor_summary(fails), parity)


def test_build_record_keeps_versions_diagnosis_and_parity() -> None:
    # Arrange
    parity = ParityResult(
        ParityStatus.UNAVAILABLE, {**ALL_VERSIONS, "textometry": None},
        reason="Ausente(s) no R: textometry.",
    )

    # Act
    record = _record(parity)

    # Assert
    assert record == {
        "checagem": "feita",
        "data": "2026-10-15T21:30:05-03:00",
        "versoes": {"Python": "3.12.13", "R": "4.4.3", "ca": "0.71.1",
                    "textometry": None},
        "diagnostico": _doctor_summary(),
        "paridade_r": {"resultado": "NÃO CONFERIDA",
                       "motivo": "Ausente(s) no R: textometry.",
                       "divergencias": []},
    }


def test_build_skipped_record_has_only_date_and_python() -> None:
    # Act
    record = preflight.build_skipped_record(NOW, "3.12.13")

    # Assert
    assert record == {
        "checagem": "pulada",
        "data": "2026-10-15T21:30:05-03:00",
        "versoes": {"Python": "3.12.13"},
    }


def test_write_record_saves_readable_utf8_json(tmp_path: Path) -> None:
    # Arrange
    record = _record()

    # Act
    path = preflight.write_record(tmp_path, record)

    # Assert
    assert path == tmp_path / preflight.RECORD_NAME
    text = path.read_text(encoding="utf-8")
    assert "NÃO VERIFICADO" in text
    assert json.loads(text) == record


def test_describe_record_after_check() -> None:
    # Act
    text = preflight.describe_record(_record())

    # Assert
    assert text == (
        "Ambiente conferido em 15/10/2026 21:30: Python 3.12.13, R 4.4.3, "
        "ca 0.71.1, textometry 0.1.7. Paridade com o R: OK. Diagnóstico: "
        "0 FALHA, 3 AVISO, 1 NÃO VERIFICADO, 28 OK. Detalhes em "
        "checagem_ambiente.json."
    )


def test_describe_record_without_r_gives_reason() -> None:
    # Arrange
    parity = ParityResult(
        ParityStatus.UNAVAILABLE, {"R": None, "ca": None, "textometry": None},
        reason=preflight.MSG_NOT_FOUND,
    )

    # Act
    text = preflight.describe_record(_record(parity))

    # Assert
    assert "R ausente, ca ausente, textometry ausente" in text
    assert "Paridade com o R: NÃO CONFERIDA (Rscript não encontrado no PATH.)" in text


def test_describe_record_skipped_names_option() -> None:
    # Act
    text = preflight.describe_record(preflight.build_skipped_record(NOW, "3.12.13"))

    # Assert
    assert text == (
        "Checagem do ambiente pulada (--sem-checagem) em 15/10/2026 21:30, "
        "com Python 3.12.13. Registro em checagem_ambiente.json."
    )


@pytest.mark.parametrize(
    ("record", "clean"),
    [
        (_record(), True),
        (_record(fails=1), False),
        (_record(ParityResult(ParityStatus.UNAVAILABLE, dict(ALL_VERSIONS))), False),
        (preflight.build_skipped_record(NOW, "3.12.13"), False),
    ],
    ids=["tudo_ok", "falha_do_r", "paridade_nao_conferida", "pulada"],
)
def test_record_is_clean(record: dict[str, object], clean: bool) -> None:
    # Act / Assert
    assert preflight.record_is_clean(record) is clean


def test_fail_label_matches_doctor() -> None:
    # Assert
    assert preflight.FAIL_LABEL == doctor.Level.FAIL.value


def test_preflight_imports_only_standard_library() -> None:
    # Arrange
    tree = ast.parse(Path(preflight.__file__).read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "import relativo quebra a carga pelo caminho"
            modules.add((node.module or "").split(".")[0])

    # Assert
    assert modules <= set(sys.stdlib_module_names) | {"__future__"}
