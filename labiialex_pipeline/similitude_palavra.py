"""Rede de uma palavra da similitude (RN-20), como o IRaMuTeQ 0.8a7.

O oficial monta a rede de uma forma escolhida em três passos, depois da matriz
do índice:

1. ``graph.word`` (``Rscripts/simi.R:407-412``): só a linha e a coluna da
   forma ficam na matriz, e o resto vira 0. A diagonal já saiu no ``as.dist``
   (``PrintRScript.py:845``).
2. Limpeza (``PrintRScript.py:867-878``): saem as formas sem associação com a
   escolhida (coluna e linha zeradas).
3. ``do.simi`` com as opções da rede (árvore ou grafo completo, limiar e
   comunidades), aqui pelo ``select_graph`` e pelo ``detect_communities`` do
   B3-2 (RN-19), inclusive o limiar sobre o peso desfeito na árvore. O limiar
   compara com o maior valor da matriz da palavra, como o oficial.

Divergências deliberadas:

* Só associação positiva entra (regra de positividade da árvore, RN-18). O
  oficial cria aresta para todo valor diferente de zero.
* A forma sem nenhuma associação positiva dá rede vazia, com aviso, sem erro.
  O oficial devolve um grafo de 0 vértices, também sem erro.
* Forma fora das formas selecionadas para com ``SimilitudeError``.

A rede é uma estrela: toda aresta tem a forma escolhida numa ponta, e a árvore
máxima tem as mesmas arestas do grafo completo. Só o limiar separa os dois,
porque na árvore ele compara o peso transformado e desfeito.

Os campos da ``RedePalavra`` que o ``run_simi.py`` usa para desenhar (``forms``,
``frequency``, ``nodes``, ``edges``, ``communities`` e ``grafo``) têm os nomes
do ``SimilitudeGraph``, para o desenho e o GEXF servirem às duas redes.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

import numpy as np

from labiialex_pipeline import similitude
from labiialex_pipeline.errors import SimilitudeError

#: Prefixo dos arquivos da rede da palavra na pasta simi/.
PREFIXO_ARQUIVO = "simi_palavra_"
#: Maior comprimento do nome seguro da forma no nome do arquivo.
NOME_SEGURO_MAXIMO = 60
#: Nome seguro de uma forma sem nenhuma letra ou algarismo ASCII.
NOME_SEGURO_VAZIO = "forma"
#: Tudo o que não é letra minúscula ASCII nem algarismo vira sublinhado.
_FORA_DO_NOME_SEGURO = re.compile(r"[^a-z0-9]+")
#: Aviso da forma sem associação positiva com nenhuma outra.
AVISO_SEM_VIZINHOS = (
    "a forma '{forma}' não tem associação positiva com nenhuma outra forma "
    "selecionada; a rede da palavra fica vazia (o IRaMuTeQ devolve um grafo "
    "sem vértices)")
#: Erro da forma que não aparece na matriz do corpus.
ERRO_AUSENTE = ("a forma '{forma}' não aparece na matriz do corpus; escreva-a "
                "em minúsculas, como no simi_nodes.csv")
#: Erro da forma que existe, mas ficou fora das formas do --top.
ERRO_FORA_DO_TOP = (
    "a forma '{forma}' não está entre as {n} formas selecionadas pelo --top; "
    "aumente o --top ou escolha outra forma")


@dataclass
class RedePalavra:
    """Rede de uma palavra, com índices das formas da rede inteira."""

    forma: str                       # forma escolhida
    forms: list[str]                 # formas da rede inteira (as do --top)
    frequency: np.ndarray            # nº de UCEs de cada forma, na mesma ordem
    edges: list[tuple[int, int, float]]   # (i, j, peso) na ordem do R
    nodes: list[int]                 # formas da rede da palavra, em ordem
    communities: np.ndarray | None   # comunidade por forma; None sem igraph
    detection: similitude.CommunityDetection | None   # None na rede vazia
    index: str                       # índice de associação
    grafo: str = similitude.GRAPH_TREE
    comunidades: str = similitude.COMMUNITY_ALGORITHM
    seuil: float | None = None
    seuil_warning: str | None = None
    #: formas associadas à escolhida que o limiar tirou, em ordem
    formas_tiradas_pelo_limiar: list[str] = field(default_factory=list)

    @property
    def vazia(self) -> bool:
        """Verdadeiro quando a forma não tem nenhuma associação positiva."""
        return not self.edges

    @property
    def aviso(self) -> str | None:
        """Aviso da rede vazia; None quando a forma tem vizinhos."""
        return AVISO_SEM_VIZINHOS.format(forma=self.forma) if self.vazia else None

    @property
    def vizinhos(self) -> list[tuple[str, float]]:
        """Vizinhos da forma e o peso da aresta, na ordem das formas."""
        centro = self.forms.index(self.forma)
        peso = {(j if i == centro else i): w for i, j, w in self.edges}
        return [(self.forms[k], peso[k]) for k in self.nodes if k in peso]

    @property
    def grau(self) -> int:
        """Grau da forma: número de arestas (a rede é uma estrela)."""
        return len(self.edges)

    @property
    def forca(self) -> float:
        """Força da forma: soma dos pesos das arestas."""
        return float(sum(w for _, _, w in self.edges))

    def arestas_nomeadas(self) -> list[tuple[str, str, float]]:
        """Arestas com os nomes das formas, na ordem do ``g.toplot`` do R."""
        return [(self.forms[i], self.forms[j], w) for i, j, w in self.edges]

    def resumo(self) -> dict[str, object]:
        """Conteúdo do ``simi_palavra_<nome>.json``.

        Returns:
            Forma, nome seguro, opções da rede (com ``n_forms``, as formas do
            ``--top``, como no simi_comparison.json), vizinhos, grau, força,
            peso de cada aresta, formas tiradas pelo limiar, comunidades e
            aviso.
        """
        deteccao = (self.detection.summary() if self.detection is not None
                    else similitude.CommunityDetection(
                        None, similitude.NO_COMMUNITY_ALGORITHM, 0, 0,
                        None).summary())
        return {
            "forma": self.forma,
            "nome_arquivo": nome_seguro(self.forma),
            "index": self.index,
            "n_forms": len(self.forms),
            "grafo": self.grafo,
            "comunidades": self.comunidades,
            "seuil": self.seuil,
            "seuil_warning": self.seuil_warning,
            "n_vizinhos": len(self.vizinhos),
            "grau": self.grau,
            "forca": self.forca,
            "vizinhos": [{"forma": f, "peso": w} for f, w in self.vizinhos],
            "arestas": [{"forma_i": i, "forma_j": j, "peso": w}
                        for i, j, w in self.arestas_nomeadas()],
            "formas_tiradas_pelo_limiar": self.formas_tiradas_pelo_limiar,
            "n_communities": (self.detection.n_communities
                              if self.detection is not None else None),
            **deteccao,
            "aviso": self.aviso,
        }


def nome_seguro(forma: str, maximo: int | None = NOME_SEGURO_MAXIMO) -> str:
    """Nome da forma para o nome do arquivo, seguro em qualquer sistema.

    Tira os acentos (decomposição NFKD), passa para minúsculas e troca toda
    sequência de caracteres fora de a-z e 0-9 por um sublinhado, sem
    sublinhado nas pontas, com até ``maximo`` caracteres. Sem
    nenhuma letra ou algarismo, vale ``NOME_SEGURO_VAZIO``. Formas diferentes
    podem dar o mesmo nome (``ação`` e ``acao``): o json guarda a forma.

    Args:
        forma: forma escolhida.
        maximo: caracteres que ficam, ou None para não cortar.

    Returns:
        O nome seguro.
    """
    sem_acento = (unicodedata.normalize("NFKD", forma)
                  .encode("ascii", "ignore").decode("ascii"))
    nome = _FORA_DO_NOME_SEGURO.sub("_", sem_acento.lower()).strip("_")
    nome = nome[:maximo].strip("_")
    return nome or NOME_SEGURO_VAZIO


def normalizar_palavra(forma: str) -> str:
    """Passa a forma pedida a NFC, como as formas da matriz (RN-01).

    O nome copiado de um arquivo do macOS vem em NFD (letra mais acento), e
    sem a normalização a forma não seria achada.

    Args:
        forma: forma pedida no ``--palavra``.

    Returns:
        A forma em NFC.
    """
    return unicodedata.normalize("NFC", forma)


def validar_palavra(
    forma: str, selecionadas: list[str], do_corpus: list[str],
) -> None:
    """Confere se a forma pode ter rede de uma palavra.

    Args:
        forma: forma pedida no ``--palavra``.
        selecionadas: formas do ``--top``.
        do_corpus: todas as formas da matriz do corpus.

    Raises:
        SimilitudeError: forma fora da matriz do corpus ou fora do ``--top``.
    """
    if forma in selecionadas:
        return
    if forma in do_corpus:
        raise SimilitudeError(
            ERRO_FORA_DO_TOP.format(forma=forma, n=len(selecionadas)))
    raise SimilitudeError(ERRO_AUSENTE.format(forma=forma))


def matriz_da_palavra(similaridade: np.ndarray, posicao: int) -> np.ndarray:
    """Matriz só com a linha e a coluna da forma, como o ``graph.word``.

    Args:
        similaridade: matriz forma x forma do índice.
        posicao: coluna da forma escolhida.

    Returns:
        Matriz do mesmo tamanho, com zero fora da linha e da coluna da forma e
        na diagonal (o ``as.dist`` do oficial já a tirou).
    """
    matriz = np.asarray(similaridade, dtype=float)
    resultado = np.zeros_like(matriz)
    resultado[:, posicao] = matriz[:, posicao]
    resultado[posicao, :] = matriz[posicao, :]
    np.fill_diagonal(resultado, 0.0)
    return resultado


def montar_rede_palavra(
    similaridade: np.ndarray,
    formas: list[str],
    frequencia: np.ndarray,
    forma: str,
    index: str,
    grafo: str = similitude.GRAPH_TREE,
    seuil: float | None = None,
    comunidades: str = similitude.COMMUNITY_ALGORITHM,
) -> RedePalavra:
    """Rede de uma palavra a partir da matriz do índice da rede inteira.

    Args:
        similaridade: matriz forma x forma do índice, já finalizada.
        formas: formas da matriz, na ordem das colunas.
        frequencia: número de UCEs de cada forma, na mesma ordem.
        forma: forma escolhida.
        index: nome Python do índice (decide o peso da árvore no limiar).
        grafo: ``"arvore"`` (padrão) ou ``"completo"``.
        seuil: limiar de aresta; None desliga.
        comunidades: ``"louvain"`` (padrão) ou ``"edge_betweenness"``.

    Returns:
        A rede, vazia quando a forma não tem associação positiva.

    Raises:
        SimilitudeError: forma fora de ``formas``, tipo de grafo ou algoritmo
            desconhecido, ou limiar que não deixa nenhuma forma.
    """
    similitude.validate_graph(grafo)
    similitude.validate_community_algorithm(comunidades)
    if forma not in formas:
        raise SimilitudeError(ERRO_AUSENTE.format(forma=forma))
    posicao = formas.index(forma)
    matriz = matriz_da_palavra(similaridade, posicao)
    vizinhas = [k for k in range(len(formas)) if matriz[posicao, k] > 0]
    base = dict(forma=forma, forms=list(formas),
                frequency=np.asarray(frequencia), index=index, grafo=grafo,
                comunidades=comunidades, seuil=seuil)
    if not vizinhas:
        return RedePalavra(edges=[], nodes=[], communities=None, detection=None,
                           **base)
    associadas = sorted([posicao, *vizinhas])
    selecao = similitude.select_graph(
        matriz[np.ix_(associadas, associadas)], grafo, seuil, index)
    kept = selecao.kept
    deteccao = similitude.detect_communities(
        len(kept.nodes), similitude.community_edges(kept, comunidades),
        comunidades)
    nos = [associadas[k] for k in kept.nodes]
    arestas = similitude.edge_order_like_r(
        [(associadas[i], associadas[j], w) for i, j, w in kept.edges])
    return RedePalavra(
        edges=arestas, nodes=nos,
        communities=_espalhar(deteccao.membership, nos, len(formas)),
        detection=deteccao,
        seuil_warning=(similitude.SEUIL_IGNORED_WARNING.format(
            seuil=seuil,
            maximum=round(selecao.maximum, similitude.SEUIL_WARNING_DECIMALS))
            if kept.ignored else None),
        formas_tiradas_pelo_limiar=[formas[k] for k in associadas
                                    if k not in set(nos)],
        **base,
    )


def _espalhar(
    membership: np.ndarray | None, nos: list[int], n_formas: int,
) -> np.ndarray | None:
    """Leva a partição da rede da palavra para todas as formas.

    Args:
        membership: comunidade de cada forma da rede da palavra; None sem
            igraph.
        nos: índices dessas formas na rede inteira.
        n_formas: número de formas da rede inteira.

    Returns:
        Comunidade por forma, com ``NO_COMMUNITY`` fora da rede da palavra, ou
        None sem igraph.
    """
    if membership is None:
        return None
    espalhada = np.full(n_formas, similitude.NO_COMMUNITY, dtype=int)
    espalhada[nos] = membership
    return espalhada
