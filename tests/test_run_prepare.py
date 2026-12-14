# Requisitos: RNF-06
"""Testes do run_prepare.py: o manifesto da preparação.

Usa o dicionário e o corpus sintéticos de ``tests/fixtures/lema``, copiados
para ``tmp_path``, para o teste não depender do dicionário do IRaMuTeQ.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import pytest

import run_prepare
from labiialex_pipeline import manifesto

FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Corpus sintético do repositório: 12 documentos e o metadata.csv.
CORPUS_SYNTH = Path(__file__).resolve().parents[1] / "corpus_synth"
N_ARQUIVOS_DO_CORPUS = 13
#: shasum -a 256 de tests/fixtures/lema/lexique_pt.txt, normalizado como o
#: manifesto (tr -d '\r' | grep -v '^$' | LC_ALL=C sort -u).
LEXIQUE_NORMALIZADO = (
    "b51c1f6a28b1d6121c72dbf53af9ddae923e1f4da977fccee90e52746e135184"
)


def _rodar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extras: str,
) -> Path:
    """Roda a preparação sobre o fixture de lema e devolve a pasta de saída."""
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir(exist_ok=True)
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    corpus = tmp_path / "corpus"
    if not corpus.exists():
        shutil.copytree(CORPUS_SYNTH, corpus)
    saida = tmp_path / "saida"
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(saida),
        "--dictionaries", str(dicionario), "--min-freq", "1", *extras,
    ])
    assert run_prepare.main() == 0
    return saida


def test_run_prepare_grava_o_manifesto_na_raiz_da_saida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    dados = json.loads(
        (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    )
    assert dados["etapa"] == "prepare"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == LEXIQUE_NORMALIZADO
    assert dados["corpus"]["n_arquivos"] == N_ARQUIVOS_DO_CORPUS
    assert dados["corpus"]["sha256_agregado"] == manifesto.sha256_pasta(
        tmp_path / "corpus"
    )
    assert dados["avisos"] == []


def test_run_prepare_grava_os_parametros_efetivos_sem_caminhos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--uce-size", "30")

    # Assert
    texto = (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    parametros = json.loads(texto)["parametros"]
    assert parametros["uce_size"] == 30
    assert parametros["min_freq"] == 1
    assert parametros["lang"] == "pt"
    assert parametros["drop_speakers"] == list(run_prepare.DEFAULT_DROP_SPEAKERS)
    assert not {"corpus", "out", "dictionaries"} & set(parametros)
    assert str(tmp_path) not in texto


def test_run_prepare_nao_poe_texto_do_corpus_no_manifesto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _rodar(tmp_path, monkeypatch)

    texto = (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    assert "nutricionista" not in texto  # palavra do corpus_synth
    assert "fome" not in texto


def test_run_prepare_registra_o_arquivo_de_stopwords_por_nome_e_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    stopwords = tmp_path / "minhas_stopwords.txt"
    stopwords.write_text("uma\n", encoding="utf-8")

    # Act
    saida = _rodar(tmp_path, monkeypatch, "--stopwords", str(stopwords))

    # Assert
    dados = json.loads(
        (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    )
    assert dados["configuracao"]["stopwords"] == {
        "nome": "minhas_stopwords.txt",
        "tamanho": 4,
        "sha256": manifesto.sha256_arquivo(stopwords),
    }
    assert dados["configuracao"]["synonyms"] is None
