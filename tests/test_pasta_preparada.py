# Requisitos: RNF-06, RNF-08
"""Testes da conferência da pasta preparada (labiialex_pipeline/pasta_preparada.py).

A conferência acontece antes de qualquer escrita da etapa: pasta inexistente,
sem o ``prepared.json`` ou com ele ilegível para numa ``PastaPreparadaError``,
que o ``main()`` do script transforma em "ERRO: ..." e código 2.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from labiialex_pipeline.errors import PastaPreparadaError
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada


def _gravar_prepared(pasta: Path, conteudo: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "prepared.json").write_text(conteudo, encoding="utf-8")


def test_ler_pasta_preparada_returns_the_prepared_json(tmp_path: Path) -> None:
    # Arrange
    _gravar_prepared(tmp_path, json.dumps({"lang": "pt"}))

    # Act
    info = ler_pasta_preparada(tmp_path)

    # Assert
    assert info == {"lang": "pt"}


@pytest.mark.parametrize("criar_pasta", [False, True])
def test_ler_pasta_preparada_without_prepared_json_names_the_file(
    tmp_path: Path, criar_pasta: bool,
) -> None:
    """RNF-08 pasta inexistente ou vazia: a mensagem diz o arquivo e o remédio."""
    # Arrange
    pasta = tmp_path / "saida"
    if criar_pasta:
        pasta.mkdir()

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        ler_pasta_preparada(pasta)

    # Assert
    mensagem = str(info.value)
    assert str(pasta / "prepared.json") in mensagem
    assert "run_prepare.py" in mensagem
    assert pasta.exists() is criar_pasta


def test_ler_pasta_preparada_without_a_required_file_names_it(
    tmp_path: Path,
) -> None:
    # Arrange
    _gravar_prepared(tmp_path, "{}")

    # Act
    with pytest.raises(PastaPreparadaError, match="forms.csv") as info:
        ler_pasta_preparada(tmp_path, exigidos=("forms.csv",))

    # Assert
    assert "run_prepare.py" in str(info.value)


@pytest.mark.parametrize("conteudo", ["{não é json", "[1, 2]"])
def test_ler_pasta_preparada_with_invalid_prepared_json_raises(
    tmp_path: Path, conteudo: str,
) -> None:
    # Arrange
    _gravar_prepared(tmp_path, conteudo)

    # Act
    with pytest.raises(PastaPreparadaError, match="prepared.json") as info:
        ler_pasta_preparada(tmp_path)

    # Assert
    assert "run_prepare.py" in str(info.value)


def test_ler_pasta_preparada_chains_the_json_error(tmp_path: Path) -> None:
    # Arrange
    _gravar_prepared(tmp_path, "{não é json")

    # Act
    with pytest.raises(PastaPreparadaError) as info:
        ler_pasta_preparada(tmp_path)

    # Assert
    assert isinstance(info.value.__cause__, ValueError)


def test_ler_pasta_preparada_with_a_file_says_it_is_not_a_dir(
    tmp_path: Path,
) -> None:
    """RNF-08 caminho que é arquivo: a mensagem diz que não é uma pasta."""
    # Arrange
    arquivo = tmp_path / "arquivo.txt"
    arquivo.write_text("x", encoding="utf-8")

    # Act
    with pytest.raises(PastaPreparadaError, match="não é uma pasta") as info:
        ler_pasta_preparada(arquivo)

    # Assert
    mensagem = str(info.value)
    assert str(arquivo) in mensagem
    assert "prepared.json" not in mensagem
