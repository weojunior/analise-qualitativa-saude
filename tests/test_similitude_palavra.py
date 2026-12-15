# Requisitos: RN-20, RN-19, RNF-03
"""Testes da rede de uma palavra da similitude (similitude_palavra.py).

A rede é comparada com o caminho do IRaMuTeQ 0.8a7 refeito no R (``as.dist``,
``graph.word``, retirada das formas sem associação e ``do.simi`` com o igraph
2.3.1), gravado em ``tests/fixtures/similitude`` (origem e comando no README
da pasta). Arestas, vizinhos, grau e força são iguais com tolerância absoluta
de 1e-10, nos dois grafos (completo e árvore), com e sem limiar. O teste roda
sem R e sem o python-igraph.

A forma sem nenhuma associação dá, no oficial, um grafo de 0 vértices sem
erro. Aqui a rede da palavra fica vazia, sem erro. Forma fora das formas
selecionadas para com ``SimilitudeError``.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import similitude_palavra as palavra
from labiialex_pipeline.errors import SimilitudeError

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: Tolerância absoluta pedida pelo critério de aceite do B3-3.
TOLERANCIA = 1e-10
#: Índice Python de cada método do script R (só decide o peso da árvore).
INDICE_DO_METODO = {"cooc": "cooccurrence", "outro": "jaccard"}
GRAFOS = ("completo", "arvore")
CASOS = pd.read_csv(FIXTURE_DIR / "palavra_casos.csv", sep=";")


def _montar(caso: str, grafo: str) -> palavra.RedePalavra:
    """Monta a rede da palavra do caso a partir da matriz do fixture."""
    linha = CASOS.loc[CASOS["caso"] == caso].iloc[0]
    matriz = pd.read_csv(FIXTURE_DIR / f"{linha['arquivo']}.csv", sep=";",
                         index_col=0)
    seuil = None if pd.isna(linha["seuil"]) else float(linha["seuil"])
    formas = list(matriz.columns)
    return palavra.montar_rede_palavra(
        matriz.to_numpy(float), formas, np.ones(len(formas)), linha["forma"],
        index=INDICE_DO_METODO[linha["metodo"]], grafo=grafo, seuil=seuil)


def _casos_com_rede() -> list[tuple[str, str]]:
    """Pares (caso, grafo) em que a forma chega ao grafo no R."""
    erros = pd.read_csv(FIXTURE_DIR / "pal_erros.csv", sep=";")
    sem_rede = set(zip(erros["caso"], erros["grafo"]))
    return [(caso, grafo) for caso in CASOS["caso"] for grafo in GRAFOS
            if (caso, grafo) not in sem_rede]


@pytest.fixture(autouse=True)
def _sem_igraph(monkeypatch: pytest.MonkeyPatch) -> None:
    """As medidas não dependem das comunidades: o teste roda como no CI."""
    monkeypatch.setitem(sys.modules, "igraph", None)


@pytest.mark.parametrize(("caso", "grafo"), _casos_com_rede())
def test_edges_match_do_simi_in_r(caso: str, grafo: str) -> None:
    """RN-20 Arestas e pesos da rede da palavra iguais aos do R, na ordem do R."""
    # Arrange
    esperadas = pd.read_csv(FIXTURE_DIR / f"pal_{caso}_{grafo}_arestas.csv",
                            sep=";")

    # Act
    rede = _montar(caso, grafo)
    arestas = rede.arestas_nomeadas()

    # Assert
    assert [(i, j) for i, j, _ in arestas] == list(
        zip(esperadas["forma_i"], esperadas["forma_j"]))
    for (_, _, peso), esperado in zip(arestas, esperadas["peso"]):
        assert abs(peso - float(esperado)) <= TOLERANCIA


@pytest.mark.parametrize(("caso", "grafo"), _casos_com_rede())
def test_neighbors_match_do_simi_in_r(caso: str, grafo: str) -> None:
    """RN-20 Vizinhos da forma, na ordem dos vértices, iguais aos do R."""
    # Arrange
    esperados = pd.read_csv(FIXTURE_DIR / f"pal_{caso}_{grafo}_vizinhos.csv",
                            sep=";")

    # Act
    vizinhos = _montar(caso, grafo).vizinhos

    # Assert
    assert [forma for forma, _ in vizinhos] == esperados["vizinho"].tolist()
    for (_, peso), esperado in zip(vizinhos, esperados["peso"]):
        assert abs(peso - float(esperado)) <= TOLERANCIA


@pytest.mark.parametrize(("caso", "grafo"), _casos_com_rede())
def test_degree_and_strength_match_igraph_in_r(caso: str, grafo: str) -> None:
    """RN-20 Vértices, arestas, grau e força da forma iguais aos do igraph do R."""
    # Arrange
    medidas = pd.read_csv(FIXTURE_DIR / "pal_medidas.csv", sep=";")
    esperada = medidas.loc[(medidas["caso"] == caso)
                           & (medidas["grafo"] == grafo)].iloc[0]

    # Act
    rede = _montar(caso, grafo)

    # Assert
    assert len(rede.nodes) == esperada["n_vertices"]
    assert len(rede.edges) == esperada["n_arestas"]
    assert len(rede.vizinhos) == esperada["vizinhos"]
    assert rede.grau == esperada["grau"]
    assert abs(rede.forca - float(esperada["forca"])) <= TOLERANCIA


@pytest.mark.parametrize(("caso", "grafo"), _casos_com_rede())
def test_nodes_follow_matrix_column_order_like_r(caso: str, grafo: str) -> None:
    """RN-20 Os vértices seguem a ordem das colunas da matriz, como no R.

    O vizinhos.csv do R está na ordem dos vértices, e a forma fica na posição
    da sua coluna.
    """
    # Arrange
    esperados = pd.read_csv(FIXTURE_DIR / f"pal_{caso}_{grafo}_vizinhos.csv",
                            sep=";")["vizinho"].tolist()

    # Act
    rede = _montar(caso, grafo)
    vertices = [rede.forms[k] for k in rede.nodes]

    # Assert
    assert rede.nodes == sorted(rede.nodes)
    assert [f for f in vertices if f != rede.forma] == esperados


@pytest.mark.parametrize("grafo", GRAFOS)
def test_form_without_association_gives_empty_network(grafo: str) -> None:
    """RN-20 Sem associação, a rede fica vazia sem erro, como no oficial."""
    # Act
    rede = _montar("sem_vizinho_hera", grafo)

    # Assert
    assert rede.vazia
    assert (rede.edges, rede.nodes, rede.vizinhos) == ([], [], [])
    assert (rede.grau, rede.forca) == (0, 0.0)
    assert "hera" in rede.aviso


def test_threshold_lists_neighbors_it_removes() -> None:
    """RN-20 As formas associadas que o limiar tira ficam listadas."""
    # Act: limiar 0,3 no completo tira aqua (0,3) e dedo (0,1), ficam cano e
    # eixo
    rede = _montar("solo_bolo_limiar", "completo")

    # Assert
    assert [forma for forma, _ in rede.vizinhos] == ["cano", "eixo"]
    assert rede.formas_tiradas_pelo_limiar == ["aqua", "dedo"]


@pytest.mark.parametrize("grafo", GRAFOS)
def test_threshold_above_word_maximum_is_ignored_with_warning(grafo: str) -> None:
    """RN-20 O limiar ignorado usa o máximo da matriz da palavra, como o oficial.

    gato só se associa a aqua (0,1). O limiar 0,3 fica acima desse máximo e
    abaixo do máximo da matriz inteira (0,7): nenhuma aresta sai.
    """
    # Arrange
    matriz = pd.read_csv(FIXTURE_DIR / "mat_palavra_jacc.csv", sep=";",
                         index_col=0)
    formas = list(matriz.columns)

    # Act
    rede = palavra.montar_rede_palavra(
        matriz.to_numpy(float), formas, np.ones(len(formas)), "gato",
        index="jaccard", grafo=grafo, seuil=0.3)

    # Assert
    assert [forma for forma, _ in rede.vizinhos] == ["aqua"]
    assert rede.seuil_warning.startswith("limiar 0.3 maior ou igual")
    assert rede.resumo()["seuil_warning"] == rede.seuil_warning


def test_word_matrix_keeps_only_row_and_column_of_the_form() -> None:
    """RN-20 O graph.word zera tudo fora da linha e da coluna da forma."""
    # Arrange: diagonal com contagens, como a matriz de coocorrência
    matriz = np.array([[9.0, 1.0, 2.0], [1.0, 9.0, 3.0], [2.0, 3.0, 9.0]])

    # Act
    resultado = palavra.matriz_da_palavra(matriz, 1)

    # Assert: a diagonal sai, como no as.dist do oficial
    assert resultado.tolist() == [[0.0, 1.0, 0.0], [1.0, 0.0, 3.0],
                                  [0.0, 3.0, 0.0]]


def test_negative_association_does_not_enter_the_network() -> None:
    """RN-20 Só associação positiva entra, pela regra de positividade (RN-18)."""
    # Arrange
    matriz = np.array([[0.0, 0.5, -0.2], [0.5, 0.0, 0.1], [-0.2, 0.1, 0.0]])

    # Act
    rede = palavra.montar_rede_palavra(matriz, ["a", "b", "c"], np.ones(3), "a",
                                       index="phi", grafo="completo")

    # Assert
    assert rede.vizinhos == [("b", 0.5)]
    assert [rede.forms[k] for k in rede.nodes] == ["a", "b"]


def test_unknown_form_raises_similitude_error() -> None:
    """RN-20 Forma fora das formas da matriz para com SimilitudeError."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="xyz"):
        palavra.montar_rede_palavra(np.zeros((2, 2)), ["a", "b"], np.ones(2),
                                    "xyz", index="jaccard")


