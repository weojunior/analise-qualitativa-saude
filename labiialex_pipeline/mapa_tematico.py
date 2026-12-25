"""Mapa temático (diagrama estratégico) das formas pela coocorrência na UCE.

O IRaMuTeQ 0.8a7 não tem mapa temático. A ideia (rede de coocorrência pelo
índice de equivalência, comunidades e as medidas de centralidade e densidade
de Callon, com os quatro quadrantes) vem do ``thematic_map_analysis.py`` do
labiia_lex 1.20.1, reescrita sem copiar código. A definição é própria do
projeto, conferida contra o ``r/mapa_tematico_reference.R`` no
``tests/fixtures/mapa_tematico``.

B é a matriz binária UCE x forma (``dtm.csv``), com as formas em NFC. Para a
forma i, c_i é o número de UCEs com a forma, e para o par (i, j), c_ij é o
número de UCEs com as duas.

- Formas (nós): as ``top`` de maior c_i, empate pela forma em ordem de ponto
  de código. Nenhuma sai do grafo por falta de aresta.
- Arestas: pares de formas escolhidas com c_ij de pelo menos ``min_cooc``,
  peso E = c_ij² / (c_i c_j), o índice de equivalência, calculado com
  produtos inteiros e uma divisão, para os empates exatos de E saírem iguais
  bit a bit. Ordem: E decrescente, c_ij decrescente, ``forma_a`` e
  ``forma_b`` (ponto de código, ``forma_a`` antes de ``forma_b``), e ficam as
  ``max_arestas`` primeiras. Ordem e corte usam o valor exato. Não há árvore
  geradora para religar as ilhas, ao contrário do 1.20.1.
- Comunidades: ``louvain_communities`` do ``networkx`` com o peso E, a
  ``resolucao`` dada (0,5 por padrão, a do 1.20.1) e a semente 42. O grafo
  recebe primeiro todas as formas e depois as arestas, nas duas vezes em
  ordem de ponto de código, porque o Louvain do ``networkx`` sorteia sobre a
  ordem de inserção. As comunidades são numeradas por tamanho decrescente e,
  no empate, pela menor forma. A partição pode diferir da similitude, que
  usa o ``igraph``.
- Centralidade = 10 x soma de E das arestas com uma ponta na comunidade e a
  outra fora. Densidade = 100 x soma de E das arestas com as duas pontas na
  comunidade / número de formas. As somas seguem a ordem das arestas.
- Diagrama: só as comunidades de 2 formas ou mais. A comunidade de 1 forma
  fica fora do diagrama e das medianas, e aparece só na lista dos nós.
- Quadrante: pela posição em relação à mediana de cada medida entre as
  comunidades do diagrama. Motor: as duas acima. Básico: centralidade acima
  e densidade abaixo. Especializado: densidade acima e centralidade abaixo.
  Periférico: as duas abaixo. Em cima de uma das medianas, com as casas do
  CSV, ou com uma medida igual em todas: sem quadrante, como na figura. O
  1.20.1 usa a média dos ranks.
- Rótulo: as 2 formas de maior c_i da comunidade, empate pela forma.

As funções daqui não leem arquivo: quem lê o ``dtm.csv`` é o
``run_extras.py --what mapa_tematico``. As mensagens de erro trazem só
contagens, nunca uma forma.
"""

from __future__ import annotations

import csv
import io
import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import networkx as nx
import numpy as np

from labiialex_pipeline.errors import ConfigError, MatrixError
from labiialex_pipeline.interpretacao.base import situar_na_mediana
from labiialex_pipeline.similitude import cooccurrence_matrix

