# Requisitos: RN-18, RNF-03
"""Testes dos índices de associação da similitude (similitude_indices.py).

Cada índice que o IRaMuTeQ 0.8a7 calcula pelo ``proxy::simil`` ou pelo
``binom.sim`` do ``simi.R`` é comparado, com tolerância absoluta de 1e-10, com
a matriz que o R gravou em ``tests/fixtures/similitude`` (origem e comando no
README da pasta). NaN, Inf e -Inf contam como iguais quando o R dá o mesmo. O
teste roda sem R.

O ``binomial_z`` não existe no IRaMuTeQ: a referência é a fórmula escrita de
novo no script R do fixture, mais dois casos à mão (z positivo e negativo) e a
propriedade de que pares com z menor ou igual a zero ficam fora da árvore
máxima e das comunidades. A matriz ``grande`` leva a cauda do binomial abaixo
do menor número representável, e o ``binomial_log`` precisa sair finito.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import similitude, similitude_indices
from labiialex_pipeline.errors import PipelineError, SimilitudeError

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "similitude"
MATRIZES = ("pequena", "saturacao", "grande")
#: Tolerância absoluta pedida pelo critério de aceite do B3-1.
TOLERANCIA = 1e-10
#: Sufixo do arquivo do R de cada índice com referência no fixture.
ARQUIVO_DO_INDICE = {
    "cooccurrence": "cooccurrence",
    "prcooc": "russel",
    "russel": "russel",
    "jaccard": "jaccard",
    "kulczynski1": "kulczynski1",
    "kulczynski2": "kulczynski2",
    "mountford": "mountford",
    "fager": "fager",
    "simple_matching": "simple_matching",
    "hamman": "hamman",
    "faith": "faith",
    "tanimoto": "tanimoto",
    "dice": "dice",
    "phi": "phi",
    "stiles": "stiles",
    "michael": "michael",
    "mozley": "mozley",
    "yule": "yule",
    "yule2": "yule2",
    "ochiai": "ochiai",
    "cosine": "ochiai",
    "simpson": "simpson",
    "braun_blanquet": "braun_blanquet",
    "chi_squared": "chi_squared",
    "phi_squared": "phi_squared",
    "tschuprow": "tschuprow",
    "cramer": "cramer",
    "pearson": "pearson",
    "binomial": "binomial",
    "binomial_log": "binomial_log",
    "binomial_z": "binomial_z",
}
#: Índices que o R grava só no triângulo inferior (molde do ``binom.sim``).
SO_TRIANGULO_INFERIOR = {"binomial", "binomial_log"}
#: Lista ``indices_simi`` do ``functions.py:47`` do IRaMuTeQ 0.8a7.
INDICES_SIMI_OFICIAL = [
    "cooccurrence", "pourcentage de cooccurrence", "Russel", "Jaccard",
    "Kulczynski1", "Kulczynski2", "Mountford", "Fager", "simple matching",
    "Hamman", "Faith", "Tanimoto", "Dice", "Phi", "Stiles", "Michael", "Mozley",
    "Yule", "Yule2", "Ochiai", "Simpson", "Braun-Blanquet", "Chi-squared",
    "Phi-squared", "Tschuprow", "Cramer", "Pearson", "binomial",
]
#: Índices que existiam antes do B3-1 e cujo valor não pode mudar.
INDICES_ANTERIORES = ("cooccurrence", "jaccard", "dice", "cosine", "phi")


def _valor_do_r(texto: str) -> float:
    """Converte uma célula do CSV do R em float (``NA`` vira NaN)."""
    return math.nan if texto == "NA" else float(texto)


def _ler_dtm(matriz: str) -> np.ndarray:
    """Matriz binária UCE x forma de entrada do fixture."""
    quadro = pd.read_csv(FIXTURE_DIR / f"{matriz}_dtm.csv", sep=";",
                         index_col=0)
    return quadro.to_numpy(dtype=float)


def _ler_referencia(matriz: str, arquivo: str) -> np.ndarray:
    """Matriz forma x forma que o R gravou para um índice."""
    quadro = pd.read_csv(FIXTURE_DIR / f"{matriz}_{arquivo}.csv", sep=";",
                         index_col=0, dtype=str, keep_default_na=False)
    return quadro.map(_valor_do_r).to_numpy(dtype=float)


def _tabela(matriz: str) -> similitude_indices.Tabela2x2:
    """Tabela 2x2 de todos os pares de formas de uma matriz do fixture."""
    binaria = _ler_dtm(matriz)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    return similitude_indices.tabela_2x2(cooc, frequencia, binaria.shape[0])


def _mascara(indice: str, n_formas: int) -> np.ndarray:
    """Células comparáveis: fora da diagonal, ou só o triângulo inferior."""
    if indice in SO_TRIANGULO_INFERIOR:
        return np.tril(np.ones((n_formas, n_formas), dtype=bool), k=-1)
    return ~np.eye(n_formas, dtype=bool)


def _binaria_da_tabela(n: int, a: int, b: int, c: int) -> np.ndarray:
    """Duas formas com a tabela 2x2 pedida (d = n - a - b - c)."""
    linhas = [[1, 1]] * a + [[1, 0]] * b + [[0, 1]] * c
    linhas += [[0, 0]] * (n - a - b - c)
    return np.array(linhas, dtype=float)


@pytest.mark.parametrize("matriz", MATRIZES)
@pytest.mark.parametrize("indice", sorted(ARQUIVO_DO_INDICE))
def test_indice_cru_igual_ao_r(matriz: str, indice: str) -> None:
    """RN-18 RNF-03 Cada índice cru bate com o R (proxy ou binom.sim)."""
    # Arrange
    tabela = _tabela(matriz)
    esperado = _ler_referencia(matriz, ARQUIVO_DO_INDICE[indice])
    mascara = _mascara(indice, esperado.shape[0])

    # Act
    obtido = similitude_indices.indice_cru(indice, tabela)

    # Assert: NaN e infinitos na mesma posição, demais valores a 1e-10
    np.testing.assert_allclose(obtido[mascara], esperado[mascara],
                               rtol=0, atol=TOLERANCIA)


@pytest.mark.parametrize("matriz", MATRIZES)
@pytest.mark.parametrize("indice", sorted(SO_TRIANGULO_INFERIOR | {"fager"}))
def test_indice_cru_espelha_o_triangulo_inferior(matriz: str, indice: str) -> None:
    """RN-18 A matriz sai simétrica, com o triângulo inferior do R espelhado."""
    # Arrange
    tabela = _tabela(matriz)

    # Act
    obtido = similitude_indices.indice_cru(indice, tabela)

    # Assert: o as.dist do oficial lê o triângulo inferior
    np.testing.assert_array_equal(obtido, obtido.T)


def test_fager_depende_da_ordem_das_colunas_como_no_proxy() -> None:
    """RN-18 No Fager, o termo da raiz usa a frequência da forma de coluna anterior."""
    # Arrange: forma 0 em 4 UCEs, forma 1 em 9, juntas em 2, n = 16
    binaria = _binaria_da_tabela(16, a=2, b=2, c=7)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 16)
    esperado = 2 / math.sqrt(4 * 9) - math.sqrt(4) / 2

    # Act
    obtido = similitude_indices.indice_cru("fager", tabela)

    # Assert
    assert obtido[1, 0] == pytest.approx(esperado, abs=TOLERANCIA)
    assert obtido[0, 1] == obtido[1, 0]


def test_nomes_cobrem_a_lista_oficial_do_iramuteq() -> None:
    """RN-18 Cada nome do indices_simi oficial tem um nome Python."""
    # Act
    nomes_oficiais = set(similitude_indices.INDICES_IRAMUTEQ.values())

    # Assert
    assert set(INDICES_SIMI_OFICIAL) <= nomes_oficiais


def test_nomes_python_em_minusculas_com_sublinhado() -> None:
    # Act
    nomes = similitude_indices.INDICES

    # Assert
    assert all(nome == nome.lower() and " " not in nome and "-" not in nome
               for nome in nomes)
    assert set(INDICES_ANTERIORES) <= set(nomes)
    assert {"binomial_log", "binomial_z"} <= set(nomes)


def test_validar_indice_desconhecido_levanta_erro_do_pipeline() -> None:
    """RN-18 Nome desconhecido para com a exceção da classe-base do projeto."""
    # Act
    with pytest.raises(SimilitudeError, match="inexistente") as erro:
        similitude_indices.validar_indice("inexistente")

    # Assert: a mensagem lista os nomes aceitos
    assert isinstance(erro.value, PipelineError)
    assert "binomial_z" in str(erro.value)


def test_association_matrix_com_indice_desconhecido_levanta_erro() -> None:
    # Arrange
    cooc, frequencia = similitude.cooccurrence_matrix(np.eye(3))

    # Act e Assert
    with pytest.raises(SimilitudeError):
        similitude.association_matrix(cooc, frequencia, 3, index="Jaccard")


@pytest.mark.parametrize(("matriz", "valor"), [
    (np.array([[0.0, np.nan], [np.nan, 0.0]]), np.zeros((2, 2))),
    (np.array([[0.0, 2.0, np.inf], [2.0, 0.0, 0.5], [np.inf, 0.5, 0.0]]),
     np.array([[0.0, 2.0, 3.0], [2.0, 0.0, 0.5], [3.0, 0.5, 0.0]])),
    (np.array([[0.0, -2.0, np.inf], [-2.0, 0.0, -1.0], [np.inf, -1.0, 0.0]]),
     np.array([[0.0, -2.0, 0.0], [-2.0, 0.0, -1.0], [0.0, -1.0, 0.0]])),
    (np.array([[0.0, -2.0, -np.inf], [-2.0, 0.0, 1.0], [-np.inf, 1.0, 0.0]]),
     np.array([[0.0, -2.0, 0.0], [-2.0, 0.0, 1.0], [0.0, 1.0, 0.0]])),
    (np.array([[0.0, 2.0, -np.inf], [2.0, 0.0, 1.0], [-np.inf, 1.0, 0.0]]),
     np.array([[0.0, 2.0, 0.0], [2.0, 0.0, 1.0], [0.0, 1.0, 0.0]])),
    (np.array([[0.0, -2.0, np.inf], [-2.0, 0.0, -np.inf], [np.inf, -np.inf, 0.0]]),
     np.array([[0.0, -2.0, 0.0], [-2.0, 0.0, 0.0], [0.0, 0.0, 0.0]])),
    (np.array([[0.0, 2.0, np.inf], [2.0, 0.0, -np.inf], [np.inf, -np.inf, 0.0]]),
     np.array([[0.0, 2.0, 3.0], [2.0, 0.0, 0.0], [3.0, 0.0, 0.0]])),
], ids=["nan_vira_zero", "inf_vira_max_mais_1", "inf_com_max_nao_positivo",
        "menos_inf_sem_inf_vira_zero_com_min_negativo",
        "menos_inf_sem_inf_vira_zero_com_min_nao_negativo",
        "menos_inf_com_inf_e_max_nao_positivo_vira_zero",
        "menos_inf_com_inf_vira_zero"])
def test_tratar_valores_especiais_como_no_oficial(
    matriz: np.ndarray, valor: np.ndarray,
) -> None:
    """RN-18 NaN, Inf e -Inf recebem o tratamento do PrintRScript.py:839-865.

    O -Inf vai sempre a 0: com +Inf o oficial dá 0 (``maxmat`` nunca é
    negativo), e sem +Inf o oficial para com ``maxmat`` indefinido.
    """
    # Act
    tratada = similitude_indices.tratar_valores_especiais(matriz)

    # Assert
    np.testing.assert_array_equal(tratada, valor)


def test_tratar_valores_especiais_nao_altera_a_entrada() -> None:
    # Arrange
    matriz = np.array([[0.0, np.inf], [np.inf, 0.0]])

    # Act
    similitude_indices.tratar_valores_especiais(matriz)

    # Assert
    assert np.isinf(matriz[0, 1])


@pytest.mark.parametrize(("matriz", "indice", "especial"), [
    ("pequena", "stiles", -np.inf),
    ("saturacao", "kulczynski1", np.inf),
    ("saturacao", "mountford", np.inf),
    ("pequena", "tschuprow", np.nan),
])
def test_association_matrix_trata_valores_especiais_do_r(
    matriz: str, indice: str, especial: float,
) -> None:
    """RN-18 O resultado final bate com o R depois do tratamento do oficial."""
    # Arrange: aplica ao R, à mão, o tratamento do PrintRScript.py
    original = _ler_referencia(matriz, ARQUIVO_DO_INDICE[indice])
    fora = ~np.eye(original.shape[0], dtype=bool)
    if np.isnan(especial):
        assert np.isnan(original[fora]).any()
    else:
        assert (original[fora] == especial).any()
    esperado = original.copy()
    np.fill_diagonal(esperado, 0.0)
    esperado[np.isnan(esperado)] = 0.0
    finitos = esperado[np.isfinite(esperado)]
    if especial == np.inf:
        substituto = finitos.max() + 1 if finitos.max() > 0 else 0.0
    else:
        substituto = 0.0          # -Inf vai sempre a 0, como o oficial observável
    esperado[np.isinf(esperado)] = substituto
    binaria = _ler_dtm(matriz)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)

    # Act
    obtido = similitude.association_matrix(cooc, frequencia, binaria.shape[0],
                                           index=indice)

    # Assert
    assert np.isfinite(obtido).all()
    np.testing.assert_allclose(obtido, esperado, rtol=0, atol=TOLERANCIA)


def _association_matrix_anterior(
    cooc: np.ndarray, frequency: np.ndarray, n_uce: int, index: str,
) -> np.ndarray:
    """Cópia do association_matrix da base 37f494c, para provar que nada muda."""
    a = cooc.astype(float)
    fi = frequency[:, None]
    fj = frequency[None, :]
    b = fi - a
    c = fj - a
    d = n_uce - a - b - c
    with np.errstate(divide="ignore", invalid="ignore"):
        if index == "cooccurrence":
            sim = a.copy()
        elif index == "jaccard":
            sim = a / (a + b + c)
        elif index == "dice":
            sim = 2 * a / (2 * a + b + c)
        elif index == "cosine":
            sim = a / np.sqrt((a + b) * (a + c))
        else:
            num = a * d - b * c
            den = np.sqrt((a + b) * (c + d) * (a + c) * (b + d))
            sim = num / den
    sim = np.nan_to_num(sim, nan=0.0, posinf=0.0, neginf=0.0)
    np.fill_diagonal(sim, 0.0)
    return sim


@pytest.mark.parametrize("matriz", MATRIZES)
@pytest.mark.parametrize("indice", INDICES_ANTERIORES)
def test_association_matrix_mantem_os_indices_anteriores(
    matriz: str, indice: str,
) -> None:
    """RN-18 Os cinco índices anteriores dão os mesmos bits de antes."""
    # Arrange
    binaria = _ler_dtm(matriz)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    n_uce = binaria.shape[0]

    # Act
    obtido = similitude.association_matrix(cooc, frequencia, n_uce, index=indice)

    # Assert
    np.testing.assert_array_equal(
        obtido, _association_matrix_anterior(cooc, frequencia, n_uce, indice))


@pytest.mark.parametrize("indice", sorted(similitude_indices.INDICES))
def test_association_matrix_sai_finita_simetrica_e_com_diagonal_zero(
    indice: str,
) -> None:
    # Arrange
    binaria = _ler_dtm("pequena")
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)

    # Act
    obtido = similitude.association_matrix(cooc, frequencia, binaria.shape[0],
                                           index=indice)

    # Assert
    assert np.isfinite(obtido).all()
    np.testing.assert_array_equal(obtido, obtido.T)
    assert (np.diag(obtido) == 0).all()


def test_binomial_z_por_formula_escrita_a_mao() -> None:
    """RN-18 z = (a - esperado) / raiz(esperado (1 - p)), p = pi pj."""
    # Arrange: n = 10, forma 0 em 4 UCEs, forma 1 em 5, juntas em 3
    binaria = _binaria_da_tabela(10, a=3, b=1, c=2)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 10)
    # p = 0,4 x 0,5 = 0,2; esperado = 2; variância = 2 x 0,8 = 1,6
    esperado = (3 - 2) / math.sqrt(1.6)

    # Act
    obtido = similitude_indices.indice_cru("binomial_z", tabela)

    # Assert
    assert obtido[1, 0] == pytest.approx(esperado, abs=TOLERANCIA)
    assert obtido[0, 1] == obtido[1, 0]


def test_binomial_z_com_variancia_zero_vale_zero() -> None:
    """RN-18 Duas formas em todas as UCEs: p = 1, variância 0, z = 0."""
    # Arrange
    binaria = np.ones((6, 2))
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 6)

    # Act
    obtido = similitude_indices.indice_cru("binomial_z", tabela)

    # Assert
    assert obtido[1, 0] == 0.0


def test_binomial_z_negativo_fica_fora_da_arvore_e_das_comunidades(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-18 Par com z menor ou igual a zero não vira aresta nem comunidade."""
    # Arrange: captura as arestas que chegam ao Louvain
    recebidas: list[list[tuple[int, int, float]]] = []

    def _detectar(n_nodes: int, edges: list[tuple[int, int, float]],
                  algorithm: str = "louvain"):
        recebidas.append(list(edges))
        return similitude._no_detection(n_nodes)

    monkeypatch.setattr(similitude, "detect_communities", _detectar)
    binaria = _ler_dtm("pequena")
    forms = [f"f{k}" for k in range(binaria.shape[1])]
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, binaria.shape[0])
    z = similitude_indices.indice_cru("binomial_z", tabela)
    nao_positivos = {(i, j) for i in range(len(forms)) for j in range(len(forms))
                     if i != j and z[i, j] <= 0}
    assert nao_positivos

    # Act
    graph = similitude.build_similitude(binaria, forms, binaria.shape[0],
                                        index="binomial_z")

    # Assert
    assert graph.mst_edges == recebidas[0]
    assert all(w > 0 for _, _, w in graph.mst_edges)
    assert not {(i, j) for i, j, _ in graph.mst_edges} & nao_positivos


