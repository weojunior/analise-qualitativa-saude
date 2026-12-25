# Requisitos: RNF-05, RNF-06, RNF-07, RNF-08, RN-15, RN-44, RN-45
"""Testes do orquestrador (run_all.py): código de saída e checagem do ambiente."""

from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import re
import shutil
import signal
import sys
import threading
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import _r_com_syuzhet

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
            (out_dir / "kwic" / "manifesto_kwic_comida_lemma.json").write_text(
                json.dumps({"avisos": ["aviso de teste"]}), encoding="utf-8",
            )
        return True

    monkeypatch.setattr(sys, "argv", [*run_all_args, "--kwic", "comida,enjoo"])
    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    run_all.main()

    # Assert
    por_nome = {e["etapa"]: e for e in _etapas_do_manifesto(out_dir)}
    assert por_nome["kwic_comida"]["manifesto"] == "kwic/manifesto_kwic_comida_lemma.json"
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
        ("kwic_comida", "kwic", "comida_lemma"),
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


def test_main_passes_the_text_column_to_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
    preflight_ok: None,
) -> None:
    """RNF-07 o run_all repassa a coluna de texto à preparação."""
    # Arrange
    calls: dict[str, list[str]] = {}
    monkeypatch.setattr(sys, "argv", [*run_all_args, "--text-column", "depoimento"])
    monkeypatch.setattr(run_all, "run_step", _capture_chd_args(calls))

    # Act
    run_all.main()

    # Assert
    prep_args = calls["preparacao"]
    assert prep_args[prep_args.index("--text-column") + 1] == "depoimento"


def test_main_passes_the_config_files_to_the_check(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str],
) -> None:
    """RNF-05 os arquivos do estudo chegam à checagem."""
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


# ------------------------------------------- passos do estudo (B6-4, D2)
#: Passos do run_all no corpus_synth com --kwic comida,enjoo, na ordem.
PASSOS_COM_KWIC = [
    "preparacao", "chd", "afc_especificidades", "similitude", "lda", "labbe",
    "emocoes", "extras_wordcloud", "extras_ngrams", "extras_ngrams3",
    "extras_heatmap", "extras_yake", "kwic_comida", "kwic_enjoo", "relatorio",
]


def _args(*extra: str) -> argparse.Namespace:
    return run_all.criar_parser().parse_args(["--corpus", "c", "--out", "o", *extra])


def test_criar_parser_keeps_the_run_all_defaults() -> None:
    # Act
    args = _args()

    # Assert
    assert (args.lang, args.uce_size, args.min_freq) == ("pt", 40, 3)
    assert (args.n_classes, args.selecao, args.top, args.k) == (4, "k", 60, 4)
    assert args.kwic == ""
    assert args.sem_checagem is False


def test_passos_do_estudo_lists_the_steps_in_the_run_all_order() -> None:
    """RN-44 A lista de passos que o caderno usa é a do run_all."""
    # Arrange
    args = _args("--kwic", "comida, enjoo,")

    # Act
    passos = run_all.passos_do_estudo(args, "o")

    # Assert
    assert [nome for nome, _, _ in passos] == PASSOS_COM_KWIC


