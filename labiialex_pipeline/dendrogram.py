"""Dendrograma da CHD (árvore de divisões descendentes).

A CHD de Reinert é divisiva: a cada passo a maior classe é bipartida. Este módulo
desenha a árvore deitada: a raiz à esquerda, as classes terminais à direita e, no
eixo horizontal, a ordem da divisão. O qui-quadrado do corte fica dentro da
bifurcação. Ao lado de cada folha vêm a classe, na cor dela, o tamanho e as
principais formas características.
"""

from __future__ import annotations

import re
from pathlib import Path

from .figuras import (
    CORPO, CORPO_MENOR, LARGURA_DA_PAGINA, LINHA, TINTA, TINTA_SECUNDARIA, anotar,
    cor, cor_do_traco, escrever_numero, estilo, nova, plt, salvar)

#: Largura, em caracteres, em que a lista de formas da folha quebra de linha.
LEAF_FORM_WIDTH = 58
#: Linhas de formas em cada folha, no máximo.
LEAF_LINES = 2
#: Altura de cada folha e das margens, em polegadas.
LEAF_HEIGHT = 0.56
MARGINS_HEIGHT = 0.9
#: Parte da largura que fica com a árvore. O resto é das folhas.
TREE_SHARE = 0.36
#: Margem à esquerda da raiz e à direita da última divisão, em divisões.
ROOT_STUB = 0.35
LEAF_GAP = 0.7
NOTE = ("n: trechos (UCE) da classe e percentual dos trechos classificados. "
        "A posição da bifurcação mostra só a ordem das divisões. "
        "χ²: qui-quadrado da divisão, maior quando os dois lados usam palavras "
        "mais diferentes.")


def wrap_form(form: str, width: int = LEAF_FORM_WIDTH) -> str:
    """Quebra a forma longa em linhas, de preferência depois de um ``_``.

    Args:
        form: forma característica. A expressão composta tem ``_`` entre as
            palavras.
        width: maior linha, em caracteres.

    Returns:
        A forma, com quebra de linha onde passa da largura. Nenhum caractere
        sai, e a linha que termina em ``_`` continua na de baixo.
    """
    lines = [""]
    for part in re.findall(r"[^_]*_|[^_]+", form):
        if lines[-1] and len(lines[-1]) + len(part) > width:
            lines.append("")
        lines[-1] += part
        while len(lines[-1]) > width:
            lines[-1:] = [lines[-1][:width], lines[-1][width:]]
    return "\n".join(lines)


def leaf_words(terms, top_terms: int) -> str:
    """Formas de sinal ``+`` da folha, separadas por vírgula.

    Args:
        terms: formas características da classe, da mais à menos característica.
        top_terms: formas por folha, no máximo.

    Returns:
        O texto, em até ``LEAF_LINES`` linhas. A forma que não cabe fica fora, com
        as seguintes, e a primeira entra sempre.
    """
    lines: list[str] = []
    for term in [t for t in terms if t.sign == "+"][:top_terms]:
        if lines and len(f"{lines[-1]}, {term.form}") <= LEAF_FORM_WIDTH:
            lines[-1] += f", {term.form}"
            continue
        if lines and len(lines) >= LEAF_LINES:
            break
        if lines:
            lines[-1] += ","
        lines += wrap_form(term.form).split("\n")
    return "\n".join(lines)


def place_leaves(tree: list[dict]) -> dict[int, float]:
    """Altura de cada nó: as folhas em fila, sem cruzar ramos.

    Args:
        tree: nós da árvore, com a raiz na posição 0.

    Returns:
        A altura de cada nó. A folha de cima é a 0, e o nó de dentro fica no
        meio dos dois filhos.
    """
    heights: dict[int, float] = {}
    leaves = 0
    stack = [(0, False)]
    while stack:
        i, visited = stack.pop()
        children = tree[i]["children"]
        if children is None:
            heights[i] = float(leaves)
            leaves += 1
        elif visited:
            heights[i] = sum(heights[c] for c in children) / 2
        else:
            stack += [(i, True), (children[1], False), (children[0], False)]
    return heights