@pytest.mark.parametrize(("forma", "trecho"), [
    ("pao", "não aparece"),
    ("leite", "--top"),
])
def test_validar_palavra_tells_missing_from_outside_top(
    forma: str, trecho: str,
) -> None:
    """RN-20 A mensagem separa a forma ausente da forma fora do --top."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match=trecho):
        palavra.validar_palavra(forma, ["agua"], ["agua", "leite"])


def test_missing_form_message_reminds_lowercase() -> None:
    """RN-20 A mensagem da forma ausente lembra que ela vai em minúsculas."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="minúsculas"):
        palavra.validar_palavra("Agua", ["agua"], ["agua"])


def test_normalizar_palavra_turns_nfd_into_nfc() -> None:
    """RN-20 A forma pedida passa a NFC, como as formas da matriz."""
    # Act / Assert
    assert palavra.normalizar_palavra("ac\u0327a\u0303o") == "ação"


def test_validar_palavra_accepts_selected_form() -> None:
    """RN-20 A forma entre as selecionadas passa sem erro."""
    # Act / Assert
    palavra.validar_palavra("agua", ["agua"], ["agua", "leite"])


@pytest.mark.parametrize(("forma", "esperado"), [
    ("comida", "comida"),
    ("ação", "acao"),
    ("Saúde Mental", "saude_mental"),
    ("../etc/passwd", "etc_passwd"),
    ("a/b\\c:d", "a_b_c_d"),
    ("***", "forma"),
    ("x" * 100, "x" * 60),
])
def test_nome_seguro_keeps_ascii_letters_digits_and_underscore(
    forma: str, esperado: str,
) -> None:
    """RN-20 O nome do arquivo da palavra só tem a-z, 0-9 e sublinhado."""
    # Act / Assert
    assert palavra.nome_seguro(forma) == esperado


def test_resumo_lists_measures_and_edge_weights() -> None:
    """RN-20 O resumo do json traz vizinhos, grau, força e o peso de cada aresta."""
    # Act
    resumo = _montar("solo_aqua", "completo").resumo()

    # Assert
    assert resumo["forma"] == "aqua"
    assert resumo["n_vizinhos"] == resumo["grau"] == 4
    assert math.isclose(resumo["forca"], 0.7, abs_tol=TOLERANCIA)
    assert [v["forma"] for v in resumo["vizinhos"]] == [
        "bolo", "cano", "dedo", "gato"]
    assert len(resumo["arestas"]) == 4
    assert resumo["arestas"][0] == {"forma_i": "aqua", "forma_j": "bolo",
                                    "peso": 0.3}
    assert resumo["aviso"] is None
    assert resumo["community_algorithm"] == "ausente"
    assert resumo["n_forms"] == 8