def test_contar_binomial_saturado_na_matriz_de_saturacao() -> None:
    """RN-18 O par pica x pico satura o binomial em 1,0."""
    # Arrange
    tabela = _tabela("saturacao")
    valores = similitude_indices.indice_cru("binomial", tabela)

    # Act
    saturados = similitude_indices.contar_binomial_saturado(tabela, valores)

    # Assert
    assert saturados == 1


def test_contar_binomial_saturado_sem_saturacao() -> None:
    # Arrange
    tabela = _tabela("pequena")
    valores = similitude_indices.indice_cru("binomial", tabela)

    # Act
    saturados = similitude_indices.contar_binomial_saturado(tabela, valores)

    # Assert
    assert saturados == 0


def test_binomial_log_nao_satura_no_par_saturado() -> None:
    """RN-18 O binomial_log separa o par que o binomial deixa em 1,0."""
    # Arrange
    tabela = _tabela("saturacao")

    # Act
    valores = similitude_indices.indice_cru("binomial_log", tabela)

    # Assert: pica (linha 1) x pico (coluna 0), valor do R
    assert valores[1, 0] == pytest.approx(38.04119769652273, abs=TOLERANCIA)


def test_contar_esperada_baixa_conta_pares_positivos_abaixo_de_5() -> None:
    """RN-18 Pares com coocorrência positiva e esperada menor que 5."""
    # Arrange: n = 10, esperado = 2 no único par, que tem a = 3
    binaria = _binaria_da_tabela(10, a=3, b=1, c=2)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 10)

    # Act
    baixos = similitude_indices.contar_esperada_baixa(tabela)

    # Assert
    assert similitude_indices.COOCORRENCIA_ESPERADA_MINIMA == 5
    assert baixos == 1


