# Requisitos: RNF-06, RN-05
"""Testes do arquivos_de_variavel.py: de que variável é cada arquivo."""

from __future__ import annotations

import json
import unicodedata
from pathlib import Path

import pytest

from labiialex_pipeline.arquivos_de_variavel import (
    achar_variavel,
    e_de_variavel_ausente,
    ler_nomes_da_afc,
    ler_variaveis,
    nomear_nas_emocoes,
)


def _preparar(pasta: Path, *variaveis: str, nomes: object = None) -> Path:
    """Grava o cabeçalho do uce_meta.csv e a troca de nomes da AFC."""
    colunas = ";".join(("uce_id", "uci_id", *variaveis, "n_tokens", "n_active"))
    (pasta / "uce_meta.csv").write_text(f"{colunas}\n", encoding="utf-8")
    (pasta / "afc_spec").mkdir()
    (pasta / "emotions").mkdir()
    if nomes is not None:
        (pasta / "afc_spec" / "afc_spec_comparison.json").write_text(
            json.dumps({"nomes_de_arquivo": nomes}), encoding="utf-8")
    return pasta


def _gravar(pasta: Path, relativo: str) -> Path:
    (pasta / relativo).parent.mkdir(exist_ok=True)
    (pasta / relativo).write_bytes(b"x")
    return pasta / relativo


def test_ler_variaveis_leaves_out_the_columns_of_the_preparation(
    tmp_path: Path,
) -> None:
    _preparar(tmp_path, "tema", "n_participantes")
    assert ler_variaveis(tmp_path) == ["tema", "n_participantes"]


@pytest.mark.parametrize("conteudo", [None, b"", b"\xff\xfe;x\n"])
def test_ler_variaveis_without_a_readable_file_is_none(
    tmp_path: Path, conteudo: bytes | None,
) -> None:
    if conteudo is not None:
        (tmp_path / "uce_meta.csv").write_bytes(conteudo)
    assert ler_variaveis(tmp_path) is None


@pytest.mark.parametrize(("nomes", "esperado"), [
    ({"a/b": "a_b"}, {"a/b": "a_b"}), (None, {}), ([1], {}), ({"a": 3}, {}),
])
def test_ler_nomes_da_afc_accepts_only_a_map_of_names(
    tmp_path: Path, nomes: object, esperado: dict[str, str],
) -> None:
    assert ler_nomes_da_afc(_preparar(tmp_path, nomes=nomes)) == esperado


def test_nomear_nas_emocoes_follows_the_rule_of_the_step() -> None:
    assert nomear_nas_emocoes(["a/b", "Tema", "tema", "a_b"]) == {
        "Tema": "Tema", "tema": "tema_2", "a_b": "a_b", "a/b": "a_b_2"}


def test_achar_variavel_goes_from_the_file_name_to_the_variable() -> None:
    variaveis, nomes = ["Tema", "tema", "serviço"], {"tema": "tema_2"}
    assert achar_variavel("tema_2", variaveis, nomes) == "tema"
    assert achar_variavel("TEMA", variaveis, nomes) == "Tema"
    decomposto = unicodedata.normalize("NFD", "serviço")
    assert achar_variavel(decomposto, variaveis, nomes) == "serviço"
    assert achar_variavel("idade", variaveis, nomes) is None


@pytest.mark.parametrize(("relativo", "esperado"), [
    ("afc_spec/specificities_idade.csv", True),
    ("afc_spec/specificities_idade_r.csv", True),
    ("afc_spec/specificities_idade.png", True),
    ("lda/lda_topicos_por_idade.png", True),
    ("lda/lda_topicos_por_idade.csv", True),
    ("lda/lda_topicos_por_tipo_local.png", False),
    ("lda/lda_palavras.png", False),
    ("afc_spec/specificities_tema.png", False),
    ("afc_spec/_spec_table_idade.csv", True),
    ("afc_spec/_afc_var_idade_table.csv", True),
    ("afc_spec/afc_var_idade_plane.png", True),
    ("emotions/emotions_by_idade.png", True),
    ("emotions/emotions_by_tema_2.csv", True),
    ("afc_spec/specificities_tema.csv", False),
    ("afc_spec/specificities_tema_r.csv", False),
    ("afc_spec/afc_var_tema_coords_modalidades.csv", False),
    ("afc_spec/afc_var_tipo_local_inertia.csv", False),
    ("emotions/emotions_by_tipo_local.png", False),
    ("afc_spec/afc_plane.png", False),
    ("afc_spec/afc_spec_comparison.json", False),
    ("emotions/emotions_overall.png", False),
])
def test_e_de_variavel_ausente_by_file(
    tmp_path: Path, relativo: str, esperado: bool,
) -> None:
    pasta = _preparar(tmp_path, "tema", "tipo/local",
                      nomes={"tipo/local": "tipo_local"})
    assert e_de_variavel_ausente(_gravar(pasta, relativo), pasta) is esperado


def test_e_de_variavel_ausente_accepts_the_long_name_of_an_older_version(
    tmp_path: Path,
) -> None:
    """RNF-06 As emoções gravavam a pergunta longa inteira, com o e/ou trocado."""
    # Arrange
    pergunta = "O que mais pesou durante todo o tratamento da criança " * 3
    pasta = _preparar(tmp_path, f"{pergunta}no sono e/ou na comida")

    # Act and assert
    for fim, esperado in (("no sono e_ou na comida", False), ("na escola", True)):
        arquivo = _gravar(pasta, f"emotions/emotions_by_{pergunta}{fim}.png")
        assert e_de_variavel_ausente(arquivo, pasta) is esperado


def test_e_de_variavel_ausente_without_uce_meta_is_false(tmp_path: Path) -> None:
    pasta = _preparar(tmp_path)
    (pasta / "uce_meta.csv").unlink()
    arquivo = _gravar(pasta, "emotions/emotions_by_tema.png")
    assert not e_de_variavel_ausente(arquivo, pasta)


def test_e_de_variavel_ausente_compares_names_as_the_disk_does(
    tmp_path: Path,
) -> None:
    """No macOS, o arquivo da variável guarda a caixa da rodada anterior."""
    # Arrange
    pasta = _preparar(tmp_path, "tema")
    arquivo = _gravar(pasta, "emotions/emotions_by_Tema.png")
    mesmo_arquivo = (pasta / "emotions" / "emotions_by_tema.png").exists()

    # Act and assert
    assert e_de_variavel_ausente(arquivo, pasta) is not mesmo_arquivo
