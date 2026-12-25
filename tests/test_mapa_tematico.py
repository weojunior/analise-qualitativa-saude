# Requisitos: RN-36, RNF-01
"""Testes do mapa temático (labiialex_pipeline/mapa_tematico.py).

A referência é o ``r/mapa_tematico_reference.R``, que conta a coocorrência por
laço explícito sobre as UCEs e, dada a partição fixada à mão em
``tests/fixtures/mapa_tematico/particao.csv``, calcula a centralidade, a
densidade, as medianas e os quadrantes. As medidas são comparadas a 1e-10, e
as contagens, a ordem, a numeração, os rótulos e os quadrantes sem
tolerância. O teste roda sem o R. O Louvain do ``networkx`` é conferido à
parte contra a mesma partição.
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
from labiialex_pipeline.mapa_tematico import (
    BASICO,
    COLUNAS_DAS_ARESTAS,
    COLUNAS_DAS_COMUNIDADES,
    COLUNAS_DOS_NOS,
    ESPECIALIZADO,
    MAX_ARESTAS_PADRAO,
    MIN_COOC_PADRAO,
    MOTOR,
    PERIFERICO,
    RESOLUCAO_PADRAO,
    SEM_QUADRANTE,
    SEMENTE,
    TOP_PADRAO,
    Aresta,
    calcular_mapa,
    contar_formas,
    detectar_comunidades,
    escolher_formas,
    mediana,
    medir_comunidades,
    montar_arestas,
    quadrante,
    texto_das_arestas,
    texto_das_comunidades,
    texto_dos_nos,
    validar_opcoes,
)

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mapa_tematico"
#: Tolerância absoluta das medidas (README do fixture).
TOLERANCIA = 1e-10
#: Quadrante do R (sem acento) para o do pipeline.
QUADRANTES_DO_R = {"motor": MOTOR, "basico": BASICO,
                   "especializado": ESPECIALIZADO, "periferico": PERIFERICO}
#: Sementes das permutações da entrada.
SEMENTES = (0, 1, 2)
#: Diferença menor que a última das seis casas do CSV.
MENOR_QUE_O_ARREDONDAMENTO = 1e-9


def _ler(nome: str) -> list[dict[str, str]]:
    """Lê um CSV do fixture como texto."""
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _dtm() -> tuple[np.ndarray, list[str]]:
    """Matriz e formas do ``dtm.csv`` do fixture."""
    with (FIXTURE / "dtm.csv").open(encoding="utf-8", newline="") as arquivo:
        cabecalho, *linhas = list(csv.reader(arquivo, delimiter=";"))
    return np.array([[int(v) for v in linha[1:]] for linha in linhas]), cabecalho[1:]


def _particao() -> dict[str, int]:
    return {r["forma"]: int(r["comunidade"]) for r in _ler("particao.csv")}


def _contagem_do_fixture():  # noqa: ANN202
    matriz, formas = _dtm()
    return contar_formas(matriz, formas)


def _arestas_do_fixture() -> list[Aresta]:
    contagem = _contagem_do_fixture()
    escolhidas = escolher_formas(contagem, TOP_PADRAO)
    return montar_arestas(contagem, escolhidas, MIN_COOC_PADRAO,
                          MAX_ARESTAS_PADRAO)


def _nos_do_fixture() -> list[tuple[str, int]]:
    contagem = _contagem_do_fixture()
    return [(contagem.formas[k], int(contagem.n_uce[k]))
            for k in escolher_formas(contagem, TOP_PADRAO)]


def _medidas_do_fixture():  # noqa: ANN202
    return medir_comunidades(_nos_do_fixture(), _arestas_do_fixture(),
                             _particao())


# ------------------------------------------------------------ contra o R


def test_escolher_formas_follows_n_uce_then_code_point_like_r() -> None:
    """RN-36 Os nós seguem o n_uce e o ponto de código, como no R."""
    # Arrange
    esperado = [(r["forma"], int(r["n_uce"])) for r in _ler("nos_r.csv")]

    # Act
    nos = _nos_do_fixture()

    # Assert
    assert nos == esperado


def test_montar_arestas_equals_r_reference() -> None:
    """RN-36 As arestas, a ordem e E batem com o R (E a 1e-10)."""
    # Arrange
    esperado = _ler("arestas_r.csv")

    # Act
    arestas = _arestas_do_fixture()

    # Assert
    assert [(a.forma_a, a.forma_b, a.coocorrencia) for a in arestas] == [
        (r["forma_a"], r["forma_b"], int(r["coocorrencia"])) for r in esperado]
    for aresta, linha in zip(arestas, esperado, strict=True):
        assert abs(aresta.equivalencia - float(linha["equivalencia"])) <= TOLERANCIA


def test_montar_arestas_keeps_exact_tie_of_equivalence_bit_for_bit() -> None:
    """RN-36 E = 4/9 com coocorrência 6 e 4 empata bit a bit e a maior vem antes."""
    # Act
    arestas = {(a.forma_a, a.forma_b): (k, a) for k, a in
               enumerate(_arestas_do_fixture())}

    # Assert
    k1, primeira = arestas[("bárdulo", "cêmbria")]
    k2, segunda = arestas[("frômbio", "gêlvio")]
    assert primeira.equivalencia == segunda.equivalencia == 4 / 9
    assert (primeira.coocorrencia, segunda.coocorrencia) == (6, 4)
    assert k2 == k1 + 1
    assert arestas[("mélfio", "nórdia")][1].equivalencia == 1.0


def test_medir_comunidades_with_fixture_partition_equals_r_reference() -> None:
    """RN-36 Centralidade, densidade e quadrante batem com o R, dada a partição."""
    # Arrange
    esperado = {int(r["comunidade"]): r for r in _ler("comunidades_r.csv")}
    medianas_r = {r["criterio"]: r for r in _ler("medianas_r.csv")}

    # Act
    medidas = _medidas_do_fixture()

    # Assert
    assert [c.numero for c in medidas.comunidades] == sorted(esperado)
    for comunidade in medidas.comunidades:
        linha = esperado[comunidade.numero]
        assert comunidade.n_formas == int(linha["n_formas"])
        assert abs(comunidade.centralidade - float(linha["centralidade"])) <= TOLERANCIA
        assert abs(comunidade.densidade - float(linha["densidade"])) <= TOLERANCIA
        assert comunidade.quadrante == QUADRANTES_DO_R.get(linha["quadrante"])
        assert comunidade.rotulo == tuple(
            f for f in (linha["rotulo_1"], linha["rotulo_2"]) if f)
    principal = medianas_r["exclui_singleton"]
    assert abs(medidas.mediana_centralidade
               - float(principal["mediana_centralidade"])) <= TOLERANCIA
    assert abs(medidas.mediana_densidade
               - float(principal["mediana_densidade"])) <= TOLERANCIA


def test_medir_comunidades_lists_forms_by_n_uce_then_code_point() -> None:
    # Act
    medidas = _medidas_do_fixture()

    # Assert
    formas = {c.numero: c.formas for c in medidas.comunidades}
    assert formas[2] == ("zulfo", "zárdio", "zôrnia", "zêmbula")
    assert formas[3] == ("ônquio", "ímpalo", "ágrio", "ébrula")
    assert formas[5] == ("xílbio",)
    assert all(c.rotulo == c.formas[:2] for c in medidas.comunidades)


def test_medir_comunidades_hand_case_of_community_4() -> None:
    """RN-36 Densidade 100 x 1 / 2 e centralidade 10 x (1/12 + 1/12), como no README."""
    # Act
    comunidade = {c.numero: c for c in _medidas_do_fixture().comunidades}[4]

    # Assert
    assert comunidade.densidade == 50.0
    assert abs(comunidade.centralidade - 10 / 6) <= TOLERANCIA
    assert comunidade.quadrante == ESPECIALIZADO


# ------------------------------------------------------------ Louvain


def test_detectar_comunidades_gives_fixture_partition_and_repeats() -> None:
    """RNF-01 O Louvain com semente fixa dá a partição do fixture, duas vezes."""
    # Arrange
    formas = [forma for forma, _ in _nos_do_fixture()]
    arestas = _arestas_do_fixture()

    # Act
    primeira = detectar_comunidades(formas, arestas, RESOLUCAO_PADRAO, SEMENTE)
    segunda = detectar_comunidades(formas, arestas, RESOLUCAO_PADRAO, SEMENTE)

    # Assert
    assert primeira == _particao()
    assert segunda == primeira


@pytest.mark.parametrize("semente", SEMENTES)
def test_detectar_comunidades_ignores_order_of_forms_and_edges(semente: int) -> None:
    """RNF-01 A ordem em que as formas e as arestas chegam não muda a partição."""
    # Arrange
    formas = [forma for forma, _ in _nos_do_fixture()]
    arestas = _arestas_do_fixture()
    gerador = Random(semente)
    gerador.shuffle(formas)
    gerador.shuffle(arestas)

    # Act
    particao = detectar_comunidades(formas, arestas, RESOLUCAO_PADRAO, SEMENTE)

    # Assert
    assert particao == _particao()


def test_detectar_comunidades_on_a_larger_graph_ignores_input_order() -> None:
    """RNF-01 Sem a ordem de ponto de código dos nós, este grafo dá outra partição.

    O fixture dá a mesma partição em qualquer ordem de inserção. Nesta matriz
    sorteada (400 UCEs, 150 formas, 400 arestas), o Louvain do ``networkx``
    3.6.1 sem ordenar deu 28 partições em 30 ordens, e por isso o teste
    pega a falta da ordem dos nós. Com os nós ordenados e as arestas na
    ordem de chegada, a partição não mudou: a ordem das arestas fica por
    defesa e o teste não a cobre.
    """
    # Arrange
    matriz = (np.random.default_rng(7).random((400, 150)) < 0.04).astype(int)
    contagem = contar_formas(matriz, [f"f{k:03d}" for k in range(150)])
    escolhidas = escolher_formas(contagem, TOP_PADRAO)
    arestas = montar_arestas(contagem, escolhidas, MIN_COOC_PADRAO,
                             MAX_ARESTAS_PADRAO)
    formas = [contagem.formas[k] for k in escolhidas]
    referencia = detectar_comunidades(formas, arestas)
    particoes = []

    # Act
    for semente in SEMENTES:
        gerador = Random(semente)
        embaralhadas, sorteadas = formas[:], arestas[:]
        gerador.shuffle(embaralhadas)
        gerador.shuffle(sorteadas)
        particoes.append(detectar_comunidades(embaralhadas, sorteadas))

    # Assert
    assert all(particao == referencia for particao in particoes)


def test_detectar_comunidades_keeps_isolated_form_as_its_own_community() -> None:
    # Act
    particao = detectar_comunidades(["b", "a", "c"], [Aresta("a", "b", 2, 1.0)],
                                    RESOLUCAO_PADRAO, SEMENTE)

    # Assert
    assert particao == {"a": 1, "b": 1, "c": 2}


def test_detectar_comunidades_numbers_ties_of_size_by_smallest_form() -> None:
    """Duas comunidades de 2 formas: a da menor forma em ponto de código é a 1."""
    # Arrange: ``zu`` < ``zá`` em ponto de código, ao contrário da localidade
    arestas = [Aresta("zu", "zá", 3, 1.0), Aresta("ab", "ác", 3, 1.0)]

    # Act
    particao = detectar_comunidades(["zá", "zu", "ác", "ab"], arestas,
                                    RESOLUCAO_PADRAO, SEMENTE)

    # Assert
    assert particao == {"ab": 1, "ác": 1, "zu": 2, "zá": 2}


# ------------------------------------------------------------ mapa inteiro


def test_calcular_mapa_on_fixture_equals_r_with_louvain_partition() -> None:
    """RN-36 O mapa inteiro, com a partição do Louvain, bate com o R."""
    # Arrange
    matriz, formas = _dtm()

    # Act
    mapa = calcular_mapa(matriz, formas, TOP_PADRAO, MIN_COOC_PADRAO,
                         MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)

    # Assert
    assert mapa.n_uces == 36
    assert mapa.n_formas == 16
    assert mapa.pares_na_coocorrencia_minima == 33
    assert [(n.forma, n.comunidade, n.n_uce) for n in mapa.nos] == [
        (r["forma"], int(r["comunidade"]), int(r["n_uce"])) for r in _ler("nos_r.csv")]
    assert [(a.forma_a, a.forma_b) for a in mapa.arestas] == [
        (r["forma_a"], r["forma_b"]) for r in _ler("arestas_r.csv")]
    assert [c.quadrante for c in mapa.comunidades] == [
        MOTOR, BASICO, PERIFERICO, ESPECIALIZADO, None]


@pytest.mark.parametrize("semente", SEMENTES)
def test_calcular_mapa_ignores_order_of_rows_columns_and_unicode_form(
    semente: int,
) -> None:
    """RNF-01 Linhas e colunas permutadas e nomes em NFD dão o mesmo mapa."""
    # Arrange
    matriz, formas = _dtm()
    antes = calcular_mapa(matriz, formas, TOP_PADRAO, MIN_COOC_PADRAO,
                          MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)
    gerador = Random(semente)
    linhas = list(range(matriz.shape[0]))
    colunas = list(range(matriz.shape[1]))
    gerador.shuffle(linhas)
    gerador.shuffle(colunas)
    em_nfd = [unicodedata.normalize("NFD", formas[k]) for k in colunas]

    # Act
    depois = calcular_mapa(matriz[np.ix_(linhas, colunas)], em_nfd, TOP_PADRAO,
                           MIN_COOC_PADRAO, MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)

    # Assert
    assert depois == antes
    assert texto_das_comunidades(depois) == texto_das_comunidades(antes)


# ------------------------------------------------------------ fronteiras


@pytest.mark.parametrize(("min_cooc", "n_arestas", "menor_cooc"),
                         [(1, 38, 1), (2, 33, 2), (3, 20, 3)])
def test_montar_arestas_keeps_pair_at_the_minimum_cooccurrence(
    min_cooc: int, n_arestas: int, menor_cooc: int,
) -> None:
    # Arrange
    contagem = _contagem_do_fixture()
    escolhidas = escolher_formas(contagem, TOP_PADRAO)

    # Act
    arestas = montar_arestas(contagem, escolhidas, min_cooc, MAX_ARESTAS_PADRAO)

    # Assert
    assert len(arestas) == n_arestas
    assert min(a.coocorrencia for a in arestas) == menor_cooc


@pytest.mark.parametrize(("maximo", "ultima"), [
    (25, ("zárdio", "zôrnia")), (24, ("zulfo", "zárdio")),
    (23, ("gêlvio", "zôrnia")),
])
def test_montar_arestas_cuts_inside_a_tie_by_code_point(
    maximo: int, ultima: tuple[str, str],
) -> None:
    """RN-36 O corte do --max-arestas no empate segue a ordem de ponto de código."""
    # Arrange
    contagem = _contagem_do_fixture()
    escolhidas = escolher_formas(contagem, TOP_PADRAO)

    # Act
    arestas = montar_arestas(contagem, escolhidas, MIN_COOC_PADRAO, maximo)

    # Assert
    assert len(arestas) == maximo
    assert (arestas[-1].forma_a, arestas[-1].forma_b) == ultima


def test_escolher_formas_cuts_inside_a_tie_by_code_point() -> None:
    """RN-36 O corte do --top no empate segue a ordem de ponto de código."""
    # Arrange
    contagem = _contagem_do_fixture()

    # Act
    escolhidas = {contagem.formas[k] for k in escolher_formas(contagem, 10)}

    # Assert
    assert len(escolhidas) == 10
    assert "zulfo" in escolhidas
    assert not {"zárdio", "zôrnia"} & escolhidas


def test_montar_arestas_orders_by_exact_equivalence_not_the_rounded_one() -> None:
    """RN-36 E de 4/3999 vem antes de 9/9000, iguais com seis casas e cooc maior."""
    # Arrange: dois blocos de UCEs sem forma em comum
    matriz = np.zeros((321, 4), dtype=int)
    matriz[0:90, 0] = 1      # a: 90 UCEs
    matriz[87:187, 1] = 1    # b: 100 UCEs, 3 com a
    matriz[187:280, 2] = 1   # c: 93 UCEs
    matriz[278:321, 3] = 1   # d: 43 UCEs, 2 com c
    contagem = contar_formas(matriz, ["a", "b", "c", "d"])

    # Act
    arestas = montar_arestas(contagem, escolher_formas(contagem, TOP_PADRAO),
                             MIN_COOC_PADRAO, MAX_ARESTAS_PADRAO)

    # Assert
    assert [(a.forma_a, a.forma_b, a.coocorrencia) for a in arestas] == [
        ("c", "d", 2), ("a", "b", 3)]
    assert round(arestas[0].equivalencia, 6) == round(arestas[1].equivalencia, 6)
    assert arestas[0].equivalencia == 4 / 3999


def test_montar_arestas_computes_equivalence_with_one_division() -> None:
    """RN-36 4/10 e 36/90 empatam bit a bit, e a maior coocorrência vem antes.

    Com duas divisões, (2/2) x (2/5) dá 0,4 e (6/9) x (6/10) dá
    0,39999999999999997, e o empate se desfaz na ordem errada.
    """
    # Arrange: dois blocos de UCEs sem forma em comum
    matriz = np.zeros((18, 4), dtype=int)
    matriz[0:2, 0] = 1      # a: 2 UCEs
    matriz[0:5, 1] = 1      # b: 5 UCEs, 2 com a
    matriz[5:14, 2] = 1     # c: 9 UCEs
    matriz[8:18, 3] = 1     # d: 10 UCEs, 6 com c
    contagem = contar_formas(matriz, ["a", "b", "c", "d"])

    # Act
    arestas = montar_arestas(contagem, escolher_formas(contagem, TOP_PADRAO),
                             MIN_COOC_PADRAO, MAX_ARESTAS_PADRAO)

    # Assert
    assert [(a.forma_a, a.forma_b, a.coocorrencia) for a in arestas] == [
        ("c", "d", 6), ("a", "b", 2)]
    assert arestas[0].equivalencia == arestas[1].equivalencia == 0.4


@pytest.mark.parametrize(("lado_da_centralidade", "lado_da_densidade", "esperado"), [
    (1, 1, MOTOR), (1, -1, BASICO), (-1, 1, ESPECIALIZADO), (-1, -1, PERIFERICO),
    (0, 1, SEM_QUADRANTE), (0, -1, SEM_QUADRANTE), (1, 0, SEM_QUADRANTE),
    (-1, 0, SEM_QUADRANTE), (0, 0, SEM_QUADRANTE),
])
def test_quadrante_needs_a_side_on_both_axes(
    lado_da_centralidade: int, lado_da_densidade: int, esperado: str,
) -> None:
    """RN-36 Em cima de qualquer das duas medianas, o tema fica sem quadrante."""
    # Act
    resultado = quadrante(lado_da_centralidade, lado_da_densidade)

    # Assert
    assert resultado == esperado


@pytest.mark.parametrize(("valores", "esperado"), [
    ([3.0], 3.0), ([4.0, 1.0], 2.5), ([7.5, 15.0, 12.5], 12.5),
    ([1.0, 9.0, 2.0, 4.0], 3.0),
])
def test_mediana_takes_middle_value_or_mean_of_the_two(
    valores: list[float], esperado: float,
) -> None:
    # Act
    resultado = mediana(valores)

    # Assert
    assert resultado == esperado


def _arestas_de_tres_comunidades() -> tuple[list[tuple[str, int]], list[Aresta],
                                            dict[str, int]]:
    """Três comunidades de 2 formas e uma de 1 forma ligada à comunidade 1.

    Centralidades 10 x: A = 0,5 + 1 + 0,125 (com a da forma solta), B = 0,5 +
    0,25 e C = 0,25 + 1. Densidades 50 x: A = 1, B = 0,25 e C = 0,5. C fica
    exatamente na mediana dos dois eixos.
    """
    nos = [("a1", 9), ("a2", 9), ("b1", 8), ("b2", 8), ("c1", 7), ("c2", 7),
           ("s", 3)]
    arestas = [
        Aresta("a1", "a2", 5, 1.0), Aresta("b1", "b2", 5, 0.25),
        Aresta("c1", "c2", 5, 0.5), Aresta("a1", "b1", 4, 0.5),
        Aresta("b2", "c1", 4, 0.25), Aresta("a2", "c2", 4, 1.0),
        Aresta("a1", "s", 2, 0.125),
    ]
    particao = {"a1": 1, "a2": 1, "b1": 2, "b2": 2, "c1": 3, "c2": 3, "s": 4}
    return nos, arestas, particao


def test_medir_comunidades_median_tie_has_no_quadrant() -> None:
    """RN-36 Com 3 comunidades, a do meio é a mediana e fica sem quadrante."""
    # Arrange
    nos, arestas, particao = _arestas_de_tres_comunidades()

    # Act
    medidas = medir_comunidades(nos, arestas, particao)

    # Assert
    por_numero = {c.numero: c for c in medidas.comunidades}
    assert por_numero[3].centralidade == medidas.mediana_centralidade == 12.5
    assert por_numero[3].densidade == medidas.mediana_densidade == 25.0
    assert [por_numero[k].quadrante for k in (1, 2, 3)] == [
        MOTOR, PERIFERICO, SEM_QUADRANTE]


def test_medir_comunidades_ties_by_the_decimals_of_the_csv() -> None:
    """RN-36 Diferença que o CSV não mostra conta como empate, como na figura."""
    # Arrange: a densidade de C sobe menos que a última casa
    nos, arestas, particao = _arestas_de_tres_comunidades()
    arestas[2] = Aresta("c1", "c2", 5, 0.5 + MENOR_QUE_O_ARREDONDAMENTO)
    nos += [("d1", 6), ("d2", 6)]
    arestas += [Aresta("d1", "d2", 5, 0.5), Aresta("d1", "a1", 2, 0.01)]
    particao |= {"d1": 5, "d2": 5}

    # Act
    medidas = medir_comunidades(nos, arestas, particao)

    # Assert
    por_numero = {c.numero: c for c in medidas.comunidades}
    assert por_numero[3].densidade > medidas.mediana_densidade
    assert por_numero[3].quadrante == por_numero[5].quadrante == SEM_QUADRANTE


def test_medir_comunidades_equal_measure_leaves_all_without_quadrant() -> None:
    """RN-36 Com a mesma centralidade em todos, o mapa não os separa."""
    # Arrange
    nos = [("a1", 9), ("a2", 9), ("b1", 8), ("b2", 8)]
    arestas = [Aresta("a1", "a2", 5, 1.0), Aresta("b1", "b2", 5, 0.25)]

    # Act
    medidas = medir_comunidades(nos, arestas, {"a1": 1, "a2": 1, "b1": 2, "b2": 2})

    # Assert
    assert [c.quadrante for c in medidas.comunidades] == [SEM_QUADRANTE] * 2


def test_medir_comunidades_single_form_with_edge_stays_out_of_the_median() -> None:
    """RN-36 A comunidade de 1 forma com aresta tem centralidade, mas fica de fora."""
    # Arrange
    nos, arestas, particao = _arestas_de_tres_comunidades()

    # Act
    medidas = medir_comunidades(nos, arestas, particao)

    # Assert
    solta = {c.numero: c for c in medidas.comunidades}[4]
    assert (solta.n_formas, solta.densidade, solta.quadrante) == (1, 0.0, None)
    assert solta.centralidade == 1.25
    assert {c.numero: c for c in medidas.comunidades}[1].centralidade == 16.25
    assert medidas.mediana_centralidade == 12.5


def test_medir_comunidades_single_form_without_edge_is_zero_and_out() -> None:
    # Act
    solta = {c.numero: c for c in _medidas_do_fixture().comunidades}[5]

    # Assert
    assert (solta.n_formas, solta.centralidade, solta.densidade,
            solta.quadrante, solta.rotulo) == (1, 0.0, 0.0, None, ("xílbio",))


# ------------------------------------------------------------ casos degenerados


def test_calcular_mapa_without_edge_raises_matrix_error() -> None:
    """RN-36 Sem par na coocorrência mínima, MatrixError."""
    # Arrange
    matriz, formas = _dtm()

    # Act / Assert
    with pytest.raises(MatrixError, match="nenhum par"):
        calcular_mapa(matriz, formas, TOP_PADRAO, 7, MAX_ARESTAS_PADRAO,
                      RESOLUCAO_PADRAO)


@pytest.mark.parametrize("matriz", [
    np.zeros((0, 3), dtype=int), np.ones((4, 1), dtype=int),
    np.zeros((5, 3), dtype=int),
])
def test_calcular_mapa_matrix_without_pair_raises_matrix_error(
    matriz: np.ndarray,
) -> None:
    # Arrange
    formas = ["a", "b", "c"][:matriz.shape[1]]

    # Act / Assert
    with pytest.raises(MatrixError, match="nenhum par"):
        calcular_mapa(matriz, formas, TOP_PADRAO, MIN_COOC_PADRAO,
                      MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)


def test_calcular_mapa_with_one_community_raises_matrix_error() -> None:
    """RN-36 Três formas sempre juntas e uma solta: uma comunidade só no diagrama."""
    # Arrange
    matriz = np.array([[1, 1, 1, 0], [1, 1, 1, 0], [1, 1, 1, 1]])

    # Act / Assert
    with pytest.raises(MatrixError, match="1 comunidade") as erro:
        calcular_mapa(matriz, ["xa", "xb", "xc", "xd"], TOP_PADRAO,
                      MIN_COOC_PADRAO, MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)
    assert not {"xa", "xb", "xc", "xd"} & set(str(erro.value).split())


def test_contar_formas_with_the_same_form_after_nfc_raises_without_the_form() -> None:
    # Arrange
    formas = ["sêmola", unicodedata.normalize("NFD", "sêmola"), "outra"]

    # Act / Assert
    with pytest.raises(MatrixError, match="2 colunas") as erro:
        contar_formas(np.ones((2, 3), dtype=int), formas)
    assert "sêmola" not in str(erro.value)


@pytest.mark.parametrize("matriz", [
    np.array([[0, 2], [1, 0]]), np.array([[0, -1], [1, 0]]), np.array([1, 0]),
])
def test_contar_formas_with_invalid_matrix_raises_matrix_error(
    matriz: np.ndarray,
) -> None:
    # Act / Assert
    with pytest.raises(MatrixError):
        contar_formas(matriz, ["a", "b"])


def test_contar_formas_with_other_number_of_forms_raises_matrix_error() -> None:
    # Act / Assert
    with pytest.raises(MatrixError, match="colunas"):
        contar_formas(np.ones((2, 3), dtype=int), ["a", "b"])


@pytest.mark.parametrize(("top", "min_cooc", "max_arestas", "resolucao"), [
    (0, 2, 400, 0.5), (120, 0, 400, 0.5), (120, 2, 0, 0.5), (120, 2, 400, 0.0),
    (120, 2, 400, -1.0), (120, 2, 400, math.nan), (120, 2, 400, math.inf),
])
def test_validar_opcoes_rejects_values_out_of_range(
    top: int, min_cooc: int, max_arestas: int, resolucao: float,
) -> None:
    # Act / Assert
    with pytest.raises(ConfigError):
        validar_opcoes(top, min_cooc, max_arestas, resolucao)


@pytest.mark.parametrize(("top", "min_cooc", "max_arestas", "resolucao"), [
    (0, 2, 400, 0.5), (120, 0, 400, 0.5), (120, 2, 0, 0.5), (120, 2, 400, 0.0),
])
def test_calcular_mapa_with_option_out_of_range_raises_config_error(
    top: int, min_cooc: int, max_arestas: int, resolucao: float,
) -> None:
    """RN-36 A função pura confere as opções antes de contar a matriz."""
    # Arrange
    matriz, formas = _dtm()

    # Act / Assert
    with pytest.raises(ConfigError):
        calcular_mapa(matriz, formas, top, min_cooc, max_arestas, resolucao)


def test_calcular_mapa_with_resolucao_0_4_merges_communities_3_and_4() -> None:
    """RN-36 Com resolução 0,4 as comunidades 3 e 4 do fixture se fundem.

    O README do fixture registra a fusão de 0,4 para baixo. As medidas da
    comunidade fundida saem das do fixture: a centralidade das duas somava
    2,407407 + 1,666667 = 4,074074, e cada lado contava as arestas entre
    elas (soma de E 1/6), então fica 4,074074 - 2 x 10 x 1/6 = 0,740741. A
    densidade é 100 x (1,743333 + 1 + 1/6) / 6 = 48,5. Com 3 comunidades no
    diagrama, as medianas são 6,349206 e 48,5.
    """
    # Arrange
    matriz, formas = _dtm()
    fundidas = {"ágrio", "ébrula", "ímpalo", "ônquio", "mélfio", "nórdia"}

    # Act
    mapa = calcular_mapa(matriz, formas, TOP_PADRAO, MIN_COOC_PADRAO,
                         MAX_ARESTAS_PADRAO, 0.4)

    # Assert
    comunidades = {c.numero: c for c in mapa.comunidades}
    assert {n.forma: n.comunidade for n in mapa.nos} == {
        forma: (1 if forma in fundidas else {1: 2, 2: 3, 5: 4}[numero])
        for forma, numero in _particao().items()}
    assert set(comunidades[1].formas) == fundidas
    assert comunidades[1].centralidade == pytest.approx(20 / 27, abs=1e-10)
    assert comunidades[1].densidade == pytest.approx(48.5, abs=1e-10)
    assert [(c.numero, c.quadrante) for c in mapa.no_diagrama] == [
        (1, SEM_QUADRANTE), (2, SEM_QUADRANTE), (3, BASICO)]
    assert mapa.mediana_densidade == pytest.approx(48.5, abs=1e-10)


def test_errors_are_pipeline_errors() -> None:
    # Assert
    assert issubclass(MatrixError, PipelineError)
    assert issubclass(ConfigError, PipelineError)


# ------------------------------------------------------------ CSV


def _mapa_do_fixture():  # noqa: ANN202
    matriz, formas = _dtm()
    return calcular_mapa(matriz, formas, TOP_PADRAO, MIN_COOC_PADRAO,
                         MAX_ARESTAS_PADRAO, RESOLUCAO_PADRAO)


def test_texto_das_comunidades_lists_only_the_diagram_with_six_decimals() -> None:
    # Act
    linhas = texto_das_comunidades(_mapa_do_fixture()).split("\n")

    # Assert
    assert linhas[0] == ";".join(COLUNAS_DAS_COMUNIDADES)
    assert linhas[1:] == [
        "1;5;6.349206;96.560847;motor;bárdulo, cêmbria;"
        "bárdulo, cêmbria, dúrnia, frômbio, gêlvio",
        "2;4;7.089947;34.722222;básico;zulfo, zárdio;"
        "zulfo, zárdio, zôrnia, zêmbula",
        "3;4;2.407407;43.583333;periférico;ônquio, ímpalo;"
        "ônquio, ímpalo, ágrio, ébrula",
        "4;2;1.666667;50.000000;especializado;mélfio, nórdia;mélfio, nórdia",
        "",
    ]


def test_texto_dos_nos_lists_every_form_with_its_community() -> None:
    # Act
    linhas = texto_dos_nos(_mapa_do_fixture()).split("\n")

    # Assert
    assert linhas[0] == ";".join(COLUNAS_DOS_NOS)
    assert linhas[1] == "bárdulo;1;9"
    assert linhas[-2] == "xílbio;5;2"
    assert len(linhas) == 18


def test_texto_das_arestas_writes_cooccurrence_and_equivalence() -> None:
    # Act
    linhas = texto_das_arestas(_mapa_do_fixture()).split("\n")

    # Assert
    assert linhas[0] == ";".join(COLUNAS_DAS_ARESTAS)
    assert linhas[1:3] == ["mélfio;nórdia;6;1.000000",
                           "dúrnia;frômbio;6;0.857143"]
    assert len(linhas) == 35
