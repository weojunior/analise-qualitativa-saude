"""Centralidades das formas no grafo da similitude, como o igraph 2.3.1 (RN-23).

O cálculo é próprio, com numpy, para que a igualdade com o igraph do R rode
também sem o python-igraph. Cada medida segue a chamada do R registrada no
fixture ``tests/fixtures/similitude`` (``r/simi_centralidades_reference.R``):

* grau: número de arestas da forma (``degree``);
* força: soma dos pesos das arestas da forma (``strength``);
* intermediação sem peso, normalizada (``betweenness(weights = NA,
  normalized = TRUE)``): caminhos mínimos de Brandes, divididos pelo número de
  pares de outras formas, (n - 1)(n - 2) / 2, com n do grafo inteiro;
* proximidade sem peso, normalizada (``closeness(weights = NA, normalized =
  TRUE)``): r / soma das distâncias, sobre as r formas que a forma alcança.
  Num grafo desconexo, cada componente é medido como se fosse o grafo inteiro,
  e a forma isolada fica NaN;
* autovetor com peso (``eigen_centrality(weights = E(g)$weight)``, que no
  2.3.1 sempre escala): vetor do maior autovalor da matriz de adjacência
  ponderada, com o maior valor igual a 1. Quando dois ou mais componentes
  empatam no maior autovalor, o igraph devolve uma combinação que depende do
  vetor inicial sorteado pelo ARPACK (muda com a semente do R). Aqui a regra
  é determinista: cada componente empatado recebe o seu próprio vetor, com
  máximo 1, e os demais ficam com 0. Com a semente do fixture, o igraph dá o
  mesmo resultado até a quinta casa, e com outras sementes fica com um só
  componente.

Intermediação e proximidade ignoram o peso: no igraph o peso é comprimento, e
aqui é similaridade, então a escolha documentada é a topologia.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd

from labiialex_pipeline.errors import SimilitudeError

#: Colunas do simi_centralidades.csv, na ordem.
COLUNAS = ("forma", "grau", "forca", "intermediacao", "proximidade", "autovetor")
#: Arquivo das centralidades na pasta simi/.
ARQUIVO_CENTRALIDADES = "simi_centralidades.csv"
#: Casas decimais das medidas no CSV. Seis casas tiram o ruído de 1e-17 do
#: autovetor fora do componente principal sem esconder diferença real.
CASAS_DECIMAIS = 6
#: Abaixo de 3 formas a intermediação normalizada divide por zero, e o igraph
#: devolve NaN.
MINIMO_PARA_INTERMEDIACAO = 3
#: Tolerância relativa para dois componentes empatarem no maior autovalor. Os
#: pesos iguais dão autovalores iguais até o erro de arredondamento (1e-15).
EMPATE_AUTOVALOR_TOLERANCIA = 1e-9


@dataclass(frozen=True)
class Centralidades:
    """Medidas por forma, na ordem dos nós do grafo."""

    grau: np.ndarray
    forca: np.ndarray
    intermediacao: np.ndarray
    proximidade: np.ndarray
    autovetor: np.ndarray


def calcular_centralidades(
    n_nos: int, arestas: Sequence[tuple[int, int, float]],
) -> Centralidades:
    """Calcula as cinco medidas do grafo não dirigido.

    Args:
        n_nos: número de formas do grafo.
        arestas: arestas (i, j, peso), com i e j de 0 a ``n_nos - 1``.

    Returns:
        Grau, força, intermediação, proximidade e autovetor de cada forma.

    Raises:
        SimilitudeError: aresta com forma fora do grafo.
    """
    vizinhos = _vizinhos(n_nos, arestas)
    grau = np.array([len(lista) for lista in vizinhos], dtype=int)
    forca = np.zeros(n_nos, dtype=float)
    for i, j, peso in arestas:
        forca[i] += peso
        forca[j] += peso
    return Centralidades(
        grau=grau,
        forca=forca,
        intermediacao=_intermediacao(vizinhos),
        proximidade=_proximidade(vizinhos),
        autovetor=_autovetor(vizinhos, arestas),
    )


def tabela_centralidades(
    formas: Sequence[str], centralidades: Centralidades,
) -> pd.DataFrame:
    """Tabela do simi_centralidades.csv.

    Args:
        formas: forma de cada nó, na ordem das medidas.
        centralidades: medidas de ``calcular_centralidades``.

    Returns:
        Uma linha por forma, com as colunas de ``COLUNAS``, as medidas
        reais arredondadas a ``CASAS_DECIMAIS`` (sem -0,0) e NaN onde o
        igraph dá NaN.
    """
    return pd.DataFrame({
        "forma": list(formas),
        "grau": centralidades.grau,
        **{nome: _arredondar(getattr(centralidades, nome))
           for nome in COLUNAS[2:]},
    })


def _arredondar(valores: np.ndarray) -> np.ndarray:
    """Arredonda a ``CASAS_DECIMAIS``; o + 0.0 troca o -0.0 por 0.0."""
    return np.round(valores, CASAS_DECIMAIS) + 0.0


def _vizinhos(
    n_nos: int, arestas: Sequence[tuple[int, int, float]],
) -> list[list[int]]:
    """Lista de vizinhos de cada forma, em ordem crescente.

    Raises:
        SimilitudeError: aresta com forma fora de 0 a ``n_nos - 1``.
    """
    vizinhos: list[set[int]] = [set() for _ in range(n_nos)]
    for i, j, _ in arestas:
        if not (0 <= i < n_nos and 0 <= j < n_nos):
            raise SimilitudeError(
                f"aresta ({i}, {j}) com forma fora do grafo de {n_nos} formas")
        vizinhos[i].add(j)
        vizinhos[j].add(i)
    return [sorted(lista) for lista in vizinhos]


def _distancias(vizinhos: list[list[int]], origem: int) -> list[int]:
    """Distância em arestas da origem a cada forma, -1 na que não alcança."""
    distancia = [-1] * len(vizinhos)
    distancia[origem] = 0
    fila = deque([origem])
    while fila:
        v = fila.popleft()
        for w in vizinhos[v]:
            if distancia[w] < 0:
                distancia[w] = distancia[v] + 1
                fila.append(w)
    return distancia


def _proximidade(vizinhos: list[list[int]]) -> np.ndarray:
    """r / soma das distâncias sobre as formas alcançadas; NaN no isolado."""
    resultado = np.full(len(vizinhos), np.nan)
    for origem in range(len(vizinhos)):
        alcancadas = [d for d in _distancias(vizinhos, origem) if d > 0]
        if alcancadas:
            resultado[origem] = len(alcancadas) / sum(alcancadas)
    return resultado


def _intermediacao(vizinhos: list[list[int]]) -> np.ndarray:
    """Intermediação sem peso de Brandes, normalizada como o igraph.

    Cada par não ordenado é percorrido nos dois sentidos, então a soma bruta
    vale o dobro, e a divisão por (n - 1)(n - 2) já dá a normalização por
    (n - 1)(n - 2) / 2 pares.
    """
    n = len(vizinhos)
    if n < MINIMO_PARA_INTERMEDIACAO:
        return np.full(n, np.nan)
    soma = np.zeros(n)
    for origem in range(n):
        ordem, predecessores, caminhos = _caminhos_minimos(vizinhos, origem)
        dependencia = np.zeros(n)
        for w in reversed(ordem):
            for v in predecessores[w]:
                dependencia[v] += caminhos[v] / caminhos[w] * (1 + dependencia[w])
            if w != origem:
                soma[w] += dependencia[w]
    return soma / ((n - 1) * (n - 2))


def _caminhos_minimos(
    vizinhos: list[list[int]], origem: int,
) -> tuple[list[int], list[list[int]], np.ndarray]:
    """Busca em largura de Brandes a partir da origem.

    Returns:
        As formas na ordem da visita, os predecessores de cada forma nos
        caminhos mínimos e o número de caminhos mínimos até cada forma.
    """
    n = len(vizinhos)
    distancia = [-1] * n
    distancia[origem] = 0
    caminhos = np.zeros(n)
    caminhos[origem] = 1.0
    predecessores: list[list[int]] = [[] for _ in range(n)]
    ordem: list[int] = []
    fila = deque([origem])
    while fila:
        v = fila.popleft()
        ordem.append(v)
        for w in vizinhos[v]:
            if distancia[w] < 0:
                distancia[w] = distancia[v] + 1
                fila.append(w)
            if distancia[w] == distancia[v] + 1:
                caminhos[w] += caminhos[v]
                predecessores[w].append(v)
    return ordem, predecessores, caminhos


def _autovetor(
    vizinhos: list[list[int]], arestas: Sequence[tuple[int, int, float]],
) -> np.ndarray:
    """Vetor do maior autovalor da adjacência ponderada, com máximo 1.

    Calcula o maior autovalor de cada componente. Os componentes que chegam ao
    maior do grafo (com ``EMPATE_AUTOVALOR_TOLERANCIA``) recebem o próprio
    vetor, com máximo 1, e os demais ficam com 0, onde o igraph dá ruído de
    1e-17. Sem empate é o vetor do igraph. No empate é a regra determinista do
    módulo. Sem arestas, o igraph devolve 1 em todas as formas, e aqui também.
    """
    n_nos = len(vizinhos)
    if not arestas:
        return np.ones(n_nos)
    adjacencia = np.zeros((n_nos, n_nos))
    for i, j, peso in arestas:
        adjacencia[i, j] += peso
        adjacencia[j, i] += peso
    componentes = _componentes(vizinhos)
    maiores = [np.linalg.eigvalsh(adjacencia[np.ix_(c, c)])[-1]
               for c in componentes]
    limite = max(maiores) * (1 - EMPATE_AUTOVALOR_TOLERANCIA)
    resultado = np.zeros(n_nos)
    for componente, maior in zip(componentes, maiores):
        if maior >= limite:
            resultado[componente] = _vetor_principal(
                adjacencia[np.ix_(componente, componente)])
    return resultado


def _componentes(vizinhos: list[list[int]]) -> list[list[int]]:
    """Componentes conexos, cada um com as formas em ordem crescente."""
    componentes: list[list[int]] = []
    visto = [False] * len(vizinhos)
    for origem in range(len(vizinhos)):
        if visto[origem]:
            continue
        componente = [v for v, d in enumerate(_distancias(vizinhos, origem))
                      if d >= 0]
        for v in componente:
            visto[v] = True
        componentes.append(componente)
    return componentes


def _vetor_principal(adjacencia: np.ndarray) -> np.ndarray:
    """Vetor do maior autovalor de um componente conexo, com máximo 1.

    No componente conexo de pesos positivos o maior autovalor é simples e o
    vetor tem um sinal só (Perron e Frobenius). O valor absoluto tira o sinal
    e o ruído negativo de 1e-17.
    """
    _, vetores = np.linalg.eigh(adjacencia)
    vetor = np.abs(vetores[:, -1])
    return vetor / vetor.max()
