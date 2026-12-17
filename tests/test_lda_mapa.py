# Requisitos: RN-35, RNF-01
"""Testes do mapa entre tópicos da LDA (labiialex_pipeline/lda_mapa.py).

A referência é o ``r/mapa_topicos_reference.R``, que calcula a divergência de
Jensen-Shannon por laço explícito e a PCoA pelo ``stats::cmdscale`` sobre o
fixture sintético ``tests/fixtures/mapa_topicos``. O teste roda sem o R. O
JS é comparado a 1e-13, porque o ``EPS`` o desloca em cerca de 1e-10, e as
coordenadas e a proporção a 1e-10 (README do fixture).
"""

from __future__ import annotations

import csv
import math
import unicodedata
from pathlib import Path
from random import Random

import numpy as np
import pytest

from labiialex_pipeline.errors import MatrixError, PipelineError
from labiialex_pipeline.lda_mapa import (
    COLUNAS_DAS_DISTANCIAS,
    COLUNAS_DAS_FRASES,
    COLUNAS_DO_MAPA,
    EPS,
    LIMIAR_DO_AUTOVALOR,
    N_TERMOS_DO_TEMA,
    TOLERANCIA_DA_SOMA,
    MapaDeTopicos,
    PontoDoMapa,
    calcular_mapa,
    divergencia_js,
    fixar_sinal,
    matriz_js,
    montar_phi,
    montar_theta,
    pcoa,
    proporcoes,
    termos_de_maior_peso,
    texto_das_distancias,
    texto_das_frases,
    texto_do_mapa,
    topicos_dominantes,
)
from labiialex_pipeline.resumo import FraseCandidata, FrasePontuada

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "mapa_topicos"
#: Tolerâncias do README do fixture.
TOLERANCIA_JS = 1e-13
TOLERANCIA = 1e-10
#: Tópicos idênticos do fixture (mesma linha de phi).
TOPICOS_IDENTICOS = (2, 5)
#: Par calculado à mão no README e o valor que o CSV traz.
PAR_A_MAO = (3, 4)
JS_A_MAO = 0.27115841041205768
#: Sementes das permutações da entrada.
SEMENTES = (0, 1, 2)


def _ler(nome: str) -> list[dict[str, str]]:
    """Lê um CSV do fixture como texto."""
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _linhas_do_phi() -> list[tuple[int, str, float]]:
    return [(int(r["topico"]), r["forma"], float(r["peso"]))
            for r in _ler("phi.csv")]


def _linhas_do_theta() -> list[tuple[str, int, float]]:
    return [(r["doc_id"], int(r["topico"]), float(r["peso"]))
            for r in _ler("theta.csv")]


def _tamanhos() -> dict[str, int]:
    return {r["doc_id"]: int(r["n_tokens"]) for r in _ler("tamanhos.csv")}


def _mapa_do_fixture() -> MapaDeTopicos:
    phi = montar_phi(_linhas_do_phi())
    return calcular_mapa(phi, montar_theta(_linhas_do_theta(), phi.topicos),
                         _tamanhos())


# ------------------------------------------------------- igualdade com o R


def test_calcular_mapa_equals_the_r_reference() -> None:
    """RN-35 Coordenadas e proporção a 1e-10 e rótulo igual nos 5 tópicos."""
    # Arrange
    esperado = _ler("mapa_topicos_r.csv")

    # Act
    mapa = _mapa_do_fixture()

    # Assert
    assert [p.topico for p in mapa.pontos] == [int(r["topico"]) for r in esperado]
    for ponto, linha in zip(mapa.pontos, esperado, strict=True):
        assert ponto.x == pytest.approx(float(linha["x"]), abs=TOLERANCIA)
        assert ponto.y == pytest.approx(float(linha["y"]), abs=TOLERANCIA)
        assert ponto.proporcao == pytest.approx(
            float(linha["proporcao"]), abs=TOLERANCIA)
        assert ponto.rotulo == linha["rotulo"]


def test_calcular_mapa_distances_equal_the_r_reference_to_1e_13() -> None:
    """RN-35 Os 10 pares com topico_a < topico_b, JS a 1e-13 (separa o EPS)."""
    # Arrange
    esperado = _ler("distancias_r.csv")

    # Act
    mapa = _mapa_do_fixture()

    # Assert
    assert [(d.topico_a, d.topico_b) for d in mapa.distancias] == [
        (int(r["topico_a"]), int(r["topico_b"])) for r in esperado]
    for distancia, linha in zip(mapa.distancias, esperado, strict=True):
        assert distancia.js == pytest.approx(float(linha["js"]), abs=TOLERANCIA_JS)


