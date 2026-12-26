# Requisitos: RNF-08, RN-26, RN-40, RN-54
"""Testes do run_chd.py: Rscripts, referência R ausente, CHD sem divisão,
seleção de classes do IRaMuTeQ, linha de UCEs classificadas, contagem do
aviso de qui-quadrado frágil e gravação do perfil oficial."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import reinert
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
    out = capsys.readouterr().out
    assert "seguindo só com Python" in out
    assert ("O R não foi encontrado neste computador. Instale o R ou siga sem a "
            "conferência.") in out


def test_main_with_single_class_writes_characteristic_terms_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: 6 UCEs iguais, que nenhum corte separa
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(6)]
    (tmp_path / "prepared.json").write_text("{}", encoding="utf-8")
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
    (tmp_path / "prepared.json").write_text("{}", encoding="utf-8")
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
    (prepared / "prepared.json").write_text("{}", encoding="utf-8")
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
    reason = run_chd.stability_skip_reason(1, 71)

    # Assert
    assert reason is not None
    assert "pelo menos 2" in reason


def test_stability_skip_reason_with_two_classes_returns_none() -> None:
    # Act
    reason = run_chd.stability_skip_reason(2, 71)

    # Assert
    assert reason is None


# ------------------------------------------- seleção do IRaMuTeQ e UCEs classificadas
#: Matriz congelada do corpus sintético (60 UCEs com forma).
SYNTH_DTM = Path(__file__).resolve().parent / "fixtures" / "synth" / "dtm.csv"
SYNTH_META = Path(__file__).resolve().parent / "fixtures" / "synth" / "uce_meta.csv"
#: UCEs sem forma ativa, que a preparação grava no uce_meta.csv e tira da matriz.
UCES_WITHOUT_FORM = ["SEM01__uce0000", "SEM01__uce0001"]


def _write_synth_prepared(prepared: Path) -> None:
    """Grava a matriz sintética e um uce_meta.csv com 2 UCEs sem forma a mais."""
    (prepared / "prepared.json").write_text("{}", encoding="utf-8")
    (prepared / "dtm.csv").write_text(
        SYNTH_DTM.read_text(encoding="utf-8"), encoding="utf-8")
    extra = "".join(f"{u};SEM01;alimentacao;3;0\n" for u in UCES_WITHOUT_FORM)
    (prepared / "uce_meta.csv").write_text(
        SYNTH_META.read_text(encoding="utf-8") + extra, encoding="utf-8")


def _run_synth(
    monkeypatch: pytest.MonkeyPatch, prepared: Path, *extra: str,
    r_reference: object = None,
) -> int:
    """Roda o main do run_chd na matriz sintética, com o R imitado."""
    _write_synth_prepared(prepared)
    fake = r_reference if r_reference is not None else (lambda *args: None)
    monkeypatch.setattr(run_chd, "run_r_reference", fake)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(prepared), *extra,
    ])
    return run_chd.main()


def _comparison(prepared: Path) -> dict:
    return json.loads(
        (prepared / "chd" / "comparison.json").read_text(encoding="utf-8"))


def test_selection_summary_in_k_mode_counts_uces_without_form() -> None:
    # Act
    summary = run_chd.selection_summary(6, np.array([1, 1, 2, 0]))

    # Assert
    assert summary == {"n_uce_total": 6, "classificadas": 3, "percentual": 50.0,
                       "fora_mincl": 0, "fora_falta_de_forma": 3}


def test_selection_summary_in_iramuteq_mode_splits_mincl_and_missing_form() -> None:
    # Act
    summary = run_chd.selection_summary(
        8, np.array([1, 0, 2, 0, 0]), np.array([1, 2, 3, 4, 0]))

    # Assert
    assert summary == {"n_uce_total": 8, "classificadas": 2, "percentual": 25.0,
                       "fora_mincl": 2, "fora_falta_de_forma": 4}


def test_classified_line_in_k_mode_uses_decimal_comma() -> None:
    # Arrange
    summary = {"n_uce_total": 381, "classificadas": 378, "percentual": 99.2,
               "fora_mincl": 0, "fora_falta_de_forma": 3}

    # Act
    line = run_chd.classified_line(summary, run_chd.SELECTION_K)

    # Assert
    assert line == "378 de 381 UCEs classificadas (99,2%)."


def test_classified_line_in_iramuteq_mode_tells_why_uces_left() -> None:
    # Arrange
    summary = {"n_uce_total": 555, "classificadas": 491, "percentual": 88.5,
               "fora_mincl": 64, "fora_falta_de_forma": 0}

    # Act
    line = run_chd.classified_line(summary, run_chd.SELECTION_IRAMUTEQ)

    # Assert
    assert line == ("491 de 555 UCEs classificadas (88,5%). 64 saíram pelo mincl "
                    "e 0 por falta de forma.")


def test_main_in_iramuteq_mode_writes_selection_block(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq")

    # Assert
    selection = _comparison(tmp_path)["selecao"]
    phase1 = selection.pop("classes_fase1")
    assert selection == {
        "modo": "iramuteq", "nbcl_p1": 10, "mincl": 6, "mincl_automatico": True,
        "n_uce_total": 62, "classificadas": 47, "percentual": 75.8,
        "fora_mincl": 13, "fora_falta_de_forma": 2,
    }
    assert len(phase1) == 10
    assert sum(phase1.values()) == 60


def test_main_in_k_mode_writes_selection_block(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    assert _comparison(tmp_path)["selecao"] == {
        "modo": "k", "n_classes_pedido": 3, "n_uce_total": 62,
        "classificadas": 60, "percentual": 96.8, "fora_mincl": 0,
        "fora_falta_de_forma": 2,
    }


def test_main_in_iramuteq_mode_prints_classified_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq")

    # Assert
    out = capsys.readouterr().out
    assert ("[Python] CHD de Reinert, seleção do IRaMuTeQ (10 classes terminais "
            "na fase 1, mincl automático 6) ...") in out
    assert ("[Python] 47 de 62 UCEs classificadas (75,8%). 13 saíram pelo mincl "
            "e 2 por falta de forma.") in out


def test_main_in_k_mode_prints_classified_line(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    assert "[Python] 60 de 62 UCEs classificadas (96,8%)." in capsys.readouterr().out


def test_main_in_iramuteq_mode_writes_selected_classes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq")

    # Assert
    classes = pd.read_csv(tmp_path / "chd" / "chd_classes.csv", sep=";")
    cmp = _comparison(tmp_path)
    assert cmp["python"]["n_classes"] == 6
    assert int((classes["classe_py"] == 0).sum()) == 13


def test_main_in_iramuteq_mode_with_explicit_mincl_uses_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq", "--mincl", "10")

    # Assert
    selection = _comparison(tmp_path)["selecao"]
    assert selection["mincl"] == 10
    assert selection["mincl_automatico"] is False


def test_main_in_iramuteq_mode_without_class_reaching_mincl_returns_1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq",
                      "--mincl", "100")

    # Assert
    assert code == 1
    assert "Nenhuma classe da fase 1 tem 100 UCEs" in capsys.readouterr().out


def test_main_in_iramuteq_mode_passes_nbcl_p1_and_mincl_to_r(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    calls: list[tuple] = []

    def fake_r(*args: object) -> None:
        calls.append(args)

    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq",
               r_reference=fake_r)

    # Assert
    assert len(calls) == 1
    assert calls[0][2:] == (10, tmp_path / "chd", 6)


def test_main_in_k_mode_calls_r_without_mincl(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    calls: list[tuple] = []

    def fake_r(*args: object) -> None:
        calls.append(args)

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3", r_reference=fake_r)

    # Assert
    assert calls[0][2:] == (3, tmp_path / "chd")


def test_run_r_reference_with_mincl_passes_it_to_driver(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    calls: list[tuple] = []

    def fake_rscript(*args: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, "", "")

    monkeypatch.setattr(run_chd, "run_rscript", fake_rscript)

    # Act
    run_chd.run_r_reference(tmp_path, tmp_path / "dtm.csv", 10, tmp_path, 6)

    # Assert
    assert calls[0][3] == "10"
    assert calls[0][-1] == "6"


def test_run_r_reference_without_mincl_keeps_driver_arguments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    calls: list[tuple] = []

    def fake_rscript(*args: object) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(args, 1, "", "")

    monkeypatch.setattr(run_chd, "run_rscript", fake_rscript)

    # Act
    run_chd.run_r_reference(tmp_path, tmp_path / "dtm.csv", 3, tmp_path)

    # Assert
    assert len(calls[0]) == 6


@pytest.mark.parametrize(
    "extra", [("--nbcl-p1", "1"), ("--mincl", "-1")],
    ids=["nbcl_p1_abaixo_de_2", "mincl_negativo"],
)
def test_main_rejects_invalid_selection_arguments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: tuple[str, str],
) -> None:
    # Act / Assert
    with pytest.raises(SystemExit):
        _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq", *extra)


def test_main_in_iramuteq_mode_draws_only_selected_classes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    drawn: list[object] = []

    def fake_render(result: object, path: Path) -> Path:
        drawn.append(result)
        return path

    monkeypatch.setattr(run_chd, "render_dendrogram", fake_render)

    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq")

    # Assert
    leaves = [n for n in drawn[0].tree if n["children"] is None]
    assert sorted(n["label"] for n in leaves) == [1, 2, 3, 4, 5, 6]


def test_main_in_iramuteq_mode_stability_records_classes_by_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq", "--stability")

    # Assert
    stability = _comparison(tmp_path)["stability"]
    assert stability["n_classes_by_run"] == [7, 6, 7, 6, 7, 6, 7, 6]


def test_main_in_iramuteq_mode_has_no_requested_classes_warning(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--selecao", "iramuteq")

    # Assert
    assert not any(w.startswith("Atingiu")
                   for w in _comparison(tmp_path)["warnings"])


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [("--n-classes", "0"), ("--nbcl-p1", "abc"), ("--mincl", "-1"),
     ("--min-class-size", "-1")],
)
def test_main_with_invalid_number_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RNF-08 número fora do intervalo para no argparse, com código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(tmp_path / "nao_existe"), opcao, valor,
    ])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_chd.main()

    # Assert
    err = capsys.readouterr().err
    assert stop.value.code == 2
    assert opcao in err
    assert "Traceback" not in err


#: UCEs de dois blocos que a CHD separa em 2 classes de 6.
DOIS_BLOCOS = [f"ALI01__uce{i:04d}" for i in range(12)]


def _write_dois_blocos(prepared: Path) -> None:
    """Grava 12 UCEs: 6 só com ``_ctx`` e ``2024``, 6 com ``enjoo`` e ``dose``."""
    (prepared / "prepared.json").write_text("{}", encoding="utf-8")
    linhas = [
        f"{u};1;1;0;0\n" if i < 6 else f"{u};0;0;1;1\n"
        for i, u in enumerate(DOIS_BLOCOS)
    ]
    (prepared / "dtm.csv").write_text(
        "uce_id;2024;_ctx;dose;enjoo\n" + "".join(linhas), encoding="utf-8")
    (prepared / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in DOIS_BLOCOS),
        encoding="utf-8")


def test_main_with_single_class_writes_rotulos_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_main(monkeypatch, tmp_path, "--n-classes", "1")

    # Assert
    csv_path = tmp_path / "chd" / "rotulos_classes.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        "classe;n_uce;rotulo;termos",
    ]


def test_main_writes_rotulos_and_warns_class_without_label(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    _write_dois_blocos(tmp_path)
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(tmp_path), "--n-classes", "2",
    ])

    # Act
    code = run_chd.main()

    # Assert
    chd = tmp_path / "chd"
    rotulos = pd.read_csv(chd / "rotulos_classes.csv", sep=";", dtype=str,
                          keep_default_na=False, encoding="utf-8")
    classes = pd.read_csv(chd / "chd_classes.csv", sep=";", encoding="utf-8")
    por_rotulo = dict(zip(rotulos["rotulo"], rotulos["classe"]))
    sem_rotulo = por_rotulo[""]
    assert code == 0
    assert list(rotulos.columns) == ["classe", "n_uce", "rotulo", "termos"]
    assert rotulos["classe"].tolist() == ["1", "2"]
    assert set(rotulos["rotulo"]) == {"dose / enjoo", ""}
    assert rotulos["n_uce"].tolist() == [
        str(n) for n in classes["classe_py"].value_counts().sort_index()
    ]
    assert f">>> AVISO: classe {sem_rotulo} sem forma positiva" in (
        capsys.readouterr().out)


def test_fragile_counts_leave_out_forms_absent_from_class() -> None:
    # Arrange: na classe 1, uma forma presente e uma ausente, as duas frágeis
    terms = {
        1: [
            reinert.CharacteristicTerm("dose", 9.0, "+", 3, 3, min_expected=1.5),
            reinert.CharacteristicTerm("sono", 6.0, "-", 0, 3, min_expected=1.5),
            reinert.CharacteristicTerm("fome", 5.0, "-", 1, 9, min_expected=2.0),
            reinert.CharacteristicTerm("mãe", 4.0, "+", 6, 8, min_expected=6.0),
        ],
        2: [reinert.CharacteristicTerm("dose", 9.0, "-", 0, 3, min_expected=1.5)],
    }

    # Act
    counts = run_chd.fragile_counts(terms)

    # Assert: a forma de n_classe 0 fica fora, como antes do antiperfil
    assert counts == {1: 2, 2: 0}


def test_main_fragile_warning_leaves_out_forms_absent_from_class(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: dois blocos de 6 UCEs, comida só no primeiro e enjoo só no
    # segundo. Em cada classe, a forma presente (+) e a ausente (-) têm
    # qui-quadrado 12 e célula esperada 3, as duas frágeis.
    uce_ids = [f"ALI01__uce{i:04d}" for i in range(12)]
    (tmp_path / "prepared.json").write_text("{}", encoding="utf-8")
    (tmp_path / "dtm.csv").write_text(
        "uce_id;comida;enjoo\n"
        + "".join(f"{u};{int(i < 6)};{int(i >= 6)}\n" for i, u in enumerate(uce_ids)),
        encoding="utf-8")
    (tmp_path / "uce_meta.csv").write_text(
        "uce_id;tema\n" + "".join(f"{u};alimentacao\n" for u in uce_ids),
        encoding="utf-8")
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(tmp_path), "--n-classes", "2",
    ])

    # Act
    run_chd.main()

    # Assert: só a forma presente de cada classe entra no aviso
    terms = pd.read_csv(tmp_path / "chd" / "characteristic_terms.csv", sep=";")
    cmp = json.loads(
        (tmp_path / "chd" / "comparison.json").read_text(encoding="utf-8"))
    fragile = [w for w in cmp["warnings"] if "χ² frágil" in w]
    assert (terms["n_classe"] == 0).sum() == 2
    assert len(fragile) == 1
    assert fragile[0].startswith("2 formas características")
    assert fragile[0].endswith("Por classe: C1:1, C2:1")


# --------------------------------------------- perfil oficial (chd/perfil_oficial.csv)
#: Cabeçalho do ``chd/perfil_oficial.csv``.
CABECALHO_PERFIL_OFICIAL = "classe;tipo;n_classe;n_total;percentual;qui2;forma;p_valor"


def _linhas_esperadas_dois_blocos(
    prepared: Path, perfil_a: list[str], perfil_b: list[str],
) -> list[str]:
    """Linhas do perfil oficial dos dois blocos, com o p-valor do qui2 12.

    Em cada classe, as 2 formas do bloco dela têm qui2 +12 e as 2 do outro
    bloco -12: todo o perfil empata, e a ordem é a das linhas de x.

    Args:
        prepared: pasta da rodada, de onde sai a classe de cada bloco.
        perfil_a: formas do bloco de ``2024`` e ``_ctx``, na ordem esperada.
        perfil_b: formas do bloco de ``dose`` e ``enjoo``, na ordem esperada.
    """
    from scipy.stats import chi2

    classes = pd.read_csv(prepared / "chd" / "chd_classes.csv", sep=";")
    classe_a = int(classes["classe_py"].iloc[0])
    p_valor = repr(float(chi2.sf(12.0, 1)))
    linhas = []
    for classe in (1, 2):
        dentro, fora = ((perfil_a, perfil_b) if classe == classe_a
                        else (perfil_b, perfil_a))
        linhas += [f"{classe};perfil;6;6;100;12;{f};{p_valor}" for f in dentro]
        linhas += [f"{classe};antiperfil;0;6;0;-12;{f};{p_valor}" for f in fora]
    return linhas


def _rodar_dois_blocos(
    monkeypatch: pytest.MonkeyPatch, prepared: Path, forms_csv: str | None,
) -> int:
    """Roda o main com 2 classes nos dois blocos e, se dado, um forms.csv."""
    _write_dois_blocos(prepared)
    if forms_csv is not None:
        (prepared / "forms.csv").write_text(forms_csv, encoding="utf-8")
    monkeypatch.setattr(run_chd, "run_r_reference", lambda *args: None)
    monkeypatch.setattr(sys, "argv", [
        "run_chd.py", "--prepared", str(prepared), "--n-classes", "2",
    ])
    return run_chd.main()


def test_main_with_single_class_writes_perfil_oficial_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-40 sem divisão da CHD, o perfil oficial sai só com o cabeçalho."""
    # Act
    _run_main(monkeypatch, tmp_path, "--n-classes", "1")

    # Assert
    csv_path = tmp_path / "chd" / "perfil_oficial.csv"
    assert csv_path.read_text(encoding="utf-8").splitlines() == [
        CABECALHO_PERFIL_OFICIAL,
    ]