def render_dendrogram(result, path: str | Path, top_terms: int = 5) -> Path:
    """Desenha o dendrograma da árvore descendente em ``result.tree``.

    Args:
        result: resultado da CHD, com ``tree`` e ``characteristic_terms``.
        path: arquivo PNG.
        top_terms: formas por folha, no máximo.

    Returns:
        O caminho gravado.

    Raises:
        ValueError: árvore vazia ou sem divisões.
    """
    tree = result.tree
    if not tree or tree[0].get("children") is None:
        raise ValueError("Árvore da CHD vazia ou sem divisões para desenhar.")
    heights = place_leaves(tree)
    leaves = [i for i, node in enumerate(tree) if node["children"] is None]
    n_splits = len(tree) - len(leaves)
    leaf_x = n_splits + LEAF_GAP
    total = sum(tree[i].get("size", 0) for i in leaves) or 1
    path = Path(path)
    with estilo():
        fig, ax = nova(LARGURA_DA_PAGINA, len(leaves) * LEAF_HEIGHT + MARGINS_HEIGHT)
        left = 1 - ROOT_STUB
        ax.set_xlim(left, left + (leaf_x - left) / TREE_SHARE)
        ax.set_ylim(len(leaves) - 0.5, -0.5)
        for i, node in enumerate(tree):
            if node["children"] is not None:
                _draw_split(ax, tree, heights, i, leaf_x, len(leaves))
        for i in leaves:
            _draw_leaf(ax, result, tree[i], heights[i], leaf_x, total,
                       len(leaves), top_terms)
        _draw_axis(ax, n_splits)
        anotar(fig, NOTE)
        salvar(fig, path)
    return path


def _draw_split(ax, tree, heights, i: int, leaf_x: float, n_leaves: int) -> None:
    """Desenha uma bifurcação, com o qui-quadrado no vão entre os dois filhos."""
    x = tree[i]["order"]
    first, second = tree[i]["children"]
    style = {"color": TINTA_SECUNDARIA, "lw": 1.1, "solid_capstyle": "projecting"}
    ax.plot([x, x], [heights[first], heights[second]], **style)
    if i == 0:
        ax.plot([1 - ROOT_STUB, x], [heights[i]] * 2, **style)
    for child in (first, second):
        node = tree[child]
        if node["children"] is None:
            ax.plot([x, leaf_x], [heights[child]] * 2, lw=2.2,
                    color=cor_do_traco(cor(node["label"] - 1, n_leaves)),
                    solid_capstyle="butt")
        else:
            ax.plot([x, node["order"]], [heights[child]] * 2, **style)
    ax.annotate(f"χ² = {escrever_numero(tree[i]['chi2'], 0)}",
                (x, _gap(tree, heights, first, second)),
                xytext=(4, 0), textcoords="offset points", ha="left", va="center",
                fontsize=CORPO_MENOR, color=TINTA_SECUNDARIA)


def _gap(tree, heights, first: int, second: int) -> float:
    """Meio do vão entre os dois filhos, onde nenhum outro ramo passa."""
    while tree[first]["children"] is not None:
        first = tree[first]["children"][1]
    while tree[second]["children"] is not None:
        second = tree[second]["children"][0]
    return (heights[first] + heights[second]) / 2


def _draw_leaf(
    ax, result, node: dict, y: float, x: float, total: int, n_leaves: int,
    top_terms: int,
) -> None:
    """Escreve a classe, o tamanho e as formas ao lado da folha."""
    label, size = node["label"], node.get("size", 0)
    words = leaf_words(result.characteristic_terms.get(label, []), top_terms)
    place = {"textcoords": "offset points", "ha": "left"}
    name = ax.annotate(f"Classe {label}", (x, y), xytext=(6, 2), va="bottom",
                       fontweight="bold", fontsize=CORPO + 0.5,
                       color=cor_do_traco(cor(label - 1, n_leaves)), **place)
    ax.annotate(f"n = {size} ({escrever_numero(100 * size / total)}%)", (1, 0),
                xycoords=name, xytext=(6, 0), va="bottom", fontsize=CORPO_MENOR,
                color=TINTA_SECUNDARIA, **place)
    ax.annotate(words, (x, y), xytext=(6, 0), va="top", color=TINTA,
                linespacing=1.15, **place)


def _draw_axis(ax, n_splits: int) -> None:
    """Deixa no eixo só o número de cada divisão, embaixo da árvore."""
    ax.set_yticks([])
    ax.set_xticks(range(1, n_splits + 1))
    ax.tick_params(axis="x", color=LINHA)
    ax.set_xlabel("ordem da divisão", x=0, ha="left")
    ax.spines[["left", "bottom"]].set_visible(False)


__all__ = ["leaf_words", "place_leaves", "plt", "render_dendrogram", "wrap_form"]
