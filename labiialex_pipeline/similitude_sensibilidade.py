"""Sensibilidade das comunidades da similitude (RN-21).

O Louvain roda 20 reinícios de semente fixa e fica com a partição de maior
modularidade (RN-07). Este módulo mede quanto os outros reinícios se afastam
dela, sem mudar a escolha: para cada reinício, a modularidade, o número de
comunidades, o NMI e o ARI contra a partição escolhida, e, por forma, a fração
dos reinícios em que ela cai na comunidade pareada com a sua.

NMI, ARI e modularidade seguem as fórmulas do igraph (``compare`` com
``method = "nmi"`` e ``"adjusted.rand"``, e ``modularity`` com pesos), na mesma
ordem de operações do código C, e são conferidos contra o igraph 2.3.1 do R no
fixture ``tests/fixtures/similitude``. O cálculo é feito aqui, com numpy, para
o teste rodar sem o python-igraph.

* NMI de Danon e colegas: 2 I(A, B) / (H(A) + H(B)), com logaritmo natural.
  Quando as duas entropias são zero (duas partições de uma comunidade só), o
  igraph devolve 1.
* ARI de Hubert e Arabie. Entre partições triviais iguais (uma comunidade só,
  ou cada forma sozinha, nas duas) a esperança do índice de Rand é 1 e o ARI
  é 0/0: o igraph devolve ``NaN``, e o json grava ``null``.
* Modularidade ponderada com resolução 1. Sem peso total, ``NaN``.

O pareamento das comunidades de um reinício com as da partição escolhida é um
a um e maximiza o número de formas em comum (``linear_sum_assignment``, o mesmo
algoritmo húngaro do Jaccard da LDA). A comunidade que sobra sem par, quando os
números de comunidades diferem, não conta como a mesma para nenhuma forma.
Quando o reinício junta duas comunidades da partição escolhida, a fundida
pareia com uma delas, e todas as formas da outra contam como mudança, mesmo
que continuem juntas. No empate do pareamento, as comunidades entram na
tabela pela menor forma de cada uma, com as formas em NFC na ordem do
``sorted`` do Python (letras acentuadas depois do z). O resultado não depende
dos rótulos das comunidades.

O edge betweenness não sorteia nada: a sensibilidade registra isso e não
repete reinícios.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

from labiialex_pipeline.errors import SimilitudeError
from labiialex_pipeline.similitude import (
    COMMUNITY_ALGORITHM,
    EDGE_BETWEENNESS_ALGORITHM,
    CommunityDetection,
    LouvainRun,
)

#: Arquivos da sensibilidade na pasta simi/: o json sempre que há comunidades,
#: o CSV por forma só no Louvain.
ARQUIVO_JSON = "simi_sensibilidade.json"
ARQUIVO_FORMAS = "simi_sensibilidade_formas.csv"
#: Menor número de vértices para o NMI e o pareamento, e para o índice de
#: Rand, como no igraph.
MIN_VERTICES_NMI = 1
MIN_VERTICES_RAND = 2
#: Casas decimais dos valores gravados no json e no CSV.
DECIMAIS = 6
#: Nota do json no edge betweenness.
NOTA_DETERMINISTICO = (
    "edge betweenness é determinístico: a mesma rede dá sempre a mesma "
    "partição, e os reinícios não são repetidos")
#: Nota do json sobre o ARI indefinido.
NOTA_ARI = (
    "ARI null quando as duas partições são triviais e iguais (uma comunidade "
    "só, ou cada forma sozinha): o igraph devolve NaN, e a média deixa o "
    "reinício de fora")


@dataclass
class Sensibilidade:
    """Sensibilidade das comunidades, pronta para gravar."""

    resumo: dict[str, object]           # conteúdo do simi_sensibilidade.json
    formas: pd.DataFrame | None         # estabilidade por forma; None sem reinícios


def nmi(a: Sequence[int], b: Sequence[int]) -> float:
    """Informação mútua normalizada, como o ``compare(method = "nmi")``.

    Args:
        a: comunidade de cada vértice na primeira partição.
        b: comunidade de cada vértice na segunda partição.

    Returns:
        2 I(A, B) / (H(A) + H(B)), ou 1 quando as duas entropias são zero.

    Raises:
        SimilitudeError: partições vazias ou de tamanhos diferentes.
    """
    contagem, linhas, colunas = _contingencia(a, b, minimo=MIN_VERTICES_NMI)
    n = float(contagem.sum())
    p_a = linhas / n
    p_b = colunas / n
    h_a = -float(np.sum(p_a * np.log(p_a)))
    h_b = -float(np.sum(p_b * np.log(p_b)))
    if h_a == 0 and h_b == 0:
        return 1.0
    log_a, log_b = np.log(p_a), np.log(p_b)
    mutua = 0.0
    for i, j in zip(*np.nonzero(contagem)):
        p = contagem[i, j] / n
        mutua += p * (math.log(p) - log_a[i] - log_b[j])
    return 2 * mutua / (h_a + h_b)


def ari(a: Sequence[int], b: Sequence[int]) -> float:
    """Índice de Rand ajustado, como o ``compare(method = "adjusted.rand")``.

    Args:
        a: comunidade de cada vértice na primeira partição.
        b: comunidade de cada vértice na segunda partição.

    Returns:
        O ARI, ou ``NaN`` quando a esperança do índice de Rand é 1 (partições
        triviais iguais), como no igraph.

    Raises:
        SimilitudeError: menos de dois vértices ou tamanhos diferentes.
    """
    contagem, linhas, colunas = _contingencia(a, b, minimo=MIN_VERTICES_RAND)
    n = float(contagem.sum())
    rand = 0.0
    for i, j in zip(*np.nonzero(contagem)):
        valor = float(contagem[i, j])
        rand += (valor / n) * (valor - 1) / (n - 1)
    pares_a = float(sum((s / n) * (s - 1) / (n - 1) for s in linhas))
    pares_b = float(sum((s / n) * (s - 1) / (n - 1) for s in colunas))
    rand = 1.0 + 2.0 * rand - pares_a - pares_b
    esperado = pares_a * pares_b + (1 - pares_a) * (1 - pares_b)
    if esperado == 1:
        return math.nan
    return (rand - esperado) / (1 - esperado)


def modularidade(
    n_vertices: int,
    arestas: Sequence[tuple[int, int, float]],
    particao: Sequence[int],
) -> float:
    """Modularidade ponderada, como o ``modularity(g, membership, weights)``.

    Args:
        n_vertices: número de vértices.
        arestas: arestas (i, j, peso) do grafo não dirigido, peso não negativo.
        particao: comunidade de cada vértice (inteiros não negativos).

    Returns:
        A modularidade com resolução 1, ou ``NaN`` sem peso total.

    Raises:
        SimilitudeError: partição de tamanho diferente do número de vértices,
            rótulo negativo ou peso negativo.
    """
    rotulos = np.asarray(particao, dtype=int)
    if rotulos.shape != (n_vertices,) or (rotulos.size and rotulos.min() < 0):
        raise SimilitudeError(
            "a partição precisa de um rótulo não negativo por vértice")
    tipos = int(rotulos.max()) + 1 if rotulos.size else 0
    dentro = np.zeros(tipos)
    grau = np.zeros(tipos)
    total = 0.0
    for i, j, peso in arestas:
        if peso < 0:
            raise SimilitudeError("a modularidade não aceita peso negativo")
        c_i, c_j = rotulos[i], rotulos[j]
        if c_i == c_j:
            dentro[c_i] += 2 * peso
        grau[c_i] += peso
        grau[c_j] += peso
        total += peso
    if total <= 0:
        return math.nan
    dentro /= 2 * total
    grau /= 2 * total
    resultado = 0.0
    for k in range(tipos):
        resultado += dentro[k]
        resultado -= grau[k] * grau[k]
    return float(resultado)


def formas_na_comunidade_pareada(
    escolhida: Sequence[int], outra: Sequence[int], formas: Sequence[str],
) -> np.ndarray:
    """Diz, por forma, se ela cai na comunidade pareada com a sua.

    As comunidades das duas partições são pareadas um a um, maximizando o
    número de formas em comum (``linear_sum_assignment``). Linhas e colunas da
    tabela vão na ordem da menor forma de cada comunidade (NFC), e o empate
    não depende dos rótulos.

    Args:
        escolhida: partição escolhida.
        outra: partição de um reinício, com as formas na mesma ordem.
        formas: as formas, na ordem das partições.

    Returns:
        Vetor booleano, verdadeiro quando a comunidade da forma em ``outra`` é
        a pareada com a comunidade dela em ``escolhida``.

    Raises:
        SimilitudeError: partições vazias ou de tamanhos diferentes.
    """
    contagem, _, _ = _contingencia(escolhida, outra, minimo=MIN_VERTICES_NMI)
    if len(formas) != len(escolhida):
        raise SimilitudeError("as formas precisam ter o tamanho das partições")
    _, codigo_a = np.unique(np.asarray(escolhida), return_inverse=True)
    _, codigo_b = np.unique(np.asarray(outra), return_inverse=True)
    nfc = [unicodedata.normalize("NFC", forma) for forma in formas]
    ordem_a = _ordem_pela_menor_forma(codigo_a, nfc)
    ordem_b = _ordem_pela_menor_forma(codigo_b, nfc)
    linhas, colunas = linear_sum_assignment(
        contagem[np.ix_(ordem_a, ordem_b)], maximize=True)
    par = {int(ordem_a[i]): int(ordem_b[j]) for i, j in zip(linhas, colunas)}
    return np.array([par.get(int(i)) == int(j)
                     for i, j in zip(codigo_a, codigo_b)], dtype=bool)


def _ordem_pela_menor_forma(codigos: np.ndarray, formas: list[str]) -> list[int]:
    """Ordena as comunidades pela menor forma de cada uma.

    Args:
        codigos: comunidade de cada forma, de 0 a k - 1.
        formas: as formas em NFC, na mesma ordem.

    Returns:
        Os códigos das comunidades, da que tem a menor forma à que tem a maior.
    """
    menor: dict[int, str] = {}
    for codigo, forma in zip(codigos.tolist(), formas):
        if codigo not in menor or forma < menor[codigo]:
            menor[codigo] = forma
    return sorted(menor, key=menor.__getitem__)


def sensibilidade(
    deteccao: CommunityDetection, formas: Sequence[str],
) -> Sensibilidade | None:
    """Sensibilidade da partição escolhida aos reinícios do Louvain.

    Args:
        deteccao: resultado do ``detect_communities``, sobre as formas que
            ficam no grafo desenhado.
        formas: essas formas, na ordem da partição.

    Returns:
        O resumo do json e a tabela por forma (None no edge betweenness, que
        não tem reinícios), ou None quando não houve detecção (grafo sem
        arestas ou igraph ausente).
    """
    if deteccao.algorithm == EDGE_BETWEENNESS_ALGORITHM:
        return Sensibilidade(resumo={
            "algoritmo": EDGE_BETWEENNESS_ALGORITHM,
            "deterministico": True,
            "modularidade_escolhida": _arredondar(deteccao.modularity),
            "n_comunidades_escolhida": deteccao.n_communities,
            "n_reinicios": 0,
            "reinicios": [],
            "nota": NOTA_DETERMINISTICO,
        }, formas=None)
    if deteccao.algorithm != COMMUNITY_ALGORITHM or deteccao.membership is None:
        return None
    escolhida = [int(c) for c in deteccao.membership]
    reinicios = [_reinicio(run, escolhida) for run in deteccao.runs]
    estaveis = [formas_na_comunidade_pareada(escolhida, run.membership, formas)
                for run in deteccao.runs]
    fracao = (np.mean(estaveis, axis=0) if estaveis
              else np.full(len(escolhida), math.nan))
    tabela = pd.DataFrame({
        "forma": list(formas),
        "comunidade": escolhida,
        "fracao_mesma_comunidade": np.round(fracao, DECIMAIS),
    })
    resumo: dict[str, object] = {
        "algoritmo": COMMUNITY_ALGORITHM,
        "deterministico": False,
        "modularidade_escolhida": _arredondar(deteccao.modularity),
        "n_comunidades_escolhida": deteccao.n_communities,
        "semente_escolhida": _semente_escolhida(deteccao, escolhida),
        "n_reinicios": len(reinicios),
        "reinicios_iguais_a_escolhida": sum(
            r["igual_a_escolhida"] for r in reinicios),
        "nmi_medio": _media(r["nmi"] for r in reinicios),
        "nmi_minimo": _minimo(r["nmi"] for r in reinicios),
        "ari_medio": _media(r["ari"] for r in reinicios),
        "ari_minimo": _minimo(r["ari"] for r in reinicios),
        "formas_instaveis": int(np.sum(fracao < 1)),
        "reinicios": reinicios,
        "nota": NOTA_ARI,
    }
    return Sensibilidade(resumo=resumo, formas=tabela)


def _reinicio(run: LouvainRun, escolhida: list[int]) -> dict[str, object]:
    """Linha de um reinício no json.

    Args:
        run: o reinício.
        escolhida: partição escolhida.

    Returns:
        Semente, modularidade, número de comunidades, NMI, ARI (None se
        indefinido) e se a partição é a escolhida.
    """
    membros = list(run.membership)
    return {
        "semente": run.seed,
        "modularidade": _arredondar(run.modularity),
        "n_comunidades": len(set(membros)),
        "nmi": _arredondar(nmi(membros, escolhida)),
        "ari": _arredondar(ari(membros, escolhida)),
        "igual_a_escolhida": membros == escolhida,
    }


def _semente_escolhida(
    deteccao: CommunityDetection, escolhida: list[int],
) -> int | None:
    """Semente do primeiro reinício que chegou à partição escolhida.

    Args:
        deteccao: resultado do Louvain.
        escolhida: partição escolhida.

    Returns:
        A semente, ou None quando os reinícios não foram guardados.
    """
    for run in deteccao.runs:
        if list(run.membership) == escolhida:
            return run.seed
    return None


def _contingencia(
    a: Sequence[int], b: Sequence[int], minimo: int,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Tabela de contingência das duas partições.

    Args:
        a: primeira partição.
        b: segunda partição.
        minimo: menor número de vértices aceito.

    Returns:
        A tabela (comunidades de ``a`` nas linhas, de ``b`` nas colunas, na
        ordem crescente dos rótulos) e as somas das linhas e das colunas.

    Raises:
        SimilitudeError: tamanhos diferentes ou menos vértices que ``minimo``.
    """
    rotulos_a = np.asarray(a)
    rotulos_b = np.asarray(b)
    if rotulos_a.shape != rotulos_b.shape:
        raise SimilitudeError("as duas partições precisam ter o mesmo tamanho")
    if rotulos_a.size < minimo:
        raise SimilitudeError(
            f"a comparação de partições precisa de pelo menos {minimo} vértices")
    _, codigo_a = np.unique(rotulos_a, return_inverse=True)
    _, codigo_b = np.unique(rotulos_b, return_inverse=True)
    contagem = np.zeros((codigo_a.max() + 1, codigo_b.max() + 1))
    np.add.at(contagem, (codigo_a, codigo_b), 1)
    return contagem, contagem.sum(axis=1), contagem.sum(axis=0)


def _arredondar(valor: float | None) -> float | None:
    """Arredonda para o json, com None no lugar de NaN e de None.

    Args:
        valor: número, NaN ou None.

    Returns:
        O número com ``DECIMAIS`` casas, ou None quando indefinido.
    """
    if valor is None or math.isnan(valor):
        return None
    return round(float(valor), DECIMAIS)


def _media(valores: Iterable[float | None]) -> float | None:
    """Média dos valores definidos.

    Args:
        valores: números, com None nos indefinidos.

    Returns:
        A média arredondada dos que não são None, ou None se nenhum for.
    """
    definidos = [v for v in valores if v is not None]
    return _arredondar(float(np.mean(definidos))) if definidos else None


def _minimo(valores: Iterable[float | None]) -> float | None:
    """Menor dos valores definidos.

    Args:
        valores: números, com None nos indefinidos.

    Returns:
        O menor dos que não são None, ou None se nenhum for.
    """
    definidos = [v for v in valores if v is not None]
    return min(definidos) if definidos else None