def test_passos_do_estudo_keeps_the_arguments_of_each_step() -> None:
    # Arrange
    args = _args("--stopwords", "sw.txt", "--n-classes", "5", "--top", "80",
                 "--k", "6", "--kwic", "comida")

    # Act
    passos = {nome: (script, argumentos)
              for nome, script, argumentos in run_all.passos_do_estudo(args, "o")}

    # Assert
    assert passos["preparacao"] == ("run_prepare.py", [
        "--corpus", "c", "--out", "o", "--lang", "pt", "--uce-size", "40",
        "--min-freq", "3", "--stopwords", "sw.txt",
    ])
    assert passos["chd"] == ("run_chd.py", [
        "--prepared", "o", "--n-classes", "5", "--selecao", "k", "--stability",
    ])
    assert passos["similitude"] == ("run_simi.py", [
        "--prepared", "o", "--index", "cooccurrence", "--top", "80",
        "--layout", "fa2",
    ])
    assert passos["lda"] == ("run_lda.py", [
        "--prepared", "o", "--k", "6", "--level", "uce", "--stability",
        "--ktuning",
    ])
    assert passos["extras_ngrams3"] == ("run_extras.py", [
        "--prepared", "o", "--what", "ngrams", "--n", "3",
    ])
    assert passos["kwic_comida"] == ("run_kwic.py", [
        "--prepared", "o", "--query", "comida", "--sem-trechos",
    ])
    assert passos["relatorio"] == ("report.py", ["--prepared", "o"])


def test_passos_do_estudo_points_every_step_to_the_given_output() -> None:
    # Arrange
    args = _args()

    # Act
    passos = run_all.passos_do_estudo(args, "outra_saida")

    # Assert
    for _, _, argumentos in passos:
        opcao = "--out" if "--out" in argumentos else "--prepared"
        assert argumentos[argumentos.index(opcao) + 1] == "outra_saida"


def test_main_runs_the_steps_of_passos_do_estudo_in_order(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
) -> None:
    # Arrange
    chamadas: list[tuple[str, str, list[str]]] = []

    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        chamadas.append((name, script, script_args))
        return True

    monkeypatch.setattr(sys, "argv", [*run_all_args, "--kwic", "comida,enjoo"])
    monkeypatch.setattr(run_all, "run_step", passo)
    args = run_all.criar_parser().parse_args(
        [*run_all_args[1:], "--kwic", "comida,enjoo"],
    )

    # Act
    run_all.main()

    # Assert
    assert chamadas == run_all.passos_do_estudo(args, args.out)


def test_checar_ambiente_without_check_records_skip_and_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    def falhar(*args: object) -> None:
        raise AssertionError("--sem-checagem não roda a checagem")

    monkeypatch.setattr(run_all, "run_preflight", falhar)

    # Act
    ok, registro = run_all.checar_ambiente(_args("--sem-checagem"))

    # Assert
    assert ok is True
    assert registro["checagem"] == "pulada"


def test_checar_ambiente_passes_the_preflight_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_preflight", lambda *args: (False, {"x": 1}))

    # Act
    resultado = run_all.checar_ambiente(_args())

    # Assert
    assert resultado == (False, {"x": 1})


def test_preparar_saida_writes_the_record_and_returns_the_logs(
    out_dir: Path,
) -> None:
    # Arrange
    args = run_all.criar_parser().parse_args(["--corpus", "c", "--out", str(out_dir)])

    # Act
    logs = run_all.preparar_saida(args, dict(CHECKED_RECORD))

    # Assert
    assert logs == out_dir / "logs"
    assert logs.is_dir()
    registro = json.loads((out_dir / preflight.RECORD_NAME).read_text(encoding="utf-8"))
    assert registro == CHECKED_RECORD


# ------------------------------------------------ pseudonimização (RN-45)

#: Corpus sintético do repositório e dicionário sintético dos testes.
CORPUS_SYNTH = Path(__file__).resolve().parents[1] / "corpus_synth"
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Ids da planilha do teste de aceite, que só podem ir para a chave.
IDS_DA_PLANILHA = ("PARTICIPANTE_ZETA", "PARTICIPANTE_OMEGA")
#: Arquivos acrescentados ao corpus_synth no teste de aceite.
PLANILHA = "Respostas_Joana.csv"
LOTE = "Lote_Carlos.zip"
MEMBROS_DO_LOTE = ("Entrevista_Pedro.txt", "sub/Grupo_Lucia.txt")


def test_criar_parser_leaves_pseudonymization_off() -> None:
    # Act
    args = _args()

    # Assert
    assert args.pseudonimizar is False
    assert args.chave is None


