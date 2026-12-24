"""Testes do ``labiialex_pipeline.saida_etapa``."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from labiialex_pipeline.errors import SaidaError
from labiialex_pipeline.saida_etapa import (
    apagar_saidas_anteriores,
    aviso_de_apagados,
    texto_json,
)


def test_apagar_saidas_anteriores_removes_only_the_exact_names(tmp_path: Path) -> None:
    # Arrange
    for nome in ("a.csv", "b.png", "a_2.csv", "nota.txt"):
        (tmp_path / nome).write_text("x", encoding="utf-8")

    # Act
    apagados = apagar_saidas_anteriores(tmp_path, ["b.png", "a.csv", "falta.json"])

    # Assert
    assert apagados == ["b.png", "a.csv"]
    assert {p.name for p in tmp_path.iterdir()} == {"a_2.csv", "nota.txt"}


def test_apagar_saidas_anteriores_accepts_a_folder_that_does_not_exist(
    tmp_path: Path,
) -> None:
    assert apagar_saidas_anteriores(tmp_path / "chd", ["a.csv"]) == []
    assert not (tmp_path / "chd").exists()


def test_apagar_saidas_anteriores_raises_when_a_file_cannot_be_removed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    (tmp_path / "a.csv").write_text("x", encoding="utf-8")

    def falhar(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError("sem permissão")

    monkeypatch.setattr(Path, "unlink", falhar)

    # Act / Assert
    with pytest.raises(SaidaError, match="a.csv"):
        apagar_saidas_anteriores(tmp_path, ["a.csv"])


@pytest.mark.parametrize(("apagados", "trecho"), [
    ([], None),
    (["a"], "1 arquivo de uma rodada anterior foi apagado de chd/"),
    (["a", "b"], "2 arquivos de uma rodada anterior foram apagados de chd/"),
])
def test_aviso_de_apagados_counts_the_files(
    apagados: list[str], trecho: str | None,
) -> None:
    # Act
    aviso = aviso_de_apagados(Path("x/chd"), apagados)

    # Assert
    if trecho is None:
        assert aviso is None
    else:
        assert aviso is not None
        assert aviso.startswith(">>> AVISO: ") and trecho in aviso


def test_texto_json_writes_null_where_the_number_is_missing() -> None:
    # Arrange
    dados = {"a": float("nan"), "b": [np.float64("nan"), 1.5], "c": float("inf"),
             "d": {"e": (1, None)}, "f": "NaN"}

    # Act
    texto = texto_json(dados)

    # Assert
    assert json.loads(texto) == {
        "a": None, "b": [None, 1.5], "c": None, "d": {"e": [1, None]}, "f": "NaN"}


def test_texto_json_keeps_the_layout_of_the_stage_files() -> None:
    # Arrange
    dados = {"ação": {"n": 1, "x": [0.5]}, 3: "a"}

    # Act / Assert
    assert texto_json(dados) == json.dumps(dados, ensure_ascii=False, indent=2)