#: Formas do grafo por padrão (as de maior número de UCEs).
TOP_PADRAO = 120
#: Mínimo padrão de UCEs com as duas formas da aresta, o do labiia_lex 1.20.1.
MIN_COOC_PADRAO = 2
#: Arestas que ficam por padrão, o ``top_edges`` do labiia_lex 1.20.1.
MAX_ARESTAS_PADRAO = 400
#: Resolução padrão do Louvain, a do labiia_lex 1.20.1.
RESOLUCAO_PADRAO = 0.5
#: Semente do Louvain.
SEMENTE = 42
#: Menor valor aceito para ``top``, ``min_cooc`` e ``max_arestas``.
LIMITE_MINIMO = 1
#: Fatores de Callon da centralidade e da densidade (os do 1.20.1).
FATOR_DA_CENTRALIDADE = 10.0
FATOR_DA_DENSIDADE = 100.0
#: Formas do rótulo de cada comunidade.
N_FORMAS_DO_ROTULO = 2
#: Menor comunidade que entra no diagrama e nas medianas.
MIN_FORMAS_NO_DIAGRAMA = 2
#: Menor número de comunidades no diagrama para haver mediana que separe.
MIN_COMUNIDADES_NO_DIAGRAMA = 2
#: Valores aceitos na matriz de presença.
VALORES_DA_MATRIZ = (0, 1)
#: Normalização das formas, a do pipeline (RN-01).
NORMALIZACAO = "NFC"
#: Quadrantes do diagrama estratégico.
MOTOR = "motor"
BASICO = "básico"
ESPECIALIZADO = "especializado"
PERIFERICO = "periférico"
#: Tema do diagrama em cima de uma das medianas, ou que o mapa não separa.
SEM_QUADRANTE = "sem quadrante"
#: Cabeçalhos, separadores e casas decimais dos CSV.
COLUNAS_DAS_COMUNIDADES: tuple[str, ...] = (
    "comunidade", "n_formas", "centralidade", "densidade", "quadrante",
    "rotulo", "formas",
)
COLUNAS_DOS_NOS: tuple[str, ...] = ("forma", "comunidade", "n_uce")
COLUNAS_DAS_ARESTAS: tuple[str, ...] = (
    "forma_a", "forma_b", "coocorrencia", "equivalencia",
)
SEPARADOR_DO_CSV = ";"
SEPARADOR_DAS_FORMAS = ", "
CASAS_DO_CSV = 6


@dataclass(frozen=True, eq=False)
class Contagem:
    """Contagens da matriz de presença.

    Attributes:
        formas: formas em NFC, em ordem de ponto de código.
        n_uce: número de UCEs de cada forma (c_i), na ordem de ``formas``.
        cooc: UCEs com as duas formas (c_ij), diagonal zerada.
        n_uces: linhas da matriz.
    """

    formas: tuple[str, ...]
    n_uce: np.ndarray
    cooc: np.ndarray
    n_uces: int


@dataclass(frozen=True)
class Aresta:
    """Um par de formas do grafo.

    Attributes:
        forma_a: forma em NFC, antes de ``forma_b`` em ponto de código.
        forma_b: a outra forma.
        coocorrencia: UCEs com as duas formas (c_ij).
        equivalencia: c_ij² / (c_i c_j), o peso da aresta.
    """

    forma_a: str
    forma_b: str
    coocorrencia: int
    equivalencia: float


@dataclass(frozen=True)
class No:
    """Uma forma do grafo.

    Attributes:
        forma: forma em NFC.
        comunidade: número da comunidade.
        n_uce: número de UCEs com a forma.
    """

    forma: str
    comunidade: int
    n_uce: int


@dataclass(frozen=True)
class Comunidade:
    """Uma comunidade e as medidas de Callon.

    Attributes:
        numero: número da comunidade, de 1 em diante.
        formas: formas em ordem de ``n_uce`` decrescente e de ponto de código.
        centralidade: 10 x soma de E das arestas que saem da comunidade.
        densidade: 100 x soma de E das arestas internas / número de formas.
        quadrante: o quadrante, ``SEM_QUADRANTE`` em cima de uma das medianas
            ou ``None`` fora do diagrama (1 forma).
        rotulo: as ``N_FORMAS_DO_ROTULO`` primeiras formas.
    """

    numero: int
    formas: tuple[str, ...]
    centralidade: float
    densidade: float
    quadrante: str | None
    rotulo: tuple[str, ...]

    @property
    def n_formas(self) -> int:
        """Número de formas da comunidade."""
        return len(self.formas)


