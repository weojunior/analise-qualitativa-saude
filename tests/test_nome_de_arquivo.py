# Requisitos: RNF-08, RN-37
"""Testes do corte do nome de arquivo longo e de quem o usa."""

from __future__ import annotations

import unicodedata

import pytest

import run_afc_spec
import run_all
import run_extras
import run_sentiment
from labiialex_pipeline import kwic, manifesto
from labiialex_pipeline.arquivos_de_variavel import nomear_nas_emocoes
from labiialex_pipeline.nome_de_arquivo import MAX_BYTES_DO_NOME, cortar_nome

LONGO = "como você descreve a comunicação da equipe durante o tratamento " * 4
OUTRO = LONGO + "e depois"


def _bytes(nome: str) -> int:
    return len(nome.encode("utf-8"))


def test_cortar_nome_keeps_the_name_at_the_limit() -> None:
    assert cortar_nome("a" * MAX_BYTES_DO_NOME) == "a" * MAX_BYTES_DO_NOME
    assert cortar_nome("a" * (MAX_BYTES_DO_NOME - 6), "_lemma") == (
        "a" * (MAX_BYTES_DO_NOME - 6) + "_lemma")


@pytest.mark.parametrize("nome", ["a" * 300, "ação " * 50, "💊" * 70])
@pytest.mark.parametrize("final", ["", "_lemma"])
def test_cortar_nome_fits_the_limit_and_keeps_the_ending(
    nome: str, final: str,
) -> None:
    # Act
    cortado = cortar_nome(nome, final)

    # Assert
    assert MAX_BYTES_DO_NOME - 4 < _bytes(cortado) <= MAX_BYTES_DO_NOME
    assert cortado.endswith(final)
    assert nome.startswith(cortado.removesuffix(final)[:-7])
    assert cortar_nome(cortado) == cortado


def test_cortar_nome_does_not_split_an_accented_letter() -> None:
    """O acento escrito em caractere próprio não fica para trás."""
    for sobra in range(4):
        nome = "x" * sobra + unicodedata.normalize("NFD", "ã" * 100)
        inicio = cortar_nome(nome)[:-7]
        assert unicodedata.normalize("NFC", inicio).lstrip("x").strip("ã") == ""


NOMEADORES = {
    "manifesto": lambda nome: manifesto.nome_manifesto("extras", nome),
    "kwic": lambda nome: kwic.kwic_variant(nome, "lemma"),
    "kwic_regex": lambda nome: kwic.kwic_variant(nome, "regex"),
    "arvore": lambda nome: run_extras._nome_da_arvore(nome, "right"),
    "keyness": lambda nome: run_extras._nome_do_alvo(None, nome, "sim")[0],
    "log": lambda nome: run_all.nome_do_log(f"kwic_{nome}"),
    "emocoes": lambda nome: nomear_nas_emocoes([nome])[nome],
    "sentimento": lambda nome: run_sentiment.nomes_de_arquivo([nome])[nome],
    "afc": lambda nome: run_afc_spec.output_stems([nome])[nome],
}


@pytest.mark.parametrize("quem", NOMEADORES)
def test_long_names_are_cut_and_do_not_collide(quem: str) -> None:
    """Dois termos longos com o mesmo começo dão dois arquivos."""
    # Arrange
    nomear = NOMEADORES[quem]
    enfeite = len("manifesto_extras_.json") if quem == "manifesto" else 0

    # Act
    nomes = [nomear(LONGO), nomear(OUTRO)]

    # Assert
    assert len(set(nomes)) == 2
    assert all(_bytes(nome) <= MAX_BYTES_DO_NOME + enfeite for nome in nomes)


@pytest.mark.parametrize("consulta", [LONGO, "dor, " + LONGO])
@pytest.mark.parametrize("modo", kwic.KWIC_MODES)
def test_manifest_has_the_variant_of_the_kwic_file(consulta: str, modo: str) -> None:
    """A situação da etapa casa o CSV com o manifesto pelo nome."""
    variante = kwic.kwic_variant(consulta, modo)
    assert manifesto.nome_manifesto("kwic", variante) == (
        f"manifesto_kwic_{variante}.json")


@pytest.mark.parametrize("direcao", ["left", "right", "both"])
def test_manifest_has_the_variant_of_the_tree_file(direcao: str) -> None:
    nome = run_extras._nome_da_arvore(LONGO, direcao)
    assert nome.endswith(f"_{direcao}")
    assert manifesto.nome_manifesto("extras", nome) == (
        f"manifesto_extras_{nome}.json")