def test_matriz_js_of_identical_topics_is_exactly_zero() -> None:
    """RN-35 Tópicos idênticos têm JS zero exato."""
    # Arrange
    phi = montar_phi(_linhas_do_phi())
    a, b = (phi.topicos.index(t) for t in TOPICOS_IDENTICOS)

    # Act
    d = matriz_js(phi.pesos)

    # Assert: zero exato e as distâncias aos outros iguais bit a bit
    assert d[a, b] == 0.0
    assert np.array_equal(d, d.T)
    assert np.all(np.diag(d) == 0.0)
    for outro in range(d.shape[0]):
        assert d[a, outro] == d[b, outro]


def test_divergencia_js_of_the_pair_done_by_hand() -> None:
    # Arrange
    phi = montar_phi(_linhas_do_phi())
    p, q = (phi.pesos[phi.topicos.index(t)] for t in PAR_A_MAO)

    # Act
    js = divergencia_js(p, q)

    # Assert
    assert js == pytest.approx(JS_A_MAO, abs=TOLERANCIA_JS)
    assert divergencia_js(q, p) == js


def test_divergencia_js_cuts_zero_weight_at_eps_without_renormalizing() -> None:
    """RN-35 O peso zero vira EPS, e a conta não é a de 0 ln 0 = 0."""
    # Arrange: zero só de um lado; com 0 ln 0 = 0 daria ln 2 exato
    p = np.array([1.0, 0.0])
    q = np.array([0.0, 1.0])
    pe = np.array([1.0, EPS])
    m = (pe + pe[::-1]) / 2
    esperado = float(np.sum(pe * np.log(pe / m)))

    # Act
    js = divergencia_js(p, q)

    # Assert
    assert js == pytest.approx(esperado, abs=1e-15)
    assert abs(js - math.log(2)) > 1e-11


def test_divergencia_js_is_never_negative() -> None:
    """RN-35 Linhas a 1 ulp: a soma sem corte daria -2,2e-17, e o JS fica 0."""
    # Arrange: achadas por busca; só o 4.º peso difere, por 1 ulp
    p = np.array([0.13139089030396614, 0.019954829182505313, 0.00804925015178311,
                  0.3960769575916508, 0.44452807277009454])
    q = p.copy()
    q[3] = 0.39607695759165085
    m = (p + q) / 2
    sem_corte = 0.5 * float(np.sum(p * np.log(p / m))) + 0.5 * float(
        np.sum(q * np.log(q / m)))

    # Act
    js = divergencia_js(p, q)

    # Assert
    assert sem_corte < 0.0
    assert js == 0.0


@pytest.mark.parametrize("semente", SEMENTES)
def test_calcular_mapa_does_not_depend_on_line_order(semente: int) -> None:
    # Arrange
    phi_linhas, theta_linhas = _linhas_do_phi(), _linhas_do_theta()
    Random(semente).shuffle(phi_linhas)
    Random(semente + 10).shuffle(theta_linhas)
    phi = montar_phi(phi_linhas)

    # Act
    mapa = calcular_mapa(phi, montar_theta(theta_linhas, phi.topicos),
                         _tamanhos())

    # Assert
    assert mapa == _mapa_do_fixture()


# ------------------------------------------------------------------ PCoA


def test_fixar_sinal_turns_the_largest_absolute_value_positive() -> None:
    """RN-35 O eixo negado volta ao sinal do mapa."""
    # Arrange
    mapa = _mapa_do_fixture()
    coords = np.array([[p.x, p.y] for p in mapa.pontos])

    # Act
    negadas = fixar_sinal(-coords)
    so_x = fixar_sinal(coords * np.array([-1.0, 1.0]))

    # Assert
    assert np.array_equal(negadas, coords)
    assert np.array_equal(so_x, coords)


def test_fixar_sinal_tie_of_absolute_value_goes_to_the_smallest_index() -> None:
    # Arrange
    coords = np.array([[-0.5, 0.25], [0.5, -0.25]])

    # Act
    fixadas = fixar_sinal(coords)

    # Assert
    assert fixadas.tolist() == [[0.5, 0.25], [-0.5, -0.25]]


