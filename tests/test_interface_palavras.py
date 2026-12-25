# Requisitos: RF-04
"""Testes das palavras do trecho que contam para a classe."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from aqs_interface import palavras
from labiialex_pipeline.lexique import Lexique


@pytest.fixture
def preparado(tmp_path: Path) -> dict[str, Any]:
    """Preparação com um dicionário inventado de cinco formas."""
    (tmp_path / "lexique_pt.txt").write_text(
        "inflamou\tinflamar\tver\ninflamar\tinflamar\tver\ndores\tdor\tnom\n"
        "forte\tforte\tadj\nque\tque\tpro\n", encoding="utf-8")
    (tmp_path / "key.cfg").write_text(
        "[KEYS]\nver=1\nnom=1\nadj=1\npro=2\n", encoding="utf-8")
    listas = {"stopwords": "forte\n", "synonyms": "variante,canonico\nque,dor\n",
              "expressions": "perna inchada\n"}
    for nome, texto in listas.items():
        (tmp_path / nome).write_text(texto, encoding="utf-8")
    return {"dictionaries": str(tmp_path), "lang": "pt",
            "preprocess": {n: str(tmp_path / n) for n in listas}}


def test_achar_no_texto_returns_words_as_written(preparado: dict[str, Any]) -> None:
    """Flexão, maiúscula e expressão saem como estão no texto."""
    leitor = palavras.montar_leitor(preparado)
    assert leitor is not None
    achadas = palavras.achar_no_texto(
        leitor, "Inflamou, que dores forte na Perna  inchada. Perna, inchada. Dores.",
        {"inflamar", "dor", "forte", "perna_inchada"})
    assert achadas == ["Inflamou", "dores", "Perna  inchada", "Dores"]


def test_montar_leitor_loads_the_dictionary_once(
    preparado: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A segunda leitura usa a memória, e dicionário trocado é lido de novo."""
    lidas = []
    original = Lexique.load
    monkeypatch.setattr(Lexique, "load", lambda *a, **k: (
        lidas.append(1), original(*a, **k))[1])
    palavras.montar_leitor(preparado)
    palavras.montar_leitor(preparado)
    assert len(lidas) == 1
    with Path(preparado["dictionaries"], "lexique_pt.txt").open("a") as arquivo:
        arquivo.write("casa\tcasa\tnom\n")
    palavras.montar_leitor(preparado)
    assert len(lidas) == 2


@pytest.mark.parametrize("some", ["lexique_pt.txt", "key.cfg", "stopwords"])
def test_montar_leitor_without_a_file(
    preparado: dict[str, Any], some: str,
) -> None:
    """Sem o dicionário ou a lista, não dá para dizer."""
    Path(preparado["dictionaries"], some).unlink()
    assert palavras.montar_leitor(preparado) is None


def test_montar_leitor_without_preparation() -> None:
    """Sem preparação ou sem o caminho do dicionário, não há leitor."""
    assert palavras.montar_leitor(None) is None
    assert palavras.montar_leitor({"dictionaries": None}) is None
