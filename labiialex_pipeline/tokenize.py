"""Tokenizador único, Unicode-aware (correção do bug de tokenização original).

O código original usava várias expressões divergentes como ``[a-zA-ZÀ-ÿ]+``, que
incluem os sinais × (U+00D7) e ÷ (U+00F7) como se fossem letras e ignoram letras
fora do Latin-1. Aqui usamos a classe Unicode de letras, garantindo contagem
consistente entre frequência, KWIC e especificidades.

Antes de tokenizar, o texto passa por NFKC. Acento decomposto volta a ser uma
letra só, ligadura de PDF vira as letras dela, e ordinal, sobrescrito e fração
viram letra ou dígito comum.
"""

from __future__ import annotations

import re
import unicodedata

#: Forma de normalização Unicode aplicada ao texto e à configuração.
NORMAL_FORM: str = "NFKC"

#: Sequências de uma ou mais letras Unicode (sem dígitos), que podem se juntar
#: por sublinhado, como em ``bem_estar``, igual ao IRaMuTeQ.
#: ``[^\W\d_]`` = caractere de palavra que não é dígito nem sublinhado => letra.
_WORD_RE = re.compile(r"[^\W\d_]+(?:_[^\W\d_]+)*", re.UNICODE)

#: Sentenças: corta em pontuação final ou quebras de linha.
_SENTENCE_RE = re.compile(r"[^.!?;\n\r]+[.!?;]?", re.UNICODE)


def normalize_text(text: str) -> str:
    """Normaliza o texto em NFKC, a mesma forma usada pelo tokenizador."""
    return unicodedata.normalize(NORMAL_FORM, text)


def tokenize(text: str) -> list[str]:
    """Quebra o texto em tokens minúsculos de letras, preservando acentos."""
    return _WORD_RE.findall(normalize_text(text).lower())


def split_sentences(text: str) -> list[str]:
    """Segmenta em sentenças por pontuação final e quebras de linha."""
    return [s.strip() for s in _SENTENCE_RE.findall(text) if s.strip()]


def strip_accents(text: str) -> str:
    """Remove acentos (uso OPCIONAL; desligado por padrão para preservar pt-BR).

    Manter desligado evita fundir pares mínimos do português como
    está/esta, é/e, só/so, pôde/pode.
    """
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))