def test_fixar_sinal_uses_the_exact_value_not_a_rounded_one() -> None:
    """RN-35 O pivô do sinal sai do valor exato."""
    # Arrange: o tópico 2 vence por 1 ulp; arredondado, empataria com o 1
    coords = np.array([[-0.5, 0.0], [0.5000000000000001, 0.0]])

    # Act
    fixadas = fixar_sinal(coords)

    # Assert
    assert fixadas[:, 0].tolist() == [-0.5, 0.5000000000000001]


def test_pcoa_with_one_topic_puts_it_at_the_origin() -> None:
    """RN-35 K = 1 fica em (0, 0)."""
    # Act
    coords = pcoa(np.zeros((1, 1)))

    # Assert
    assert coords.tolist() == [[0.0, 0.0]]


@pytest.mark.parametrize("d", [0.3, 1e-9, 0.0])
def test_pcoa_with_two_topics_splits_the_distance_on_the_first_axis(
    d: float,
) -> None:
    """RN-35 K = 2 fica em (d/2, 0) e (-d/2, 0)."""
    # Arrange
    distancias = np.array([[0.0, d], [d, 0.0]])

    # Act
    coords = pcoa(distancias)

    # Assert: a regra geral em conta exata; o empate do pivô vai ao tópico 1
    assert coords[:, 0].tolist() == [d / 2, -d / 2 + 0.0]
    assert coords[:, 1].tolist() == [0.0, 0.0]
    assert all(math.copysign(1.0, y) == 1.0 for y in coords[:, 1])
    assert coords[0, 0] >= 0.0


def _distancias_de(pontos: list[tuple[float, float]]) -> np.ndarray:
    """Distância euclidiana entre pontos do plano."""
    a = np.array(pontos)
    return np.sqrt(((a[:, None, :] - a[None, :, :]) ** 2).sum(axis=2))


@pytest.mark.parametrize(("h", "eixo_2_zero"), [
    (0.0, True),
    (math.sqrt(1.5 * LIMIAR_DO_AUTOVALOR / 10), True),
    (math.sqrt(1.5 * LIMIAR_DO_AUTOVALOR * 10), False),
])
def test_pcoa_second_eigenvalue_below_the_threshold_becomes_zero(
    h: float, eixo_2_zero: bool,
) -> None:
    """RN-35 Autovalor abaixo de 1e-12 vira zero, e acima dele fica."""
    # Arrange: três pontos, o terceiro a h da reta; o 2.º autovalor é 2h²/3
    distancias = _distancias_de([(0.0, 0.0), (1.0, 0.0), (0.5, h)])

    # Act
    coords = pcoa(distancias)

    # Assert
    assert (coords[:, 1].tolist() == [0.0, 0.0, 0.0]) is eixo_2_zero
    assert np.abs(coords[:, 0]) == pytest.approx([0.5, 0.5, 0.0], abs=1e-6)


def test_pcoa_recovers_euclidean_points_up_to_sign_and_rotation() -> None:
    # Arrange: pontos com eixos de variância diferentes
    pontos = [(0.0, 0.0), (4.0, 0.0), (0.0, 1.0), (4.0, 1.0), (2.0, 3.0)]
    distancias = _distancias_de(pontos)

    # Act
    coords = pcoa(distancias)

    # Assert: as distâncias entre as coordenadas são as de entrada
    assert _distancias_de([tuple(c) for c in coords]) == pytest.approx(
        distancias, abs=1e-12)


@pytest.mark.parametrize("semente", range(10))
def test_pcoa_turns_the_largest_coordinate_of_each_axis_positive(
    semente: int,
) -> None:
    """RN-35 O sinal do eigh é descartado: o pivô de cada eixo fica positivo."""
    # Arrange: nas sementes 0, 2, 3 a 9 o eigh devolve um pivô negativo
    pontos = np.random.default_rng(semente).random((5, 2))
    distancias = _distancias_de([tuple(p) for p in pontos])

    # Act
    coords = pcoa(distancias)

    # Assert
    for eixo in range(2):
        assert coords[int(np.argmax(np.abs(coords[:, eixo]))), eixo] > 0


def test_pcoa_keeps_the_two_largest_positive_eigenvalues_not_the_largest_moduli(
) -> None:
    """RN-35 O autovalor negativo de módulo grande não entra no mapa."""
    # Arrange: distância 3 entre os extremos fura a desigualdade triangular, e
    # o B fica com autovalores 4,5, 0,5, 0 e -1,5
    distancias = np.array([[0.0, 1.0, 1.0, 3.0], [1.0, 0.0, 1.0, 1.0],
                           [1.0, 1.0, 0.0, 1.0], [3.0, 1.0, 1.0, 0.0]])

    # Act
    coords = pcoa(distancias)

    # Assert: a soma dos quadrados de cada eixo é o autovalor dele
    assert (coords ** 2).sum(axis=0) == pytest.approx([4.5, 0.5], abs=1e-12)


