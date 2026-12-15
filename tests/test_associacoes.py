# Requisitos: RN-28
"""Testes das associações de palavra-chave por G2 (labiialex_pipeline/associacoes.py).

A referência é o que o ``r/assoc_g2_reference.R`` calcula por laço explícito
sobre a matriz sintética ``tests/fixtures/associacoes/dtm.csv``: todos os
pares foco x outra forma, sem corte. O teste roda sem o R. A conferência
adicional usa o ``scipy.stats.power_divergence`` com a razão de
verossimilhança.
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import power_divergence

from labiialex_pipeline.associacoes import (
    COLUNAS_DAS_ASSOCIACOES,
    MAX_FOCAIS,
    Associacao,
    associar_foco,
    linhas_do_csv,
    selecionar_associacoes,
    separar_focos,
)
from labiialex_pipeline.errors import ConfigError

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "associacoes"
#: Tolerância absoluta da comparação com o R e com o scipy.
TOLERANCIA = 1e-10
#: Focos gravados pelo script do R, na ordem do ``assoc_r.csv``.
FOCOS_DO_R = ("brisa", "cálice")
#: ``g2`` de ``brisa;hélice`` e de ``brisa;farol`` calculados à mão no README
#: do fixture, com seis casas nos logaritmos.
G2_A_MAO_BRISA_HELICE = 2.141504
G2_A_MAO_BRISA_FAROL = 5.822063


def _matriz() -> tuple[np.ndarray, list[str]]:
    """Matriz binária e formas do ``dtm.csv`` do fixture."""
    frame = pd.read_csv(FIXTURES / "dtm.csv", sep=";", encoding="utf-8", dtype=str)
    return frame.iloc[:, 1:].to_numpy(dtype=int), list(frame.columns[1:])


def _referencia(foco: str) -> pd.DataFrame:
    """Linhas do ``assoc_r.csv`` de um foco, na ordem do arquivo."""
    frame = pd.read_csv(FIXTURES / "assoc_r.csv", sep=";", encoding="utf-8",
                        dtype={"foco": str, "colocado": str, "sinal": str})
    return frame[frame["foco"] == foco].reset_index(drop=True)


def _todas(foco: str) -> list[Associacao]:
    """Todas as associações do foco no fixture, sem corte."""
    matriz, formas = _matriz()
    return associar_foco(matriz, formas, foco)


def _por_colocado(associacoes: list[Associacao]) -> dict[str, Associacao]:
    """Associações indexadas pela forma colocada."""
    return {a.colocado: a for a in associacoes}


# ------------------------------------------------------- igualdade com o R


@pytest.mark.parametrize("foco", FOCOS_DO_R)
def test_associar_foco_equals_r_reference(foco: str) -> None:
    """RN-28 Contagens, esperado, G2, sinal e p-valor iguais aos do R."""
    # Arrange
    referencia = _referencia(foco)

    # Act
    associacoes = _todas(foco)

    # Assert: mesmos colocados, na ordem das colunas da matriz (a do R)
    assert [a.colocado for a in associacoes] == list(referencia["colocado"])
    for a, (_, linha) in zip(associacoes, referencia.iterrows()):
        assert a.foco == foco
        assert a.tabela == (linha["a"], linha["b"], linha["c"], linha["d"])
        assert a.conjunto == linha["a"]
        assert a.n_foco == linha["a"] + linha["b"]
        assert a.n_colocado == linha["a"] + linha["c"]
        assert a.n_uce == linha["n_uce"]
        assert a.sinal == linha["sinal"]
        assert a.esperado == pytest.approx(linha["esperado"], rel=0, abs=TOLERANCIA)
        assert a.g2 == pytest.approx(linha["g2"], rel=0, abs=TOLERANCIA)
        assert a.p_valor == pytest.approx(linha["p_valor"], rel=0, abs=TOLERANCIA)


@pytest.mark.parametrize("foco", FOCOS_DO_R)
def test_associar_foco_g2_equals_scipy_power_divergence(foco: str) -> None:
    """RN-28 O G2 bate com o power_divergence de razão de verossimilhança."""
    # Arrange
    associacoes = _todas(foco)

    # Act: só as células de margem positiva entram. Na de margem nula (ébano)
    # o observado e o esperado são 0, e o scipy daria 0/0 (NaN)
    estatisticas = []
    for a in associacoes:
        observado = np.array(a.tabela, dtype=float)
        linhas = (a.n_foco, a.n_uce - a.n_foco)
        colunas = (a.n_colocado, a.n_uce - a.n_colocado)
        esperado = np.array([linhas[i] * colunas[j] / a.n_uce
                             for i in (0, 1) for j in (0, 1)])
        positivas = esperado > 0
        resultado = power_divergence(observado[positivas], esperado[positivas],
                                     lambda_="log-likelihood")
        estatisticas.append(float(resultado.statistic))

    # Assert
    for a, estatistica in zip(associacoes, estatisticas):
        assert a.g2 == pytest.approx(estatistica, rel=0, abs=TOLERANCIA)


def test_associar_foco_g2_matches_hand_computed_cases() -> None:
    """RN-28 O G2 bate com os dois cálculos à mão do README do fixture."""
    # Act
    brisa = _por_colocado(_todas("brisa"))

    # Assert: a conta à mão arredonda os logaritmos a seis casas
    assert brisa["hélice"].tabela == (5, 3, 5, 11)
    assert brisa["hélice"].g2 == pytest.approx(G2_A_MAO_BRISA_HELICE, abs=1e-5)
    assert brisa["farol"].tabela == (0, 8, 6, 10)
    assert brisa["farol"].g2 == pytest.approx(G2_A_MAO_BRISA_FAROL, abs=1e-6)
    assert brisa["farol"].sinal == "-"


def test_associar_foco_with_collocate_in_every_uce_gives_zero_and_plus() -> None:
    # Act: ébano está nas 24 UCEs (b = 0 e d = 0)
    ebano = _por_colocado(_todas("cálice"))["ébano"]

    # Assert
    assert ebano.tabela == (6, 0, 18, 0)
    assert ebano.g2 == 0.0
    assert ebano.p_valor == 1.0
    assert ebano.sinal == "+"


def test_associar_foco_with_observed_equal_to_expected_gives_plus() -> None:
    # Act: brisa;jangada tem a = E = 4
    jangada = _por_colocado(_todas("brisa"))["jangada"]

    # Assert
    assert jangada.esperado == 4.0
    assert jangada.sinal == "+"


def test_associar_foco_leaves_the_focus_out_of_its_collocates() -> None:
    # Act
    colocados = [a.colocado for a in _todas("brisa")]

    # Assert
    assert "brisa" not in colocados
    assert len(colocados) == len(_matriz()[1]) - 1


def test_associar_foco_outside_matrix_raises_config_error() -> None:
    # Arrange
    matriz, formas = _matriz()

    # Act / Assert
    with pytest.raises(ConfigError, match="fora da matriz"):
        associar_foco(matriz, formas, "inexistente")


def test_associar_foco_without_uces_raises_config_error() -> None:
    # Arrange
    formas = ["brisa", "farol"]

    # Act / Assert
    with pytest.raises(ConfigError, match="UCE"):
        associar_foco(np.zeros((0, 2), dtype=int), formas, "brisa")


# ------------------------------------------------------- seleção e ordem


def test_selecionar_associacoes_orders_by_g2_and_breaks_ties_by_code_point() -> None:
    """RN-28 G2 decrescente, empate pela forma em ordem de ponto de código."""
    # Act
    selecionadas = selecionar_associacoes(_todas("brisa"), top=30, min_freq=1)

    # Assert: zelo (U+007A) antes de ânimo (U+00E2), mesmo g2 bit a bit
    assert [a.colocado for a in selecionadas] == [
        "gáudio", "farol", "íris", "hélice", "zelo", "ânimo", "cálice",
        "jangada", "ébano",
    ]


def test_selecionar_associacoes_three_way_tie_and_opposite_signs() -> None:
    # Act
    selecionadas = selecionar_associacoes(_todas("cálice"), top=30, min_freq=1)

    # Assert: gáudio (+) e jangada (-) empatam e o sinal não desempata
    assert [a.colocado for a in selecionadas] == [
        "gáudio", "jangada", "hélice", "farol", "íris", "brisa", "zelo", "ânimo",
        "ébano",
    ]
    assert [a.sinal for a in selecionadas[:2]] == ["+", "-"]


def test_selecionar_associacoes_keeps_both_signs() -> None:
    """RN-28 Atração e repulsão entram na seleção."""
    # Act
    selecionadas = selecionar_associacoes(_todas("brisa"), top=30, min_freq=1)

    # Assert
    assert {a.sinal for a in selecionadas} == {"+", "-"}


@pytest.mark.parametrize("foco", FOCOS_DO_R)
def test_selecionar_associacoes_order_does_not_depend_on_column_order(
    foco: str,
) -> None:
    """RN-28 Colunas em ordem inversa dão a mesma ordem, com o desempate."""
    # Arrange: a matriz do fixture já vem em ordem de ponto de código, e a
    # ordem inversa obriga a chave de desempate a trabalhar
    matriz, formas = _matriz()
    esperada = [a.colocado for a in selecionar_associacoes(
        associar_foco(matriz, formas, foco), top=30, min_freq=1)]

    # Act
    invertidas = associar_foco(matriz[:, ::-1], formas[::-1], foco)
    obtida = [a.colocado for a in selecionar_associacoes(
        invertidas, top=30, min_freq=1)]

    # Assert
    assert obtida == esperada


def _associacao(colocado: str, sinal: str, g2: float = 1.5) -> Associacao:
    """Associação montada à mão, só com o que a seleção lê."""
    return Associacao(
        foco="foco", colocado=colocado, conjunto=1, n_foco=2, n_colocado=3,
        n_uce=10, esperado=0.6, g2=g2, sinal=sinal, p_valor=0.2)


def test_selecionar_associacoes_tie_ignores_the_sign() -> None:
    """RN-28 No empate, o colocado de sinal - vem antes quando é menor."""
    # Arrange: abraço (-) vem antes de zebra (+) em ponto de código
    associacoes = [_associacao("zebra", "+"), _associacao("abraço", "-")]

    # Act
    selecionadas = selecionar_associacoes(associacoes, top=30, min_freq=1)

    # Assert
    assert [(a.colocado, a.sinal) for a in selecionadas] == [
        ("abraço", "-"), ("zebra", "+")]


def test_selecionar_associacoes_tie_compares_collocates_in_nfc() -> None:
    """RN-28 O desempate compara a forma em NFC, não como veio."""
    # Arrange: em NFD, ébano começa por "e" (U+0065) e viria antes de farol;
    # em NFC começa por U+00E9 e vem depois
    ebano_nfd = unicodedata.normalize("NFD", "ébano")
    associacoes = [_associacao(ebano_nfd, "+"), _associacao("farol", "+")]

    # Act
    selecionadas = selecionar_associacoes(associacoes, top=30, min_freq=1)

    # Assert
    assert [a.colocado for a in selecionadas] == ["farol", ebano_nfd]


@pytest.mark.parametrize(
    ("min_freq", "fora"),
    [
        (6, set()),
        (7, {"cálice", "farol"}),
        (9, {"cálice", "farol", "zelo", "ânimo"}),
    ],
)
def test_selecionar_associacoes_filters_by_collocate_uce_count(
    min_freq: int, fora: set[str],
) -> None:
    # Arrange
    todas = _todas("brisa")

    # Act
    selecionadas = selecionar_associacoes(todas, top=30, min_freq=min_freq)

    # Assert
    assert {a.colocado for a in selecionadas} == {a.colocado for a in todas} - fora
    assert all(a.n_colocado >= min_freq for a in selecionadas)


def test_selecionar_associacoes_keeps_the_top_k() -> None:
    # Act
    selecionadas = selecionar_associacoes(_todas("brisa"), top=3, min_freq=1)

    # Assert
    assert [a.colocado for a in selecionadas] == ["gáudio", "farol", "íris"]


@pytest.mark.parametrize(("top", "min_freq"), [(0, 2), (30, 0)])
def test_selecionar_associacoes_with_invalid_limits_raises_config_error(
    top: int, min_freq: int,
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError):
        selecionar_associacoes(_todas("brisa"), top=top, min_freq=min_freq)


# ------------------------------------------------------- consulta


@pytest.mark.parametrize(
    ("consulta", "esperado"),
    [
        ("brisa", ["brisa"]),
        ("brisa, cálice", ["brisa", "cálice"]),
        (" brisa ,,cálice, ", ["brisa", "cálice"]),
        ("plano de saúde,dor", ["plano de saúde", "dor"]),
        (",".join(f"t{i}" for i in range(MAX_FOCAIS)),
         [f"t{i}" for i in range(MAX_FOCAIS)]),
    ],
    ids=["um", "dois", "espacos-e-vazios", "expressao", "seis"],
)
def test_separar_focos_splits_on_commas(consulta: str, esperado: list[str]) -> None:
    # Act / Assert
    assert separar_focos(consulta) == esperado


@pytest.mark.parametrize(
    ("consulta", "trecho"),
    [
        ("", "--query"),
        (" , ,", "--query"),
        (",".join(f"t{i}" for i in range(MAX_FOCAIS + 1)), "6"),
    ],
    ids=["vazia", "so-virgulas", "sete"],
)
def test_separar_focos_without_terms_or_with_more_than_six_raises(
    consulta: str, trecho: str,
) -> None:
    """RNF-08 Consulta sem termo ou com mais de 6 levanta ConfigError."""
    # Act / Assert
    with pytest.raises(ConfigError, match=trecho):
        separar_focos(consulta)


# ------------------------------------------------------- CSV


def test_linhas_do_csv_writes_header_and_six_decimals() -> None:
    """RN-28 Cabeçalho do brief, seis casas e p-valor com %.6g."""
    # Arrange
    brisa = _por_colocado(_todas("brisa"))

    # Act
    linhas = linhas_do_csv([brisa["farol"], brisa["gáudio"], brisa["ébano"]])

    # Assert
    assert linhas == [
        ";".join(COLUNAS_DAS_ASSOCIACOES),
        "brisa;farol;5.822063;-;0;8;6;24;2.000000;0.0158264",
        "brisa;gáudio;15.276340;+;8;8;12;24;4.000000;9.28725e-05",
        "brisa;ébano;0.000000;+;8;8;24;24;8.000000;1",
    ]


def test_colunas_das_associacoes_follow_the_brief() -> None:
    # Assert
    assert COLUNAS_DAS_ASSOCIACOES == (
        "foco", "colocado", "g2", "sinal", "conjunto", "n_foco", "n_colocado",
        "n_uce", "esperado", "p_valor",
    )


def test_linhas_do_csv_writes_tiny_negative_g2_as_zero() -> None:
    """RN-28 Um g2 da ordem de -1e-15 sai 0.000000, como o -0 do R sai 0."""
    # Arrange: o g2_tabela não corta em zero
    quase_zero = Associacao(
        foco="foco", colocado="colocado", conjunto=2, n_foco=4, n_colocado=5,
        n_uce=10, esperado=2.0, g2=-1e-15, sinal="+", p_valor=1.0)

    # Act
    linha = linhas_do_csv([quase_zero])[1]

    # Assert: o valor guardado não muda, só a escrita
    assert linha.split(";")[2] == "0.000000"
    assert quase_zero.g2 == -1e-15
