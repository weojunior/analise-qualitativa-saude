"""Interpretação breve de cada análise, feita por regras a partir da rodada.

Lê os arquivos que a etapa gravou e devolve frases prontas em português simples.
Não há modelo de linguagem, rede nem sorteio: a mesma pasta dá sempre o mesmo
texto. O texto traz só palavras soltas do vocabulário, nomes de grupo do
``metadata.csv`` e números, nunca trecho de fala. A definição das frases é do
projeto, e nenhuma delas vem do IRaMuTeQ.

Só usa a biblioteca padrão, porque a interface chama a cada tela.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from . import afc, classes, derivados, documentos, palavras, redes
from .base import (
    ERROS_DE_DADO,
    MAX_FRASES,
    Contexto,
    Interpretacao,
    limpar_nomes,
)

AVISO_DA_INTERPRETACAO = (
    "Texto automático, feito por regras a partir dos números desta rodada. "
    "Confira nas falas antes de usar.")

#: Etapa da preparação, a ``ETAPA_PREPARACAO`` do ``manifesto.py``.
ETAPA_PREPARACAO = "prepare"
#: Etapas cuja interpretação depende da variante.
ETAPA_EXTRAS = "extras"

Interprete = Callable[[Contexto], Interpretacao]

#: Quem interpreta cada etapa.
INTERPRETES: dict[str, Interprete] = {
    ETAPA_PREPARACAO: classes.interpretar_preparacao,
    "chd": classes.interpretar_chd,
    "afc_spec": afc.interpretar_afc_spec,
    "simi": redes.interpretar_simi,
    "lda": redes.interpretar_lda,
    "labbe": redes.interpretar_labbe,
    "embeddings": redes.interpretar_embeddings,
    "kwic": palavras.interpretar_kwic,
    "janela": documentos.interpretar_janela,
    "emotions": documentos.interpretar_emotions,
    "sentiment": documentos.interpretar_sentiment,
    "saturation": documentos.interpretar_saturation,
}

#: Quem interpreta cada variante dos extras. A chave é a variante inteira ou o
#: começo dela, quando a variante leva opção no nome.
INTERPRETES_DOS_EXTRAS: dict[str, Interprete] = {
    "wordcloud_classes": palavras.interpretar_wordcloud_classes,
    "wordcloud": palavras.interpretar_wordcloud,
    "ngrams_n": palavras.interpretar_ngrams,
    "yake": palavras.interpretar_yake,
    "expressoes_candidatas": palavras.interpretar_expressoes,
    "wordtree_": palavras.interpretar_wordtree,
    "associacoes_": palavras.interpretar_associacoes,
    "ngram_net_n": palavras.interpretar_ngram_net,
    "ppmi_pares": palavras.interpretar_ppmi,
    "conceitos": palavras.interpretar_conceitos,
    "keyness_": palavras.interpretar_keyness,
    "heatmap": derivados.interpretar_heatmap,
    "nuvem_classes": derivados.interpretar_nuvem_classes,
    "resumo": derivados.interpretar_resumo,
    "corpus_colorido": derivados.interpretar_corpus_colorido,
    "mapa_topicos": redes.interpretar_mapa_topicos,
    "mapa_tematico": redes.interpretar_mapa_tematico,
}

#: O que não tem interpretação própria, com o motivo.
SEM_INTERPRETACAO: dict[str, str] = {
    "run_all": "roda as outras análises, e cada uma tem a sua",
    "report": "reúne as outras análises, e cada uma tem a sua",
    "explorador": "é navegação pelos resultados, sem resultado próprio",
}


def _achar_interprete(etapa: str, variante: str | None) -> Interprete | None:
    """Acha quem interpreta a etapa, ou None."""
    if etapa != ETAPA_EXTRAS:
        return INTERPRETES.get(etapa)
    for chave, interprete in INTERPRETES_DOS_EXTRAS.items():
        if (variante or "").startswith(chave):
            return interprete
    return None


def interpretar(
    pasta: str | Path, etapa: str, variante: str | None = None,
    nomes: Mapping[Any, Any] | None = None,
) -> Interpretacao:
    """Lê os arquivos de uma etapa e devolve a interpretação breve.

    Quem chama confere antes, com o ``situacao_etapas.py``, se a etapa é atual.
    Arquivo ausente, vazio ou ilegível só tira a frase que depende dele.

    Args:
        pasta: pasta de saída da rodada.
        etapa: etapa, como no ``situacao_etapas.py``.
        variante: variante da etapa, em ``extras`` e ``kwic``.
        nomes: nome dado pela pessoa a cada classe, pelo número da classe.

    Returns:
        A interpretação, vazia quando a etapa não tem interpretação ou quando
        nenhum arquivo dela serve.
    """
    interprete = _achar_interprete(etapa, variante)
    if interprete is None:
        return Interpretacao()
    try:
        return interprete(Contexto(Path(pasta), variante, limpar_nomes(nomes)))
    except ERROS_DE_DADO:
        return Interpretacao()


def interpretar_teste_de_classes(
    linhas: Iterable[Mapping[str, Any]],
) -> Interpretacao:
    """Compara os números de classes testados, sem indicar qual escolher.

    Args:
        linhas: um item por número testado, com ``k``, ``menor_classe``,
            ``estabilidade`` e, se houver, ``desatualizado``.

    Returns:
        A interpretação, vazia quando nenhum teste mediu a estabilidade.
    """
    try:
        frases = classes.frases_do_teste(list(linhas))
    except ERROS_DE_DADO:
        return Interpretacao()
    return Interpretacao(frases=frases[:MAX_FRASES])


__all__ = [
    "AVISO_DA_INTERPRETACAO", "INTERPRETES", "INTERPRETES_DOS_EXTRAS",
    "SEM_INTERPRETACAO", "Interpretacao", "interpretar",
    "interpretar_teste_de_classes",
]