def test_pcoa_squares_the_distances_before_centering() -> None:
    # Arrange: quatro pontos de um quadrado de lado 1
    distancias = _distancias_de([(0, 0), (1, 0), (0, 1), (1, 1)])

    # Act
    coords = pcoa(distancias)

    # Assert: com D no lugar de D², a distância entre vizinhos mudaria
    assert np.linalg.norm(coords[0] - coords[1]) == pytest.approx(1.0, abs=1e-12)


# ------------------------------------------------------------- proporção


def test_proporcoes_of_topic_one_is_31_5_over_175() -> None:
    """RN-35 Proporção pelo theta vezes os tokens do documento."""
    # Arrange
    phi = montar_phi(_linhas_do_phi())
    theta = montar_theta(_linhas_do_theta(), phi.topicos)

    # Act
    prop = proporcoes(theta, _tamanhos())

    # Assert
    assert prop[0] == pytest.approx(31.5 / 175, abs=1e-15)
    assert prop.sum() == pytest.approx(1.0, abs=1e-15)


def test_proporcoes_topic_without_weight_gets_eps_over_the_total() -> None:
    # Arrange: o tópico 2 não tem peso em nenhum documento
    theta = montar_theta([("d1", 1, 1.0), ("d1", 2, 0.0)], (1, 2))

    # Act
    prop = proporcoes(theta, {"d1": 4})

    # Assert
    assert prop.tolist() == [4.0 / (4.0 + EPS), EPS / (4.0 + EPS)]


def test_proporcoes_document_without_size_raises() -> None:
    # Arrange
    theta = montar_theta([("d1", 1, 1.0), ("d2", 1, 1.0)], (1,))

    # Act / Assert
    with pytest.raises(MatrixError, match="1 documento"):
        proporcoes(theta, {"d1": 3})


def test_proporcoes_size_of_a_document_outside_theta_raises() -> None:
    # Arrange
    theta = montar_theta([("d1", 1, 1.0)], (1,))

    # Act / Assert
    with pytest.raises(MatrixError, match="outra rodada"):
        proporcoes(theta, {"d1": 3, "d9": 2})


@pytest.mark.parametrize("tamanhos", [{"d1": 0}, {"d1": -1}])
def test_proporcoes_without_positive_size_raises(tamanhos: dict[str, int]) -> None:
    # Arrange
    theta = montar_theta([("d1", 1, 1.0)], (1,))

    # Act / Assert
    with pytest.raises(MatrixError):
        proporcoes(theta, tamanhos)


# ------------------------------------------------------------------ rótulo


def test_termos_de_maior_peso_tie_breaks_by_code_point() -> None:
    """RN-35 zênite (U+007A) antes de ânzio (U+00E2), contra a localidade."""
    # Arrange
    phi = montar_phi(_linhas_do_phi())
    linha = phi.pesos[phi.topicos.index(3)]

    # Act
    termos = termos_de_maior_peso(phi.formas, linha, 4)

    # Assert
    assert termos == ["lúmina", "jórdel", "zênite", "ânzio"]


def test_termos_de_maior_peso_uses_the_exact_weight() -> None:
    """RN-35 O rótulo sai do peso exato, não do arredondado."""
    # Arrange: b vence a por 1 ulp; com seis casas, a viria antes
    formas = ("a", "b", "c")
    pesos = np.array([0.3, 0.30000000000000004, 0.39999999999999997])

    # Act
    termos = termos_de_maior_peso(formas, pesos, 2)

    # Assert
    assert termos == ["c", "b"]


def test_termos_de_maior_peso_with_fewer_forms_returns_all() -> None:
    # Act
    termos = termos_de_maior_peso(("x", "y"), np.array([0.25, 0.75]), 3)

    # Assert
    assert termos == ["y", "x"]


def test_termos_do_tema_are_twelve() -> None:
    # Assert
    assert N_TERMOS_DO_TEMA == 12


# ------------------------------------------------------------ montar_phi