@dataclass(frozen=True)
class Medidas:
    """Medidas das comunidades e as medianas do diagrama.

    Attributes:
        comunidades: todas as comunidades, em ordem numérica.
        mediana_centralidade: mediana da centralidade no diagrama.
        mediana_densidade: mediana da densidade no diagrama.
    """

    comunidades: tuple[Comunidade, ...]
    mediana_centralidade: float
    mediana_densidade: float


@dataclass(frozen=True)
class MapaTematico:
    """Mapa calculado.

    Attributes:
        n_uces: linhas da matriz.
        n_formas: colunas da matriz.
        pares_na_coocorrencia_minima: pares das formas escolhidas com c_ij de
            pelo menos ``min_cooc``, antes do corte de ``max_arestas``.
        nos: as formas escolhidas, em ordem de ``n_uce`` decrescente e de
            ponto de código.
        arestas: as arestas, em ordem de E.
        comunidades: todas as comunidades, em ordem numérica.
        mediana_centralidade: mediana da centralidade no diagrama.
        mediana_densidade: mediana da densidade no diagrama.
    """

    n_uces: int
    n_formas: int
    pares_na_coocorrencia_minima: int
    nos: tuple[No, ...]
    arestas: tuple[Aresta, ...]
    comunidades: tuple[Comunidade, ...]
    mediana_centralidade: float
    mediana_densidade: float

    @property
    def no_diagrama(self) -> tuple[Comunidade, ...]:
        """As comunidades de 2 formas ou mais, as do diagrama."""
        return tuple(c for c in self.comunidades if c.quadrante is not None)


def validar_opcoes(
    top: int, min_cooc: int, max_arestas: int, resolucao: float,
) -> None:
    """Confere as opções da entrada antes de ler a matriz.

    Args:
        top: formas do grafo.
        min_cooc: mínimo de UCEs com as duas formas da aresta.
        max_arestas: arestas que ficam.
        resolucao: resolução do Louvain.

    Raises:
        ConfigError: inteiro menor que 1, ou resolução que não é real finito
            maior que 0.
    """
    for nome, valor in (("--top", top), ("--min-cooc", min_cooc),
                        ("--max-arestas", max_arestas)):
        if valor < LIMITE_MINIMO:
            raise ConfigError(f"o {nome} deve ser pelo menos {LIMITE_MINIMO}, "
                              f"e veio {valor}")
    if not (math.isfinite(resolucao) and resolucao > 0):
        raise ConfigError(f"a --resolucao deve ser um número real finito maior "
                          f"que 0, e veio {resolucao!r}")


def _conferir_matriz(matriz: np.ndarray, n_formas: int) -> np.ndarray:
    """Confere que a matriz é UCE x forma, com 0 e 1, uma coluna por forma.

    Args:
        matriz: matriz de presença.
        n_formas: número de formas.

    Returns:
        A matriz como ``ndarray`` de inteiros.

    Raises:
        MatrixError: matriz sem duas dimensões, com outro número de colunas
            ou com valor fora de 0 e 1.
    """
    matriz = np.asarray(matriz)
    if matriz.ndim != 2:
        raise MatrixError(f"a matriz de presença deve ter duas dimensões, e "
                          f"tem {matriz.ndim}")
    if matriz.shape[1] != n_formas:
        raise MatrixError(f"a matriz tem {matriz.shape[1]} colunas e "
                          f"{n_formas} formas")
    if not np.isin(matriz, VALORES_DA_MATRIZ).all():
        raise MatrixError("a matriz de presença tem valor diferente de 0 e 1")
    return matriz.astype(np.int64)


