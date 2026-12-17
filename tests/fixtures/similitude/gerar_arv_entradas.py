"""Gera as matrizes de entrada do fixture da árvore máxima (``arv_*_matriz.csv``).

As matrizes são sintéticas, com formas fictícias ``f00`` em diante, e saem de
``numpy.random.default_rng(SEMENTE)``, sorteadas na ordem dos casos de
``arv_casos.csv``. A coocorrência e o Jaccard das matrizes aleatórias vêm do
``labiialex_pipeline`` (``association_matrix``). Os dois casos de
arredondamento são sorteados até que a árvore com a chave trocada (``1 / w``
ou ``1 - w``) difira da árvore com a chave crua, pelo Prim do pipeline
(``_prim_like_igraph``). A semente reproduz os arquivos byte a byte.

Uso, a partir da raiz do repositório:
    python3 tests/fixtures/similitude/gerar_arv_entradas.py [pasta]

Sem argumento, grava em ``tests/fixtures/similitude``. Depois, a árvore do R
sai de ``r/simi_arvore_reference.R``.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from labiialex_pipeline import similitude  # noqa: E402

#: Semente que gerou os arquivos versionados.
SEMENTE = 20261215
#: Pasta padrão da saída.
PASTA_PADRAO = Path(__file__).resolve().parent
#: Número de matrizes aleatórias de cada índice.
N_ALEATORIAS = 30
#: Faixas das DTMs aleatórias: UCEs, formas e probabilidade de presença.
UCES_ALEATORIAS = (15, 41)
FORMAS_ALEATORIAS = (8, 17)
PRESENCA_ALEATORIA = (0.1, 0.35)
#: DTM do caso jacc_empates: 12 UCEs, 12 formas, presença 0,35.
TAMANHO_EMPATES = 12
PRESENCA_EMPATES = 0.35
#: Formas dos casos de arredondamento.
FORMAS_ARREDONDAMENTO = 6
#: Blocos do caso floresta (a forma 4 fica isolada) e o divisor do Jaccard.
FORMAS_FLORESTA = 10
BLOCOS_FLORESTA = ([0, 2, 5, 7], [1, 3, 6, 8, 9])
DIVISOR_JACCARD_FLORESTA = 4


def _simetrica(n: int, valores: list[float], rng: np.random.Generator) -> np.ndarray:
    """Matriz simétrica com cada par sorteado entre ``valores``.

    Args:
        n: número de formas.
        valores: valores possíveis de cada par.
        rng: gerador do numpy.

    Returns:
        Matriz n x n simétrica com diagonal 0.
    """
    m = np.zeros((n, n))
    for alta in range(1, n):
        for baixa in range(alta):
            m[alta, baixa] = m[baixa, alta] = rng.choice(valores)
    return m


def _arvore_com_chave(
    m: np.ndarray, chave: Callable[[np.ndarray], np.ndarray],
) -> list[int]:
    """Arestas da árvore do Prim do pipeline com uma chave qualquer.

    Args:
        m: matriz forma x forma.
        chave: função do peso para a chave (menor entra antes).

    Returns:
        Índices das arestas escolhidas, em ordem crescente.
    """
    alta, baixa = np.nonzero(np.tril(m, k=-1) > 0)
    chaves = chave(m[alta, baixa])
    return sorted(similitude._prim_like_igraph(len(m), baixa, alta, chaves))


def _sortear_arredondamento(
    valores: list[float], trocada: Callable[[np.ndarray], np.ndarray],
    rng: np.random.Generator,
) -> np.ndarray:
    """Sorteia até que a chave trocada dê outra árvore que a chave crua.

    Args:
        valores: valores possíveis de cada par.
        trocada: chave do oficial (``1 / w`` ou ``1 - w``).
        rng: gerador do numpy.

    Returns:
        A primeira matriz sorteada em que as duas árvores diferem.
    """
    while True:
        m = _simetrica(FORMAS_ARREDONDAMENTO, valores, rng)
        if _arvore_com_chave(m, trocada) != _arvore_com_chave(m, lambda w: -w):
            return m


def _x_com_mesmo_inverso() -> float:
    """Menor ``double`` a partir de 3 cujo seguinte tem o mesmo ``1 / x``."""
    x = 3.0
    while 1 / x != 1 / math.nextafter(x, 4):
        x = math.nextafter(x, 4)
    return x


def gerar_casos(semente: int = SEMENTE) -> list[tuple[str, str, np.ndarray]]:
    """Sorteia os 66 casos do fixture.

    Args:
        semente: semente do gerador do numpy.

    Returns:
        Lista de (caso, método do script R, matriz).
    """
    rng = np.random.default_rng(semente)
    casos: list[tuple[str, str, np.ndarray]] = []
    casos.append(("cooc_empates", "cooc",
                  _simetrica(TAMANHO_EMPATES, [1.0, 2.0, 3.0], rng)))
    dtm = (rng.random((TAMANHO_EMPATES, TAMANHO_EMPATES))
           < PRESENCA_EMPATES).astype(float)
    cooc, freq = similitude.cooccurrence_matrix(dtm)
    casos.append(("jacc_empates", "outro", similitude.association_matrix(
        cooc, freq, dtm.shape[0], "jaccard")))
    casos.append(("jacc_arredondamento", "outro", _sortear_arredondamento(
        [0.3, 0.1 + 0.2, 0.15, math.nextafter(0.15, 1), 0.5],
        lambda w: 1.0 - w, rng)))
    x = _x_com_mesmo_inverso()
    casos.append(("cooc_arredondamento", "cooc", _sortear_arredondamento(
        [x, math.nextafter(x, 4), 2.0], lambda w: 1.0 / w, rng)))
    floresta = np.zeros((FORMAS_FLORESTA, FORMAS_FLORESTA))
    for bloco in BLOCOS_FLORESTA:
        for a in bloco:
            for c in bloco:
                if a < c:
                    floresta[a, c] = floresta[c, a] = rng.choice([1.0, 2.0])
    casos.append(("cooc_floresta", "cooc", floresta))
    casos.append(("jacc_floresta", "outro", np.where(
        floresta > 0, floresta / DIVISOR_JACCARD_FLORESTA, 0.0)))
    for k in range(N_ALEATORIAS):
        n_uce = int(rng.integers(*UCES_ALEATORIAS))
        n_formas = int(rng.integers(*FORMAS_ALEATORIAS))
        presenca = float(rng.uniform(*PRESENCA_ALEATORIA))
        dtm = (rng.random((n_uce, n_formas)) < presenca).astype(float)
        cooc, freq = similitude.cooccurrence_matrix(dtm)
        casos.append((f"cooc_aleat{k:02d}", "cooc", similitude.association_matrix(
            cooc, freq, n_uce, "cooccurrence")))
        casos.append((f"jacc_aleat{k:02d}", "outro", similitude.association_matrix(
            cooc, freq, n_uce, "jaccard")))
    return casos


def _formatar(valor: float) -> str:
    """Número com 17 algarismos, como o ``sprintf("%.17g")`` do R."""
    return f"{float(valor) + 0.0:.17g}"


def gravar(pasta: Path, casos: list[tuple[str, str, np.ndarray]]) -> None:
    """Grava ``arv_casos.csv`` e uma ``arv_<caso>_matriz.csv`` por caso.

    Args:
        pasta: pasta de saída.
        casos: lista de (caso, método, matriz).
    """
    for nome, _, m in casos:
        formas = [f"f{k:02d}" for k in range(len(m))]
        linhas = ["forma;" + ";".join(formas)]
        linhas += [formas[i] + ";" + ";".join(_formatar(v) for v in m[i])
                   for i in range(len(m))]
        (pasta / f"arv_{nome}_matriz.csv").write_text(
            "\n".join(linhas) + "\n", encoding="utf-8")
    (pasta / "arv_casos.csv").write_text(
        "caso;metodo\n" + "".join(f"{n};{mt}\n" for n, mt, _ in casos),
        encoding="utf-8")


if __name__ == "__main__":
    destino = Path(sys.argv[1]) if len(sys.argv) > 1 else PASTA_PADRAO
    gravar(destino, gerar_casos())