def test_contar_esperada_baixa_ignora_par_sem_coocorrencia() -> None:
    # Arrange: a = 0, esperado = 10 x 0,4 x 0,5 = 2
    binaria = _binaria_da_tabela(10, a=0, b=4, c=5)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 10)

    # Act
    baixos = similitude_indices.contar_esperada_baixa(tabela)

    # Assert
    assert baixos == 0


@pytest.mark.parametrize(("matriz", "indice", "campo", "pares"), [
    ("saturacao", "binomial", "binomial_saturated_pairs", 1),
    ("pequena", "binomial", "binomial_saturated_pairs", 0),
    ("pequena", "binomial_z", "binomial_z_low_expected_pairs", None),
])
def test_aviso_do_indice_traz_campo_e_contagem(
    matriz: str, indice: str, campo: str, pares: int | None,
) -> None:
    """RN-18 O binomial e o binomial_z devolvem o campo do JSON e a contagem."""
    # Arrange
    tabela = _tabela(matriz)
    if pares is None:
        # conta à mão: a > 0 e fi fj / n < 5, um par por vez
        binaria = _ler_dtm(matriz)
        n, k = binaria.shape
        f = binaria.sum(axis=0)
        pares = sum(
            1 for i in range(k) for j in range(i + 1, k)
            if (binaria[:, i] * binaria[:, j]).sum() > 0 and f[i] * f[j] / n < 5)
        assert 0 < pares
    valores = similitude_indices.indice_cru(indice, tabela)

    # Act
    aviso = similitude_indices.aviso_do_indice(indice, tabela, valores)

    # Assert
    assert aviso.campo == campo
    assert aviso.pares == pares
    assert (aviso.mensagem is None) == (pares == 0)


