"""Palavras de um trecho que contam para uma classe, como estão no texto."""

from __future__ import annotations

import threading
from collections.abc import Collection
from pathlib import Path
from typing import Any

# é a função com que o pipeline corta o texto, e a única que dá as posições
from labiialex_pipeline.corpus import _text_units
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import (
    MOTIVO_SUPLEMENTAR,
    Preprocessor,
    load_preprocessor,
)
from labiialex_pipeline.tokenize import normalize_text

LINGUA_PADRAO = "pt"

_trava = threading.Lock()
_guardado: tuple[tuple[Any, ...], Lexique] | None = None


def montar_leitor(preparado: dict[str, Any] | None) -> Preprocessor | None:
    """Monta o pré-processamento com que a rodada foi preparada.

    Args:
        preparado: conteúdo do ``prepared.json``.

    Returns:
        O pré-processamento, ou None se o dicionário ou uma lista não está mais
        no lugar.
    """
    if not preparado or not isinstance(preparado.get("dictionaries"), str):
        return None
    try:
        return load_preprocessor(preparado, _ler_dicionario(
            Path(preparado["dictionaries"]),
            str(preparado.get("lang") or LINGUA_PADRAO)))
    except (PipelineError, OSError):
        return None


def achar_no_texto(
    leitor: Preprocessor, texto: str, formas: Collection[str],
) -> list[str]:
    """Acha no texto as palavras que contam como uma das formas.

    Args:
        leitor: pré-processamento da rodada.
        texto: texto do trecho.
        formas: formas características da classe.

    Returns:
        As palavras e expressões como foram escritas, sem repetir, na ordem do
        texto.
    """
    texto = normalize_text(texto)
    achadas = {
        texto[unidade.start:unidade.end]: None
        for unidade in _text_units(texto, leitor)
        if unidade.token is not None and _contar(leitor, unidade.token, formas)}
    return list(achadas)


def _contar(leitor: Preprocessor, palavra: str, formas: Collection[str]) -> bool:
    """Se a palavra entra na análise como uma das formas."""
    if leitor.lemma(palavra) not in formas:
        return False
    motivo = leitor.motivo_inativo(palavra)
    # O estado é do lema, e a forma característica tem lema ativo. Só o
    # sinônimo pode vir de outro lema, que tem o estado dele.
    return motivo is None or (
        motivo == MOTIVO_SUPLEMENTAR and leitor.lex.lookup(palavra).lemme in formas)


def _ler_dicionario(pasta: Path, lingua: str) -> Lexique:
    """Lê o dicionário uma vez e guarda o último na memória."""
    global _guardado
    arquivos = (pasta / f"lexique_{lingua}.txt", pasta / "key.cfg",
                pasta / f"expression_{lingua}.txt")
    chave = (pasta, lingua, *(
        (a.stat().st_mtime_ns, a.stat().st_size) if a.is_file() else None
        for a in arquivos))
    with _trava:
        if _guardado is None or _guardado[0] != chave:
            _guardado = chave, Lexique.load(pasta, lang=lingua)
        return _guardado[1]
