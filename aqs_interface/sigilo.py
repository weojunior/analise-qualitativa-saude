"""Tira do registro da tarefa as linhas que repetem uma fala do corpus.

O registro fica na pasta do estudo e costuma ser copiado para pedir ajuda. O
texto da tela sai das tabelas, então o registro só precisa de contagens e
avisos. A saída de alguns scripts mostra trechos, como a do KWIC.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Callable, Iterator
from pathlib import Path

TEXTOS = "uce_texts.csv"
COLUNA_DO_TEXTO = 1
#: Quantas palavras seguidas, iguais às de um documento, contam como fala.
PALAVRAS_SEGUIDAS = 4
LINHA_RETIRADA = "[linha com fala do corpus, que não fica no registro]"
_PALAVRA = re.compile(r"\w+")


def montar_filtro(saida: Path) -> Callable[[str], str]:
    """Monta o filtro das linhas a partir dos trechos da preparação.

    Args:
        saida: pasta de saída da rodada.

    Returns:
        Função que devolve a linha, ou o aviso de que ela saiu. Sem o arquivo
        dos trechos, nenhuma linha sai.
    """
    falas = _ler_sequencias(saida / TEXTOS)

    def filtrar(linha: str) -> str:
        if falas.isdisjoint(_separar(linha)):
            return linha
        recuo = linha[:len(linha) - len(linha.lstrip())]
        return f"{recuo}{LINHA_RETIRADA}\n"

    return filtrar


def _separar(texto: str) -> Iterator[tuple[str, ...]]:
    """Sequências de palavras seguidas de um texto."""
    palavras = _PALAVRA.findall(texto.casefold())
    return zip(*(palavras[i:] for i in range(PALAVRAS_SEGUIDAS)))


def _ler_sequencias(caminho: Path) -> set[tuple[str, ...]]:
    """Sequências de palavras de todos os trechos, vazio sem o arquivo."""
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            return {sequencia for linha in csv.reader(arquivo, delimiter=";")
                    if len(linha) > COLUNA_DO_TEXTO
                    for sequencia in _separar(linha[COLUNA_DO_TEXTO])}
    except (OSError, ValueError, csv.Error):
        return set()
