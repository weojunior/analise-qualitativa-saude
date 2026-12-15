"""Análises complementares: nuvem de palavras, n-gramas, árvore de palavras,
heatmap e extração de termos (YAKE).

Operam sobre o corpus já importado (UCIs/UCEs) e/ou a matriz preparada.
"""

from __future__ import annotations

import unicodedata
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

from .corpus import Uce, text_tokens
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
#: Direções aceitas pela árvore de palavras.
WORD_TREE_DIRECTIONS: tuple[str, ...] = ("right", "left")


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
        ValueError: se a direção não é ``right`` nem ``left``.
    """
    if direction not in WORD_TREE_DIRECTIONS:
        raise ValueError(
            f"direção desconhecida {direction!r}; use uma de {WORD_TREE_DIRECTIONS}"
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


def render_word_tree(node: WordTreeNode, indent: int = 0) -> list[str]:
    """Serializa a árvore em linhas de texto indentadas."""
    lines = []
    prefix = "  " * indent
    label = f"{node.word} ({node.count})" if indent else f"[{node.word}] ({node.count})"
    lines.append(prefix + label)
    for child in sorted(node.children.values(), key=lambda c: c.count, reverse=True):
        lines.extend(render_word_tree(child, indent + 1))
    return lines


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
