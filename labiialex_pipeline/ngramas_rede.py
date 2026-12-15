"""Índices de associação e rede de bigramas e trigramas (RN-25).

Nem o IRaMuTeQ 0.8a7 nem o ``bigram_network.R`` do labiia_lex 1.20.1 trazem
índice de associação para n-gramas (o 1.20.1 só conta). A definição é própria
do projeto e está no README (seção Rede de n-gramas).

A sequência é a mesma do ``extras.ngram_counts``: as formas ativas de cada UCE,
na ordem do texto, com janela deslizante que não atravessa UCE. As contagens
de n-gramas não mudam.

Bigramas (x seguido de y): N é o número de posições de bigrama, f(x.) conta x
na 1ª posição e f(.y) conta y na 2ª. ``pmi`` = log2(f(xy) N / (f(x.) f(.y))) e
``g2`` = 2 soma O ln(O / E) sobre a tabela 2x2, com 0 ln 0 = 0. Trigramas
(x, y, z): N é o número de posições de trigrama, as margens contam cada forma
na sua posição, ``pmi`` = log2(f(xyz) N² / (f(x..) f(.y.) f(..z))), sem ``g2``.
"""

from __future__ import annotations

import math
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from labiialex_pipeline.corpus import Uce
from labiialex_pipeline.errors import NgramaError

#: Tamanhos de n-grama da rede.
TAMANHOS_DA_REDE: tuple[int, ...] = (2, 3)
#: Índices aceitos pelo ``--indice``.
INDICES_DA_REDE: tuple[str, ...] = ("frequencia", "pmi", "g2")
#: Índice que só existe para bigramas (a tabela 2x2x2 fica fora do escopo).
INDICE_SO_DE_BIGRAMAS = "g2"
#: Frequência mínima padrão: o PMI não premia o n-grama visto uma vez só.
MIN_FREQ_PADRAO = 2
#: Menor valor aceito para K e para a frequência mínima.
LIMITE_MINIMO = 1
#: Forma de normalização Unicode do desempate.
NORMALIZACAO = "NFC"


@dataclass(frozen=True)
class AssociacaoNgrama:
    """Contagens e índices de um n-grama.

    Attributes:
        ngrama: formas do n-grama, na ordem do texto.
        total: N, número de posições de n-grama no corpus.
        frequencia: quantas vezes o n-grama ocorre.
        margens: quantas vezes cada forma ocupa a sua posição, sobre as
            posições de n-grama (f(x.), f(.y) nos bigramas).
        pmi: informação mútua pontual, em base 2.
        tabela: O11, O12, O21 e O22 da tabela 2x2 (só bigramas).
        g2: razão de verossimilhança da tabela 2x2 (só bigramas).
    """

    ngrama: tuple[str, ...]
    total: int
    frequencia: int
    margens: tuple[int, ...]
    pmi: float
    tabela: tuple[int, int, int, int] | None
    g2: float | None

    def indice(self, nome: str) -> float:
        """Valor do índice pedido.

        Args:
            nome: ``frequencia``, ``pmi`` ou ``g2``.

        Returns:
            O valor, como ``float``.

        Raises:
            NgramaError: índice desconhecido ou ``g2`` de um trigrama.
        """
        validar_opcoes(len(self.ngrama), nome)
        if nome == "frequencia":
            return float(self.frequencia)
        if nome == "pmi":
            return self.pmi
        return float(self.g2)


def rotulo_ngrama(ngrama: Sequence[str]) -> str:
    """Formas separadas por um espaço, como a coluna ``ngrama`` dos CSV.

    Args:
        ngrama: formas do n-grama.

    Returns:
        O rótulo em NFC, a mesma forma dos nós da rede.
    """
    return unicodedata.normalize(NORMALIZACAO, " ".join(ngrama))


def validar_opcoes(n: int, indice: str) -> None:
    """Confere o tamanho do n-grama e o índice da rede.

    Args:
        n: tamanho do n-grama.
        indice: nome do índice.

    Raises:
        NgramaError: ``n`` fora de ``TAMANHOS_DA_REDE``, índice fora de
            ``INDICES_DA_REDE`` ou ``g2`` pedido para trigramas.
    """
    if n not in TAMANHOS_DA_REDE:
        raise NgramaError(
            f"--n {n} inválido na rede de n-gramas; use "
            f"{' ou '.join(map(str, TAMANHOS_DA_REDE))}")
    if indice not in INDICES_DA_REDE:
        raise NgramaError(
            f"--indice {indice!r} desconhecido; use um de "
            f"{', '.join(INDICES_DA_REDE)}")
    if indice == INDICE_SO_DE_BIGRAMAS and n != 2:
        raise NgramaError(
            f"--indice {INDICE_SO_DE_BIGRAMAS} só existe para bigramas (--n 2); "
            "em trigramas use frequencia ou pmi")


def sequencias_das_uces(uces: Iterable[Uce]) -> list[list[str]]:
    """Sequência de formas ativas de cada UCE, a mesma do ``ngram_counts``.

    Args:
        uces: UCEs com os lemas ativos na ordem do texto.

    Returns:
        Uma lista de formas por UCE, na ordem recebida.
    """
    return [list(uce.active_lemmas) for uce in uces]