def contar_formas(matriz: np.ndarray, formas: Sequence[str]) -> Contagem:
    """Conta as UCEs de cada forma e de cada par, com as formas em NFC.

    Args:
        matriz: matriz binária UCE x forma, em qualquer ordem de linhas e
            colunas.
        formas: forma de cada coluna, em qualquer forma Unicode.

    Returns:
        As contagens, com as colunas em ordem de ponto de código.

    Raises:
        MatrixError: matriz inválida ou duas colunas com a mesma forma depois
            da NFC (a mensagem traz o número de colunas, não a forma).
    """
    binaria = _conferir_matriz(matriz, len(formas))
    em_nfc = [unicodedata.normalize(NORMALIZACAO, forma) for forma in formas]
    repetidas = sum(em_nfc.count(forma) > 1 for forma in em_nfc)
    if repetidas:
        raise MatrixError(f"a matriz tem a mesma forma em {repetidas} colunas "
                          "depois da NFC")
    ordem = sorted(range(len(em_nfc)), key=em_nfc.__getitem__)
    binaria = binaria[:, ordem]
    cooc, _ = cooccurrence_matrix(binaria)
    # contagens inteiras: a soma em ponto flutuante de 0 e 1 é exata
    cooc = np.rint(cooc).astype(np.int64)
    np.fill_diagonal(cooc, 0)
    return Contagem(formas=tuple(em_nfc[k] for k in ordem),
                    n_uce=binaria.sum(axis=0).astype(np.int64), cooc=cooc,
                    n_uces=int(binaria.shape[0]))


def escolher_formas(contagem: Contagem, top: int) -> list[int]:
    """Índices das ``top`` formas de maior número de UCEs.

    Args:
        contagem: contagens da matriz.
        top: formas que ficam.

    Returns:
        Os índices em ``contagem.formas``, em ordem de ``n_uce`` decrescente
        e de ponto de código da forma.
    """
    ordem = sorted(range(len(contagem.formas)),
                   key=lambda k: (-int(contagem.n_uce[k]), contagem.formas[k]))
    return ordem[:top]


def _chave_da_aresta(aresta: Aresta) -> tuple[float, int, str, str]:
    """E e coocorrência decrescentes, depois ``forma_a`` e ``forma_b``."""
    return (-aresta.equivalencia, -aresta.coocorrencia, aresta.forma_a,
            aresta.forma_b)


def _pares_na_coocorrencia_minima(
    contagem: Contagem, escolhidas: Sequence[int], min_cooc: int,
) -> list[Aresta]:
    """Arestas de todos os pares escolhidos com c_ij de pelo menos ``min_cooc``.

    Args:
        contagem: contagens da matriz.
        escolhidas: índices das formas do grafo.
        min_cooc: mínimo de UCEs com as duas formas.

    Returns:
        As arestas, sem ordem definida.
    """
    # índices em ordem crescente = formas em ordem de ponto de código
    indices = sorted(escolhidas)
    arestas = []
    for posicao, i in enumerate(indices):
        for j in indices[posicao + 1:]:
            c = int(contagem.cooc[i, j])
            if c >= min_cooc:
                # produto inteiro e uma divisão: empates exatos de E
                e = (c * c) / (int(contagem.n_uce[i]) * int(contagem.n_uce[j]))
                arestas.append(Aresta(contagem.formas[i], contagem.formas[j], c, e))
    return arestas


def montar_arestas(
    contagem: Contagem, escolhidas: Sequence[int], min_cooc: int,
    max_arestas: int,
) -> list[Aresta]:
    """Arestas do grafo, em ordem de E, cortadas em ``max_arestas``.

    Args:
        contagem: contagens da matriz.
        escolhidas: índices das formas do grafo, em qualquer ordem.
        min_cooc: mínimo de UCEs com as duas formas.
        max_arestas: arestas que ficam.

    Returns:
        As arestas em ordem de E decrescente, coocorrência decrescente,
        ``forma_a`` e ``forma_b``, pelo valor exato.
    """
    pares = _pares_na_coocorrencia_minima(contagem, escolhidas, min_cooc)
    return sorted(pares, key=_chave_da_aresta)[:max_arestas]