def test_passos_do_estudo_passes_pseudonymization_only_to_the_preparation() -> None:
    """RN-45 A opção e a chave vão só à preparação."""
    # Arrange
    args = _args("--pseudonimizar", "--chave", "/guarda/chave.csv")

    # Act
    passos = run_all.passos_do_estudo(args, "o")

    # Assert
    prep = passos[0][2]
    assert prep[-3:] == ["--pseudonimizar", "--chave", "/guarda/chave.csv"]
    for _, _, argumentos in passos[1:]:
        assert "--pseudonimizar" not in argumentos
        assert "/guarda/chave.csv" not in argumentos


def test_passos_do_estudo_without_pseudonymization_keeps_the_preparation() -> None:
    """RN-45 Sem a opção, os argumentos da preparação ficam como antes."""
    # Act
    prep = run_all.passos_do_estudo(_args(), "o")[0][2]

    # Assert
    assert "--pseudonimizar" not in prep
    assert "--chave" not in prep


@pytest.mark.parametrize(
    "extra",
    [["--pseudonimizar"], ["--pseudonimizar", "--chave", "{out}/chave.csv"],
     ["--pseudonimizar", "--chave", "{corpus}/chave.csv"],
     ["--chave", "{raiz}/chave.csv"],
     ["--pseudonimizar", "--chave", "{raiz}/uma_pasta"],
     ["--pseudonimizar", "--chave", "{raiz}/repo/chave.csv"]],
    ids=["sem-chave", "na-saida", "no-corpus", "chave-sem-opcao", "pasta",
         "no-git"],
)
def test_main_refuses_the_key_before_the_check_and_the_output(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], tmp_path: Path,
    out_dir: Path, capsys: pytest.CaptureFixture[str], extra: list[str],
) -> None:
    """RN-45 RNF-08 Chave inválida para com ERRO e código 2, sem criar a saída."""
    # Arrange
    calls: list[str] = []
    checks: list[bool] = []
    (tmp_path / "uma_pasta").mkdir()
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    monkeypatch.setattr(
        run_all, "checar_ambiente", lambda args: checks.append(True) or (True, {}),
    )
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None, calls))
    extra = [a.format(out=out_dir, corpus=tmp_path / "corpus", raiz=tmp_path)
             for a in extra]
    monkeypatch.setattr(sys, "argv", [*run_all_args, *extra])

    # Act
    code = run_all.main()

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert checks == [] and calls == []
    assert not out_dir.exists()


def _texto_do_arquivo(arquivo: Path) -> str:
    """Conteúdo para a busca de nomes, com as imagens embutidas decodificadas.

    Em milhões de letras de base64, um nome curto aparece por acaso.
    """
    texto = arquivo.read_bytes().decode("utf-8", errors="replace")
    return re.sub(
        r"base64,([A-Za-z0-9+/=]+)",
        lambda m: base64.b64decode(m[1]).decode("utf-8", errors="replace"), texto)


def _corpus_de_aceite(pasta: Path) -> list[str]:
    """Copia o corpus_synth e acrescenta uma planilha com id e um .zip.

    Todo documento ganha a variável ``tema``, do metadata.csv ou da planilha,
    porque a AFC não aceita variável que falta em parte das UCIs.

    Returns:
        Os nomes, nomes base e ids que não podem aparecer na saída.
    """
    shutil.copytree(CORPUS_SYNTH, pasta)
    textos = [p.read_text(encoding="utf-8") for p in sorted(pasta.glob("*.txt"))]
    with (pasta / PLANILHA).open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(["id", "tema", "texto"])
        for ident, texto in zip(IDS_DA_PLANILHA, textos):
            escritor.writerow([ident, "familia", " ".join(texto.split())])
    with zipfile.ZipFile(pasta / LOTE, "w") as lote:
        for membro, texto in zip(MEMBROS_DO_LOTE, textos[2:]):
            lote.writestr(membro, texto)
    with (pasta / "metadata.csv").open("a", encoding="utf-8") as metadata:
        for membro in MEMBROS_DO_LOTE:
            metadata.write(f"{Path(membro).name},sintomas\n")
    nomes = [p.name for p in pasta.iterdir()] + [m for m in MEMBROS_DO_LOTE]
    proibidos = {*nomes, *(Path(n).stem for n in nomes), *IDS_DA_PLANILHA}
    # "metadata" é palavra comum do relatório; o nome do arquivo inteiro vale
    proibidos.discard("metadata")
    return sorted(proibidos)


