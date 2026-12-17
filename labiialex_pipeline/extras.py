"""Análises complementares: nuvem de palavras, n-gramas, árvore de palavras,
heatmap e extração de termos (YAKE).

Operam sobre o corpus já importado (UCIs/UCEs) e/ou a matriz preparada.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .corpus import Uce, Uci, text_tokens
from .lexique import Lexique
from .preprocess import Preprocessor


# --------------------------------------------------------------- n-gramas
def ngram_counts(uces: list[Uce], n: int = 2) -> Counter:
    """Conta n-gramas de formas ATIVAS (na ordem do texto), por UCE.

    Args:
        uces: UCEs com os lemas ativos na ordem do texto.
        n: Tamanho do n-grama, a partir de 1.

    Returns:
        Contagem de cada n-grama (tupla de lemas).

    Raises:
        ValueError: se ``n`` é menor que 1.
    """
    if n < 1:
        raise ValueError(f"n deve ser maior ou igual a 1: {n}")
    counter: Counter = Counter()
    for uce in uces:
        seq = uce.active_lemmas
        for i in range(len(seq) - n + 1):
            counter[tuple(seq[i: i + n])] += 1
    return counter


# ------------------------------------------------------------- árvore de palavras
#: Direções de uma árvore só, as que o ``word_tree`` calcula.
WORD_TREE_SIDES: tuple[str, ...] = ("right", "left")
#: Direção que monta as duas árvores da mesma consulta (``word_tree_both``).
WORD_TREE_BOTH: str = "both"
#: Direções aceitas pela árvore de palavras na linha de comando.
WORD_TREE_DIRECTIONS: tuple[str, ...] = WORD_TREE_SIDES + (WORD_TREE_BOTH,)
#: Lado de cada árvore do ``both`` e a direção dela, na ordem do TXT e do CSV.
WORD_TREE_BOTH_SIDES: tuple[tuple[str, str], ...] = (
    ("esquerda", "left"), ("direita", "right"),
)
#: Cabeçalho de cada lado no TXT do ``both``.
WORD_TREE_BOTH_HEADERS: dict[str, str] = {
    "esquerda": "== esquerda: o que precede a consulta, do mais perto ao mais longe ==",
    "direita": "== direita: o que segue a consulta, do mais perto ao mais longe ==",
}
#: Forma normal da consulta na raiz das árvores do ``both``.
WORD_TREE_QUERY_FORM: str = "NFC"


@dataclass
class WordTreeNode:
    word: str
    count: int
    children: dict = field(default_factory=dict)


def word_tree(
    ucis, processor: "Preprocessor | Lexique", query: str,
    direction: str = "right", depth: int = 2
) -> WordTreeNode:
    """Árvore de palavras: o que segue (right) ou precede (left) a palavra-chave.

    O texto e a consulta passam pelas expressões do estudo, como na matriz
    (``corpus.text_tokens`` e ``Preprocessor.query_form``), e a expressão é um
    token só na árvore.

    Args:
        ucis: Documentos do corpus.
        processor: Léxico ou pré-processador que dá o lema de cada token.
        query: Palavra-chave ou expressão (com espaço ou sublinhado), casada
            pelo lema.
        direction: ``right`` (o que segue) ou ``left`` (o que precede).
        depth: Quantos tokens a árvore desce a partir da palavra-chave.

    Returns:
        A raiz da árvore, com a contagem de cada ramo.

    Raises:
        ValueError: se a direção não é ``right`` nem ``left`` (o ``both`` é do
            ``word_tree_both``).
    """
    if direction not in WORD_TREE_SIDES:
        raise ValueError(
            f"direção desconhecida {direction!r}; use uma de {WORD_TREE_SIDES} "
            f"(o {WORD_TREE_BOTH!r} é do word_tree_both)"
        )
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    target = pre.lemma(pre.query_form(query))
    root = WordTreeNode(word=query, count=0)
    step = 1 if direction == "right" else -1
    for uci in ucis:
        tokens = text_tokens(uci.text, pre)
        lemmas = [pre.lemma(t) for t in tokens]
        for pos, lemma in enumerate(lemmas):
            if lemma != target:
                continue
            root.count += 1
            node = root
            for d in range(1, depth + 1):
                idx = pos + step * d
                if idx < 0 or idx >= len(tokens):
                    break
                w = tokens[idx]
                if w not in node.children:
                    node.children[w] = WordTreeNode(word=w, count=0)
                node.children[w].count += 1
                node = node.children[w]
    return root


def _children_in_order(node: WordTreeNode) -> list[WordTreeNode]:
    """Filhos do nó na ordem do TXT e do CSV.

    Args:
        node: Nó da árvore.

    Returns:
        Os filhos em contagem decrescente. No empate, vale a ordem de
        inserção, a da primeira ocorrência do ramo no corpus (ordem estável
        do ``sorted``).
    """
    return sorted(node.children.values(), key=lambda c: c.count, reverse=True)


def render_word_tree(node: WordTreeNode, indent: int = 0) -> list[str]:
    """Serializa a árvore em linhas de texto indentadas."""
    lines = []
    prefix = "  " * indent
    label = f"{node.word} ({node.count})" if indent else f"[{node.word}] ({node.count})"
    lines.append(prefix + label)
    for child in _children_in_order(node):
        lines.extend(render_word_tree(child, indent + 1))
    return lines


def word_tree_query_form(processor: "Preprocessor | Lexique", query: str) -> str:
    """Forma de busca da consulta, a raiz do caminho no CSV do ``both``.

    Args:
        processor: Léxico ou pré-processador com as expressões do estudo.
        query: Consulta como veio da linha de comando.

    Returns:
        A consulta em NFKC (cuja saída está em NFC) e em minúsculas, com a
        expressão fundida (``plano de saúde`` vira ``plano_de_saúde``), como
        o ``word_tree`` a compara com os tokens.
    """
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    return pre.query_form(unicodedata.normalize(WORD_TREE_QUERY_FORM, query))


def word_tree_both(
    ucis: list[Uci], processor: "Preprocessor | Lexique", query: str,
    depth: int = 2,
) -> dict[str, WordTreeNode]:
    """As árvores da esquerda e da direita da mesma consulta.

    Cada uma sai do ``word_tree`` sem mudança no cálculo, com a consulta em
    NFC na raiz.

    Args:
        ucis: Documentos do corpus.
        processor: Léxico ou pré-processador que dá o lema de cada token.
        query: Palavra-chave ou expressão, como no ``word_tree``.
        depth: Quantos tokens cada árvore desce a partir da palavra-chave.

    Returns:
        A raiz de cada lado, com as chaves ``esquerda`` e ``direita``, nessa
        ordem.
    """
    consulta = unicodedata.normalize(WORD_TREE_QUERY_FORM, query)
    return {
        lado: word_tree(ucis, processor, consulta, direction=direcao, depth=depth)
        for lado, direcao in WORD_TREE_BOTH_SIDES
    }


def render_word_tree_both(trees: dict[str, WordTreeNode]) -> list[str]:
    """Linhas do TXT do ``both``: cada lado com o cabeçalho e a árvore.

    Args:
        trees: Saída do ``word_tree_both``.

    Returns:
        O cabeçalho e as linhas do ``render_word_tree`` da esquerda, uma linha
        vazia e o mesmo da direita.
    """
    lines: list[str] = []
    for lado, _direcao in WORD_TREE_BOTH_SIDES:
        if lines:
            lines.append("")
        lines.append(WORD_TREE_BOTH_HEADERS[lado])
        lines.extend(render_word_tree(trees[lado]))
    return lines


def _edges_below(
    node: WordTreeNode, path: list[str],
) -> list[tuple[int, str, str, int]]:
    """Arestas abaixo do nó, em pré-ordem, na ordem do ``render_word_tree``.

    Args:
        node: Nó de onde as arestas descem.
        path: Caminho da raiz até o nó, a raiz primeiro.

    Returns:
        Uma tupla ``(profundidade, pai, filho, contagem)`` por aresta, com o
        pai unido por espaço.
    """
    edges: list[tuple[int, str, str, int]] = []
    for child in _children_in_order(node):
        edges.append((len(path), " ".join(path), child.word, child.count))
        edges.extend(_edges_below(child, [*path, child.word]))
    return edges


def word_tree_both_edges(
    trees: dict[str, WordTreeNode], root: str,
) -> list[tuple[str, int, str, str, int]]:
    """Arestas das duas árvores, na ordem das linhas do TXT.

    Args:
        trees: Saída do ``word_tree_both``.
        root: Primeiro elemento do caminho, a forma de busca da consulta
            (``word_tree_query_form``).

    Returns:
        Uma tupla ``(lado, profundidade, pai, filho, contagem)`` por ramo,
        primeiro os da esquerda. O pai é o caminho de ``root`` até o nó de
        cima, unido por espaço. Nenhum elemento do caminho tem espaço, porque
        a consulta que acha ramo e os tokens usam sublinhado na expressão.
    """
    return [
        (lado, *edge)
        for lado, _direcao in WORD_TREE_BOTH_SIDES
        for edge in _edges_below(trees[lado], [root])
    ]


# ----------------------------------------------------------------- heatmap
#: Forma normal da comparação alfabética das formas do heatmap.
HEATMAP_SORT_FORM: str = "NFC"


def _chave_alfabetica(form: str) -> str:
    """Chave de ordem alfabética de uma forma: a ``str`` em NFC."""
    return unicodedata.normalize(HEATMAP_SORT_FORM, form)


def form_class_proportions(
    dtm: np.ndarray, assignments: np.ndarray, forms: list[str],
    n_classes: int, top: int = 30
) -> tuple[np.ndarray, list[str], list[str]]:
    """Proporção de UCEs de cada classe que contêm cada forma (top formas).

    As ``top`` formas presentes em mais UCEs entram no heatmap. No empate da
    frequência, decide a forma em ordem alfabética (comparação de ``str`` em
    NFC), e não a posição da coluna. As linhas saem em ordem alfabética, pela
    mesma comparação.

    Args:
        dtm: Matriz UCE x formas.
        assignments: Classe de cada UCE, de 1 a ``n_classes``.
        forms: Forma de cada coluna da matriz.
        n_classes: Número de classes.
        top: Quantas formas entram no heatmap.

    Returns:
        A matriz forma x classe com a proporção de UCEs da classe que contêm
        a forma, as formas das linhas e os rótulos das colunas.
    """
    present = (dtm > 0).astype(float)
    freq = present.sum(axis=0)
    ordem = sorted(range(len(forms)),
                   key=lambda i: (-freq[i], _chave_alfabetica(forms[i])))
    escolhidas = sorted(ordem[:top], key=lambda i: _chave_alfabetica(forms[i]))
    top_idx = np.array(escolhidas, dtype=int)
    rows = [forms[i] for i in top_idx]
    cols = [f"classe{c}" for c in range(1, n_classes + 1)]
    mat = np.zeros((len(rows), n_classes))
    for c in range(1, n_classes + 1):
        mask = assignments == c
        denom = max(int(mask.sum()), 1)
        mat[:, c - 1] = present[mask][:, top_idx].sum(axis=0) / denom
    return mat, rows, cols


# ------------------------------------------------------------------- YAKE
def yake_keyphrases(
    text: str, lang: str = "pt", n: int = 3, top: int = 20,
    stopwords: set[str] | None = None,
) -> list[tuple[str, float]]:
    """Extrai palavras-chave/expressões com YAKE (menor score = mais relevante).

    ``stopwords`` (as palavras vazias do domínio) são unidas ao stopword interno
    do YAKE, para que a extração respeite a mesma limpeza das demais análises.
    """
    import yake

    extractor = yake.KeywordExtractor(lan=lang, n=n, top=top, dedupLim=0.9)
    if stopwords:
        extractor.stopword_set = extractor.stopword_set | {w.lower() for w in stopwords}
    return extractor.extract_keywords(text)