def detectar_comunidades(
    formas: Iterable[str], arestas: Iterable[Aresta],
    resolucao: float = RESOLUCAO_PADRAO, semente: int = SEMENTE,
) -> dict[str, int]:
    """Comunidades de Louvain do ``networkx``, numeradas de 1 em diante.

    O grafo recebe todas as formas como nós (a forma sem aresta vira uma
    comunidade de 1 forma), em ordem de ponto de código: o Louvain do
    ``networkx`` sorteia sobre a ordem dos nós, e é essa ordem que fixa a
    partição. As arestas entram depois, também em ordem de ponto de código,
    o que fixa a ordem dos vizinhos de cada nó.

    Args:
        formas: formas do grafo, em NFC.
        arestas: arestas entre essas formas, com peso E.
        resolucao: resolução do Louvain.
        semente: semente do Louvain.

    Returns:
        O número da comunidade de cada forma, por tamanho decrescente e, no
        empate, pela menor forma em ordem de ponto de código.
    """
    grafo = nx.Graph()
    grafo.add_nodes_from(sorted(formas))
    for aresta in sorted(arestas, key=lambda a: (a.forma_a, a.forma_b)):
        grafo.add_edge(aresta.forma_a, aresta.forma_b, weight=aresta.equivalencia)
    grupos = nx.community.louvain_communities(
        grafo, weight="weight", resolution=resolucao, seed=semente)
    ordenados = sorted((sorted(grupo) for grupo in grupos),
                       key=lambda grupo: (-len(grupo), grupo[0]))
    return {forma: numero for numero, grupo in enumerate(ordenados, start=1)
            for forma in grupo}


def mediana(valores: Sequence[float]) -> float:
    """Mediana: o valor do meio, ou a média dos dois do meio.

    Args:
        valores: ao menos um valor.

    Returns:
        A mediana, como a ``median()`` do R.
    """
    ordenados = sorted(valores)
    meio = len(ordenados) // 2
    if len(ordenados) % 2:
        return ordenados[meio]
    return (ordenados[meio - 1] + ordenados[meio]) / 2


def quadrante(lado_da_centralidade: int, lado_da_densidade: int) -> str:
    """Quadrante pelo lado de cada medida em relação à mediana.

    Args:
        lado_da_centralidade: 1 acima da mediana, -1 abaixo e 0 em cima dela.
        lado_da_densidade: idem, para a densidade.

    Returns:
        ``MOTOR``, ``BASICO``, ``ESPECIALIZADO`` ou ``PERIFERICO``, e
        ``SEM_QUADRANTE`` com qualquer das duas em cima da mediana.
    """
    if not lado_da_centralidade or not lado_da_densidade:
        return SEM_QUADRANTE
    if lado_da_centralidade > 0:
        return MOTOR if lado_da_densidade > 0 else BASICO
    return ESPECIALIZADO if lado_da_densidade > 0 else PERIFERICO


def _dar_quadrantes(
    centralidade: Sequence[float], densidade: Sequence[float],
) -> list[str]:
    """Quadrante de cada comunidade do diagrama, pela mesma regra da figura.

    Args:
        centralidade: centralidade de cada comunidade do diagrama.
        densidade: densidade de cada uma, na mesma ordem.

    Returns:
        O quadrante de cada uma, na ordem. Com uma medida igual em todas, o
        mapa não as separa e nenhuma tem quadrante.
    """
    lados = situar_na_mediana(centralidade), situar_na_mediana(densidade)
    if lados[0] is None or lados[1] is None:
        return [SEM_QUADRANTE] * len(centralidade)
    return [quadrante(x, y) for x, y in zip(*lados)]