def test_montar_phi_normalizes_forms_to_nfc_and_sorts_by_code_point() -> None:
    # Arrange
    nfd = unicodedata.normalize("NFD", "ânzio")
    linhas = [(2, "zênite", 0.5), (2, nfd, 0.5), (1, "zênite", 1.0),
              (1, nfd, 0.0)]

    # Act
    phi = montar_phi(linhas)

    # Assert
    assert phi.topicos == (1, 2)
    assert phi.formas == ("zênite", "ânzio")
    assert phi.pesos.tolist() == [[1.0, 0.0], [0.5, 0.5]]


def test_montar_phi_with_one_line_gives_one_topic() -> None:
    # Act
    phi = montar_phi([(1, "a", 1.0)])

    # Assert
    assert phi.topicos == (1,)
    assert phi.pesos.tolist() == [[1.0]]


@pytest.mark.parametrize(("linhas", "trecho"), [
    ([], "não tem linha"),
    ([(1, "a", 0.5), (1, "a", 0.5)], "repete"),
    ([(1, "ânzio", 0.5), (1, unicodedata.normalize("NFD", "ânzio"), 0.5)],
     "repete"),
    ([(1, "a", 1.0), (2, "b", 1.0)], "todas as formas"),
    ([(1, "a", 1.5), (1, "b", -0.5)], "negativo"),
    ([(1, "a", float("nan")), (1, "b", 1.0)], "não finito"),
    ([(1, "a", float("inf")), (1, "b", 1.0)], "não finito"),
    ([(1, "a", 0.5), (1, "b", 0.4)], "não soma 1"),
])
def test_montar_phi_with_invalid_lines_raises(
    linhas: list[tuple[int, str, float]], trecho: str,
) -> None:
    # Act / Assert
    with pytest.raises(MatrixError, match=trecho):
        montar_phi(linhas)


@pytest.mark.parametrize(("desvio", "aceita"), [
    (TOLERANCIA_DA_SOMA / 10, True),
    (TOLERANCIA_DA_SOMA * 10, False),
])
def test_montar_phi_row_sum_tolerance_boundary(desvio: float, aceita: bool) -> None:
    # Arrange
    linhas = [(1, "a", 0.5), (1, "b", 0.5 + desvio)]

    # Act / Assert
    if aceita:
        assert montar_phi(linhas).pesos.shape == (1, 2)
    else:
        with pytest.raises(MatrixError):
            montar_phi(linhas)


def test_montar_phi_error_message_carries_no_form() -> None:
    # Arrange
    linhas = [(1, "segredo", 0.5), (1, "segredo", 0.5)]

    # Act
    with pytest.raises(MatrixError) as erro:
        montar_phi(linhas)

    # Assert
    assert "segredo" not in str(erro.value)


# ---------------------------------------------------------- montar_theta


def test_montar_theta_keeps_the_order_of_first_appearance() -> None:
    # Act
    theta = montar_theta([("d2", 2, 0.25), ("d2", 1, 0.75), ("d1", 1, 1.0),
                          ("d1", 2, 0.0)], (1, 2))

    # Assert
    assert theta.documentos == ("d2", "d1")
    assert theta.pesos.tolist() == [[0.75, 0.25], [1.0, 0.0]]


@pytest.mark.parametrize(("linhas", "trecho"), [
    ([], "não tem linha"),
    ([("d1", 1, 0.5), ("d1", 1, 0.5)], "repete"),
    ([("d1", 1, 1.0), ("d1", 3, 0.0)], "fora do phi"),
    ([("d1", 1, 1.0), ("d2", 2, 1.0)], "todos os tópicos"),
    ([("d1", 1, 1.5), ("d1", 2, -0.5)], "negativo"),
    ([("d1", 1, float("nan")), ("d1", 2, 0.0)], "não finito"),
    ([("d1", 1, 0.5), ("d1", 2, 0.4)], "não soma 1"),
])
def test_montar_theta_with_invalid_lines_raises(
    linhas: list[tuple[str, int, float]], trecho: str,
) -> None:
    # Act / Assert
    with pytest.raises(MatrixError, match=trecho):
        montar_theta(linhas, (1, 2))


def test_montar_theta_without_a_topic_of_phi_raises() -> None:
    # Act / Assert
    with pytest.raises(MatrixError, match="todos os tópicos"):
        montar_theta([("d1", 1, 1.0)], (1, 2))


def test_montar_theta_error_message_carries_no_document_id() -> None:
    # Act
    with pytest.raises(MatrixError) as erro:
        montar_theta([("paciente_joao", 1, 0.5), ("paciente_joao", 1, 0.5)],
                     (1,))

    # Assert
    assert "joao" not in str(erro.value)


