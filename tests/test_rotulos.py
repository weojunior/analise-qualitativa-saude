# Requisitos: RN-26
"""Testes do rótulo sugerido das classes da CHD (labiialex_pipeline/rotulos.py).

O caso de ponta a ponta usa a matriz e a partição de ``fixtures/chd_perfil``,
com o perfil calculado pelo ``_class_profiles``. As formas ``_ctx``, ``anon_``
e ``2024`` têm sinal positivo e qui-quadrado alto e devem sair do rótulo, e
``plano_saúde`` (sublinhado no meio) deve ficar.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd
import pytest

from labiialex_pipeline import reinert
from labiialex_pipeline.errors import ChdError, PipelineError
from labiialex_pipeline.reinert import CharacteristicTerm
from labiialex_pipeline.rotulos import (
    N_TERMOS_PRINCIPAIS,
    N_TERMOS_ROTULO,
    RotuloClasse,
    forma_entra_no_rotulo,
    ordenar_formas_do_rotulo,
    rotular_classes,
)

#: Fixture do perfil das classes (matriz binária e partição sintéticas).
PERFIL_DIR = Path(__file__).resolve().parent / "fixtures" / "chd_perfil"
#: Classes do fixture, numeradas de 1 a 3, mais a classe 0.
PERFIL_N_CLASSES = 3
#: Rótulos esperados no fixture, depois do filtro e do desempate.
ROTULOS_FIXTURE = [
    RotuloClasse(1, 9, "acolhimento / atendimento / dor",
                 "acolhimento, atendimento, dor"),
    RotuloClasse(2, 9, "enfermeira / médico / espera", "enfermeira, médico, espera"),
    RotuloClasse(3, 8, "remédio / plano_saúde / preço",
                 "remédio, plano_saúde, preço"),
]


def _termo(forma: str, qui2: float, sinal: str = "+") -> CharacteristicTerm:
    """Monta um termo do perfil com contagens irrelevantes para o rótulo."""
    return CharacteristicTerm(
        form=forma, chi2=qui2, sign=sinal, n_in_class=1, n_total=1)


@pytest.mark.parametrize(
    ("forma", "esperado"),
    [
        ("acolhimento", True),
        ("plano_saúde", True),
        ("covid19", True),
        ("_ctx", False),
        ("anon_", False),
        ("_", False),
        ("2024", False),
        ("", False),
    ],
)
def test_forma_entra_no_rotulo_filtra_marcador_e_digitos(
    forma: str, esperado: bool,
) -> None:
    # Act
    resultado = forma_entra_no_rotulo(forma)

    # Assert
    assert resultado is esperado


def test_ordenar_formas_do_rotulo_usa_qui2_decrescente() -> None:
    # Arrange
    termos = [_termo("dor", 6.2), _termo("acolhimento", 26.0), _termo("fila", 9.1)]

    # Act
    formas = ordenar_formas_do_rotulo(termos)

    # Assert
    assert formas == ["acolhimento", "fila", "dor"]


def test_ordenar_formas_do_rotulo_desempata_pela_forma_em_nfc() -> None:
    # Arrange: em NFD, "éa" começa por "e" (0x65) e viria antes de "fa". Em NFC,
    # "é" é 0xE9, maior que "f" (0x66), e "fa" vem antes.
    ea_nfd = unicodedata.normalize("NFD", "éa")
    termos = [_termo(ea_nfd, 5.7), _termo("fa", 5.7)]

    # Act
    formas = ordenar_formas_do_rotulo(termos)

    # Assert
    assert formas == ["fa", ea_nfd]


def test_ordenar_formas_do_rotulo_tira_sinal_negativo_e_filtradas() -> None:
    # Arrange
    termos = [
        _termo("anon_", 30.0), _termo("espera", 20.0, "-"), _termo("2024", 15.0),
        _termo("preço", 10.0),
    ]

    # Act
    formas = ordenar_formas_do_rotulo(termos)

    # Assert
    assert formas == ["preço"]


def test_rotular_classes_no_fixture_do_perfil() -> None:
    # Arrange
    matriz = pd.read_csv(PERFIL_DIR / "matriz.csv", sep=";", encoding="utf-8")
    particao = pd.read_csv(PERFIL_DIR / "particao.csv", sep=";", encoding="utf-8")
    classes = matriz["uce_id"].map(dict(zip(particao["uce_id"], particao["classe"])))
    forms = list(matriz.columns[1:])
    tamanhos, termos = reinert._class_profiles(
        matriz[forms].to_numpy(), classes.to_numpy(), PERFIL_N_CLASSES, forms,
        reinert.CHI2_THRESHOLD,
    )

    # Act
    rotulos = rotular_classes(termos, tamanhos)

    # Assert
    assert rotulos == ROTULOS_FIXTURE


def test_rotular_classes_limita_rotulo_e_termos_principais() -> None:
    # Arrange: 12 formas positivas de qui-quadrado decrescente
    formas = [f"forma{i:02d}" for i in range(12)]
    termos = {1: [_termo(f, 100.0 - i) for i, f in enumerate(formas)]}

    # Act
    (rotulo,) = rotular_classes(termos, {1: 30})

    # Assert
    assert rotulo.rotulo == " / ".join(formas[:N_TERMOS_ROTULO])
    assert rotulo.termos == ", ".join(formas[:N_TERMOS_PRINCIPAIS])


def test_rotular_classes_sem_termo_positivo_da_rotulo_vazio() -> None:
    # Arrange
    termos = {1: [_termo("espera", 20.0, "-"), _termo("_ctx", 9.0)], 2: []}

    # Act
    rotulos = rotular_classes(termos, {1: 5, 2: 4})

    # Assert
    assert rotulos == [RotuloClasse(1, 5, "", ""), RotuloClasse(2, 4, "", "")]


def test_rotular_classes_ordena_classes_e_deixa_a_classe_zero_fora() -> None:
    # Arrange
    termos = {3: [_termo("c", 5.0)], 0: [_termo("z", 9.0)], 1: [_termo("a", 5.0)]}

    # Act
    rotulos = rotular_classes(termos, {0: 7, 1: 2, 3: 4})

    # Assert
    assert [r.classe for r in rotulos] == [1, 3]


def test_rotular_classes_sem_contagem_da_classe_levanta_chd_error() -> None:
    # Arrange
    termos = {1: [_termo("a", 5.0)], 2: [_termo("b", 5.0)]}

    # Act / Assert
    with pytest.raises(ChdError, match="classe 2") as erro:
        rotular_classes(termos, {1: 3})
    assert isinstance(erro.value, PipelineError)