@pytest.mark.parametrize("indice", ["cooccurrence", "phi", "binomial_log"])
def test_aviso_do_indice_ausente_nos_demais(indice: str) -> None:
    # Arrange
    tabela = _tabela("pequena")
    valores = similitude_indices.indice_cru(indice, tabela)

    # Act
    aviso = similitude_indices.aviso_do_indice(indice, tabela, valores)

    # Assert
    assert aviso is None


def test_build_similitude_guarda_o_aviso_do_binomial() -> None:
    # Arrange
    binaria = _ler_dtm("saturacao")
    forms = [f"f{k}" for k in range(binaria.shape[1])]

    # Act
    graph = similitude.build_similitude(binaria, forms, binaria.shape[0],
                                        index="binomial")

    # Assert
    assert graph.index_warning.campo == "binomial_saturated_pairs"
    assert graph.index_warning.pares == 1
    assert graph.index_warning.mensagem == (
        "1 de 15 pares com coocorrência positiva têm binomial igual a 1,0 e "
        "empatam no valor máximo do índice; o binomial_log ordena esses pares "
        "sem saturar")


def test_binomial_log_finito_com_cauda_abaixo_do_subnormal() -> None:
    """RN-18 O binomial_log não satura quando a cauda some no ponto flutuante."""
    # Arrange: alfa x alfe, cauda de cerca de e elevado a -884
    tabela = _tabela("grande")

    # Act
    valores = similitude_indices.indice_cru("binomial_log", tabela)
    final = similitude_indices.matriz_indice("binomial_log", tabela)

    # Assert: valor do R, e os dois pares saturados não empatam
    assert valores[1, 0] == pytest.approx(884.23094511864576, abs=TOLERANCIA)
    assert valores[3, 2] == pytest.approx(726.27537964310307, abs=TOLERANCIA)
    assert np.isfinite(valores).all()
    assert final[1, 0] > final[3, 2] > 0