def test_run_all_pseudonimizado_nao_grava_nome_de_arquivo_do_corpus(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 Teste de aceite: nenhum arquivo da saída, logs inclusive, traz nome
    de arquivo, nome base ou id de planilha do corpus.

    Sem o R e o syuzhet (job ``pytest`` do CI), só a etapa das emoções falha, e
    a varredura vale para as demais saídas.
    """
    # Arrange
    corpus = tmp_path / "corpus"
    proibidos = _corpus_de_aceite(corpus)
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    monkeypatch.setenv("LABIIALEX_DICT", str(dicionario))
    saida = tmp_path / "saida"
    chave = tmp_path / "guarda" / "chave.csv"
    monkeypatch.setattr(sys, "argv", [
        "run_all.py", "--corpus", str(corpus), "--out", str(saida),
        "--min-freq", "1", "--kwic", "comida", "--sem-checagem",
        "--pseudonimizar", "--chave", str(chave),
    ])

    # Act
    code = run_all.main()

    # Assert
    texto_da_chave = chave.read_text(encoding="utf-8")
    for ident in IDS_DA_PLANILHA:
        assert f";{PLANILHA};{ident}\n" in texto_da_chave
    assert f";{LOTE}/{MEMBROS_DO_LOTE[1]};\n" in texto_da_chave
    # o caminho da chave também não pode ir para a saída (logs inclusive)
    proibidos = [*proibidos, str(chave), chave.name]
    achados = []
    arquivos = [a for a in saida.rglob("*") if a.is_file()]
    # sem diferenciar caixa: o preprocessador baixa a caixa do texto
    procurados = [nome.casefold() for nome in proibidos]
    for arquivo in arquivos:
        conteudo = _texto_do_arquivo(arquivo).casefold()
        nome_do_arquivo = arquivo.name.casefold()
        achados += [(arquivo.relative_to(saida).as_posix(), nome)
                    for nome in procurados if nome in conteudo]
        achados += [(arquivo.name, nome) for nome in procurados
                    if nome in nome_do_arquivo]
    assert achados == []
    assert (saida / "logs" / "preparacao.log").is_file()
    # ALI E01-E04, FAM E05-E08, Lote E09, Respostas E10, SIN E11-E14
    meta = (saida / "uce_meta.csv").read_text(encoding="utf-8")
    assert "E10_lin0002" in meta and "E09_02" in meta
    falhas = [linha for linha in capsys.readouterr().out.splitlines()
              if "[FALHOU]" in linha]
    if _r_com_syuzhet():
        assert code == 0, falhas
    else:
        assert code == 1
        assert len(falhas) == 1 and falhas[0].endswith("emocoes.log"), falhas


def test_run_all_with_unwritable_key_stops_without_the_key_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 RNF-08 Chave que não pode ser gravada: ERRO e código 2 na
    preparação, sem traceback e sem o caminho da chave no console nem em logs/."""
    # Arrange
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("como root, a permissão da pasta não impede a gravação")
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_SYNTH, corpus)
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir()
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    monkeypatch.setenv("LABIIALEX_DICT", str(dicionario))
    trancada = tmp_path / "trancada"
    trancada.mkdir()
    trancada.chmod(0o555)
    chave = trancada / "segredo_chave.csv"
    saida = tmp_path / "saida"
    monkeypatch.setattr(sys, "argv", [
        "run_all.py", "--corpus", str(corpus), "--out", str(saida),
        "--sem-checagem", "--pseudonimizar", "--chave", str(chave),
    ])

    # Act
    try:
        code = run_all.main()
    finally:
        trancada.chmod(0o755)

    # Assert
    console = capsys.readouterr()
    log = (saida / "logs" / "preparacao.log").read_text(encoding="utf-8")
    assert code == 1
    assert "ERRO: " in log
    assert "Traceback" not in log
    for texto in (log, console.out, console.err):
        assert "segredo_chave" not in texto
        assert "trancada" not in texto
    assert not chave.exists()


