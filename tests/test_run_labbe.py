"""Testes da etapa de Labbé (run_labbe.py), que roda em Python, sem o R.

O ``prepared`` dos testes é sintético e mínimo: uma DTM de UCEs com duas formas
e um ``uce_meta`` com a variável ``grupo``. Não usa dicionário nem Rscripts.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import run_labbe
from labiialex_pipeline.labbe import distancia_labbe

#: Três grupos: grupo_a = [2, 0], grupo_b = [0, 3], grupo_c = [1, 1].
DTM_CSV = "uce_id;forma_a;forma_b\n1;2;0\n2;0;3\n3;1;1\n"
META_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_b\n3;3;grupo_c\n"
#: Um grupo só: não há par para a distância.
META_UM_GRUPO_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_a\n3;3;grupo_a\n"
#: Sem variável de grupo no metadata.
META_SEM_GRUPO_CSV = "uce_id;uci_id\n1;1\n2;2\n3;3\n"
#: grupo_a = [2, 3] e grupo_z = [0, 0]: um grupo sem nenhuma ocorrência.
DTM_TOTAL_ZERO_CSV = "uce_id;forma_a;forma_b\n1;2;0\n2;0;3\n3;0;0\n"
META_TOTAL_ZERO_CSV = "uce_id;uci_id;grupo\n1;1;grupo_a\n2;2;grupo_a\n3;3;grupo_z\n"


def _write_prepared(folder: Path, meta_csv: str = META_CSV) -> Path:
    """Grava ``dtm.csv`` e ``uce_meta.csv`` sintéticos numa pasta nova."""
    folder.mkdir()
    (folder / "dtm.csv").write_text(DTM_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(meta_csv, encoding="utf-8")
    return folder


def _run_main(monkeypatch: pytest.MonkeyPatch, prepared: Path) -> int:
    """Roda ``run_labbe.main()`` com ``--prepared`` apontando para a pasta."""
    monkeypatch.setattr(sys, "argv", ["run_labbe.py", "--prepared", str(prepared)])
    return run_labbe.main()


def test_main_calcula_a_distancia_sem_rscripts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Sem R e sem Rscripts, a etapa grava a matriz, o heatmap e o dendrograma."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    out_dir = prepared / "labbe"
    assert code == 0
    assert (out_dir / "labbe_distance.csv").is_file()
    assert (out_dir / "labbe_heatmap.png").is_file()
    assert (out_dir / "labbe_clusters.png").is_file()


def test_main_grava_a_matriz_do_modulo_python(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """O CSV (separador ``;``) traz a matriz de ``distancia_labbe`` da tabela.

    grupo_a = [2, 0] e grupo_b = [0, 3] não têm forma comum: o par vale 1,0
    (numerador 2 + 2, denominador 2 + 2).
    """
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")
    tabela = run_labbe.aggregate_form_by_group(prepared, "grupo")

    # Act
    _run_main(monkeypatch, prepared)
    gravada = pd.read_csv(prepared / "labbe" / "labbe_distance.csv", sep=";",
                          index_col=0, encoding="utf-8",
                          float_precision="round_trip")

    # Assert
    esperada = distancia_labbe(tabela)
    assert list(gravada.columns) == ["grupo_a", "grupo_b", "grupo_c"]
    assert np.array_equal(gravada.to_numpy(), esperada.to_numpy())
    assert gravada.loc["grupo_b", "grupo_a"] == 1.0


def test_main_grava_a_tabela_forma_por_grupo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """A tabela forma x grupo usada no cálculo fica em ``_labbe_table.csv``."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared")

    # Act
    _run_main(monkeypatch, prepared)
    tabela = pd.read_csv(prepared / "labbe" / "_labbe_table.csv", sep=";",
                         index_col=0, encoding="utf-8")

    # Assert
    assert tabela.loc["forma_a"].tolist() == [2, 0, 1]
    assert tabela.loc["forma_b"].tolist() == [0, 3, 1]


def test_main_com_um_grupo_so_pula_com_aviso(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Com um grupo só não há par: a etapa é pulada com aviso e código 0."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", META_UM_GRUPO_CSV)

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "[pulado]" in saida
    assert "grupo_a" in saida
    assert not (prepared / "labbe" / "labbe_distance.csv").exists()


def test_main_com_grupo_de_total_zero_falha_com_codigo_3(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Um grupo sem nenhuma ocorrência não pode ser reescalado: código 3."""
    # Arrange
    folder = tmp_path / "prepared"
    folder.mkdir()
    (folder / "dtm.csv").write_text(DTM_TOTAL_ZERO_CSV, encoding="utf-8")
    (folder / "uce_meta.csv").write_text(META_TOTAL_ZERO_CSV, encoding="utf-8")

    # Act
    code = _run_main(monkeypatch, folder)

    # Assert
    assert code == 3
    assert "Falha ao calcular a distância de Labbé" in capsys.readouterr().out
    assert not (folder / "labbe" / "labbe_distance.csv").exists()


def test_main_sem_variavel_de_grupo_pula_com_aviso(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Sem variável de grupo no metadata, a etapa é pulada com aviso e código 0."""
    # Arrange
    prepared = _write_prepared(tmp_path / "prepared", META_SEM_GRUPO_CSV)

    # Act
    code = _run_main(monkeypatch, prepared)

    # Assert
    assert code == 0
    assert "[pulado]" in capsys.readouterr().out
