"""Concordâncias KWIC (keyword in context) com casamento consistente.

Corrige a divergência do original (concordancer.py sem dobra de acentos vs
kwic_engine.py com dobra): aqui o casamento é por LEMA por padrão, sensível a
acento (preserva pares mínimos do pt-BR), com modos alternativos explícitos.

O texto e a consulta passam pelas expressões do estudo (usuário e léxico), como
na matriz: "plano de saúde" e "plano_de_saúde" acham a expressão, e "plano" não
conta as ocorrências de dentro dela.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from .corpus import Uci, text_tokens
from .lexique import Lexique
from .preprocess import Preprocessor

#: Prefixo do nome do CSV da concordância.
KWIC_FILE_PREFIX: str = "kwic_"

#: Janela de contexto (tokens à esquerda/direita) padrão.
DEFAULT_WINDOW: int = 6

#: Modos de casamento aceitos pela concordância.
KWIC_MODES: tuple[str, ...] = ("lemma", "exact")

#: Modo de casamento padrão do ``run_kwic.py`` e do ``run_all.py``.
DEFAULT_KWIC_MODE: str = "lemma"

#: Forma normal da consulta no nome do arquivo. Em NFC, a consulta digitada em
#: NFD (teclado do macOS, texto colado de PDF) dá o mesmo nome que em NFC.
QUERY_FILE_FORM: str = "NFC"

#: O que não é letra, dígito ou sublinhado no nome do arquivo vira ``_``.
_OUTSIDE_FILE_NAME = re.compile(r"[^\w]+")


def query_file_stem(query: str) -> str:
    """Converte a consulta na parte do nome de arquivo do KWIC e da árvore.

    Args:
        query: Consulta como veio da linha de comando.

    Returns:
        A consulta em NFC, com cada sequência fora de letra, dígito e
        sublinhado trocada por ``_``. "alimentação" em NFD dá "alimentação".
    """
    return _OUTSIDE_FILE_NAME.sub("_", unicodedata.normalize(QUERY_FILE_FORM, query))


def kwic_file_name(query: str, mode: str) -> str:
    """Nome do CSV da concordância: ``kwic_<consulta em NFC>_<modo>.csv``.

    Args:
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        O nome do arquivo. Os dois modos da mesma consulta dão nomes distintos.
    """
    return f"{KWIC_FILE_PREFIX}{kwic_variant(query, mode)}.csv"


def kwic_variant(query: str, mode: str) -> str:
    """Parte variável do nome do CSV e do manifesto: ``<consulta NFC>_<modo>``.

    Args:
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        A consulta em NFC, como em ``query_file_stem``, seguida do modo.
    """
    return f"{query_file_stem(query)}_{mode}"


@dataclass
class KwicLine:
    uci_id: str
    variables: dict[str, str]
    left: str
    keyword: str
    right: str
    position: int


def concordance(
    ucis: list[Uci],
    processor: "Preprocessor | Lexique",
    query: str,
    window: int = DEFAULT_WINDOW,
    mode: str = "lemma",
) -> list[KwicLine]:
    """Retorna linhas KWIC para ``query``.

    mode='lemma'  -> casa pelo lema (recomendado; agrupa flexões e sinônimos).
    mode='exact'  -> casa a forma exata (minúscula, com acento).

    O texto e a consulta passam pelas expressões do estudo, como na matriz
    (``corpus.text_tokens`` e ``Preprocessor.query_form``). A expressão conta
    como um token só no contexto e na posição.

    Args:
        ucis: Documentos do corpus.
        processor: Pré-processador da preparação, ou só o léxico.
        query: Consulta, uma palavra ou uma expressão com espaço ou sublinhado.
        window: Tokens de contexto de cada lado.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        As linhas da concordância, na ordem dos documentos e do texto.

    Raises:
        ValueError: se o modo não é um de ``KWIC_MODES``.
    """
    if mode not in KWIC_MODES:
        raise ValueError(f"modo desconhecido {mode!r}; use um de {KWIC_MODES}")
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    query_norm = pre.query_form(query)
    target = pre.lemma(query_norm) if mode == "lemma" else query_norm

    lines: list[KwicLine] = []
    for uci in ucis:
        tokens = text_tokens(uci.text, pre)
        for pos, token in enumerate(tokens):
            key = pre.lemma(token) if mode == "lemma" else token
            if key != target:
                continue
            left = " ".join(tokens[max(0, pos - window): pos])
            right = " ".join(tokens[pos + 1: pos + 1 + window])
            lines.append(
                KwicLine(
                    uci_id=uci.uci_id, variables=dict(uci.variables),
                    left=left, keyword=token, right=right, position=pos,
                )
            )
    return lines