# --------------------------------------- rodada na pasta usada (F5-03 a F5-10)


def _gravar_manifesto(pasta: Path, etapa: str, data: str) -> None:
    caminho = pasta / manifesto.caminho_relativo_manifesto(etapa)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps({"etapa": etapa, "data": data}), encoding="utf-8")


@pytest.fixture
def rodada_anterior(out_dir: Path) -> Path:
    """Pasta de saída com o que sobra de uma rodada que terminou."""
    out_dir.mkdir()
    for nome in ("prepared.json", "corpus_iramuteq.txt", "dtm.csv", "report.html",
                 "manifesto.json", "checagem_ambiente.json"):
        (out_dir / nome).write_text(f"{nome} anterior", encoding="utf-8")
    _gravar_manifesto(out_dir, "prepare", "2026-01-01T10:00:00-03:00")
    return out_dir


@pytest.mark.parametrize("saida", ["igual", "atalho", "arquivo", "dentro_de_arquivo"])
def test_main_with_an_unusable_output_stops_before_the_check(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], saida: str,
) -> None:
    """RNF-08 A saída igual ao corpus e a que é arquivo param com código 2."""
    # Arrange
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "a.txt").write_text("x", encoding="utf-8")
    (tmp_path / "atalho").symlink_to(corpus)
    (tmp_path / "arquivo").write_text("x", encoding="utf-8")
    alvo = {"igual": corpus, "atalho": tmp_path / "atalho",
            "arquivo": tmp_path / "arquivo",
            "dentro_de_arquivo": tmp_path / "arquivo" / "out"}[saida]
    monkeypatch.setattr(run_all, "run_preflight", lambda *args: (True, {}))
    monkeypatch.setattr(run_all, "run_step", _fake_run_step(None))
    monkeypatch.setattr(sys, "argv", ["run_all.py", "--corpus", str(corpus),
                                      "--out", str(alvo)])

    # Act
    codigo = run_all.main()

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert sorted(p.name for p in corpus.iterdir()) == ["a.txt"]


def test_main_removes_the_old_report_only_after_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    rodada_anterior: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    vistos: dict[str, bool] = {}

    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        vistos[name] = (rodada_anterior / "report.html").exists()
        return name != "relatorio"

    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    codigo = run_all.main()

    # Assert: o relatório falhou, e o antigo não fica no lugar dele
    saida = capsys.readouterr().out
    assert codigo == 1
    assert vistos["preparacao"] and not vistos["chd"]
    assert not (rodada_anterior / "report.html").exists()
    assert saida.count(">>> AVISO") == 1
    assert "Relatório:" not in saida


