# Requisitos: RN-41, RNF-03
"""Testes do núcleo dos tópicos por embeddings (labiialex_pipeline/embeddings.py).

O agrupamento é conferido contra o ``stats::kmeans`` do R em
``tests/fixtures/embeddings`` (script ``r/embeddings_kmeans_reference.R``):
com os mesmos centros iniciais, partição com os mesmos rótulos e centroides a
1e-10; no caminho de produção (``n_init`` 10, semente 42), Rand ajustado 1.
A codificação usa o codificador falso do ``conftest.py``, sem modelo.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import adjusted_rand_score

from labiialex_pipeline import embeddings
from labiialex_pipeline.embeddings import (
    ALGORITMO,
    K_MAXIMO,
    K_MINIMO,
    N_INICIOS,
    N_REPRESENTATIVAS,
    SEMENTE,
    agrupar,
    centroides_dos_topicos,
    codificar_uces,
    conferir_k,
    dividir_em_blocos,
    faixa_de_k,
    numerar_topicos,
    rand_ajustado_contra_chd,
    representativas,
    separar_textos,
    similaridade_ao_centroide,
    similaridade_entre_topicos,
    termos_dos_topicos,
)
from labiialex_pipeline.errors import EmbeddingError

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "embeddings"
TOLERANCIA = 1e-10


def _ler(nome: str) -> pd.DataFrame:
    return pd.read_csv(FIXTURE / nome, sep=";", encoding="utf-8")


@pytest.fixture(scope="module")
def vetores_r() -> np.ndarray:
    return _ler("vetores.csv").iloc[:, 1:].to_numpy(dtype=float)


# ------------------------------------------------------------ R (RNF-03)


def test_agrupar_com_os_centros_do_r_da_mesma_particao_e_centroides(
    vetores_r: np.ndarray,
) -> None:
    """RN-41 Com os centros do R, os mesmos rótulos e centroides a 1e-10."""
    # Arrange
    centros = _ler("centros_iniciais.csv").iloc[:, 1:].to_numpy(dtype=float)
    particao = _ler("kmeans_r_particao.csv")["grupo"].to_numpy()
    centroides_r = _ler("kmeans_r_centroides.csv").iloc[:, 1:].to_numpy(dtype=float)
    resumo = _ler("kmeans_r_resumo.csv").iloc[0]

    # Act
    resultado = agrupar(vetores_r, 4, centros_iniciais=centros)

    # Assert
    np.testing.assert_array_equal(resultado.rotulos + 1, particao)
    np.testing.assert_allclose(resultado.centroides, centroides_r,
                               rtol=0, atol=TOLERANCIA)
    assert resultado.inercia == pytest.approx(resumo["tot_withinss"],
                                              rel=0, abs=TOLERANCIA)
    assert resultado.iteracoes == int(resumo["iteracoes"])


def test_agrupar_de_producao_da_a_particao_do_r(vetores_r: np.ndarray) -> None:
    """RN-41 Com 10 inícios e semente 42, Rand ajustado 1 com o R."""
    # Arrange
    particao = _ler("kmeans_r_particao.csv")["grupo"].to_numpy()

    # Act
    resultado = agrupar(vetores_r, 4)

    # Assert
    assert adjusted_rand_score(particao, resultado.rotulos) == 1.0
    assert resultado.inercia == pytest.approx(
        _ler("kmeans_r_resumo.csv").iloc[0]["tot_withinss"], rel=0, abs=TOLERANCIA)


def test_agrupar_de_producao_usa_lloyd_dez_inicios_e_semente_42() -> None:
    # Assert
    assert (ALGORITMO, N_INICIOS, SEMENTE) == ("lloyd", 10, 42)


def test_agrupar_passa_tolerancia_zero_e_300_iteracoes_ao_kmeans(
    vetores_r: np.ndarray, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-41 O k-means só para quando a partição não muda (tolerância 0)."""
    # Arrange
    recebidos: list[dict[str, object]] = []
    original = embeddings.KMeans

    def _espiao(**kwargs: object) -> object:
        recebidos.append(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(embeddings, "KMeans", _espiao)

    # Act
    agrupar(vetores_r, 4)

    # Assert
    assert len(recebidos) == 1
    assert {chave: recebidos[0][chave] for chave in
            ("algorithm", "n_init", "random_state", "max_iter", "tol")} == {
        "algorithm": "lloyd", "n_init": 10, "random_state": 42,
        "max_iter": 300, "tol": 0.0}


def test_agrupar_com_grupo_vazio_para(
    vetores_r: np.ndarray, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-41 Partição com menos de K grupos não segue adiante."""
    # Arrange: um KMeans que devolve só 3 rótulos distintos para K = 4
    class _KMeansComGrupoVazio:
        def __init__(self, **kwargs: object) -> None:
            self.n_clusters = int(kwargs["n_clusters"])

        def fit(self, dados: np.ndarray) -> None:
            self.labels_ = np.arange(dados.shape[0]) % (self.n_clusters - 1)
            self.cluster_centers_ = np.zeros((self.n_clusters, dados.shape[1]))
            self.inertia_ = 0.0
            self.n_iter_ = 1

    monkeypatch.setattr(embeddings, "KMeans", _KMeansComGrupoVazio)

    # Act / Assert
    with pytest.raises(EmbeddingError, match="3 dos 4 tópicos"):
        agrupar(vetores_r, 4)


def test_agrupar_repete_o_resultado(vetores_r: np.ndarray) -> None:
    # Act
    a = agrupar(vetores_r, 4)
    b = agrupar(vetores_r, 4)

    # Assert
    np.testing.assert_array_equal(a.rotulos, b.rotulos)
    np.testing.assert_array_equal(a.centroides, b.centroides)


def test_agrupar_com_menos_vetores_distintos_que_k_para() -> None:
    # Arrange: 4 vetores, só 2 distintos
    vetores = np.array([[1.0, 0.0], [1.0, 0.0], [0.0, 1.0], [0.0, 1.0]])

    # Act / Assert
    with pytest.raises(EmbeddingError, match="distintos"):
        agrupar(vetores, 3)


# ------------------------------------------------------------ K


@pytest.mark.parametrize(("n", "esperado"), [
    (3, (2, 2)), (10, (2, 9)), (51, (2, 50)), (500, (2, 50)),
])
def test_faixa_de_k_vai_de_2_a_min_50_n_menos_1(
    n: int, esperado: tuple[int, int],
) -> None:
    # Assert
    assert (K_MINIMO, K_MAXIMO) == (2, 50)
    assert faixa_de_k(n) == esperado


@pytest.mark.parametrize("k", [2, 9])
def test_conferir_k_aceita_os_extremos(k: int) -> None:
    # Act / Assert
    conferir_k(k, 10)


@pytest.mark.parametrize("k", [1, 10, 51, 0, -3])
def test_conferir_k_fora_da_faixa_para_com_a_faixa(k: int) -> None:
    # Act / Assert
    with pytest.raises(EmbeddingError, match=r"de 2 a 9"):
        conferir_k(k, 10)


@pytest.mark.parametrize("n", [0, 1, 2])
def test_conferir_k_com_menos_de_tres_uces_com_texto_para(n: int) -> None:
    # Act / Assert
    with pytest.raises(EmbeddingError, match="UCEs com texto"):
        conferir_k(2, n)


# ------------------------------------------------------------ textos


def test_separar_textos_tira_as_uces_sem_texto_e_passa_a_nfc() -> None:
    # Arrange: "é" decomposto (NFD) no texto e no id
    linhas = [("a1", "café quente"), ("a2", "   "), ("á", "pão"),
              ("a4", "")]

    # Act
    ids, textos, sem_texto = separar_textos(linhas)

    # Assert
    assert ids == ["a1", "á"]
    assert textos == ["café quente", "pão"]
    assert sem_texto == ["a2", "a4"]


# ------------------------------------------------------------ blocos


@pytest.mark.parametrize(("n", "capacidade", "esperado"), [
    (0, 3, []),
    (3, 3, [[0, 1, 2]]),
    (4, 3, [[0, 1, 2], [3]]),
    (7, 3, [[0, 1, 2], [3, 4, 5], [6]]),
])
def test_dividir_em_blocos_nao_trunca_nem_sobrepoe(
    n: int, capacidade: int, esperado: list[list[int]],
) -> None:
    # Act
    blocos = dividir_em_blocos(list(range(n)), capacidade)

    # Assert
    assert blocos == esperado


def test_dividir_em_blocos_com_capacidade_zero_para() -> None:
    # Act / Assert
    with pytest.raises(EmbeddingError, match="capacidade"):
        dividir_em_blocos([1, 2], 0)


def test_codificar_uces_faz_a_media_ponderada_pelos_tokens_e_l2(
    codificador_falso: Callable[..., object],
) -> None:
    """RN-41 Média dos blocos ponderada pelos tokens de conteúdo, em L2."""
    # Arrange: 5 palavras com capacidade 3 dão blocos de 3 e 2 tokens
    codificador = codificador_falso(3)
    texto = "um dois tres quatro cinco"
    blocos = codificador.codificar_blocos(
        [codificador.tokenizar("um dois tres"), codificador.tokenizar("quatro cinco")])
    esperado = (3 * blocos[0].astype(float) + 2 * blocos[1].astype(float)) / 5
    esperado /= np.linalg.norm(esperado)

    # Act
    vetores, n_blocos = codificar_uces([texto], codificador)

    # Assert
    assert n_blocos == [2]
    assert vetores.dtype == np.float32
    np.testing.assert_allclose(vetores[0], esperado, rtol=0, atol=1e-6)
    assert np.linalg.norm(vetores[0].astype(float)) == pytest.approx(1, abs=1e-6)


def test_codificar_uces_media_simples_mataria_a_ponderacao(
    codificador_falso: Callable[..., object],
) -> None:
    # Arrange: blocos de 3 e 1 tokens; a média simples dá outro vetor
    codificador = codificador_falso(3)
    blocos = codificador.codificar_blocos(
        [codificador.tokenizar("a b c"), codificador.tokenizar("d")])
    simples = blocos.astype(float).mean(axis=0)
    simples /= np.linalg.norm(simples)

    # Act
    vetores, _ = codificar_uces(["a b c d"], codificador)

    # Assert
    assert np.abs(vetores[0] - simples).max() > 1e-3


def test_codificar_uces_conta_os_blocos_de_cada_uce(
    codificador_falso: Callable[..., object],
) -> None:
    # Arrange
    codificador = codificador_falso(2)

    # Act
    _, n_blocos = codificar_uces(["a", "a b", "a b c", "a b c d e"], codificador)

    # Assert
    assert n_blocos == [1, 1, 2, 3]
    assert codificador.blocos_recebidos == [1, 2, 2, 1, 2, 2, 1]


def test_codificar_uces_sem_token_para_sem_o_texto() -> None:
    # Arrange
    class _Vazio:
        capacidade = 4

        def tokenizar(self, texto: str) -> list[int]:
            return []

        def codificar_blocos(self, blocos: list[list[int]]) -> np.ndarray:
            return np.ones((len(blocos), 2), dtype=np.float32)

    # Act / Assert
    with pytest.raises(EmbeddingError) as info:
        codificar_uces(["segredo do paciente"], _Vazio())
    assert "segredo" not in str(info.value)
    assert "posição 1" in str(info.value)


@pytest.mark.parametrize("saida", [
    np.zeros((1, 3), dtype=np.float32),
    np.full((1, 3), np.nan, dtype=np.float32),
    np.ones((2, 3), dtype=np.float32),
])
def test_codificar_uces_com_saida_invalida_do_codificador_para(
    saida: np.ndarray,
) -> None:
    # Arrange
    class _Ruim:
        capacidade = 4

        def tokenizar(self, texto: str) -> list[int]:
            return [1]

        def codificar_blocos(self, blocos: list[list[int]]) -> np.ndarray:
            return saida

    # Act / Assert
    with pytest.raises(EmbeddingError):
        codificar_uces(["x"], _Ruim())


# ------------------------------------------------------------ numeração


def test_numerar_topicos_pelo_tamanho_decrescente() -> None:
    # Arrange: rótulo 2 tem 3 UCEs, 0 tem 2, 1 tem 1
    rotulos = np.array([0, 2, 1, 2, 0, 2])

    # Act
    topicos = numerar_topicos(rotulos)

    # Assert
    np.testing.assert_array_equal(topicos, [2, 1, 3, 1, 2, 1])


def test_numerar_topicos_desempata_pela_primeira_uce() -> None:
    """RN-41 Empate do tamanho decidido pela primeira UCE."""
    # Arrange: rótulos 1 e 0 com 2 UCEs; o 1 aparece primeiro
    rotulos = np.array([1, 0, 1, 0])

    # Act
    topicos = numerar_topicos(rotulos)

    # Assert
    np.testing.assert_array_equal(topicos, [1, 2, 1, 2])


# ------------------------------------------------------------ similaridade


def test_centroides_dos_topicos_e_a_media_na_ordem_do_topico() -> None:
    # Arrange
    vetores = np.array([[1.0, 0.0], [0.0, 1.0], [3.0, 0.0]], dtype=np.float32)
    topicos = np.array([2, 1, 2])

    # Act
    centroides = centroides_dos_topicos(vetores, topicos, 2)

    # Assert
    np.testing.assert_array_equal(centroides, [[0.0, 1.0], [2.0, 0.0]])


def test_similaridade_ao_centroide_e_o_cosseno() -> None:
    # Arrange
    vetores = np.array([[1.0, 0.0], [0.6, 0.8]])
    centroides = np.array([[2.0, 0.0], [0.0, 3.0]])
    topicos = np.array([1, 2])

    # Act
    sim = similaridade_ao_centroide(vetores, centroides, topicos)

    # Assert
    np.testing.assert_allclose(sim, [1.0, 0.8])


def test_similaridade_entre_topicos_da_pares_com_a_menor_antes() -> None:
    # Arrange
    centroides = np.array([[1.0, 0.0], [0.0, 2.0], [1.0, 1.0]])

    # Act
    pares = similaridade_entre_topicos(centroides)

    # Assert
    assert [(a, b) for a, b, _ in pares] == [(1, 2), (1, 3), (2, 3)]
    np.testing.assert_allclose([c for _, _, c in pares],
                               [0.0, 2 ** -0.5, 2 ** -0.5], atol=1e-15)


def test_representativas_pega_as_mais_proximas_de_cada_topico() -> None:
    # Arrange
    ids = [f"u{i}" for i in range(8)]
    topicos = np.array([1, 1, 1, 1, 1, 1, 1, 2])
    sim = np.array([0.1, 0.9, 0.5, 0.7, 0.3, 0.8, 0.2, 0.4])

    # Act
    linhas = representativas(ids, topicos, sim)

    # Assert
    assert N_REPRESENTATIVAS == 5
    assert [(t, r, u) for t, r, u, _ in linhas] == [
        (1, 1, "u1"), (1, 2, "u5"), (1, 3, "u3"), (1, 4, "u2"), (1, 5, "u4"),
        (2, 1, "u7"),
    ]


def test_representativas_ordena_pelo_valor_exato_e_nao_pelo_arredondado() -> None:
    """RN-41 A ordem usa o valor exato, não o de 6 casas."""
    # Arrange: iguais a 6 casas, diferentes no valor exato; o id menor perde
    ids = ["a", "b"]
    topicos = np.array([1, 1])
    sim = np.array([0.5000001, 0.5000004])

    # Act
    linhas = representativas(ids, topicos, sim)

    # Assert
    assert [u for _, _, u, _ in linhas] == ["b", "a"]


def test_representativas_desempata_pelo_id_em_nfc() -> None:
    # Arrange: empate exato; "b" vem antes de "c" e "á" depois de ambos
    ids = ["c", "á", "b"]
    topicos = np.array([1, 1, 1])
    sim = np.array([0.5, 0.5, 0.5])

    # Act
    linhas = representativas(ids, topicos, sim)

    # Assert
    assert [u for _, _, u, _ in linhas] == ["b", "c", "á"]


# ------------------------------------------------------------ termos


def test_termos_dos_topicos_usa_o_qui2_assinado_sobre_a_matriz() -> None:
    """RN-41 Termos pelo qui-quadrado assinado do RN-26 sobre a matriz."""
    # Arrange: forma "x" só no tópico 1, forma "y" só no 2
    matriz = np.array([[1, 0], [1, 0], [1, 0], [0, 1], [0, 1], [0, 1]])
    formas = ["x", "y"]
    ids_da_matriz = [f"u{i}" for i in range(6)]
    ids = list(ids_da_matriz)
    topicos = np.array([1, 1, 1, 2, 2, 2])

    # Act
    termos, n_por_topico = termos_dos_topicos(
        matriz, formas, ids_da_matriz, ids, topicos, 2)

    # Assert
    assert n_por_topico == {1: 3, 2: 3}
    assert [(t.form, t.sign, t.n_in_class, t.n_total) for t in termos[1]] == [
        ("x", "+", 3, 3), ("y", "-", 0, 3)]
    assert termos[1][0].chi2 == pytest.approx(6.0)


def test_termos_dos_topicos_usa_so_as_uces_da_matriz_com_topico() -> None:
    # Arrange: u9 tem tópico e não está na matriz; m5 está na matriz sem tópico
    matriz = np.array([[1, 0], [1, 0], [0, 1], [0, 1], [1, 1]])
    formas = ["x", "y"]
    ids_da_matriz = ["u0", "u1", "u2", "u3", "m5"]
    ids = ["u0", "u1", "u2", "u3", "u9"]
    topicos = np.array([1, 1, 2, 2, 1])

    # Act
    termos, n_por_topico = termos_dos_topicos(
        matriz, formas, ids_da_matriz, ids, topicos, 2)

    # Assert
    assert n_por_topico == {1: 2, 2: 2}
    assert termos[1][0].n_total == 2


def test_termos_dos_topicos_sem_uce_na_matriz_da_lista_vazia() -> None:
    # Arrange
    matriz = np.array([[1, 0], [0, 1], [1, 1]])
    ids_da_matriz = ["u0", "u1", "u2"]
    ids = ["u0", "u1", "u2", "u3"]
    topicos = np.array([1, 1, 1, 2])

    # Act
    termos, n_por_topico = termos_dos_topicos(
        matriz, ["x", "y"], ids_da_matriz, ids, topicos, 2)

    # Assert
    assert termos[2] == []
    assert n_por_topico[2] == 0


# ------------------------------------------------------------ CHD


def test_rand_ajustado_contra_chd_so_nas_uces_classificadas() -> None:
    # Arrange: u3 fora da CHD (classe 0), u4 sem tópico
    ids = ["u0", "u1", "u2", "u3"]
    topicos = np.array([1, 1, 2, 2])
    classes = {"u0": 5, "u1": 5, "u2": 7, "u3": 0, "u4": 7}

    # Act
    valor, n = rand_ajustado_contra_chd(ids, topicos, classes)

    # Assert
    assert (valor, n) == (1.0, 3)


def test_rand_ajustado_contra_chd_sem_uce_em_comum_da_none() -> None:
    # Act
    valor, n = rand_ajustado_contra_chd(["u0"], np.array([1]), {"x": 1})

    # Assert
    assert (valor, n) == (None, 0)


def test_modulo_nao_importa_torch_nem_sentence_transformers() -> None:
    # Arrange
    texto = Path(embeddings.__file__).read_text(encoding="utf-8")

    # Assert
    assert "import torch" not in texto
    assert "sentence_transformers" not in texto
