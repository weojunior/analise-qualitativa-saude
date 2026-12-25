"""Testes do ``labiialex_pipeline.saida_etapa``."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pytest

from labiialex_pipeline.errors import SaidaError
from labiialex_pipeline.saida_etapa import (
    abrir_etapa,
    apagar_saidas_anteriores,
    avisar,
    aviso_de_apagados,
    ler_tabela_do_r,
    motivo_sem_r,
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
        assert aviso.startswith(trecho)


def test_avisar_prints_the_marker_and_keeps_the_sentence(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    avisos: list[str] = []

    # Act
    avisar(avisos, "algo ficou de fora.")

    # Assert
    assert avisos == ["algo ficou de fora."]
    assert capsys.readouterr().out == ">>> AVISO: algo ficou de fora.\n"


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


# ------------------------------------------------ tabela gravada pelo R


def _processo(codigo: int = 0) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(["Rscript"], codigo, "", "")


def test_ler_tabela_do_r_returns_the_table(tmp_path: Path) -> None:
    # Arrange
    saida = tmp_path / "x_r.csv"
    saida.write_text("uce_id;classe\nA;1\nB;2\n", encoding="utf-8")

    # Act
    tabela = ler_tabela_do_r(_processo(), saida, ("uce_id", "classe"), ("classe",),
                             dtype=str)

    # Assert
    assert tabela is not None
    assert tabela["classe"].tolist() == ["1", "2"]


@pytest.mark.parametrize("conteudo", [
    b"", b"\n", b"uce_id;classe\n", b"uce_id;outra\nA;1\n", b"uce_id;classe\nA;x\n",
    b"uce_id;classe\n\xff\xfe;1\n", b"uce_id;classe\nA;1\nB;2;3;4\n", None,
], ids=["vazia", "so_quebra", "so_cabecalho", "sem_coluna", "texto_no_numero",
        "fora_do_utf8", "linha_a_mais", "ausente"])
def test_ler_tabela_do_r_refuses_a_file_that_is_not_the_table(
    tmp_path: Path, conteudo: bytes | None,
) -> None:
    """O R que termina com código 0 e grava outra coisa conta como falha."""
    # Arrange
    saida = tmp_path / "x_r.csv"
    if conteudo is not None:
        saida.write_bytes(conteudo)

    # Act
    tabela = ler_tabela_do_r(_processo(), saida, ("uce_id", "classe"), ("classe",))

    # Assert
    assert tabela is None


def test_ler_tabela_do_r_refuses_the_table_of_a_failed_run(tmp_path: Path) -> None:
    # Arrange
    saida = tmp_path / "x_r.csv"
    saida.write_text("uce_id;classe\nA;1\n", encoding="utf-8")

    # Act
    tabela = ler_tabela_do_r(_processo(1), saida, ("uce_id", "classe"))

    # Assert
    assert tabela is None


@pytest.mark.parametrize(("codigo", "motivo"), [
    (127, "O R não foi encontrado neste computador. Instale o R ou siga sem a "
          "conferência."),
    (1, "O R falhou (código 1 do Rscript)."),
    (0, "O R terminou, mas não gravou a tabela esperada."),
])
def test_motivo_sem_r_says_what_happened(codigo: int, motivo: str) -> None:
    assert motivo_sem_r(_processo(codigo)) == motivo


def test_abrir_etapa_creates_the_folder_and_removes_only_its_manifest(
    tmp_path: Path,
) -> None:
    """RNF-06 O manifesto de outra variante e as saídas ficam."""
    # Arrange
    kwic = abrir_etapa("kwic", tmp_path, "comida_lemma")
    for nome in ("manifesto_kwic_comida_lemma.json", "manifesto_kwic_dor_lemma.json",
                 "kwic_comida_lemma.csv"):
        (kwic / nome).write_text("{}", encoding="utf-8")

    # Act
    pasta = abrir_etapa("kwic", tmp_path, "comida_lemma")

    # Assert
    assert pasta == tmp_path / "kwic"
    assert {p.name for p in pasta.iterdir()} == {
        "manifesto_kwic_dor_lemma.json", "kwic_comida_lemma.csv"}


def test_abrir_etapa_on_a_file_raises_saida_error(tmp_path: Path) -> None:
    """RNF-08 O caminho ocupado dá o erro da etapa, sem traceback."""
    (tmp_path / "chd").write_text("x", encoding="utf-8")
    with pytest.raises(SaidaError, match="não deu para gravar em"):
        abrir_etapa("chd", tmp_path)