def test_main_with_failed_preparation_keeps_the_previous_round(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    rodada_anterior: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a preparação falha depois de regravar o primeiro arquivo
    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        (rodada_anterior / "corpus_iramuteq.txt").write_text("novo", encoding="utf-8")
        return False

    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    codigo = run_all.main()

    # Assert
    saida = capsys.readouterr().out
    assert codigo == 1
    for nome in ("report.html", "dtm.csv", "manifesto.json",
                 "checagem_ambiente.json"):
        conteudo = (rodada_anterior / nome).read_text(encoding="utf-8")
        assert conteudo == f"{nome} anterior"
    assert "ainda tem os resultados da rodada anterior" in saida
    avisos = [linha for linha in saida.splitlines() if ">>> AVISO" in linha]
    assert len(avisos) == 1
    assert "corpus_iramuteq.txt" in avisos[0] and "dtm.csv" not in avisos[0]


def test_main_writes_the_round_manifest_before_the_report(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path,
) -> None:
    """RNF-06 O relatório lê do manifesto da rodada as etapas que falharam."""
    # Arrange
    antes: list[dict[str, Any]] = []

    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        if name == "relatorio":
            antes.extend(_etapas_do_manifesto(out_dir))
        return name != "emocoes"

    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    run_all.main()

    # Assert
    assert [e["etapa"] for e in antes if not e["ok"]] == ["emocoes"]
    assert "relatorio" not in [e["etapa"] for e in antes]
    assert _etapas_do_manifesto(out_dir)[-1]["etapa"] == "relatorio"


def test_main_round_manifest_does_not_cite_the_old_manifest_of_a_failed_step(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    rodada_anterior: Path,
) -> None:
    # Arrange
    _gravar_manifesto(rodada_anterior, "emotions", "2026-01-01T10:01:00-03:00")
    monkeypatch.setattr(run_all, "run_step", _fake_run_step("emocoes"))

    # Act
    run_all.main()

    # Assert
    emocoes = next(e for e in _etapas_do_manifesto(rodada_anterior)
                   if e["etapa"] == "emocoes")
    assert emocoes == {"etapa": "emocoes", "ok": False, "manifesto": None}


def _interromper_em(etapa: str) -> Callable[[str, str, list[str], Path], bool]:
    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        if name == etapa:
            raise KeyboardInterrupt
        return True

    return passo


def test_main_interrupted_writes_the_partial_manifest_and_returns_130(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    out_dir: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    monkeypatch.setattr(run_all, "run_step", _interromper_em("similitude"))

    # Act
    codigo = run_all.main()

    # Assert
    assert codigo == 130
    assert "Interrompido na etapa similitude" in capsys.readouterr().out
    assert [(e["etapa"], e["ok"]) for e in _etapas_do_manifesto(out_dir)] == [
        ("preparacao", True), ("chd", True), ("afc_especificidades", True),
        ("similitude", False)]


def test_main_interrupted_in_the_preparation_keeps_the_previous_round(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    rodada_anterior: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(run_all, "run_step", _interromper_em("preparacao"))
    assert run_all.main() == 130
    assert "ainda tem os resultados da rodada anterior" in capsys.readouterr().out
    for nome in ("manifesto.json", "checagem_ambiente.json"):
        anterior = (rodada_anterior / nome).read_text(encoding="utf-8")
        assert anterior == f"{nome} anterior"


@pytest.mark.parametrize("falha", ["preparacao", None])
def test_main_replaces_the_check_record_only_after_the_preparation(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
    rodada_anterior: Path, falha: str | None,
) -> None:
    """R1-09 Pasta de versão sem o registro também volta a ficar sem ele."""
    # Arrange
    registro = rodada_anterior / "checagem_ambiente.json"
    registro.unlink()
    vistos: list[bool] = []

    def passo(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
        vistos.append(registro.exists())   # a preparação lê as versões do R
        return name != falha

    monkeypatch.setattr(run_all, "run_step", passo)

    # Act
    run_all.main()

    # Assert
    assert vistos[0]
    assert registro.exists() is (falha is None)


def test_main_interrupted_in_the_check_returns_130_without_output(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], out_dir: Path,
) -> None:
    def checagem(*args: object) -> tuple[bool, dict[str, Any]]:
        raise KeyboardInterrupt

    monkeypatch.setattr(run_all, "run_preflight", checagem)
    assert run_all.main() == 130
    assert not out_dir.exists()


def test_run_step_interrupted_ends_the_process_of_the_step(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """O processo da etapa recebe o sinal e termina antes de o run_all sair."""
    # Arrange: a etapa anota o PID, e o SIGINT chega só ao processo do teste
    pid = tmp_path / "pid"
    script = tmp_path / "etapa.py"
    script.write_text(
        "import os, pathlib, sys, time\n"
        "destino = pathlib.Path(sys.argv[1])\n"
        "print('até aqui', flush=True)\n"
        "destino.with_suffix('.tmp').write_text(str(os.getpid()))\n"
        "destino.with_suffix('.tmp').rename(destino)\n"
        "time.sleep(60)\n", encoding="utf-8")
    monkeypatch.setattr(run_all, "HERE", tmp_path)

    def interromper() -> None:
        while not pid.exists():
            time.sleep(0.02)
        os.kill(os.getpid(), signal.SIGINT)

    vigia = threading.Thread(target=interromper, daemon=True)
    # a suíte iniciada com & num script herda o Ctrl+C ignorado
    anterior = signal.signal(signal.SIGINT, signal.default_int_handler)

    # Act
    try:
        vigia.start()
        with pytest.raises(KeyboardInterrupt):
            run_all.run_step("etapa", "etapa.py", [str(pid)], tmp_path)
    finally:
        signal.signal(signal.SIGINT, anterior)

    # Assert
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text(encoding="utf-8")), 0)
    log = (tmp_path / "etapa.log").read_text(encoding="utf-8")
    assert log.startswith("até aqui\n")
    assert log.endswith(run_all.MSG_LOG_INTERROMPIDO)


@pytest.mark.parametrize(("passo", "log"), [
    ("chd", "chd"), ("extras_ngrams3", "extras_ngrams3"),
    ("kwic_comida", "kwic_comida"), ("kwic_comer/beber", "kwic_comer_beber"),
    ("kwic_Sonda Nasal", "kwic_sonda_nasal"),
])
def test_nome_do_log_follows_the_csv_of_the_query(passo: str, log: str) -> None:
    """RN-15 A barra do termo não vira pasta no caminho do log."""
    assert run_all.nome_do_log(passo) == log


@pytest.mark.parametrize("letra", ["x", "ç"])
def test_nome_do_log_of_a_long_query_is_cut_without_collision(letra: str) -> None:
    """R1-05 O disco recusa nome acima de 255 bytes."""
    nomes = [run_all.nome_do_log(f"kwic_{letra * 300}{fim}") for fim in "ab"]
    assert nomes[0] != nomes[1]
    assert all(len(nome.encode("utf-8")) <= 120 for nome in nomes)
    assert all(nome.startswith(f"kwic_{letra * 20}") for nome in nomes)


def test_run_step_with_a_log_that_cannot_be_written_counts_as_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: no lugar do log há uma pasta
    (tmp_path / "etapa.py").write_text("print('OK')\n", encoding="utf-8")
    (tmp_path / "etapa.log").mkdir()
    monkeypatch.setattr(run_all, "HERE", tmp_path)

    # Act and assert
    assert not run_all.run_step("etapa", "etapa.py", [], tmp_path)
    assert "[FALHOU] o log etapa.log não pôde ser gravado" in capsys.readouterr().out


def test_main_interrupted_between_steps_ends_without_traceback(
    monkeypatch: pytest.MonkeyPatch, run_all_args: list[str], preflight_ok: None,
) -> None:
    """O segundo Ctrl+C, enquanto o manifesto parcial é gravado."""
    def gravar(*args: object, **opcoes: object) -> bool:
        raise KeyboardInterrupt

    monkeypatch.setattr(run_all, "run_step", _interromper_em("chd"))
    monkeypatch.setattr(run_all, "gravar_manifesto_da_rodada", gravar)
    assert run_all.main() == 130
