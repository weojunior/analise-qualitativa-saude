"""Coocorrência por janela deslizante dentro da UCE, para a similitude (RN-22).

O IRaMuTeQ 0.8a7 não tem rede por janela na similitude: a coocorrência é a
co-presença na UCE. Esta definição é própria do projeto. Com ``--janela N``,
duas formas selecionadas coocorrem quando aparecem a até N posições uma da
outra dentro da mesma UCE. A sequência é a das formas ativas da UCE, na ordem
do texto, a mesma que a preparação usa para montar a matriz. Forma ativa fora
da seleção (abaixo do ``min_freq`` ou fora do ``--top``) ocupa a sua posição e
não forma par, e por isso a distância entre duas formas não muda com o
``--top``. Cada par de ocorrências conta 1, nos dois sentidos, a forma consigo
mesma fica fora e a janela não atravessa UCE.

A matriz é de contagem, e só a coocorrência a recebe como peso. Os demais
índices pedem a tabela 2x2 por UCE, que a janela não tem.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

import numpy as np

from labiialex_pipeline.errors import SimilitudeError

#: Único índice que aceita a janela: a contagem vira o peso da aresta.
INDICE_DA_JANELA = "cooccurrence"
#: Menor janela aceita: a forma vizinha.
JANELA_MINIMA = 1


def descrever_janela(janela: int) -> str:
    """Texto da janela para o console e o relatório.

    Args:
        janela: número de posições da janela.

    Returns:
        "janela de 1 posição" ou "janela de N posições".
    """
    return f"janela de {janela} {'posição' if janela == 1 else 'posições'}"


def validar_janela(janela: int | None, indice: str) -> None:
    """Confere a janela e o índice pedido junto com ela.

    Args:
        janela: número de posições da janela; None quando desligada.
        indice: nome Python do índice de associação.

    Raises:
        SimilitudeError: janela menor que ``JANELA_MINIMA`` ou índice diferente
            de ``INDICE_DA_JANELA`` com a janela ligada.
    """
    if janela is None:
        return
    if janela < JANELA_MINIMA:
        raise SimilitudeError(
            f"janela {janela} inválida; use um inteiro a partir de "
            f"{JANELA_MINIMA}")
    validar_indice_da_janela(indice)


def validar_indice_da_janela(indice: str) -> None:
    """Confere que o índice aceita a contagem por janela como peso.

    Args:
        indice: nome Python do índice de associação.

    Raises:
        SimilitudeError: índice diferente de ``INDICE_DA_JANELA``.
    """
    if indice != INDICE_DA_JANELA:
        raise SimilitudeError(
            f"--janela só aceita --index {INDICE_DA_JANELA}; o índice "
            f"{indice!r} pede a tabela 2x2 por UCE, que a janela não tem")


def matriz_janela(
    sequencias: Iterable[Sequence[str]], formas: Sequence[str], janela: int,
) -> np.ndarray:
    """Matriz de contagem por janela, forma x forma.

    Args:
        sequencias: formas ativas de cada UCE, na ordem do texto, uma
            sequência por UCE.
        formas: formas selecionadas, na ordem das linhas e colunas.
        janela: distância máxima, em posições, entre as duas ocorrências.

    Returns:
        Matriz simétrica de contagens (float), com diagonal 0.

    Raises:
        SimilitudeError: janela menor que ``JANELA_MINIMA``.
    """
    validar_janela(janela, INDICE_DA_JANELA)
    posicao = {forma: k for k, forma in enumerate(formas)}
    matriz = np.zeros((len(formas), len(formas)), dtype=float)
    for sequencia in sequencias:
        colunas = [posicao.get(forma) for forma in sequencia]
        for i, a in enumerate(colunas):
            if a is None:
                continue
            for b in colunas[i + 1: i + 1 + janela]:
                if b is None or b == a:
                    continue
                matriz[a, b] += 1
                matriz[b, a] += 1
    return matriz