def g2_tabela(o11: int, o12: int, o21: int, o22: int) -> float:
    """G2 = 2 soma O ln(O / E) sobre a tabela 2x2, com 0 ln 0 = 0.

    E de cada célula é a soma da linha vezes a soma da coluna dividida por N.
    Os termos somam por ``math.fsum``, e a tabela transposta (O12 e O21
    trocados) dá o mesmo valor. O valor não é cortado em zero: numa tabela
    quase independente o ponto flutuante pode dar um negativo da ordem de
    1e-15.

    Args:
        o11: x na 1ª posição e y na 2ª.
        o12: x na 1ª posição e outra forma na 2ª.
        o21: outra forma na 1ª posição e y na 2ª.
        o22: nenhum dos dois.

    Returns:
        O G2.
    """
    total = o11 + o12 + o21 + o22
    linhas = (o11 + o12, o21 + o22)
    colunas = (o11 + o21, o12 + o22)
    celulas = ((o11, 0, 0), (o12, 0, 1), (o21, 1, 0), (o22, 1, 1))
    termos = [
        observado * math.log(observado / (linhas[linha] * colunas[coluna] / total))
        for observado, linha, coluna in celulas
        if observado != 0
    ]
    # fsum: a soma exata não depende da ordem das células, e a tabela
    # transposta dá o mesmo G2, bit a bit, para o desempate pelo rótulo
    return 2 * math.fsum(termos)


def associar_ngramas(
    sequencias: Iterable[Sequence[str]], n: int,
) -> list[AssociacaoNgrama]:
    """Contagens, margens e índices de todos os n-gramas do corpus.

    Args:
        sequencias: formas de cada UCE, na ordem do texto.
        n: 2 (bigramas) ou 3 (trigramas).

    Returns:
        Um item por n-grama distinto, em ordem de bytes do rótulo (a ordem de
        ponto de código do Python). Lista vazia quando nenhuma UCE tem n formas.

    Raises:
        NgramaError: ``n`` fora de ``TAMANHOS_DA_REDE``.
    """
    validar_opcoes(n, "frequencia")
    contagem: Counter[tuple[str, ...]] = Counter()
    margens = [Counter() for _ in range(n)]
    for sequencia in sequencias:
        for inicio in range(len(sequencia) - n + 1):
            ngrama = tuple(sequencia[inicio: inicio + n])
            contagem[ngrama] += 1
            for posicao, forma in enumerate(ngrama):
                margens[posicao][forma] += 1
    total = sum(contagem.values())
    return [_associar_um(ngrama, frequencia, margens, total)
            for ngrama, frequencia in sorted(
                contagem.items(), key=lambda item: rotulo_ngrama(item[0]))]


def _associar_um(
    ngrama: tuple[str, ...], frequencia: int,
    margens: list[Counter], total: int,
) -> AssociacaoNgrama:
    """Monta a associação de um n-grama a partir das contagens do corpus."""
    margem = tuple(margens[posicao][forma] for posicao, forma in enumerate(ngrama))
    produto_margens = math.prod(margem)
    pmi = math.log2(frequencia * total ** (len(ngrama) - 1) / produto_margens)
    if len(ngrama) != 2:
        return AssociacaoNgrama(ngrama, total, frequencia, margem, pmi, None, None)
    o11 = frequencia
    o12 = margem[0] - frequencia
    o21 = margem[1] - frequencia
    o22 = total - o11 - o12 - o21
    tabela = (o11, o12, o21, o22)
    return AssociacaoNgrama(ngrama, total, frequencia, margem, pmi, tabela,
                            g2_tabela(*tabela))


def _chave_de_desempate(associacao: AssociacaoNgrama) -> str:
    """Rótulo em NFC, para o empate por ordem alfabética."""
    return rotulo_ngrama(associacao.ngrama)


def selecionar_ngramas(
    associacoes: Iterable[AssociacaoNgrama], indice: str, top: int, min_freq: int,
) -> list[AssociacaoNgrama]:
    """N-gramas da rede: frequência mínima, depois os K de maior índice.

    Args:
        associacoes: saída de ``associar_ngramas``.
        indice: nome do índice que ordena.
        top: K, quantos n-gramas ficam.
        min_freq: frequência mínima para entrar.

    Returns:
        Até K n-gramas, do maior índice para o menor, com o empate decidido
        pelo rótulo em ordem alfabética (NFC).

    Raises:
        NgramaError: K ou frequência mínima menores que ``LIMITE_MINIMO``,
            índice desconhecido (mesmo com a lista vazia), ou ``g2`` em
            trigramas, conferidos antes do filtro.
    """
    associacoes = list(associacoes)
    tamanho = len(associacoes[0].ngrama) if associacoes else TAMANHOS_DA_REDE[0]
    validar_opcoes(tamanho, indice)
    if top < LIMITE_MINIMO or min_freq < LIMITE_MINIMO:
        raise NgramaError(
            f"--top e --min-freq devem ser inteiros a partir de {LIMITE_MINIMO}: "
            f"--top {top}, --min-freq {min_freq}")
    candidatos = [a for a in associacoes if a.frequencia >= min_freq]
    candidatos.sort(key=lambda a: (-a.indice(indice), _chave_de_desempate(a)))
    return candidatos[:top]


def arestas_da_rede(
    selecionados: Iterable[AssociacaoNgrama], indice: str,
) -> list[tuple[str, str, float]]:
    """Arestas dirigidas da rede, com o valor do índice como peso.

    O bigrama x y vira a aresta x para y. O trigrama x y z vira x para y e
    y para z, e o valor do trigrama soma em cada uma. Arestas repetidas por
    n-gramas diferentes somam os pesos.

    Args:
        selecionados: n-gramas da rede.
        indice: nome do índice que vira peso.

    Returns:
        (origem, destino, peso), em ordem de origem e destino em NFC.
    """
    pesos: dict[tuple[str, str], float] = {}
    for associacao in selecionados:
        valor = associacao.indice(indice)
        formas = [unicodedata.normalize(NORMALIZACAO, forma)
                  for forma in associacao.ngrama]
        for origem, destino in zip(formas, formas[1:]):
            pesos[(origem, destino)] = pesos.get((origem, destino), 0.0) + valor
    return [(origem, destino, peso)
            for (origem, destino), peso in sorted(pesos.items())]