def test_errors_are_pipeline_errors() -> None:
    # Assert
    assert issubclass(MatrixError, PipelineError)


# ------------------------------------------------------ tópico dominante


def test_topicos_dominantes_tie_goes_to_the_smallest_topic() -> None:
    """RN-35 Empate do tópico dominante vai ao menor tópico."""
    # Arrange
    theta = montar_theta([("d1", 1, 0.5), ("d1", 2, 0.5), ("d2", 1, 0.25),
                          ("d2", 2, 0.75)], (1, 2))

    # Act
    dominantes = topicos_dominantes(theta)

    # Assert
    assert dominantes == {"d1": 1, "d2": 2}


def test_topicos_dominantes_uses_the_exact_weight() -> None:
    # Arrange: o tópico 2 vence por 1 ulp
    theta = montar_theta([("d1", 1, 0.49999999999999994), ("d1", 2, 0.5)],
                         (1, 2))

    # Act / Assert
    assert topicos_dominantes(theta) == {"d1": 2}


# ------------------------------------------------------------- K = 1 e 2


def test_calcular_mapa_with_one_topic_has_no_distance() -> None:
    # Arrange
    phi = montar_phi([(1, "a", 1.0)])
    theta = montar_theta([("d1", 1, 1.0)], phi.topicos)

    # Act
    mapa = calcular_mapa(phi, theta, {"d1": 5})

    # Assert
    assert mapa.pontos == (PontoDoMapa(1, 0.0, 0.0, 1.0, "a"),)
    assert mapa.distancias == ()


def test_calcular_mapa_with_two_topics_has_one_distance_and_y_zero() -> None:
    # Arrange
    phi = montar_phi([(1, "a", 0.75), (1, "b", 0.25), (2, "a", 0.25),
                      (2, "b", 0.75)])
    theta = montar_theta([("d1", 1, 1.0), ("d1", 2, 0.0), ("d2", 1, 0.0),
                          ("d2", 2, 1.0)], phi.topicos)

    # Act
    mapa = calcular_mapa(phi, theta, {"d1": 3, "d2": 1})

    # Assert
    js = mapa.distancias[0].js
    assert len(mapa.distancias) == 1
    assert js == pytest.approx(divergencia_js(phi.pesos[0], phi.pesos[1]))
    assert [p.y for p in mapa.pontos] == [0.0, 0.0]
    assert [p.x for p in mapa.pontos] == pytest.approx([js / 2, -js / 2])
    assert [p.proporcao for p in mapa.pontos] == pytest.approx([0.75, 0.25])
    assert [p.rotulo for p in mapa.pontos] == ["a, b", "b, a"]


# --------------------------------------------------------------- CSV


def test_texto_do_mapa_has_header_six_decimals_and_no_negative_zero() -> None:
    # Arrange
    mapa = MapaDeTopicos(
        pontos=(PontoDoMapa(1, -1e-9, 0.123456789, 0.5, "a, b"),
                PontoDoMapa(2, 0.25, -0.0, 0.5, "ç; d")),
        distancias=())

    # Act
    texto = texto_do_mapa(mapa)

    # Assert
    assert texto == (";".join(COLUNAS_DO_MAPA) + "\n"
                     "1;0.000000;0.123457;0.500000;a, b\n"
                     '2;0.250000;0.000000;0.500000;"ç; d"\n')


def test_texto_das_distancias_lists_each_pair_once() -> None:
    # Act
    texto = texto_das_distancias(_mapa_do_fixture())

    # Assert
    linhas = texto.split("\n")
    assert linhas[0] == ";".join(COLUNAS_DAS_DISTANCIAS)
    assert linhas[-1] == ""
    assert len(linhas) == 1 + 10 + 1
    assert "3;4;0.271158" in linhas
    assert "2;5;0.000000" in linhas


def test_texto_das_frases_has_topic_and_the_columns_of_the_summary() -> None:
    # Arrange
    frase = FraseCandidata(uce_id="u1", posicao=2, texto='disse "sim"; foi',
                           lemas=("dizer", "ir"))
    pontuada = FrasePontuada(candidata=frase, pagerank=0.25, sobreposicao=0.5,
                             termos_casados=("dizer", "ir"))

    # Act
    texto = texto_das_frases([(3, [pontuada])])

    # Assert
    assert texto == (";".join(COLUNAS_DAS_FRASES) + "\n"
                     '3;1;u1;"disse ""sim""; foi";0.750000;0.250000;0.500000;'
                     "dizer, ir\n")
