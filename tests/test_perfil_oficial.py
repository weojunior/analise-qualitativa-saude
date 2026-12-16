# Requisitos: RN-31
"""Testes do perfil oficial das classes (labiialex_pipeline.perfil_oficial).

A referência é a ``new.build.prof`` do ``chdfunct.R`` do IRaMuTeQ 0.8a7 com
``lim = 2`` e o filtro das 3 UCEs, congelada pelo
``r/chd_perfil_oficial_reference.R`` em ``tests/fixtures/chd_perfil_oficial``.
O fixture usa como ordem das linhas de ``x`` a ordem das colunas da
``matriz.csv``, que os testes do fixture passam explicitamente. A ordem do
oficial (frequência de ocorrência decrescente e, no empate, forma decrescente)
tem teste à parte.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from labiialex_pipeline import perfil_oficial
from labiialex_pipeline.errors import ChdError

#: Fixture do perfil oficial gerado pelo ``r/chd_perfil_oficial_reference.R``.
FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "chd_perfil_oficial"
#: Os casos do fixture: o pequeno, feito à mão, o aleatório de semente fixa e o
#: quase empate, em que o ``round`` do R e o do Python divergem.
CASOS = ("pequeno", "aleatorio", "quase_empate")
#: Tolerância dos valores sem arredondar (o R grava 17 algarismos).
TOLERANCIA = 1e-10
#: Colunas inteiras e de texto, comparadas com igualdade exata.
COLUNAS_EXATAS = ("classe", "tipo", "n_classe", "n_total", "forma")


def _ler_caso(caso: str) -> tuple[np.ndarray, list[str], np.ndarray, int]:
    """Lê a matriz e a partição de um caso do fixture.

    Args:
        caso: ``pequeno`` ou ``aleatorio``.

    Returns:
        A matriz UCE x forma, as formas na ordem das colunas, a classe de cada
        UCE (0 fora da classificação) e o número de classes.
    """
    matriz = pd.read_csv(FIXTURE_DIR / caso / "matriz.csv", sep=";",
                         encoding="utf-8", keep_default_na=False)
    particao = pd.read_csv(FIXTURE_DIR / caso / "particao.csv", sep=";",
                           encoding="utf-8")
    classes = matriz["uce_id"].map(dict(zip(particao["uce_id"], particao["classe"])))
    formas = [str(f) for f in matriz.columns[1:]]
    return (matriz[formas].to_numpy(), formas, classes.to_numpy(dtype=int),
            int(classes.max()))


def _referencia_r(caso: str) -> pd.DataFrame:
    """Lê a saída do R de um caso, com as colunas como texto."""
    return pd.read_csv(FIXTURE_DIR / caso / "perfil_oficial_r.csv", sep=";",
                       encoding="utf-8", dtype=str, keep_default_na=False)


def _perfil_do_caso(caso: str) -> list[perfil_oficial.LinhaPerfil]:
    """Perfil oficial do caso, com a ordem das colunas da ``matriz.csv``."""
    matriz, formas, classes, n_classes = _ler_caso(caso)
    return perfil_oficial.calcular_perfil_oficial(
        matriz, formas, classes, n_classes, ordem=formas)


@pytest.mark.parametrize("caso", CASOS)
def test_calcular_perfil_oficial_igual_ao_r_em_linhas_e_ordem(caso: str) -> None:
    """RN-31 classe, tipo, contagens e forma iguais ao R, linha a linha."""
    # Arrange
    referencia = _referencia_r(caso)

    # Act
    linhas = _perfil_do_caso(caso)

    # Assert
    nosso = [[str(getattr(linha, c)) for c in COLUNAS_EXATAS] for linha in linhas]
    assert nosso == referencia[list(COLUNAS_EXATAS)].to_numpy().tolist()


@pytest.mark.parametrize("caso", CASOS)
def test_calcular_perfil_oficial_valores_exatos_a_1e10_do_r(caso: str) -> None:
    """RN-31 qui2 e percentual sem arredondar a 1e-10, p-valor a 1e-10 relativo."""
    # Arrange
    referencia = _referencia_r(caso)

    # Act
    linhas = _perfil_do_caso(caso)

    # Assert
    assert len(linhas) == len(referencia)
    for linha, (_, r) in zip(linhas, referencia.iterrows()):
        assert linha.qui2_exato == pytest.approx(float(r["qui2_exato"]),
                                                 abs=TOLERANCIA, rel=0)
        assert linha.percentual_exato == pytest.approx(
            float(r["percentual_exato"]), abs=TOLERANCIA, rel=0)
        assert linha.p_valor == pytest.approx(float(r["p_valor"]),
                                              rel=TOLERANCIA, abs=0)


@pytest.mark.parametrize("caso", CASOS)
def test_calcular_perfil_oficial_arredonda_como_o_r(caso: str) -> None:
    """RN-31 percentual e qui2 arredondados iguais aos do R, sem tolerância."""
    # Arrange
    referencia = _referencia_r(caso)

    # Act
    linhas = _perfil_do_caso(caso)

    # Assert
    assert [linha.percentual for linha in linhas] == [
        float(v) for v in referencia["percentual"]]
    assert [linha.qui2 for linha in linhas] == [float(v) for v in referencia["qui2"]]


@pytest.mark.parametrize("caso", CASOS)
def test_formatar_linhas_grava_o_texto_do_r_nas_colunas_arredondadas(
    caso: str,
) -> None:
    """RN-31 as 7 colunas fora o p-valor saem com o mesmo texto do R."""
    # Arrange
    referencia = _referencia_r(caso)
    sem_p = [c for c in perfil_oficial.COLUNAS_PERFIL_OFICIAL if c != "p_valor"]
    posicoes = [perfil_oficial.COLUNAS_PERFIL_OFICIAL.index(c) for c in sem_p]

    # Act
    texto = perfil_oficial.formatar_linhas(_perfil_do_caso(caso))

    # Assert
    assert [[campos[i] for i in posicoes] for campos in texto] == (
        referencia[sem_p].to_numpy().tolist())


@pytest.mark.parametrize("caso", CASOS)
def test_formatar_linhas_grava_p_valor_que_volta_ao_mesmo_numero(caso: str) -> None:
    """RN-31 p-valor gravado com repr, que relido dá o mesmo float."""
    # Arrange
    linhas = _perfil_do_caso(caso)
    coluna = perfil_oficial.COLUNAS_PERFIL_OFICIAL.index("p_valor")

    # Act
    texto = perfil_oficial.formatar_linhas(linhas)

    # Assert
    assert [float(campos[coluna]) for campos in texto] == [
        linha.p_valor for linha in linhas]


def test_calcular_perfil_oficial_empate_segue_a_ordem_passada() -> None:
    """RN-31 no empate do qui2 arredondado vale a ordem das linhas de x."""
    # Arrange: dor e dieta empatam nas três classes do pequeno
    matriz, formas, classes, n_classes = _ler_caso("pequeno")
    invertida = list(reversed(formas))

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, formas, classes, n_classes, ordem=invertida)

    # Assert: com a ordem invertida, dieta vem antes de dor em cada classe
    for classe in range(1, n_classes + 1):
        nomes = [lin.forma for lin in linhas if lin.classe == classe]
        assert nomes.index("dieta") < nomes.index("dor")


def test_calcular_perfil_oficial_aceita_matriz_esparsa() -> None:
    """RN-31 a matriz esparsa do run_chd dá o mesmo perfil da densa."""
    # Arrange
    matriz, formas, classes, n_classes = _ler_caso("pequeno")

    # Act
    esparsa = perfil_oficial.calcular_perfil_oficial(
        sparse.csr_matrix(matriz), formas, classes, n_classes, ordem=formas)

    # Assert
    assert esparsa == _perfil_do_caso("pequeno")


def test_calcular_perfil_oficial_filtra_rs_menor_que_3_antes_da_conta() -> None:
    """RN-31 a forma em 2 UCEs classificadas fica fora mesmo com qui2 alto."""
    # Arrange: 8 UCEs em 2 classes de 4; rara nas 2 primeiras da classe 1,
    # comum em 3 da classe 1, e a UCE de classe 0 não entra no rs
    matriz = np.array([
        [1, 1], [1, 1], [0, 1], [0, 0],
        [0, 0], [0, 0], [0, 0], [0, 0],
        [1, 0],
    ])
    classes = np.array([1, 1, 1, 1, 2, 2, 2, 2, 0])

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["rara", "comum"], classes, 2, ordem=["rara", "comum"])

    # Assert
    assert {lin.forma for lin in linhas} == {"comum"}


def test_calcular_perfil_oficial_lista_forma_ausente_no_antiperfil() -> None:
    """RN-31 a forma ausente da classe sai no antiperfil com n_classe 0."""
    # Arrange: comum só na classe 1 (3 de 4), ausente da classe 2
    matriz = np.array([[1], [1], [1], [0], [0], [0], [0], [0]])
    classes = np.array([1, 1, 1, 1, 2, 2, 2, 2])

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["comum"], classes, 2, ordem=["comum"])

    # Assert: chi2 = 8 (3x4 - 0x1)^2 / (3 x 5 x 4 x 4) = 4,8
    assert [(lin.classe, lin.tipo, lin.n_classe, lin.n_total, lin.qui2,
             lin.percentual) for lin in linhas] == [
        (1, "perfil", 3, 3, 4.8, 100.0),
        (2, "antiperfil", 0, 3, -4.8, 0.0),
    ]


def test_calcular_perfil_oficial_forma_em_todas_as_uces_fica_fora() -> None:
    """RN-31 forma em toda UCE classificada dá 0/0, que vira qui2 0."""
    # Arrange
    matriz = np.array([[1, 1], [1, 1], [1, 1], [1, 0], [1, 0], [1, 0]])
    classes = np.array([1, 1, 1, 2, 2, 2])

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["todas", "metade"], classes, 2, ordem=["todas", "metade"])

    # Assert
    assert "todas" not in {lin.forma for lin in linhas}


@pytest.mark.parametrize("n_classes", [0, 1])
def test_calcular_perfil_oficial_sem_divisao_devolve_vazio(n_classes: int) -> None:
    """RN-31 sem divisão da CHD não há perfil."""
    # Arrange
    matriz = np.ones((4, 1), dtype=int)
    classes = np.full(4, n_classes)

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["forma"], classes, n_classes, ordem=["forma"])

    # Assert
    assert linhas == []


@pytest.mark.parametrize("ordem", [["a"], ["a", "b", "c"], ["a", "a"]])
def test_calcular_perfil_oficial_ordem_que_nao_e_permutacao_levanta_erro(
    ordem: list[str],
) -> None:
    """RN-31 a ordem precisa trazer cada forma da matriz uma vez."""
    # Arrange
    matriz = np.ones((4, 2), dtype=int)
    classes = np.array([1, 1, 2, 2])

    # Act / Assert
    with pytest.raises(ChdError, match="ordem"):
        perfil_oficial.calcular_perfil_oficial(
            matriz, ["a", "b"], classes, 2, ordem=ordem)


def test_ordenar_formas_oficial_por_frequencia_e_forma_decrescentes() -> None:
    """RN-31 ordem do corpus.py: frequência decrescente, empate pela forma."""
    # Arrange: álcool e zinco empatam, e "á" vem depois de "z" no ponto de código
    frequencias = {"dor": 5, "dieta": 5, "saúde": 9, "acolhimento": 2,
                   "zinco": 4, "álcool": 4}

    # Act
    ordem = perfil_oficial.ordenar_formas_oficial(frequencias)

    # Assert
    assert ordem == ["saúde", "dor", "dieta", "álcool", "zinco", "acolhimento"]


def test_ordem_oficial_decide_o_empate_do_perfil_pela_frequencia() -> None:
    """RN-31 com a ordem oficial, a forma mais frequente vem primeiro no empate."""
    # Arrange: dor e dieta empatam no qui2 das três classes; dieta com mais
    # ocorrências que dor
    matriz, formas, classes, n_classes = _ler_caso("pequeno")
    frequencias = {f: int(n) for f, n in zip(formas, matriz.sum(axis=0))}
    frequencias["dieta"] = frequencias["dor"] + 1
    ordem = perfil_oficial.ordenar_formas_oficial(frequencias)

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, formas, classes, n_classes, ordem=ordem)

    # Assert
    for classe in range(1, n_classes + 1):
        nomes = [lin.forma for lin in linhas if lin.classe == classe]
        assert nomes.index("dieta") < nomes.index("dor")


@pytest.mark.parametrize(("valor", "casas", "esperado"), [
    # 13 de 4000: o R dá 0,32 e o round do Python, 0,33
    ((13 / 4000) * 100, 2, 0.32),
    # 4.7774999999999999: o R dá 4,778 e o round do Python, 4,777
    (4.7774999999999999, 3, 4.778),
    (-4.7774999999999999, 3, -4.778),
    # 36.3825: o R vai ao par (36,382) e o round do Python, a 36,383
    (36.3825, 3, 36.382),
    (20.047499999999999, 3, 20.048),
    (-20.047500000000003, 3, -20.048),
    (74.074074074074076, 2, 74.07),
    (10.606060606060606, 2, 10.61),
    (0.0, 2, 0.0),
    (100.0, 2, 100.0),
])
def test_arredondar_como_r_igual_ao_round_do_r_4(
    valor: float, casas: int, esperado: float,
) -> None:
    """RN-31 mesmo resultado do round do R 4.4.3, inclusive nos quase empates."""
    # Act
    resultado = perfil_oficial.arredondar_como_r(valor, casas)

    # Assert: esperado conferido com round(valor, casas) no R 4.4.3
    assert resultado == esperado


def test_calcular_perfil_oficial_quase_empate_de_39_uces_igual_ao_r() -> None:
    """RN-31 qui2 exato 4,7775 sai 4,778, como a new.build.prof devolve."""
    # Arrange: classe 1 com 7 UCEs, todas com a forma; classe 2 com 32 UCEs,
    # 18 com a forma. A new.build.prof do chdfunct.R (R 4.4.3) devolve
    # 7;25;28;4.778 na classe 1 e 18;25;72;-4.778 na classe 2.
    matriz = np.array([[1]] * 7 + [[1]] * 18 + [[0]] * 14)
    classes = np.array([1] * 7 + [2] * 32)

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["f"], classes, 2, ordem=["f"])

    # Assert
    assert [(lin.classe, lin.tipo, lin.n_classe, lin.n_total, lin.percentual,
             lin.qui2) for lin in linhas] == [
        (1, "perfil", 7, 25, 28.0, 4.778),
        (2, "antiperfil", 18, 25, 72.0, -4.778),
    ]
    assert linhas[0].p_valor == pytest.approx(0.02883395, rel=1e-6)


@pytest.mark.parametrize(("qui2", "esperado"), [
    (1000.0, 1.7958327848007259e-219),
    (1420.0, 9.4712747118293032e-311),
    # abaixo, o chi2.sf do scipy dá 0 e o R ainda dá subnormal
    (1428.6, 1.2812469518768608e-312),
    (1430.0, 6.3593731458399186e-313),
    (1482.5, 4.9406564584124654e-324),
    (1500.0, 0.0),
])
def test_p_valor_qui2_segue_o_pchisq_do_r_ate_o_subnormal(
    qui2: float, esperado: float,
) -> None:
    """RN-31 p-valor igual ao pchisq do R, sem zerar antes dele."""
    # Act
    p_valor = perfil_oficial.p_valor_qui2(qui2)

    # Assert: esperado do pchisq(qui2, 1, lower.tail = FALSE) do R 4.4.3; no
    # subnormal, o R e o Python guardam poucos algarismos
    assert p_valor == pytest.approx(esperado, rel=1e-10 if esperado > 1e-300
                                    else 1e-6, abs=0)


def test_calcular_perfil_oficial_p_valor_nao_zera_no_qui2_1430() -> None:
    """RN-31 qui2 1430 (forma só na classe 1 de 1430 UCEs) tem p-valor > 0."""
    # Arrange: tabela perfeita, qui2 = nst = 1430
    classes = np.array([1] * 715 + [2] * 715)
    matriz = (classes == 1).astype(int).reshape(-1, 1)

    # Act
    linhas = perfil_oficial.calcular_perfil_oficial(
        matriz, ["f"], classes, 2, ordem=["f"])

    # Assert: o R dá 6.3593731458399186e-313
    assert [lin.qui2 for lin in linhas] == [1430.0, -1430.0]
    assert all(lin.p_valor == pytest.approx(6.3593731458399186e-313, rel=1e-6)
               for lin in linhas)