def _somas_por_comunidade(
    arestas: Sequence[Aresta], particao: Mapping[str, int],
) -> tuple[dict[int, float], dict[int, float]]:
    """Soma de E das arestas internas e das que saem, por comunidade.

    Args:
        arestas: arestas na ordem em que as somas são feitas.
        particao: comunidade de cada forma.

    Returns:
        As somas internas e as externas, só das comunidades com aresta.
    """
    dentro: dict[int, float] = {}
    fora: dict[int, float] = {}
    for aresta in arestas:
        a, b = particao[aresta.forma_a], particao[aresta.forma_b]
        if a == b:
            dentro[a] = dentro.get(a, 0.0) + aresta.equivalencia
        else:
            fora[a] = fora.get(a, 0.0) + aresta.equivalencia
            fora[b] = fora.get(b, 0.0) + aresta.equivalencia
    return dentro, fora


def medir_comunidades(
    nos: Sequence[tuple[str, int]], arestas: Sequence[Aresta],
    particao: Mapping[str, int],
) -> Medidas:
    """Centralidade, densidade, rótulo e quadrante de cada comunidade.

    Args:
        nos: (forma, número de UCEs) das formas do grafo, em ordem de
            ``n_uce`` decrescente e de ponto de código.
        arestas: arestas do grafo, na ordem de E.
        particao: comunidade de cada forma.

    Returns:
        As comunidades em ordem numérica e as medianas do diagrama.

    Raises:
        MatrixError: menos de ``MIN_COMUNIDADES_NO_DIAGRAMA`` comunidades de
            ``MIN_FORMAS_NO_DIAGRAMA`` formas ou mais.
    """
    membros: dict[int, list[str]] = {}
    for forma, _ in nos:
        membros.setdefault(particao[forma], []).append(forma)
    dentro, fora = _somas_por_comunidade(arestas, particao)
    no_diagrama = [n for n, fs in membros.items()
                   if len(fs) >= MIN_FORMAS_NO_DIAGRAMA]
    if len(no_diagrama) < MIN_COMUNIDADES_NO_DIAGRAMA:
        raise MatrixError(
            f"o mapa temático precisa de pelo menos {MIN_COMUNIDADES_NO_DIAGRAMA}"
            f" comunidades de {MIN_FORMAS_NO_DIAGRAMA} formas ou mais, e saiu "
            f"{len(no_diagrama)} comunidade(s) assim; baixe o --min-cooc, suba "
            "o --top ou mude a --resolucao")
    centralidade = {n: FATOR_DA_CENTRALIDADE * fora.get(n, 0.0) for n in membros}
    densidade = {n: FATOR_DA_DENSIDADE * dentro.get(n, 0.0) / len(fs)
                 for n, fs in membros.items()}
    med_c = mediana([centralidade[n] for n in no_diagrama])
    med_d = mediana([densidade[n] for n in no_diagrama])
    quadrantes = dict(zip(no_diagrama, _dar_quadrantes(
        [centralidade[n] for n in no_diagrama],
        [densidade[n] for n in no_diagrama])))
    comunidades = tuple(
        Comunidade(
            numero=n, formas=tuple(membros[n]), centralidade=centralidade[n],
            densidade=densidade[n],
            quadrante=quadrantes.get(n),
            rotulo=tuple(membros[n][:N_FORMAS_DO_ROTULO]))
        for n in sorted(membros))
    return Medidas(comunidades=comunidades, mediana_centralidade=med_c,
                   mediana_densidade=med_d)