def test_main_writes_perfil_oficial_in_forms_csv_frequency_order(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-40 o empate segue a coluna frequencia do forms.csv, não o n_uce."""
    # Arrange: ordem oficial 2024 (9), dose (8), enjoo (7), _ctx (6). Pelo
    # n_uce (6 em todas) ou pela presença, o empate iria pela forma
    # decrescente (_ctx antes de 2024, enjoo antes de dose), a ordem inversa.
    forms_csv = ("forme;frequencia;n_uce\n2024;9;6\n_ctx;6;6\ndose;8;6\n"
                 "enjoo;7;6\n")

    # Act
    code = _rodar_dois_blocos(monkeypatch, tmp_path, forms_csv)

    # Assert
    texto = (tmp_path / "chd" / "perfil_oficial.csv").read_text(encoding="utf-8")
    assert code == 0
    assert texto.splitlines() == [CABECALHO_PERFIL_OFICIAL] + (
        _linhas_esperadas_dois_blocos(tmp_path, ["2024", "_ctx"],
                                      ["dose", "enjoo"]))
    assert "forms.csv ausente" not in capsys.readouterr().out


def test_main_without_forms_csv_orders_perfil_oficial_by_presence_and_warns(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-40 sem forms.csv, a ordem usa a presença por UCE, com aviso."""
    # Act: todas as formas em 6 UCEs, e o empate vai pela forma decrescente
    code = _rodar_dois_blocos(monkeypatch, tmp_path, None)

    # Assert
    texto = (tmp_path / "chd" / "perfil_oficial.csv").read_text(encoding="utf-8")
    assert code == 0
    assert texto.splitlines()[1:] == _linhas_esperadas_dois_blocos(
        tmp_path, ["_ctx", "2024"], ["enjoo", "dose"])
    assert "[aviso] forms.csv ausente" in capsys.readouterr().out


def test_main_with_form_missing_from_forms_csv_stops_with_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-40 forma da matriz sem frequência no forms.csv para a etapa."""
    # Arrange: enjoo fora do forms.csv
    forms_csv = "forme;frequencia;n_uce\n2024;6;6\n_ctx;9;6\ndose;7;6\n"

    # Act
    code = _rodar_dois_blocos(monkeypatch, tmp_path, forms_csv)

    # Assert
    err = capsys.readouterr().err
    assert code == run_chd.EXIT_PIPELINE_ERROR
    assert "ERRO:" in err and "enjoo" in err
    assert not (tmp_path / "chd" / "perfil_oficial.csv").exists()


@pytest.mark.parametrize("forms_csv", [
    "forme;n_uce\n2024;6\n_ctx;6\ndose;6\nenjoo;6\n",          # sem frequencia
    "frequencia;n_uce\n9;6\n6;6\n8;6\n7;6\n",                 # sem forme
    "forme;frequencia;n_uce\n2024;nove;6\n_ctx;6;6\ndose;8;6\nenjoo;7;6\n",
    "forme;frequencia;n_uce\n2024;9.5;6\n_ctx;6;6\ndose;8;6\nenjoo;7;6\n",
    "",                                                        # vazio
])
def test_main_with_malformed_forms_csv_stops_with_error_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], forms_csv: str,
) -> None:
    """RN-40 forms.csv malformado para a etapa com ERRO, sem traceback."""
    # Act
    code = _rodar_dois_blocos(monkeypatch, tmp_path, forms_csv)

    # Assert
    err = capsys.readouterr().err
    assert code == run_chd.EXIT_PIPELINE_ERROR
    assert err.startswith("ERRO:") and "forms.csv" in err
    assert not (tmp_path / "chd" / "perfil_oficial.csv").exists()


@pytest.mark.parametrize("ausente", ["prepared.json", "dtm.csv", "uce_meta.csv"])
def test_main_without_a_prepared_file_stops_before_writing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], ausente: str,
) -> None:
    """RNF-08 pasta incompleta para com ERRO: e código 2, sem criar o chd/."""
    # Arrange
    _write_prepared(tmp_path)
    (tmp_path / ausente).unlink()
    monkeypatch.setattr(sys, "argv", ["run_chd.py", "--prepared", str(tmp_path)])

    # Act
    code = run_chd.main()

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert ausente in err
    assert not (tmp_path / "chd").exists()


# ------------------------------------------------ saída do R de rodada anterior


@pytest.mark.parametrize(("conteudo", "codigo"), [
    (None, 1), ("uce_id;classe\nA__uce0000;1\n", 1), ("", 0),
    ("uce_id;grupo\nA__uce0000;1\n", 0),
], ids=["nao_grava", "grava_e_falha", "vazia_com_codigo_0", "sem_a_coluna"])
def test_run_r_reference_that_fails_leaves_no_r_classes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], conteudo: str | None, codigo: int,
) -> None:
    """RN-03 O chd_classes_r.csv de outra rodada sai quando o R falha."""
    # Arrange
    antigo = tmp_path / "chd_classes_r.csv"
    antigo.write_text("uce_id;classe\nA__uce0000;1\n", encoding="utf-8")

    def falha(*args: object) -> subprocess.CompletedProcess:
        assert not antigo.exists()
        if conteudo is not None:
            antigo.write_text(conteudo, encoding="utf-8")
        return subprocess.CompletedProcess(args, codigo, "", "Error")

    monkeypatch.setattr(run_chd, "run_rscript", falha)

    # Act
    r_map = run_chd.run_r_reference(tmp_path, tmp_path / "dtm.csv", 3, tmp_path)

    # Assert
    assert r_map is None
    assert not antigo.exists()
    assert ">>> AVISO: a conferência com o CHD.R ficou de fora" in (
        capsys.readouterr().out)


def test_main_without_the_r_records_that_the_agreement_was_not_measured(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-03 Sem o R, o comparison.json diz que a concordância não foi medida."""
    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    cmp = _comparison(tmp_path)
    assert cmp["r_reference"] is None
    assert run_chd.R_FAILED_WARNING in cmp["warnings"]


# ------------------------------------------------ a pasta só tem a rodada atual


def test_main_that_stops_leaves_no_output_of_the_previous_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-01 A CHD que para no meio não deixa as classes da rodada anterior."""
    # Arrange
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")
    chd = tmp_path / "chd"
    assert {p.name for p in chd.iterdir()} <= set(run_chd.SAIDAS)
    nota = chd / "minha_nota.csv"
    nota.write_text("x", encoding="utf-8")
    capsys.readouterr()

    def falhar(*args: object, **kwargs: object) -> None:
        raise run_chd.ChdError("falha simulada")

    monkeypatch.setattr(run_chd, "run_chd", falhar)

    # Act
    code = run_chd.main()

    # Assert
    assert code == 2
    assert [p.name for p in chd.iterdir()] == ["minha_nota.csv"]
    assert "de uma rodada anterior foram apagados de chd/" in (
        capsys.readouterr().out)


def test_main_prints_the_typical_segments_without_the_speech(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-54 O console vai para o logs/chd.log, que não traz fala do corpus."""
    # Arrange: o texto de cada UCE tem uma palavra que só existe nele
    _write_synth_prepared(tmp_path)
    ids = [linha.split(";")[0] for linha in (tmp_path / "dtm.csv").read_text(
        encoding="utf-8").splitlines()[1:]]
    (tmp_path / "uce_texts.csv").write_text(
        "uce_id;texto\n" + "".join(f"{u};falasecreta de {u}\n" for u in ids),
        encoding="utf-8")

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert: a tabela tem a fala, o console só o código e a pontuação
    tabela = (tmp_path / "chd" / "typical_segments.csv").read_text(encoding="utf-8")
    out = capsys.readouterr().out
    assert "falasecreta" in tabela
    assert "falasecreta" not in out
    primeiro = tabela.splitlines()[1].split(";")
    assert primeiro[2] in out and primeiro[3] in out
    assert "typical_segments.csv" in out


def test_main_without_texts_leaves_no_previous_typical_segments(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-01 O typical_segments.csv antigo sai quando a rodada não o grava."""
    # Arrange
    antigo = tmp_path / "chd" / "typical_segments.csv"
    antigo.parent.mkdir()
    antigo.write_text("classe;rank\n", encoding="utf-8")

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    assert not (tmp_path / "uce_texts.csv").exists()
    assert not antigo.exists()


# ------------------------------------------------ estabilidade em corpus pequeno


@pytest.mark.parametrize(("n_uces", "pulada"), [(8, True), (12, True), (13, False)])
def test_stability_skip_reason_with_few_uces(n_uces: int, pulada: bool) -> None:
    """RN-03 Até 12 UCEs a subamostra não chega a 85% e a medida é pulada."""
    # Act
    reason = run_chd.stability_skip_reason(3, n_uces)

    # Assert
    assert (reason is not None) == pulada
    if reason:
        assert f"{n_uces} UCEs" in reason


@pytest.mark.parametrize(("extra", "relocate"), [([], True),
                                                  (["--no-relocate"], False)])
def test_main_measures_the_stability_of_the_requested_method(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, extra: list[str],
    relocate: bool,
) -> None:
    """RN-03 Com --no-relocate, as subamostras também rodam sem realocação."""
    # Arrange
    seen: list[bool] = []

    def espiar(*args: object, **kwargs: object) -> reinert.Stability:
        seen.append(bool(kwargs["relocate"]))
        return reinert.Stability({"within_class_coassoc": 1.0,
                                  "between_class_coassoc": 0.0, "stability": 1.0,
                                  "n_runs": 8}, {})

    monkeypatch.setattr(run_chd, "measure_stability", espiar)

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3", "--stability", *extra)

    # Assert
    assert seen == [relocate]


def test_main_with_undefined_stability_writes_null_in_the_json(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-03 NaN não é JSON: o valor que falta sai como null."""
    # Arrange
    nan = float("nan")
    monkeypatch.setattr(run_chd, "measure_stability", lambda *a, **k: (
        {"within_class_coassoc": nan, "between_class_coassoc": 0.1, "stability": nan,
         "n_runs": 8},
        {(1, 1): None, (1, 2): 0.1}))

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3", "--stability")

    # Assert
    text = (tmp_path / "chd" / "comparison.json").read_text(encoding="utf-8")
    assert "NaN" not in text
    assert json.loads(text)["stability"]["stability"] is None
    assert (tmp_path / "chd" / "estabilidade_pares.csv").read_text(
        encoding="utf-8") == "classe_a;classe_b;proporcao\n1;1;\n1;2;0.1\n"


# ------------------------------------------------ tabelas das divisões e dos pares


def _ler(caminho: Path) -> list[list[str]]:
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    return [linha.split(";") for linha in linhas]


def test_main_writes_the_divisions_of_the_dendrogram(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    cabecalho, *linhas = _ler(tmp_path / "chd" / "divisoes.csv")
    tamanhos = {int(c): n for c, n in
                _comparison(tmp_path)["python"]["class_sizes"].items()}
    assert cabecalho == ["ordem", "qui2", "lado_a", "lado_b", "n_a", "n_b"]
    assert [linha[0] for linha in linhas] == ["1", "2"]
    lados = [[list(map(int, lado.split())) for lado in linha[2:4]] for linha in linhas]
    # a primeira divisão reúne todas as classes, e cada lado soma os trechos delas
    assert sorted(lados[0][0] + lados[0][1]) == [1, 2, 3]
    for linha, (lado_a, lado_b) in zip(linhas, lados):
        assert int(linha[4]) == sum(tamanhos[c] for c in lado_a)
        assert int(linha[5]) == sum(tamanhos[c] for c in lado_b)


def test_main_without_stability_leaves_no_pairs_of_the_previous_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-01 A tabela dos pares só existe na rodada que mediu a estabilidade."""
    # Arrange
    pares = tmp_path / "chd" / "estabilidade_pares.csv"
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3", "--stability")
    cabecalho, *linhas = _ler(pares)
    assert cabecalho == ["classe_a", "classe_b", "proporcao"]
    assert [linha[:2] for linha in linhas] == [
        ["1", "1"], ["1", "2"], ["1", "3"], ["2", "2"], ["2", "3"], ["3", "3"]]

    # Act
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    # Assert
    assert not pares.exists()


# ------------------------------------------------ figuras das classes e dos pares


def test_main_writes_the_figure_of_the_words_and_no_pairs_without_stability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RF-06 Sem --stability não há figura dos pares, e a antiga é apagada."""
    chd = tmp_path / "chd"
    _run_synth(monkeypatch, tmp_path, "--n-classes", "3", "--stability")
    primeira = (chd / "palavras_das_classes.png").read_bytes()
    assert (chd / "estabilidade_pares.png").is_file()

    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    assert (chd / "palavras_das_classes.png").read_bytes() == primeira
    assert not (chd / "estabilidade_pares.png").exists()


def test_main_without_characteristic_words_warns_and_leaves_no_figure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RF-06 Sem forma característica, a figura antiga some e a etapa avisa."""
    figura = tmp_path / "chd" / "palavras_das_classes.png"
    figura.parent.mkdir()
    figura.write_bytes(b"antiga")
    fazer = run_chd.run_chd

    def sem_termos(*args: object, **kwargs: object) -> object:
        resultado = fazer(*args, **kwargs)
        for classe in resultado.characteristic_terms:
            resultado.characteristic_terms[classe] = []
        return resultado

    monkeypatch.setattr(run_chd, "run_chd", sem_termos)

    _run_synth(monkeypatch, tmp_path, "--n-classes", "3")

    assert not figura.exists()
    assert ">>> AVISO" in capsys.readouterr().out
