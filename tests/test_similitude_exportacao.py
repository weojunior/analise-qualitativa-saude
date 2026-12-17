# Requisitos: RN-24, RN-32, RNF-01
"""Testes da exportação do grafo da similitude em Pajek, GraphML e GEXF.

Os arquivos são gravados pelo pipeline e reabertos pelo networkx, como um
programa de fora os leria. O ``r/simi_exportacao_reference.R`` faz a mesma
conferência com o ``igraph::read_graph`` do R (resultado no relatório B3-4).
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import pytest

from labiialex_pipeline.errors import SimilitudeError
from labiialex_pipeline.similitude_exportacao import (
    ARQUIVO_GRAPHML,
    ARQUIVO_PAJEK,
    GrafoExportado,
    gravar_exportacoes,
    texto_gexf,
    texto_graphml,
    texto_pajek,
)

#: Seis formas, uma com acento, cinco arestas, uma forma sem aresta e pesos
#: que só voltam iguais com 17 algarismos.
GRAFO = GrafoExportado(
    formas=["tilo", "çuma", "mura", "pavi", "rosu", "solo"],
    frequencias=[12, 7, 5, 3, 2, 1],
    comunidades=[1, 1, 2, 2, 3, 3],
    arestas=[(0, 1, 0.5), (0, 2, 2.25), (2, 3, 0.1 + 0.2), (3, 4, 12.0),
             (1, 4, 1e-05)],
)
SEM_COMUNIDADES = GrafoExportado(
    formas=GRAFO.formas, frequencias=GRAFO.frequencias, comunidades=None,
    arestas=GRAFO.arestas)


def _gravar(tmp_path: Path, grafo: GrafoExportado) -> tuple[Path, Path]:
    """Grava os dois arquivos e devolve os caminhos do Pajek e do GraphML."""
    gravar_exportacoes(grafo, tmp_path)
    return tmp_path / ARQUIVO_PAJEK, tmp_path / ARQUIVO_GRAPHML


def _arestas_por_forma(
    grafo: GrafoExportado,
) -> dict[frozenset[str], float]:
    """Peso de cada aresta, pelo par de formas."""
    return {frozenset((grafo.formas[i], grafo.formas[j])): w
            for i, j, w in grafo.arestas}


def test_pajek_reopened_by_networkx_keeps_forms_and_weights(
    tmp_path: Path,
) -> None:
    """RN-24 O Pajek reaberto tem as formas como rótulo e os pesos exatos."""
    # Arrange
    pajek, _ = _gravar(tmp_path, GRAFO)

    # Act
    lido = nx.read_pajek(pajek)

    # Assert
    assert not lido.is_directed()
    assert list(lido.nodes) == GRAFO.formas
    assert {frozenset((u, v)): d["weight"]
            for u, v, d in lido.edges(data=True)} == _arestas_por_forma(GRAFO)


def test_pajek_reopened_by_networkx_keeps_frequency_and_community(
    tmp_path: Path,
) -> None:
    """RN-24 Frequência e comunidade voltam como atributos de vértice."""
    # Arrange
    pajek, _ = _gravar(tmp_path, GRAFO)

    # Act
    lido = nx.read_pajek(pajek)

    # Assert: o leitor do networkx devolve os atributos extras como texto
    assert [int(lido.nodes[f]["frequencia"]) for f in GRAFO.formas] == (
        GRAFO.frequencias)
    assert [int(lido.nodes[f]["comunidade"]) for f in GRAFO.formas] == (
        GRAFO.comunidades)


def test_graphml_reopened_by_networkx_keeps_attributes_and_weights(
    tmp_path: Path,
) -> None:
    """RN-24 O GraphML reaberto tem forma, frequência, comunidade e weight."""
    # Arrange
    _, graphml = _gravar(tmp_path, GRAFO)

    # Act
    lido = nx.read_graphml(graphml)

    # Assert
    nos = list(lido.nodes(data=True))
    assert not lido.is_directed()
    assert [d["forma"] for _, d in nos] == GRAFO.formas
    assert [d["label"] for _, d in nos] == GRAFO.formas
    assert [d["frequencia"] for _, d in nos] == GRAFO.frequencias
    assert [d["comunidade"] for _, d in nos] == GRAFO.comunidades
    forma = {no: d["forma"] for no, d in nos}
    assert {frozenset((forma[u], forma[v])): d["weight"]
            for u, v, d in lido.edges(data=True)} == _arestas_por_forma(GRAFO)


def test_exports_without_communities_leave_community_out(tmp_path: Path) -> None:
    """RN-24 Sem igraph, nenhum dos dois arquivos traz a comunidade."""
    # Arrange
    pajek, graphml = _gravar(tmp_path, SEM_COMUNIDADES)

    # Act
    lido_pajek = nx.read_pajek(pajek)
    lido_graphml = nx.read_graphml(graphml)

    # Assert
    assert all("comunidade" not in d for _, d in lido_pajek.nodes(data=True))
    assert all("comunidade" not in d for _, d in lido_graphml.nodes(data=True))
    assert "comunidade" not in graphml.read_text(encoding="utf-8")


def test_exports_graph_without_edges(tmp_path: Path) -> None:
    """RN-24 Grafo sem arestas: os dois arquivos reabrem com zero arestas."""
    # Arrange
    grafo = GrafoExportado(formas=["ana", "bia"], frequencias=[2, 1],
                           comunidades=[0, 0], arestas=[])
    pajek, graphml = _gravar(tmp_path, grafo)

    # Act
    lido_pajek = nx.read_pajek(pajek)
    lido_graphml = nx.read_graphml(graphml)

    # Assert
    assert (lido_pajek.number_of_nodes(), lido_pajek.number_of_edges()) == (2, 0)
    assert (lido_graphml.number_of_nodes(),
            lido_graphml.number_of_edges()) == (2, 0)


def test_pajek_uses_edges_section_and_always_writes_weight() -> None:
    """RN-24 Seção *Edges (não *Arcs), rótulo entre aspas e peso em toda aresta."""
    # Act
    linhas = texto_pajek(GRAFO).splitlines()

    # Assert
    assert linhas[0] == "*Vertices 6"
    assert linhas[2].startswith('2 "çuma" ')
    assert linhas[7] == "*Edges"
    assert linhas[8:] == ["1 2 0.5", "1 3 2.25", "3 4 0.30000000000000004",
                          "4 5 12.0", "2 5 1e-05"]


def test_exports_are_deterministic_and_carry_no_date() -> None:
    """RNF-01 RN-24 Duas gravações dão os mesmos bytes, sem data."""
    # Act
    pajek = (texto_pajek(GRAFO), texto_pajek(GRAFO))
    graphml = (texto_graphml(GRAFO), texto_graphml(GRAFO))

    # Assert
    assert pajek[0] == pajek[1]
    assert graphml[0] == graphml[1]
    assert "date" not in graphml[0].lower()


def test_exports_escape_xml_characters_in_graphml(tmp_path: Path) -> None:
    """RN-24 Caractere especial do XML volta igual ao reabrir."""
    # Arrange
    grafo = GrafoExportado(formas=["a&b", "c<d"], frequencias=[1, 1],
                           comunidades=None, arestas=[(0, 1, 1.0)])
    _, graphml = _gravar(tmp_path, grafo)

    # Act
    lido = nx.read_graphml(graphml)

    # Assert
    assert [d["forma"] for _, d in lido.nodes(data=True)] == ["a&b", "c<d"]


@pytest.mark.parametrize("forma", ['di"to', "linha\nnova"])
def test_texto_pajek_with_unwritable_form_raises_similitude_error(
    forma: str,
) -> None:
    """RN-24 Aspas ou quebra de linha na forma quebram o Pajek: erro claro."""
    # Arrange
    grafo = GrafoExportado(formas=[forma], frequencias=[1], comunidades=None,
                           arestas=[])

    # Act / Assert
    with pytest.raises(SimilitudeError, match="Pajek"):
        texto_pajek(grafo)


def _ler_gexf(tmp_path: Path, grafo: GrafoExportado) -> nx.Graph:
    """Grava o GEXF do grafo e o reabre pelo networkx."""
    caminho = tmp_path / "grafo.gexf"
    caminho.write_text(texto_gexf(grafo), encoding="utf-8", newline="\n")
    return nx.read_gexf(caminho)


@pytest.mark.parametrize("grafo", [GRAFO, SEM_COMUNIDADES])
def test_gexf_reopened_by_networkx_keeps_attributes_and_weights(
    tmp_path: Path, grafo: GrafoExportado,
) -> None:
    """RN-32 O GEXF reaberto tem rótulo, forma, frequência, comunidade e peso."""
    # Act
    lido = _ler_gexf(tmp_path, grafo)

    # Assert
    nos = list(lido.nodes(data=True))
    assert not lido.is_directed()
    assert [d["label"] for _, d in nos] == grafo.formas
    assert [d["forma"] for _, d in nos] == grafo.formas
    assert [d["frequencia"] for _, d in nos] == grafo.frequencias
    if grafo.comunidades is None:
        assert all("comunidade" not in d for _, d in nos)
    else:
        assert [d["comunidade"] for _, d in nos] == grafo.comunidades
    forma = {no: d["forma"] for no, d in nos}
    assert {frozenset((forma[u], forma[v])): d["weight"]
            for u, v, d in lido.edges(data=True)} == _arestas_por_forma(grafo)


def test_gexf_escapes_xml_characters_and_keeps_accents(tmp_path: Path) -> None:
    # Arrange
    grafo = GrafoExportado(formas=['a&b "x"', "c<d>", "âncora"],
                           frequencias=[3, 2, 1], comunidades=None,
                           arestas=[(0, 2, 2.0), (1, 2, 1.0)])

    # Act
    lido = _ler_gexf(tmp_path, grafo)

    # Assert
    assert [d["label"] for _, d in lido.nodes(data=True)] == grafo.formas
    assert lido.number_of_edges() == 2


def test_gexf_without_edges_reopens_with_nodes_only(tmp_path: Path) -> None:
    # Arrange
    grafo = GrafoExportado(formas=["ana", "bia"], frequencias=[2, 1],
                           comunidades=None, arestas=[])

    # Act
    lido = _ler_gexf(tmp_path, grafo)

    # Assert
    assert (lido.number_of_nodes(), lido.number_of_edges()) == (2, 0)


def test_gexf_is_deterministic_without_date_or_position() -> None:
    """RN-32 RNF-01 Duas gravações dão os mesmos bytes, sem data nem posição."""
    # Act
    textos = (texto_gexf(GRAFO), texto_gexf(GRAFO))

    # Assert
    assert textos[0] == textos[1]
    assert "date" not in textos[0].lower()
    assert "viz:" not in textos[0]
    assert textos[0].endswith("</gexf>\n")
