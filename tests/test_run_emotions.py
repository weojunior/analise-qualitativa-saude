# Requisitos: RNF-06, RN-10
"""Testes do run_emotions.py: emoções NRC por documento e por variável.

O R é trocado por uma função que grava o CSV da saída do syuzhet, menos no
teste do D1, que roda o R de verdade e é pulado sem o ``Rscript`` ou sem o
pacote syuzhet. Os corpora são sintéticos (RN-10).
"""

from __future__ import annotations

import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

import run_emotions

#: Emoções do NRC, na ordem das colunas que o syuzhet grava.
EMOCOES = ["anger", "anticipation", "disgust", "fear", "joy", "sadness",
           "surprise", "trust"]
#: Nome em português de cada emoção, na mesma ordem.
EMOCOES_PT = ["raiva", "antecipação", "nojo", "medo", "alegria", "tristeza",
              "surpresa", "confiança"]
#: Processo do R que falhou: código 127 do shell e nenhuma saída gravada.
R_AUSENTE = subprocess.CompletedProcess(
    ["Rscript"], 127, "", "Rscript não encontrado no PATH.")


def _r_falso(monkeypatch: pytest.MonkeyPatch, joy_sintomas: float = 1.0) -> None:
    """Troca o R por uma saída fixa: 1,0 por emoção, uma linha por documento.

    Args:
        monkeypatch: faz a troca e a desfaz no fim do teste.
        joy_sintomas: valor de ``joy`` nos documentos SIN (tema sintomas).
    """

    def falso(_script: Path, docs: Path, saida: Path) -> object:
        ids = pd.read_csv(docs, sep=";", dtype=str)["doc_id"]
        quadro = pd.DataFrame({"doc_id": ids, **{e: 1.0 for e in EMOCOES}})
        quadro.loc[ids.str.startswith("SIN"), "joy"] = joy_sintomas
        quadro.to_csv(saida, sep=";", index=False, encoding="utf-8")
        return type("P", (), {"stdout": "ok", "stderr": ""})()

    monkeypatch.setattr(run_emotions, "run_rscript", falso)


# ------------------------------------------------------ caracterização


def test_main_writes_the_emotions_in_portuguese_with_the_variables(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    frame = pd.read_csv(preparada / "emotions" / "emotions_per_doc.csv", sep=";")
    assert code == 0
    assert list(frame.columns) == ["doc_id", *EMOCOES_PT, "tema"]
    assert len(frame) == 12


def test_main_writes_the_overall_mean_of_each_emotion(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    overall = pd.read_csv(preparada / "emotions" / "emotions_overall.csv",
                          sep=";", index_col=0)
    assert list(overall.columns) == ["media_corpus"]
    assert set(overall.index) == set(EMOCOES_PT)
    assert overall["media_corpus"].tolist() == [1.0] * 8
    assert (preparada / "emotions" / "emotions_overall.png").is_file()


def test_main_writes_the_mean_of_each_emotion_per_variable_value(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: alegria 3,0 nos 4 documentos de sintomas e 1,0 nos demais
    _r_falso(monkeypatch, joy_sintomas=3.0)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    by_tema = pd.read_csv(preparada / "emotions" / "emotions_by_tema.csv",
                          sep=";", index_col=0)
    assert list(by_tema.columns) == EMOCOES_PT
    assert by_tema.loc["sintomas", "alegria"] == 3.0
    assert by_tema.loc["familia", "alegria"] == 1.0
    assert by_tema.loc["sintomas", "raiva"] == 1.0
    assert (preparada / "emotions" / "emotions_by_tema.png").is_file()


def test_main_with_variables_option_restricts_the_variables_of_the_means(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada),
                 "--variables", "inexistente")

    # Assert
    assert code == 0
    assert not (preparada / "emotions" / "emotions_by_tema.csv").exists()


def test_main_without_r_and_without_previous_output_returns_3(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Sem o R a etapa falha com código 3 e sem manifesto."""
    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    assert code == 3
    assert "Falha ao calcular emoções" in capsys.readouterr().out
    assert not (preparada / "emotions" / "manifesto_emotions.json").exists()


# ---------------------------------------- D3: saída do R de uma rodada anterior


@pytest.mark.xfail(
    strict=True, raises=KeyError,
    reason="D3: sem o R na 2ª rodada, lê o CSV da 1ª e termina com KeyError",
)
def test_main_second_run_without_r_returns_3_and_does_not_reuse_the_old_csv(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a 1ª rodada grava o CSV, e na 2ª o R falha sem gravar nada
    _r_falso(monkeypatch)
    assert rodar(run_emotions, "--prepared", str(preparada)) == 0
    capsys.readouterr()
    monkeypatch.setattr(run_emotions, "run_rscript", lambda *args: R_AUSENTE)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    assert code == 3
    assert "Falha ao calcular emoções" in capsys.readouterr().out


# ---------------------------------------------------- D1: palavras acentuadas


def _r_com_syuzhet() -> bool:
    """Diz se o Rscript está no PATH e tem o pacote syuzhet."""
    if shutil.which("Rscript") is None:
        return False
    check = subprocess.run(
        ["Rscript", "-e",
         "quit(status = !requireNamespace('syuzhet', quietly = TRUE))"],
        capture_output=True, text=True, check=False,
    )
    return check.returncode == 0


@pytest.fixture
def r_com_syuzhet(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pula o teste sem o R e o syuzhet, e fixa o locale UTF-8 do processo."""
    if not _r_com_syuzhet():
        pytest.skip("sem o Rscript no PATH ou sem o pacote syuzhet")
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")


def _preparada_minima(tmp_path: Path, frase: str) -> Path:
    """Pasta preparada mínima: 4 documentos com a frase repetida."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for i in range(1, 5):
        (corpus / f"A{i}.txt").write_text(frase * 6, encoding="utf-8")
    prepared = tmp_path / "saida"
    prepared.mkdir()
    (prepared / "prepared.json").write_text(
        json.dumps({"corpus_dir": str(corpus)}), encoding="utf-8")
    return prepared


def test_main_counts_the_nrc_words_without_accents(
    r_com_syuzhet: None, tmp_path: Path, rodar: Callable[..., int],
) -> None:
    """Controle do D1: o R roda e conta palavra do NRC sem acento."""
    # Arrange
    prepared = _preparada_minima(tmp_path, "alegria e medo chegam. ")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = pd.read_csv(prepared / "emotions" / "emotions_per_doc.csv", sep=";")
    assert code == 0
    assert (frame["alegria"] > 0).all()
    assert (frame["medo"] > 0).all()


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D1: o syuzhet parte a palavra no acento e não conta esperança nem "
           "confiança",
)
def test_main_counts_the_nrc_words_with_accents(
    r_com_syuzhet: None, tmp_path: Path, rodar: Callable[..., int],
) -> None:
    # Arrange: "esperança" e "confiança" estão no NRC pt (alegria e confiança)
    prepared = _preparada_minima(
        tmp_path, "esperança e confiança chegam. esperança de novo. ")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = pd.read_csv(prepared / "emotions" / "emotions_per_doc.csv", sep=";")
    assert code == 0
    assert (frame["alegria"] > 0).all()
    assert (frame["confiança"] > 0).all()