def calcular_mapa(
    matriz: np.ndarray, formas: Sequence[str], top: int, min_cooc: int,
    max_arestas: int, resolucao: float,
) -> MapaTematico:
    """Calcula o mapa temático da matriz de presença.

    Args:
        matriz: matriz binária UCE x forma, em qualquer ordem de linhas e
            colunas.
        formas: forma de cada coluna, em qualquer forma Unicode.
        top: formas do grafo.
        min_cooc: mínimo de UCEs com as duas formas da aresta.
        max_arestas: arestas que ficam.
        resolucao: resolução do Louvain.

    Returns:
        Os nós, as arestas, as comunidades e as medianas.

    Raises:
        ConfigError: opção fora do intervalo.
        MatrixError: matriz inválida, forma repetida depois da NFC, nenhum
            par na coocorrência mínima ou menos de 2 comunidades no
            diagrama.
    """
    validar_opcoes(top, min_cooc, max_arestas, resolucao)
    contagem = contar_formas(matriz, formas)
    escolhidas = escolher_formas(contagem, top)
    n_pares = len(_pares_na_coocorrencia_minima(contagem, escolhidas, min_cooc))
    if not n_pares:
        raise MatrixError(
            f"nenhum par das {len(escolhidas)} formas do grafo aparece junto em "
            f"pelo menos {min_cooc} UCEs; o mapa temático ficaria sem aresta")
    arestas = montar_arestas(contagem, escolhidas, min_cooc, max_arestas)
    nos = [(contagem.formas[k], int(contagem.n_uce[k])) for k in escolhidas]
    particao = detectar_comunidades((f for f, _ in nos), arestas, resolucao)
    medidas = medir_comunidades(nos, arestas, particao)
    return MapaTematico(
        n_uces=contagem.n_uces, n_formas=len(contagem.formas),
        pares_na_coocorrencia_minima=n_pares,
        nos=tuple(No(f, particao[f], n) for f, n in nos),
        arestas=tuple(arestas), comunidades=medidas.comunidades,
        mediana_centralidade=medidas.mediana_centralidade,
        mediana_densidade=medidas.mediana_densidade,
    )


def _decimal(valor: float) -> str:
    """Valor com ``CASAS_DO_CSV`` casas, sem zero negativo."""
    arredondado = round(valor, CASAS_DO_CSV)
    return f"{(arredondado if arredondado != 0 else 0.0):.{CASAS_DO_CSV}f}"


def _csv(cabecalho: Sequence[str], linhas: Iterable[Sequence[object]]) -> str:
    """CSV com ``;``, cabeçalho e LF, com aspas só quando preciso."""
    saida = io.StringIO()
    escritor = csv.writer(saida, delimiter=SEPARADOR_DO_CSV, lineterminator="\n")
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return saida.getvalue()


def texto_das_comunidades(mapa: MapaTematico) -> str:
    """Texto do ``mapa_tematico_comunidades.csv``, só as do diagrama.

    Args:
        mapa: mapa calculado.

    Returns:
        Uma linha por comunidade de 2 formas ou mais, em ordem numérica, com
        o rótulo e as formas unidos por ``SEPARADOR_DAS_FORMAS``.
    """
    return _csv(COLUNAS_DAS_COMUNIDADES, (
        (c.numero, c.n_formas, _decimal(c.centralidade), _decimal(c.densidade),
         c.quadrante, SEPARADOR_DAS_FORMAS.join(c.rotulo),
         SEPARADOR_DAS_FORMAS.join(c.formas))
        for c in mapa.no_diagrama))


def texto_dos_nos(mapa: MapaTematico) -> str:
    """Texto do ``mapa_tematico_nos.csv``, todas as formas do grafo.

    Args:
        mapa: mapa calculado.

    Returns:
        Uma linha por forma, em ordem de ``n_uce`` decrescente e de ponto de
        código, inclusive as das comunidades de 1 forma.
    """
    return _csv(COLUNAS_DOS_NOS, (
        (n.forma, n.comunidade, n.n_uce) for n in mapa.nos))


def texto_das_arestas(mapa: MapaTematico) -> str:
    """Texto do ``mapa_tematico_arestas.csv``.

    Args:
        mapa: mapa calculado.

    Returns:
        Uma linha por aresta, na ordem de E, com E em ``CASAS_DO_CSV`` casas.
    """
    return _csv(COLUNAS_DAS_ARESTAS, (
        (a.forma_a, a.forma_b, a.coocorrencia, _decimal(a.equivalencia))
        for a in mapa.arestas))
