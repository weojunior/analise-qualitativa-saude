# Requisitos: RN-21, RNF-03
"""Testes da sensibilidade das comunidades (similitude_sensibilidade.py).

NMI, ARI e modularidade são comparados, com tolerância absoluta de 1e-10, com o
``compare`` e o ``modularity`` do igraph 2.3.1 do R, gravados em
``tests/fixtures/similitude`` (origem e comando no README da pasta). O cálculo
é do próprio módulo, com numpy, e o teste roda sem R e sem o python-igraph, no
CI também. O ARI indefinido (``NaN`` no R) entre partições triviais iguais
conta como igual quando o R dá ``NaN``.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import similitude
from labiialex_pipeline import similitude_sensibilidade as sens
from labiialex_pipeline.errors import SimilitudeError
from labiialex_pipeline.similitude import CommunityDetection, LouvainRun

FIXTURE_DIR = Path(__file__).resolve().parent / "fixtures" / "similitude"
#: Tolerância absoluta pedida pelo critério de aceite do B3-3.
TOLERANCIA = 1e-10
GRAFOS = ("tres_grupos", "desconexo")


def _ler_grafo(nome: str) -> tuple[int, list[tuple[int, int, float]]]:
    """Número de vértices e arestas (i, j, peso) de um grafo do fixture."""
    grafos = pd.read_csv(FIXTURE_DIR / "sens_grafos.csv", sep=";")
    n_vertices = int(grafos.loc[grafos["nome"] == nome, "n_vertices"].iloc[0])
    arestas = pd.read_csv(FIXTURE_DIR / f"sens_{nome}_arestas.csv", sep=";")
    return n_vertices, [(int(i), int(j), float(w)) for i, j, w
                        in arestas[["i", "j", "peso"]].itertuples(index=False)]


def _ler_particoes(nome: str) -> dict[str, list[int]]:
    """Partições do fixture, com a comunidade de cada vértice em ordem."""
    tabela = pd.read_csv(FIXTURE_DIR / f"sens_{nome}_particoes.csv", sep=";")
    return {particao: grupo.sort_values("vertice")["comunidade"].tolist()
            for particao, grupo in tabela.groupby("particao", sort=False)}


def _igual(calculado: float, esperado: float) -> bool:
    """Igualdade com a tolerância, com NaN igual a NaN."""
    if math.isnan(esperado):
        return math.isnan(calculado)
    return abs(calculado - esperado) <= TOLERANCIA


@pytest.mark.parametrize("nome", GRAFOS)
def test_modularidade_matches_igraph_in_r(nome: str) -> None:
    """RN-21 A modularidade ponderada é a do modularity do igraph do R."""
    # Arrange
    n_vertices, arestas = _ler_grafo(nome)
    particoes = _ler_particoes(nome)
    esperadas = pd.read_csv(FIXTURE_DIR / f"sens_{nome}_modularidade.csv", sep=";")

    # Act
    calculadas = {particao: sens.modularidade(n_vertices, arestas, particoes[particao])
                  for particao in esperadas["particao"]}

    # Assert
    for particao, esperada in zip(esperadas["particao"], esperadas["modularidade"]):
        assert _igual(calculadas[particao], float(esperada)), particao


@pytest.mark.parametrize("nome", GRAFOS)
def test_nmi_and_ari_match_compare_in_r_for_every_pair(nome: str) -> None:
    """RN-21 NMI e ARI são os do compare do igraph do R, NaN inclusive."""
    # Arrange
    particoes = _ler_particoes(nome)
    pares = pd.read_csv(FIXTURE_DIR / f"sens_{nome}_comparacao.csv", sep=";")

    # Act / Assert: os 64 pares ordenados, cada partição contra ela mesma também
    assert len(pares) == len(particoes) ** 2
    for a, b, nmi, ari in pares.itertuples(index=False):
        assert _igual(sens.nmi(particoes[a], particoes[b]), float(nmi)), (a, b)
        assert _igual(sens.ari(particoes[a], particoes[b]), float(ari)), (a, b)


@pytest.mark.parametrize("trivial", [[0, 0, 0, 0], [0, 1, 2, 3]],
                         ids=["uma_comunidade", "cada_no_sozinho"])
def test_ari_of_trivial_partition_against_itself_is_nan(trivial: list[int]) -> None:
    """RN-21 O ARI entre partições triviais iguais é indefinido, como no R."""
    # Act / Assert
    assert math.isnan(sens.ari(trivial, trivial))
    assert sens.nmi(trivial, trivial) == 1.0


def test_comparison_ignores_label_values() -> None:
    """RN-21 Rótulos quaisquer (não consecutivos, negativos) dão o mesmo valor."""
    # Arrange
    a = [0, 0, 1, 1, 2, 2]
    b = [7, 7, -3, -3, 40, 40]

    # Act / Assert
    assert sens.nmi(a, b) == pytest.approx(1.0, abs=TOLERANCIA)
    assert sens.ari(a, b) == pytest.approx(1.0, abs=TOLERANCIA)


@pytest.mark.parametrize(("a", "b"), [([0], [0]), ([0, 1], [0])],
                         ids=["um_vertice", "tamanhos_diferentes"])
def test_comparison_of_invalid_partitions_raises_similitude_error(
    a: list[int], b: list[int],
) -> None:
    """RN-21 Um vértice só ou tamanhos diferentes param, como no igraph do R."""
    # Act / Assert
    with pytest.raises(SimilitudeError):
        sens.ari(a, b)


def test_formas_estaveis_with_forms_of_other_size_raises_similitude_error() -> None:
    """RN-21 A lista de formas precisa ter o tamanho das partições."""
    # Act / Assert
    with pytest.raises(SimilitudeError, match="formas"):
        sens.formas_na_comunidade_pareada([0, 0, 1], [0, 1, 1], ["a", "b"])


def test_modularidade_without_edges_is_nan() -> None:
    """RN-21 Sem peso total, a modularidade é indefinida (NaN), como no igraph."""
    # Act / Assert
    assert math.isnan(sens.modularidade(3, [], [0, 0, 1]))


def test_formas_estaveis_pairs_communities_one_to_one() -> None:
    """RN-21 A forma conta como estável quando cai na comunidade pareada."""
    # Arrange: a 2ª partição troca os rótulos e põe a forma 2 no outro grupo
    escolhida = [0, 0, 0, 1, 1, 1]
    outra = [1, 1, 0, 0, 0, 0]

    # Act
    iguais = sens.formas_na_comunidade_pareada(escolhida, outra, list("abcdef"))

    # Assert: {0,1,2} pareia com {0,1} e {3,4,5} com {2,3,4,5}
    assert iguais.tolist() == [True, True, False, True, True, True]


def test_formas_estaveis_with_extra_community_leaves_unpaired_forms_out() -> None:
    """RN-21 A comunidade sem par não conta como a mesma para nenhuma forma."""
    # Arrange: o reinício divide a comunidade 1 em duas
    escolhida = [0, 0, 1, 1, 1, 1]
    outra = [0, 0, 1, 1, 2, 2]

    # Act
    iguais = sens.formas_na_comunidade_pareada(escolhida, outra, list("abcdef"))

    # Assert: a comunidade 1 pareia com a 1 (2 formas), a 2 fica sem par
    assert iguais.tolist() == [True, True, True, True, False, False]


@pytest.mark.parametrize(("escolhida", "outra", "esperado"), [
    ([0, 0, 1, 1], [0, 0, 0, 0], [True, True, False, False]),
    ([1, 1, 0, 0], [0, 0, 0, 0], [True, True, False, False]),
    ([0, 0, 0, 0], [0, 0, 1, 1], [True, True, False, False]),
    ([0, 0, 0, 0], [1, 1, 0, 0], [True, True, False, False]),
    ([0, 0, 1, 1], [0, 1, 0, 1], [True, False, False, True]),
    ([1, 1, 0, 0], [1, 0, 1, 0], [True, False, False, True]),
], ids=["fusao", "fusao_rotulos_trocados", "divisao", "divisao_rotulos_trocados",
        "cruzada", "cruzada_rotulos_trocados"])
def test_formas_estaveis_tie_does_not_depend_on_labels(
    escolhida: list[int], outra: list[int], esperado: list[bool],
) -> None:
    """RN-21 No empate, vale a comunidade com a menor forma, qualquer o rótulo.

    Na fusão, a comunidade com a forma a fica com o par, e as formas da outra
    contam como mudança, mesmo que continuem juntas.
    """
    # Act
    iguais = sens.formas_na_comunidade_pareada(escolhida, outra,
                                               ["a", "b", "c", "d"])

    # Assert
    assert iguais.tolist() == esperado


def test_formas_estaveis_compare_forms_in_nfc() -> None:
    """RN-21 O desempate compara as formas em NFC, como o sorted do Python.

    Em NFC, á (U+00E1) vem depois de d. Em NFD (a mais o acento), viria antes
    de b, e o par trocaria de comunidade.
    """
    # Arrange: empate entre {b, c} e {á, d} na fusão, com á em NFD
    formas = ["b", "c", "a\u0301", "d"]

    # Act
    iguais = sens.formas_na_comunidade_pareada([0, 0, 1, 1], [0, 0, 0, 0],
                                               formas)

    # Assert: a menor forma em NFC é b
    assert iguais.tolist() == [True, True, False, False]


def _deteccao_louvain() -> CommunityDetection:
    """Detecção com três reinícios: o 1º e o 3º chegam à partição escolhida."""
    escolhida = (0, 0, 0, 1, 1, 1)
    corridas = (
        LouvainRun(seed=0, membership=escolhida, modularity=0.5),
        LouvainRun(seed=1, membership=(0, 0, 1, 1, 1, 1), modularity=0.4),
        LouvainRun(seed=2, membership=escolhida, modularity=0.5),
    )
    return CommunityDetection(np.array(escolhida), "louvain", 3, 2, 0.5,
                              runs=corridas)


def test_sensibilidade_lists_every_restart_against_chosen_partition() -> None:
    """RN-21 Cada reinício traz semente, modularidade, comunidades, NMI e ARI."""
    # Act
    resultado = sens.sensibilidade(_deteccao_louvain(), list("abcdef"))

    # Assert
    reinicios = resultado.resumo["reinicios"]
    assert [r["semente"] for r in reinicios] == [0, 1, 2]
    assert [r["n_comunidades"] for r in reinicios] == [2, 2, 2]
    assert [r["igual_a_escolhida"] for r in reinicios] == [True, False, True]
    assert reinicios[0]["nmi"] == pytest.approx(1.0)
    assert reinicios[0]["ari"] == pytest.approx(1.0)
    assert reinicios[1]["nmi"] < 1.0
    assert resultado.resumo["semente_escolhida"] == 0
    assert resultado.resumo["deterministico"] is False


def test_sensibilidade_summarizes_restarts_and_unstable_forms() -> None:
    """RN-21 O resumo traz médias, mínimos e formas instáveis dos reinícios."""
    # Act
    resumo = sens.sensibilidade(_deteccao_louvain(), list("abcdef")).resumo

    # Assert: só o reinício 1 se afasta, e só a forma c muda de comunidade
    nmis = [r["nmi"] for r in resumo["reinicios"]]
    aris = [r["ari"] for r in resumo["reinicios"]]
    assert resumo["reinicios_iguais_a_escolhida"] == 2
    assert resumo["formas_instaveis"] == 1
    assert resumo["nmi_minimo"] == nmis[1] < 1.0
    assert resumo["ari_minimo"] == aris[1] < 1.0
    assert resumo["nmi_medio"] == pytest.approx(sum(nmis) / 3, abs=1e-6)
    assert resumo["ari_medio"] == pytest.approx(sum(aris) / 3, abs=1e-6)


def test_sensibilidade_counts_stability_per_form() -> None:
    """RN-21 A fração por forma conta os reinícios na comunidade pareada."""
    # Act
    resultado = sens.sensibilidade(_deteccao_louvain(), list("abcdef"))

    # Assert: no reinício 1 a forma c muda de grupo
    formas = resultado.formas
    assert formas["forma"].tolist() == list("abcdef")
    assert formas["comunidade"].tolist() == [0, 0, 0, 1, 1, 1]
    assert formas["fracao_mesma_comunidade"].tolist() == pytest.approx(
        [1.0, 1.0, 2 / 3, 1.0, 1.0, 1.0])


def test_sensibilidade_writes_undefined_ari_as_none() -> None:
    """RN-21 O ARI indefinido sai como null no json, e a média o deixa de fora."""
    # Arrange: grafo de duas formas, uma comunidade em todos os reinícios
    corridas = tuple(LouvainRun(seed=k, membership=(0, 0), modularity=0.0)
                     for k in range(2))
    deteccao = CommunityDetection(np.array([0, 0]), "louvain", 2, 2, 0.0,
                                  runs=corridas)

    # Act
    resumo = sens.sensibilidade(deteccao, ["a", "b"]).resumo

    # Assert
    assert [r["ari"] for r in resumo["reinicios"]] == [None, None]
    assert resumo["ari_medio"] is None
    assert resumo["nmi_medio"] == 1.0


def test_sensibilidade_of_edge_betweenness_records_determinism() -> None:
    """RN-21 O edge betweenness é determinístico e não repete reinícios."""
    # Arrange
    deteccao = CommunityDetection(np.array([0, 0, 1]), "edge_betweenness", 0, 0,
                                  0.3, requested="edge_betweenness")

    # Act
    resultado = sens.sensibilidade(deteccao, ["a", "b", "c"])

    # Assert
    assert resultado.resumo["deterministico"] is True
    assert resultado.resumo["reinicios"] == []
    assert resultado.formas is None


@pytest.mark.parametrize("algoritmo", ["nenhum", "ausente"])
def test_sensibilidade_without_detection_returns_none(algoritmo: str) -> None:
    """RN-21 Sem comunidades (sem arestas ou sem igraph) não há sensibilidade."""
    # Arrange
    membership = np.zeros(3, dtype=int) if algoritmo == "nenhum" else None
    deteccao = CommunityDetection(membership, algoritmo, 0, 0, None)

    # Act / Assert
    assert sens.sensibilidade(deteccao, ["a", "b", "c"]) is None


@pytest.mark.parametrize("nome", GRAFOS)
def test_sensibilidade_with_igraph_agrees_with_louvain_restarts(nome: str) -> None:
    """RN-21 Com o python-igraph, a modularidade própria é a de cada reinício."""
    # Arrange
    pytest.importorskip("igraph")
    n_vertices, arestas = _ler_grafo(nome)

    # Act
    deteccao = similitude.detect_communities(n_vertices, arestas)
    resumo = sens.sensibilidade(deteccao, [str(k) for k in range(n_vertices)]).resumo

    # Assert: 20 reinícios, a semente escolhida dá NMI 1 e a mesma modularidade
    assert len(deteccao.runs) == resumo["n_reinicios"] == 20
    for run in deteccao.runs:
        assert sens.modularidade(n_vertices, arestas, run.membership) == (
            pytest.approx(run.modularity, abs=TOLERANCIA))
    escolhido = next(r for r in resumo["reinicios"]
                     if r["semente"] == resumo["semente_escolhida"])
    assert escolhido["nmi"] == 1.0
    assert escolhido["igual_a_escolhida"] is True
    assert resumo["reinicios_iguais_a_escolhida"] == deteccao.restarts_best
