# Requisitos: RN-34, RNF-01
"""Testes do PPMI dos pares de formas (labiialex_pipeline/ppmi.py).

A referência é o ``r/ppmi_reference.R``, que obtém a coocorrência pela
``quanteda::fcm`` (4.4) e grava todos os pares do triângulo superior em
``tests/fixtures/ppmi`` com alpha 0,75 e 1. A igualdade é a 1e-10 e o teste
roda sem o R.
"""

from __future__ import annotations

import csv
import math
import unicodedata
from pathlib import Path
from random import Random

import numpy as np
import pytest

from labiialex_pipeline.errors import ConfigError, MatrixError, PipelineError
from labiialex_pipeline.ppmi import (
    ALPHA_PADRAO,
    COLUNAS_DO_CSV,
    MIN_COOC_PADRAO,
    TOP_PADRAO,
    ParDoPpmi,
    calcular_ppmi,
    coocorrencia,
    pares_do_triangulo,
    selecionar_pares,
    texto_do_csv,
    validar_opcoes,
)

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ppmi"
#: Arquivo da referência de cada alpha.
REFERENCIAS = {0.75: "ppmi_r_a075.csv", 1.0: "ppmi_r_a1.csv"}
#: Tolerância absoluta da comparação com o R.
TOLERANCIA = 1e-10
#: Sementes das permutações da entrada nos testes de ordem.
SEMENTES = (0, 1, 2, 3, 4)
#: Pares do fixture (README): empates e cortes.
PAR_DE_COOC_1_COM_MAIOR_PPMI = ("ímpeto", "ótica")
PAR_NA_BORDA_DO_CORTE = ("ímpeto", "úmbria")
PAR_DE_COOC_1_EMPATADO = ("ótica", "úmbria")
#: Pares que passam no fixture com --min-cooc 2 e PPMI > 0 (README).
PARES_QUE_PASSAM = 30
#: Matriz em que o par (b, d) tem PMI exatamente 0 com alpha 1 e
#: coocorrência 2, achada por busca nas matrizes 0/1 pequenas.
MATRIZ_DE_PMI_ZERO = [[1, 1, 0, 0], [1, 0, 0, 1], [1, 1, 1, 0], [1, 1, 1, 1],
                      [1, 1, 0, 1], [1, 0, 1, 1], [1, 1, 1, 0]]
FORMAS_DE_PMI_ZERO = ["a", "b", "c", "d"]


