"""Tabelas da CHD que antes só existiam na figura ou na média.

- ``divisoes.csv``: as divisões do dendrograma, na ordem em que aconteceram, com
  as classes de cada lado.
- ``estabilidade_pares.csv``: das vezes em que dois trechos entraram juntos na
  subamostra, em quantas caíram na mesma classe, por par de classes.

As duas saem do que a rodada já calculou, e nenhum número muda por causa delas.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

NOME_DIVISOES = "divisoes.csv"
NOME_PARES = "estabilidade_pares.csv"
COLUNAS_DAS_DIVISOES = ("ordem", "qui2", "lado_a", "lado_b", "n_a", "n_b")
COLUNAS_DOS_PARES = ("classe_a", "classe_b", "proporcao")
#: Casas decimais do qui-quadrado e da proporção, como no ``comparison.json``.
CASAS = 4


class Divisao(NamedTuple):
    """Uma divisão da árvore descendente.

    Attributes:
        ordem: ordem da divisão, a partir de 1.
        qui2: qui-quadrado que ela separou.
        lado_a: classes finais do primeiro lado, em ordem.
        lado_b: classes finais do outro lado, em ordem.
        n_a: trechos do primeiro lado.
        n_b: trechos do outro lado.
    """

    ordem: int
    qui2: float
    lado_a: tuple[int, ...]
    lado_b: tuple[int, ...]
    n_a: int
    n_b: int


def _classes_abaixo(arvore: Sequence[Mapping[str, Any]], no: int) -> tuple[int, ...]:
    """Classes finais das folhas abaixo de um nó."""
    filhos = arvore[no]["children"]
    if filhos is None:
        return (arvore[no]["label"],)
    return tuple(sorted(c for filho in filhos for c in _classes_abaixo(arvore, filho)))


def listar_divisoes(arvore: Sequence[Mapping[str, Any]]) -> list[Divisao]:
    """Lista as divisões de ``ChdResult.tree`` na ordem em que aconteceram.

    Args:
        arvore: nós da árvore, com a raiz no índice 0.

    Returns:
        Uma divisão por nó interno, ou nenhuma quando o corpus não se dividiu.
    """
    divisoes = [
        Divisao(no["order"], round(float(no["chi2"]), CASAS),
                _classes_abaixo(arvore, a), _classes_abaixo(arvore, b),
                int(arvore[a]["size"]), int(arvore[b]["size"]))
        for no in arvore if no["children"] is not None
        for a, b in [no["children"]]]
    return sorted(divisoes)


def _gravar(
    caminho: Path, colunas: Sequence[str], linhas: Iterable[Sequence[Any]],
) -> None:
    with open(caminho, "w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";", lineterminator="\n")
        escritor.writerow(colunas)
        escritor.writerows(linhas)


def gravar_divisoes(arvore: Sequence[Mapping[str, Any]], caminho: Path) -> None:
    """Grava as divisões, com as classes de cada lado separadas por espaço."""
    _gravar(caminho, COLUNAS_DAS_DIVISOES, (
        (d.ordem, d.qui2, " ".join(map(str, d.lado_a)), " ".join(map(str, d.lado_b)),
         d.n_a, d.n_b) for d in listar_divisoes(arvore)))


def gravar_pares(
    pares: Mapping[tuple[int, int], float | None], caminho: Path,
) -> None:
    """Grava a estabilidade por par de classes, com a diagonal.

    Args:
        pares: proporção por par, com a menor classe primeiro. None quando
            nenhum par de trechos entrou junto numa subamostra, e a célula sai
            vazia.
        caminho: arquivo a gravar.
    """
    _gravar(caminho, COLUNAS_DOS_PARES, (
        (a, b, "" if valor is None else round(valor, CASAS))
        for (a, b), valor in sorted(pares.items())))
