# Requisitos: RNF-05, RNF-06
"""Testes do orquestrador (run_all.py): código de saída e checagem do ambiente."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import run_all
import run_doctor
import run_extras
from labiialex_pipeline import doctor, manifesto, preflight
from labiialex_pipeline.doctor import Check, Level
from labiialex_pipeline.errors import ManifestoError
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


# ------------------------------------------------------- manifesto da rodada
def _etapas_do_manifesto(out_dir: Path) -> list[dict[str, Any]]:
    dados = json.loads((out_dir / "manifesto.json").read_text(encoding="utf-8"))
    return dados["etapas"]


def test_main_writes_round_manifest_listing_the_steps(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    """RNF-06 O manifesto da raiz lista cada etapa com o resultado."""
    # Arrange
    calls: list[str] = []
    monkeypatch.setattr(sys, "argv", [*run_all_args, "--kwic", "comida,enjoo"])
    monkeypatch.setattr(run_all, "run_step", _fake_run_step("lda", calls))

    # Act
    code = run_all.main()

    # Assert
    etapas = _etapas_do_manifesto(out_dir)
    assert code == 1
    assert [e["etapa"] for e in etapas] == calls
    assert {e["etapa"]: e["ok"] for e in etapas}["lda"] is False
    assert all(e["manifesto"] is None for e in etapas)  # etapas falsas não gravam
    dados = json.loads((out_dir / "manifesto.json").read_text(encoding="utf-8"))
    assert dados["etapa"] == "run_all"


def test_main_round_manifest_points_to_the_step_manifest_that_exists(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    """RNF-06 Cada etapa aponta o manifesto dela, relativo à pasta de saída."""

    # Arrange: a etapa de KWIC grava o manifesto dela, como o run_kwic.py faz
    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        if name == "kwic_comida":
            (out_dir / "kwic").mkdir()
            (out_dir / "kwic" / "manifesto_kwic_comida.json").write_text(
                json.dumps({"avisos": ["aviso de teste"]}), encoding="utf-8",
            )
        return True

    monkeypatch.setattr(sys, "argv", [*run_all_args, "--kwic", "comida,enjoo"])
    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    run_all.main()

    # Assert
    por_nome = {e["etapa"]: e for e in _etapas_do_manifesto(out_dir)}
    assert por_nome["kwic_comida"]["manifesto"] == "kwic/manifesto_kwic_comida.json"
    assert por_nome["kwic_enjoo"]["manifesto"] is None
    assert por_nome["relatorio"]["manifesto"] is None
    dados = json.loads((out_dir / "manifesto.json").read_text(encoding="utf-8"))
    assert dados["avisos"] == ["aviso de teste"]


def test_main_round_manifest_records_parameters_without_paths(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path, tmp_path: Path,
) -> None:
    """RNF-06 Parâmetros efetivos e arquivos de configuração, sem caminhos."""
    # Arrange
    stopwords = tmp_path / "minhas_stopwords.txt"
    stopwords.write_text("uma\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        *run_all_args, "--stopwords", str(stopwords), "--n-classes", "5",
        "--drop-speakers", "Ana Souza, moderador",
    ])
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    run_all.main()

    # Assert
    texto = (out_dir / "manifesto.json").read_text(encoding="utf-8")
    dados = json.loads(texto)
    assert dados["parametros"]["n_classes"] == 5
    assert dados["parametros"]["lang"] == "pt"
    assert dados["parametros"]["drop_speakers"] == manifesto.resumir_lista(
        ["Ana Souza", "moderador"]
    )
    assert "Ana" not in texto
    assert not {"corpus", "out", "stopwords"} & set(dados["parametros"])
    assert dados["configuracao"]["stopwords"]["nome"] == "minhas_stopwords.txt"
    assert dados["configuracao"]["synonyms"] is None
    assert str(tmp_path) not in texto


def test_main_round_manifest_tolerates_a_missing_corpus(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    code = run_all.main()

    # Assert
    dados = json.loads((out_dir / "manifesto.json").read_text(encoding="utf-8"))
    assert code == 0
    assert dados["corpus"]["ausente"] is True
    assert dados["dicionario"] is None


def test_main_round_manifest_reuses_the_r_versions_of_the_check_record(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], out_dir: Path,
) -> None:
    """RNF-06 Sem chamar o R de novo: as versões vêm do registro da checagem."""
    # Arrange
    registro = {"checagem": "feita", "versoes": {"Python": "3.12.1", **VERSIONS}}
    monkeypatch.setattr(run_all, "run_preflight", lambda *args: (True, registro))
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    # Act
    run_all.main()

    # Assert
    dados = json.loads((out_dir / "manifesto.json").read_text(encoding="utf-8"))
    assert dados["r"] == VERSIONS


def test_main_round_manifest_is_written_when_the_preparation_fails(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _fake_run_step("preparacao"))

    # Act
    code = run_all.main()

    # Assert
    assert code == 1
    assert _etapas_do_manifesto(out_dir) == [
        {"etapa": "preparacao", "ok": False, "manifesto": None},
    ]


def test_main_with_blocked_check_writes_no_round_manifest(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], out_dir: Path,
) -> None:
    monkeypatch.setattr(run_all, "run_preflight", lambda *args: (False, {}))
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))

    run_all.main()

    assert not (out_dir / "manifesto.json").exists()


def test_main_round_manifest_failure_returns_1(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    def falha(*args: object, **kwargs: object) -> None:
        raise ManifestoError("sem espaço")

    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))
    monkeypatch.setattr(run_all.manifesto, "registrar_rodada", falha)

    # Act
    code = run_all.main()

    # Assert
    assert code == 1
    assert "sem espaço" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("passo", "etapa", "variante"),
    [
        ("preparacao", "prepare", None),
        ("chd", "chd", None),
        ("afc_especificidades", "afc_spec", None),
        ("similitude", "simi", None),
        ("lda", "lda", None),
        ("labbe", "labbe", None),
        ("emocoes", "emotions", None),
        ("extras_wordcloud", "extras", "wordcloud"),
        ("extras_ngrams", "extras", "ngrams_n2"),
        ("extras_ngrams3", "extras", "ngrams_n3"),
        ("extras_heatmap", "extras", "heatmap"),
        ("extras_yake", "extras", "yake_n3"),
        ("kwic_comida", "kwic", "comida"),
        ("relatorio", None, None),
    ],
)
def test_manifest_of_step_maps_each_run_all_step(
    passo: str, etapa: str | None, variante: str | None,
) -> None:
    assert run_all.manifesto_da_etapa(passo) == (
        None if etapa is None else (etapa, variante)
    )


@pytest.mark.parametrize(
    ("passo", "what", "n"),
    [("extras_ngrams", "ngrams", 2), ("extras_ngrams3", "ngrams", 3),
     ("extras_yake", "yake", 3)],
)
def test_manifest_variant_of_extras_matches_the_run_extras_naming(
    passo: str, what: str, n: int,
) -> None:
    """RNF-06 O nome que o run_all espera é o que o run_extras grava."""
    args = argparse.Namespace(what=what, n=n, query="", direction="right")

    assert run_all.manifesto_da_etapa(passo) == ("extras", run_extras._variante(args))


# ------------------------------ opções do estudo repassadas às etapas (D2 e D16)

#: Opções de configuração do estudo e o argumento delas para o run_prepare.
CONFIG_OPTIONS = {"--stopwords": "sw.txt", "--synonyms": "sin.csv",
                  "--expressions": "expr.txt"}


def test_main_passes_the_config_files_to_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    preflight_ok: None,
) -> None:
    # Arrange
    calls: dict[str, list[str]] = {}
    extra = [arg for pair in CONFIG_OPTIONS.items() for arg in pair]
    monkeypatch.setattr(sys, "argv", [*run_all_args, *extra])
    monkeypatch.setattr(run_all, "run_step", _capture_chd_args(calls))

    # Act
    run_all.main()

    # Assert
    prep_args = calls["preparacao"]
    for option, value in CONFIG_OPTIONS.items():
        assert prep_args[prep_args.index(option) + 1] == value


def test_main_without_config_files_leaves_the_options_out_of_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    preflight_ok: None,
) -> None:
    # Arrange
    calls: dict[str, list[str]] = {}
    monkeypatch.setattr(run_all, "run_step", _capture_chd_args(calls))

    # Act
    run_all.main()

    # Assert
    assert not set(CONFIG_OPTIONS) & set(calls["preparacao"])
    assert "--text-column" not in calls["preparacao"]


@pytest.mark.xfail(
    strict=True, raises=SystemExit,
    reason="D2: o run_all.py não tem --text-column e não o repassa ao run_prepare",
)
def test_main_passes_the_text_column_to_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    preflight_ok: None,
) -> None:
    # Arrange
    calls: dict[str, list[str]] = {}
    monkeypatch.setattr(sys, "argv", [*run_all_args, "--text-column", "depoimento"])
    monkeypatch.setattr(run_all, "run_step", _capture_chd_args(calls))

    # Act
    run_all.main()

    # Assert
    prep_args = calls["preparacao"]
    assert prep_args[prep_args.index("--text-column") + 1] == "depoimento"


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D16: o run_all.py chama o diagnóstico sem os arquivos do estudo",
)
def test_main_passes_the_config_files_to_the_check(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
) -> None:
    # Arrange: o diagnóstico e a paridade são trocados, e as etapas também
    received: list[object] = []

    def run_checks(*args: object, **kwargs: object) -> list[Check]:
        received.extend([*args, *kwargs.values()])
        return [Check("Python", Level.OK, "Python 3.12.13")]

    parity = ParityResult(ParityStatus.OK, dict(VERSIONS), ())
    monkeypatch.setattr(doctor, "run_checks", run_checks)
    monkeypatch.setattr(preflight, "run_parity", lambda work_dir: parity)
    monkeypatch.setattr(run_doctor, "load_doctor", lambda: doctor)
    monkeypatch.setattr(run_doctor, "load_preflight", lambda: preflight)
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))
    extra = [arg for pair in CONFIG_OPTIONS.items() for arg in pair]
    monkeypatch.setattr(sys, "argv", [*run_all_args, *extra])

    # Act
    run_all.main()

    # Assert: afirma pelos valores, não pelos nomes dos parâmetros
    assert set(CONFIG_OPTIONS.values()) <= {str(v) for v in received}


@pytest.mark.parametrize(
    "option", ["--uce-size", "--min-freq", "--n-classes", "--top", "--k"],
)
def test_main_with_a_number_below_one_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    capsys: pytest.CaptureFixture[str], option: str,
) -> None:
    """D18 O número inválido para antes da checagem e de qualquer etapa."""
    # Arrange
    calls: list[str] = []
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None, calls))
    monkeypatch.setattr(sys, "argv", [*run_all_args, option, "0"])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_all.main()

    # Assert
    assert stop.value.code == 2
    assert option in capsys.readouterr().err
    assert calls == []