def test_binomial_z_negativo_por_formula_escrita_a_mao() -> None:
    """RN-18 Par que se evita tem z negativo: (0 - 2) / raiz(1,6)."""
    # Arrange: n = 10, forma 0 em 4 UCEs, forma 1 em 5, nunca juntas
    binaria = _binaria_da_tabela(10, a=0, b=4, c=5)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 10)

    # Act
    obtido = similitude_indices.indice_cru("binomial_z", tabela)

    # Assert
    assert obtido[1, 0] == pytest.approx(-2 / math.sqrt(1.6), abs=TOLERANCIA)


def test_binomial_z_forma_que_evita_as_outras_fica_isolada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-18 Forma só com z negativo não ganha aresta nem entra em comunidade."""
    # Arrange: formas 0 e 1 juntas em 6 UCEs, forma 2 só nas outras 4
    recebidas: list[list[tuple[int, int, float]]] = []

    def _detectar(n_nodes: int, edges: list[tuple[int, int, float]],
                  algorithm: str = "louvain"):
        recebidas.append(list(edges))
        return similitude._no_detection(n_nodes)

    monkeypatch.setattr(similitude, "detect_communities", _detectar)
    binaria = np.array([[1, 1, 0]] * 6 + [[0, 0, 1]] * 4, dtype=float)

    # Act
    graph = similitude.build_similitude(binaria, ["a", "b", "c"], 10,
                                        index="binomial_z")

    # Assert: só a aresta a x b; c fica isolada
    assert [(i, j) for i, j, _ in graph.mst_edges] in ([(0, 1)], [(1, 0)])
    assert recebidas == [graph.mst_edges]
    assert (graph.similarity[2, :2] < 0).all()


def test_contar_binomial_saturado_ignora_valor_perto_de_1() -> None:
    """RN-18 Só conta o binomial igual a 1,0, não o que fica logo abaixo."""
    # Arrange: n = 100, fi = fj = 20, a = 18, binomial de cerca de 0,9999999
    binaria = _binaria_da_tabela(100, a=18, b=2, c=2)
    cooc, frequencia = similitude.cooccurrence_matrix(binaria)
    tabela = similitude_indices.tabela_2x2(cooc, frequencia, 100)
    valores = similitude_indices.indice_cru("binomial", tabela)
    assert 0.999999 < valores[1, 0] < 1.0

    # Act
    saturados = similitude_indices.contar_binomial_saturado(tabela, valores)

    # Assert
    assert saturados == 0


def test_finalizar_matriz_zera_a_diagonal_antes_do_infinito() -> None:
    """RN-18 Como o as.dist do oficial, a diagonal sai antes do máximo do +Inf."""
    # Arrange: diagonal 10, maior que o máximo fora dela (2)
    cru = np.array([[10.0, 2.0, np.inf], [2.0, 10.0, 1.0], [np.inf, 1.0, 10.0]])

    # Act
    final = similitude_indices.finalizar_matriz(cru)

    # Assert: o +Inf vira 2 + 1, e não 10 + 1
    assert final[0, 2] == final[2, 0] == 3.0
    assert (np.diag(final) == 0).all()
