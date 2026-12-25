# Requisitos: RF-03
"""Testes das frases do pipeline reescritas para a tela."""

from __future__ import annotations

from pathlib import Path

import pytest

from aqs_interface import avisos
from labiialex_pipeline.pasta_preparada import (
    MSG_ARQUIVO_AUSENTE,
    MSG_PREPARED_INVALIDO,
)
from labiialex_pipeline.saida_etapa import aviso_de_apagados
from labiialex_pipeline.similitude import MISSING_IGRAPH_WARNING
from run_prepare import MSG_ETAPAS_ANTIGAS
from run_simi import LAYOUT_WARNING

#: Avisos de rotina escritos pelo próprio pipeline. Se a frase dele mudar, o teste
#: cai e o filtro é revisto.
DE_ROTINA = [
    aviso_de_apagados(Path("chd"), ["a.csv"]),
    aviso_de_apagados(Path("saida/afc_spec"), ["a.csv", "b.csv"]),
    MSG_ETAPAS_ANTIGAS.format(etapas="kwic, chd"),
]


@pytest.mark.parametrize(("texto", "frase"), [
    ("Classes pequenas (<10 UCEs): [12].", "A classe 12 tem menos de 10 trechos."),
    ("Classes pequenas (<10 UCEs): [3, 4, 12].",
     "As classes 3, 4 e 12 têm menos de 10 trechos."),
    ("Atingiu 3 de 9 classes pedidas (as demais classes não puderam ser divididas).",
     "Você pediu 9 classes e o corpus só se dividiu em 3."),
    ("1 de 71 UCEs sem valor em sexo ficam fora das especificidades e da AFC dessa "
     "variável.",
     "1 de 71 trechos está sem valor em sexo e fica fora das comparações dessa "
     "variável."),
    ("aviso que ninguém traduziu", "aviso que ninguém traduziu"),
])
def test_traduzir(texto: str, frase: str) -> None:
    """Aviso conhecido vira frase, e o desconhecido sai igual."""
    assert avisos.traduzir(texto) == frase


def test_traduzir_keeps_the_term_the_page_looks_for() -> None:
    """A página esconde este aviso por "célula esperada"."""
    frase = avisos.traduzir(
        "3 formas características têm célula esperada <5 (χ² frágil; interprete com "
        "cautela). Por classe: C1:1, C3:2")
    assert "célula esperada" in frase
    assert "1 na classe 1 e 2 na classe 3" in frase


def test_traduzir_follows_the_constants_of_the_pipeline() -> None:
    """Se o pipeline mudar a frase, o teste cai e a tradução é revista."""
    for texto in (LAYOUT_WARNING.format(iterations=50000), MISSING_IGRAPH_WARNING):
        assert avisos.traduzir(texto) != texto


@pytest.mark.parametrize(("arquivo", "trecho"), [
    ("run_chd.py", 'f"Classes pequenas (<{'),
    ("run_chd.py", "formas características têm célula esperada <5"),
    ("run_chd.py", "classes pedidas "),
    ("run_chd.py", 'f"Estabilidade pulada: '),
    ("run_chd.py", 'f"Referência R pulada: '),
    ("labiialex_pipeline/reinert.py", "UCE(s) ficaram sem forma no subconjunto"),
    ("labiialex_pipeline/matrix.py", "UCEs; mínimo {MIN_UCES}"),
    ("labiialex_pipeline/matrix.py", "UCEs com forma retida (de"),
    ("run_afc_spec.py", "UCEs sem valor em {var} "),
])
def test_the_original_sentence_still_exists(arquivo: str, trecho: str) -> None:
    """Cada frase traduzida ainda é escrita pelo pipeline."""
    raiz = Path(__file__).resolve().parents[1]
    assert trecho in (raiz / arquivo).read_text(encoding="utf-8")


@pytest.mark.parametrize("marca", ["", "AVISO: ", ">>> AVISO: "])
@pytest.mark.parametrize("texto", DE_ROTINA)
def test_routine_warning_stays_out_of_the_screen(texto: str, marca: str) -> None:
    """O aviso de rotina sai da tela e continua no registro."""
    registro = {"id": "t", "avisos": [marca + texto, "Aviso que fica."]}
    assert avisos.conferir_rotina(marca + texto)
    assert avisos.traduzir_registro(registro)["avisos"] == ["Aviso que fica."]
    assert len(registro["avisos"]) == 2


def test_other_warnings_are_not_routine() -> None:
    """Só os dois avisos de rotina ficam de fora."""
    assert not avisos.conferir_rotina(LAYOUT_WARNING.format(iterations=9))
    assert not avisos.conferir_rotina("Classes pequenas (<10 UCEs): [12].")


@pytest.mark.parametrize("modelo", [MSG_ARQUIVO_AUSENTE, MSG_PREPARED_INVALIDO])
def test_damaged_preparation_never_shows_path_or_script(modelo: str) -> None:
    """O erro que cita o ``prepared.json`` vira a frase de Calibrar."""
    texto = modelo.format(caminho="/a/b/saida/prepared.json", pasta="/a/b/saida")
    assert avisos.traduzir(texto) == (
        "Um arquivo da preparação está danificado. Prepare de novo.")


def test_traduzir_registro_changes_only_the_copy() -> None:
    """Mensagem, avisos e passos mudam na tela, e o registro fica igual."""
    texto = "Apenas 2 UCEs; mínimo 4. Corpus pequeno demais."
    registro = {"id": "t", "mensagem": texto, "avisos": [texto],
                "passos": [{"mensagem": texto}, {"mensagem": None}]}
    visto = avisos.traduzir_registro(registro)
    assert visto["mensagem"] == visto["avisos"][0] == visto["passos"][0]["mensagem"]
    assert "trechos de menos" in visto["mensagem"]
    assert registro["mensagem"] == registro["passos"][0]["mensagem"] == texto