def _ler_matriz() -> tuple[np.ndarray, list[str]]:
    """Matriz binária e formas do ``dtm.csv`` do fixture."""
    with (FIXTURE / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        cabecalho, *linhas = list(csv.reader(arquivo, delimiter=";"))
    matriz = np.array([[int(v) for v in linha[1:]] for linha in linhas])
    return matriz, cabecalho[1:]


def _referencia(alpha: float) -> list[dict[str, str]]:
    """Linhas da referência do R para o alpha."""
    with (FIXTURE / REFERENCIAS[alpha]).open(encoding="utf-8",
                                             newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _numero(texto: str) -> float:
    """Número da referência, com o ``-Inf`` do R."""
    return float("-inf") if texto == "-Inf" else float(texto)


def _por_par(pares: list[ParDoPpmi]) -> dict[tuple[str, str], ParDoPpmi]:
    return {(p.forma_a, p.forma_b): p for p in pares}


def _permutar(
    matriz: np.ndarray, formas: list[str], semente: int,
) -> tuple[np.ndarray, list[str]]:
    """Linhas e colunas em outra ordem, com cada forma na sua coluna."""
    gerador = Random(semente)
    linhas = list(range(matriz.shape[0]))
    colunas = list(range(matriz.shape[1]))
    gerador.shuffle(linhas)
    gerador.shuffle(colunas)
    return matriz[np.ix_(linhas, colunas)], [formas[k] for k in colunas]


# ------------------------------------------------------------- referência


@pytest.mark.parametrize("alpha", sorted(REFERENCIAS))
def test_pares_do_triangulo_equal_the_r_reference(alpha: float) -> None:
    """RN-34 Coocorrência exata, PPMI e PMI a 1e-10 e o -Inf igual nos 66 pares."""
    # Arrange
    matriz, formas = _ler_matriz()
    esperado = _referencia(alpha)

    # Act
    pares = pares_do_triangulo(matriz, formas, alpha, min_cooc=0)

    # Assert
    assert [(p.forma_a, p.forma_b) for p in pares] == [
        (linha["forma_a"], linha["forma_b"]) for linha in esperado]
    for par, linha in zip(pares, esperado):
        assert par.coocorrencia == int(linha["coocorrencia"])
        assert par.ppmi == pytest.approx(_numero(linha["ppmi"]), abs=TOLERANCIA)
        pmi = _numero(linha["pmi"])
        if math.isinf(pmi):
            assert par.pmi == pmi
        else:
            assert par.pmi == pytest.approx(pmi, abs=TOLERANCIA)


def test_pares_do_triangulo_pair_without_cooccurrence_has_minus_inf() -> None:
    """RN-34 Par que nunca coocorre: PMI -Inf e PPMI 0, sem aviso do numpy."""
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    with np.errstate(all="raise"):
        par = _por_par(pares_do_triangulo(matriz, formas, 0.75, min_cooc=0))[
            ("bruma", "nácar")]

    # Assert
    assert (par.coocorrencia, par.ppmi, par.pmi) == (0, 0.0, float("-inf"))


def test_pares_do_triangulo_with_min_cooc_keeps_only_pairs_from_the_cut() -> None:
    # Arrange
    matriz, formas = _ler_matriz()
    todos = pares_do_triangulo(matriz, formas, 0.75, min_cooc=0)

    # Act
    cortados = pares_do_triangulo(matriz, formas, 0.75, min_cooc=2)

    # Assert
    assert cortados == [p for p in todos if p.coocorrencia >= 2]


def test_coocorrencia_is_bt_b_with_zero_diagonal() -> None:
    # Arrange
    matriz, _ = _ler_matriz()
    esperado = matriz.T @ matriz
    np.fill_diagonal(esperado, 0)

    # Act
    cooc = coocorrencia(matriz)

    # Assert
    assert cooc.dtype.kind == "i"
    assert np.array_equal(cooc, esperado)
    assert int(cooc.sum()) == 400


# ---------------------------------------------------------- seleção e ordem


def test_calcular_ppmi_default_cut_gives_30_pairs_in_both_alphas() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    resultados = [calcular_ppmi(matriz, formas, alpha, MIN_COOC_PADRAO,
                                TOP_PADRAO) for alpha in (0.75, 1.0)]

    # Assert
    assert [len(r.pares) for r in resultados] == [PARES_QUE_PASSAM] * 2
    assert [r.pares_que_passam for r in resultados] == [PARES_QUE_PASSAM] * 2


@pytest.mark.parametrize("alpha", sorted(REFERENCIAS))
def test_calcular_ppmi_order_and_cut_equal_a_sort_of_the_reference(
    alpha: float,
) -> None:
    """RN-34 PPMI decrescente, coocorrência decrescente, forma_a e forma_b."""
    # Arrange
    matriz, formas = _ler_matriz()
    linhas = [linha for linha in _referencia(alpha)
              if int(linha["coocorrencia"]) >= MIN_COOC_PADRAO
              and _numero(linha["ppmi"]) > 0]
    linhas.sort(key=lambda linha: (-_numero(linha["ppmi"]),
                                   -int(linha["coocorrencia"]),
                                   linha["forma_a"], linha["forma_b"]))

    # Act
    resultado = calcular_ppmi(matriz, formas, alpha, MIN_COOC_PADRAO, TOP_PADRAO)

    # Assert
    assert [(p.forma_a, p.forma_b) for p in resultado.pares] == [
        (linha["forma_a"], linha["forma_b"]) for linha in linhas]


def test_calcular_ppmi_tie_of_ppmi_breaks_by_code_point_of_forma_a() -> None:
    """RN-34 zarpa (U+007A) antes de ânfora (U+00E2), contra a ordem de localidade."""
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    pares = calcular_ppmi(matriz, formas, 0.75, 2, TOP_PADRAO).pares
    ordem = [(p.forma_a, p.forma_b) for p in pares]

    # Assert
    zarpa, anfora = ordem.index(("zarpa", "égide")), ordem.index(("ânfora", "égide"))
    assert anfora == zarpa + 1
    assert pares[zarpa].ppmi == pares[anfora].ppmi


def test_calcular_ppmi_tie_of_ppmi_breaks_by_cooccurrence_descending() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    pares = calcular_ppmi(matriz, formas, 0.75, 1, TOP_PADRAO).pares
    ordem = [(p.forma_a, p.forma_b) for p in pares]

    # Assert
    borda = ordem.index(PAR_NA_BORDA_DO_CORTE)
    assert ordem[borda + 1] == PAR_DE_COOC_1_EMPATADO
    assert pares[borda].ppmi == pares[borda + 1].ppmi


def test_selecionar_pares_tie_of_ppmi_and_cooc_breaks_by_forma_b() -> None:
    # Arrange
    pares = [ParDoPpmi("a", "c", 3, 1.5, 1.5), ParDoPpmi("a", "b", 3, 1.5, 1.5),
             ParDoPpmi("a", "d", 4, 1.5, 1.5)]

    # Act
    selecionados = selecionar_pares(pares, min_cooc=1, top=10)

    # Assert
    assert [p.forma_b for p in selecionados] == ["d", "b", "c"]


def test_selecionar_pares_tie_of_ppmi_and_cooc_breaks_by_forma_a_first() -> None:
    """RN-34 forma_a decide antes de forma_b: (a, z) vem antes de (b, c)."""
    # Arrange
    pares = [ParDoPpmi("b", "c", 3, 1.5, 1.5), ParDoPpmi("a", "z", 3, 1.5, 1.5)]

    # Act
    selecionados = selecionar_pares(pares, min_cooc=1, top=10)

    # Assert
    assert [(p.forma_a, p.forma_b) for p in selecionados] == [("a", "z"),
                                                               ("b", "c")]


@pytest.mark.parametrize(("maior_cooc", "menor_cooc"), [(2, 3), (3, 2)])
def test_selecionar_pares_orders_by_the_exact_ppmi_not_the_rounded_one(
    maior_cooc: int, menor_cooc: int,
) -> None:
    """RN-34 PPMI que só difere abaixo da sexta casa decide antes da coocorrência."""
    # Arrange: os dois PPMI arredondam para 1.000000
    maior = ParDoPpmi("b", "c", maior_cooc, 1.0000002, 1.0000002)
    menor = ParDoPpmi("a", "d", menor_cooc, 1.0000001, 1.0000001)

    # Act
    selecionados = selecionar_pares([menor, maior], min_cooc=1, top=10)

    # Assert
    assert f"{maior.ppmi:.6f}" == f"{menor.ppmi:.6f}"
    assert selecionados == [maior, menor]


def test_selecionar_pares_keeps_a_ppmi_that_rounds_to_zero() -> None:
    """RN-34 O corte PPMI > 0 usa o valor exato: 1e-9 entra e sai 0.000000."""
    # Arrange
    pares = [ParDoPpmi("a", "b", 2, 1e-9, 1e-9), ParDoPpmi("a", "c", 2, 0.0, 0.0)]

    # Act
    selecionados = selecionar_pares(pares, min_cooc=1, top=10)

    # Assert
    assert selecionados == pares[:1]
    assert texto_do_csv(selecionados).splitlines()[1] == "a;b;2;0.000000;0.000000"


@pytest.mark.parametrize(("min_cooc", "passa"), [(1, True), (2, True),
                                                 (3, False)])
def test_calcular_ppmi_min_cooc_is_inclusive(min_cooc: int, passa: bool) -> None:
    """RN-34 ímpeto;úmbria tem coocorrência 2: entra com 1 e 2, sai com 3."""
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    pares = calcular_ppmi(matriz, formas, 0.75, min_cooc, TOP_PADRAO).pares

    # Assert
    assert (PAR_NA_BORDA_DO_CORTE in [(p.forma_a, p.forma_b) for p in pares]
            ) is passa


@pytest.mark.parametrize(("min_cooc", "passa"), [(1, True), (2, False)])
def test_calcular_ppmi_pair_with_cooc_1_leaves_only_by_the_cut(
    min_cooc: int, passa: bool,
) -> None:
    """RN-34 ímpeto;ótica tem o maior PPMI da tabela e coocorrência 1."""
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    pares = calcular_ppmi(matriz, formas, 0.75, min_cooc, TOP_PADRAO).pares

    # Assert
    ordem = [(p.forma_a, p.forma_b) for p in pares]
    assert (PAR_DE_COOC_1_COM_MAIOR_PPMI in ordem) is passa
    if passa:
        assert ordem[0] == PAR_DE_COOC_1_COM_MAIOR_PPMI


def test_calcular_ppmi_pair_with_pmi_exactly_zero_stays_out() -> None:
    """RN-34 PPMI > 0 estrito: o par com PMI 0,0 exato e coocorrência 2 não entra."""
    # Arrange
    matriz = np.array(MATRIZ_DE_PMI_ZERO)
    todos = _por_par(pares_do_triangulo(matriz, FORMAS_DE_PMI_ZERO, 1.0,
                                        min_cooc=0))

    # Act
    pares = calcular_ppmi(matriz, FORMAS_DE_PMI_ZERO, 1.0, 1, TOP_PADRAO).pares

    # Assert
    assert todos[("b", "d")].pmi == 0.0
    assert todos[("b", "d")].coocorrencia == 2
    assert ("b", "d") not in [(p.forma_a, p.forma_b) for p in pares]
    assert all(p.ppmi > 0 for p in pares)


@pytest.mark.parametrize(("top", "esperado"), [(1, 1), (29, 29), (30, 30),
                                               (31, 30)])
def test_calcular_ppmi_top_keeps_the_first_pairs(top: int, esperado: int) -> None:
    # Arrange
    matriz, formas = _ler_matriz()
    todos = calcular_ppmi(matriz, formas, 0.75, 2, TOP_PADRAO)

    # Act
    resultado = calcular_ppmi(matriz, formas, 0.75, 2, top)

    # Assert
    assert resultado.pares == todos.pares[:esperado]
    assert resultado.pares_que_passam == PARES_QUE_PASSAM


def test_calcular_ppmi_alpha_changes_the_values() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    com_suavizacao = _por_par(calcular_ppmi(matriz, formas, 0.75, 2, 200).pares)
    sem_suavizacao = _por_par(calcular_ppmi(matriz, formas, 1.0, 2, 200).pares)

    # Assert
    assert com_suavizacao[("nácar", "pétala")].ppmi == pytest.approx(
        1.5684, abs=1e-4)
    assert sem_suavizacao[("nácar", "pétala")].ppmi == pytest.approx(
        1.6439, abs=1e-4)


def test_calcular_ppmi_pmi_equals_ppmi_in_the_selected_pairs() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    pares = calcular_ppmi(matriz, formas, 0.75, 2, 200).pares

    # Assert
    assert all(p.pmi == p.ppmi for p in pares)


def test_calcular_ppmi_counts_forms_uces_and_pairs_with_cooccurrence() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act
    resultado = calcular_ppmi(matriz, formas, 0.75, 2, 200)

    # Assert
    assert (resultado.n_uces, resultado.n_formas) == (24, 12)
    assert resultado.pares_com_coocorrencia == 66 - 20
    assert resultado.formas_sem_coocorrencia == 0


# ---------------------------------------------------- ordem da entrada e NFC


@pytest.mark.parametrize("semente", SEMENTES)
@pytest.mark.parametrize("alpha", sorted(REFERENCIAS))
def test_calcular_ppmi_permuted_rows_and_columns_give_the_same_pairs(
    semente: int, alpha: float,
) -> None:
    # Arrange
    matriz, formas = _ler_matriz()
    esperado = calcular_ppmi(matriz, formas, alpha, 1, TOP_PADRAO)
    permutada, formas_permutadas = _permutar(matriz, formas, semente)

    # Act
    resultado = calcular_ppmi(permutada, formas_permutadas, alpha, 1, TOP_PADRAO)

    # Assert
    assert formas_permutadas != formas
    assert resultado == esperado
    assert texto_do_csv(resultado.pares) == texto_do_csv(esperado.pares)


def test_calcular_ppmi_nfd_names_give_the_same_pairs_in_nfc() -> None:
    # Arrange
    matriz, formas = _ler_matriz()
    esperado = calcular_ppmi(matriz, formas, 0.75, 1, TOP_PADRAO)
    em_nfd = [unicodedata.normalize("NFD", forma) for forma in formas]

    # Act
    resultado = calcular_ppmi(matriz, em_nfd, 0.75, 1, TOP_PADRAO)

    # Assert
    assert em_nfd != formas
    assert resultado == esperado


def test_calcular_ppmi_two_columns_with_the_same_nfc_form_raise() -> None:
    # Arrange
    matriz = np.array([[1, 1, 0], [1, 0, 1]])
    formas = ["pétala", unicodedata.normalize("NFD", "pétala"), "bruma"]

    # Act / Assert
    with pytest.raises(MatrixError, match="pétala"):
        calcular_ppmi(matriz, formas, 0.75, 2, TOP_PADRAO)


# --------------------------------------------------------- casos degenerados


def test_calcular_ppmi_form_without_cooccurrence_stays_out_without_nan() -> None:
    """RN-34 Forma só em UCE sem outra: linha de soma zero, sem dividir por 0."""
    # Arrange
    matriz, formas = _ler_matriz()
    sozinha = np.zeros((2, matriz.shape[1] + 1), dtype=int)
    sozinha[:, -1] = 1
    com_isolada = np.vstack([np.hstack([matriz, np.zeros((matriz.shape[0], 1),
                                                         dtype=int)]), sozinha])
    esperado = calcular_ppmi(matriz, formas, 0.75, 1, TOP_PADRAO)

    # Act
    with np.errstate(all="raise"):
        resultado = calcular_ppmi(com_isolada, [*formas, "xilema"], 0.75, 1,
                                  TOP_PADRAO)
        todos = pares_do_triangulo(com_isolada, [*formas, "xilema"], 0.75,
                                   min_cooc=0)

    # Assert
    assert resultado.pares == esperado.pares
    assert resultado.formas_sem_coocorrencia == 1
    assert all(p.pmi == float("-inf") for p in todos if "xilema" in
               (p.forma_a, p.forma_b))


@pytest.mark.parametrize(("matriz", "formas"), [
    (np.array([[1], [1]]), ["única"]),
    (np.zeros((3, 0), dtype=int), []),
    (np.zeros((0, 3), dtype=int), ["a", "b", "c"]),
    (np.array([[1, 0], [0, 1]]), ["a", "b"]),
])
def test_calcular_ppmi_matrix_without_pair_gives_no_pair(
    matriz: np.ndarray, formas: list[str],
) -> None:
    """RN-34 Uma forma, nenhuma forma, nenhuma UCE ou nenhuma coocorrência."""
    # Act
    with np.errstate(all="raise"):
        resultado = calcular_ppmi(matriz, formas, 0.75, 1, TOP_PADRAO)

    # Assert
    assert resultado.pares == []
    assert resultado.pares_com_coocorrencia == 0
    assert texto_do_csv(resultado.pares) == ";".join(COLUNAS_DO_CSV) + "\n"


@pytest.mark.parametrize(("matriz", "formas"), [
    (np.array([[1, 2], [0, 1]]), ["a", "b"]),
    (np.array([[1, -1], [0, 1]]), ["a", "b"]),
    (np.array([[1, 0], [0, 1]]), ["a"]),
    (np.array([1, 0]), ["a", "b"]),
])
def test_coocorrencia_or_calcular_ppmi_with_invalid_matrix_raise(
    matriz: np.ndarray, formas: list[str],
) -> None:
    # Act / Assert
    with pytest.raises(MatrixError):
        calcular_ppmi(matriz, formas, 0.75, 2, TOP_PADRAO)


# ------------------------------------------------------------------ opções


@pytest.mark.parametrize("alpha", [1.0, 0.75, 0.5, 1e-9])
def test_validar_opcoes_accepts_alpha_in_open_zero_to_one(alpha: float) -> None:
    # Act / Assert
    validar_opcoes(alpha, 1, 1)


@pytest.mark.parametrize("alpha", [0.0, -0.5, math.nextafter(1.0, 2.0), 1.5,
                                   float("nan"), float("inf"), float("-inf")])
def test_validar_opcoes_rejects_alpha_outside_zero_to_one(alpha: float) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="alpha"):
        validar_opcoes(alpha, 1, 1)


@pytest.mark.parametrize(("min_cooc", "top"), [(0, 1), (1, 0), (-1, 5)])
def test_validar_opcoes_rejects_min_cooc_or_top_below_1(
    min_cooc: int, top: int,
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError):
        validar_opcoes(0.75, min_cooc, top)


def test_calcular_ppmi_validates_the_options() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act / Assert
    with pytest.raises(ConfigError, match="alpha"):
        calcular_ppmi(matriz, formas, 0.0, 2, TOP_PADRAO)


def test_pares_do_triangulo_rejects_negative_min_cooc() -> None:
    # Arrange
    matriz, formas = _ler_matriz()

    # Act / Assert
    with pytest.raises(ConfigError):
        pares_do_triangulo(matriz, formas, 0.75, min_cooc=-1)


def test_errors_are_pipeline_errors() -> None:
    assert issubclass(ConfigError, PipelineError)
    assert issubclass(MatrixError, PipelineError)


def test_defaults_are_the_ones_of_the_brief() -> None:
    assert (ALPHA_PADRAO, MIN_COOC_PADRAO, TOP_PADRAO) == (0.75, 2, 200)


# --------------------------------------------------------------------- CSV


def test_texto_do_csv_has_header_six_decimals_and_final_lf() -> None:
    # Arrange
    pares = [ParDoPpmi("ímpeto", "úmbria", 2, 1.5502160056709939,
                       1.5502160056709939)]

    # Act
    texto = texto_do_csv(pares)

    # Assert
    assert texto == ("forma_a;forma_b;coocorrencia;ppmi;pmi\n"
                     "ímpeto;úmbria;2;1.550216;1.550216\n")


def test_texto_do_csv_of_the_fixture_matches_the_reference_rounded() -> None:
    # Arrange
    matriz, formas = _ler_matriz()
    referencia = {(linha["forma_a"], linha["forma_b"]): linha
                  for linha in _referencia(0.75)}

    # Act
    linhas = texto_do_csv(calcular_ppmi(matriz, formas, 0.75, 2, 200).pares
                          ).splitlines()[1:]

    # Assert
    for linha in linhas:
        forma_a, forma_b, cooc, ppmi, pmi = linha.split(";")
        ref = referencia[(forma_a, forma_b)]
        assert cooc == ref["coocorrencia"]
        assert ppmi == f"{float(ref['ppmi']):.6f}" == pmi
