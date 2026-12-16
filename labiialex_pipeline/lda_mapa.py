"""Mapa entre os tópicos da LDA: distância, PCoA em 2 dimensões e proporção.

O IRaMuTeQ 0.8a7 não tem LDA. A ideia (LDAvis, Sievert e Shirley, 2014) vem do
``lda_intertopic.py`` do labiia_lex 1.20.1, reescrita sem copiar código, e a
página HTML interativa fica fora. A definição é própria do projeto, conferida
contra o ``r/mapa_topicos_reference.R`` no ``tests/fixtures/mapa_topicos``.

Para phi (tópico x forma, linhas somando 1), theta (documento x tópico) e o
número de tokens ativos de cada documento:

- Corte: todo peso de phi menor que ``EPS`` vira ``EPS``, sem renormalizar.
- Distância: divergência de Jensen-Shannon, sem tirar a raiz, com logaritmo
  natural: ``js = 0,5 soma p ln(p/m) + 0,5 soma q ln(q/m)``, ``m = (p + q)/2``,
  cortada em zero por baixo. D é a matriz simétrica dos ``js``.
- PCoA: ``B = -1/2 J (D * D) J``, com ``J = I - 1/K`` (dupla centralização de
  D ao quadrado, elemento a elemento), decomposição simétrica (``eigh``), os
  dois maiores autovalores, coordenada = autovetor de norma 1 vezes a raiz do
  autovalor. Autovalor abaixo de ``LIMIAR_DO_AUTOVALOR`` vira 0.
- Sinal: em cada eixo, a coordenada de maior valor absoluto fica positiva
  (empate: o tópico de menor índice), pelo valor exato.
- Com K = 1 o tópico fica em (0, 0), sem distância. Com K = 2 os tópicos
  ficam em (d/2, 0) e (-d/2, 0), a regra geral em conta exata: o empate do
  pivô vai ao tópico 1, e o ``eigh`` poderia trocar o sinal por 1 ulp.
- Proporção: ``freq_k = soma_d theta[d, k] n_tokens[d]``, cortada em
  ``EPS`` por baixo e dividida pela soma.
- Rótulo: os ``N_TERMOS_DO_ROTULO`` termos de maior peso em phi, empate pela
  forma em NFC na ordem de ponto de código. Os termos do tema das frases
  representativas são os ``N_TERMOS_DO_TEMA`` primeiros na mesma ordem.

As funções daqui não leem arquivo: quem lê a pasta ``lda/`` é o
``run_extras.py --what mapa_topicos``.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from labiialex_pipeline.errors import MatrixError
from labiialex_pipeline.resumo import N_TERMOS_DO_TEMA as _TERMOS_DO_RESUMO
from labiialex_pipeline.resumo import FrasePontuada

#: Corte por baixo dos pesos de phi e das frequências dos tópicos.
EPS = 1e-12
#: Autovalor de B abaixo deste valor vira 0 (eixo sem variância).
LIMIAR_DO_AUTOVALOR = 1e-12
#: Dimensões do mapa.
DIMENSOES = 2
#: Termos do rótulo de cada tópico.
N_TERMOS_DO_ROTULO = 3
#: Termos do tema de cada tópico nas frases representativas (os do resumo).
N_TERMOS_DO_TEMA = _TERMOS_DO_RESUMO
#: Separador dos termos do rótulo, o do console do ``run_lda.py``.
SEPARADOR_DO_ROTULO = ", "
#: Separador dos termos casados das frases, o do resumo.
SEPARADOR_DOS_TERMOS = ", "
#: Desvio aceito na soma de cada linha de phi e de theta.
TOLERANCIA_DA_SOMA = 1e-9
#: Normalização das formas, a do pipeline (RN-01).
NORMALIZACAO = "NFC"
#: Cabeçalhos, separador e casas decimais dos CSV.
COLUNAS_DO_MAPA: tuple[str, ...] = ("topico", "x", "y", "proporcao", "rotulo")
COLUNAS_DAS_DISTANCIAS: tuple[str, ...] = ("topico_a", "topico_b", "js")
COLUNAS_DAS_FRASES: tuple[str, ...] = (
    "topico", "posicao", "uce_id", "frase", "escore", "pagerank",
    "sobreposicao", "termos_casados",
)
SEPARADOR_DO_CSV = ";"
CASAS_DO_CSV = 6


@dataclass(frozen=True, eq=False)
class Phi:
    """Distribuição de cada tópico sobre as formas.

    Attributes:
        topicos: tópicos em ordem numérica.
        formas: formas em NFC, em ordem de ponto de código.
        pesos: matriz tópico x forma, linhas somando 1.
    """

    topicos: tuple[int, ...]
    formas: tuple[str, ...]
    pesos: np.ndarray


@dataclass(frozen=True, eq=False)
class Theta:
    """Distribuição de cada documento sobre os tópicos.

    Attributes:
        documentos: documentos na ordem em que aparecem pela primeira vez.
        topicos: tópicos, na ordem das colunas (a do phi).
        pesos: matriz documento x tópico, linhas somando 1.
    """

    documentos: tuple[str, ...]
    topicos: tuple[int, ...]
    pesos: np.ndarray


@dataclass(frozen=True)
class PontoDoMapa:
    """Um tópico no mapa.

    Attributes:
        topico: número do tópico.
        x: coordenada no eixo 1 da PCoA.
        y: coordenada no eixo 2 da PCoA.
        proporcao: fração dos tokens atribuída ao tópico.
        rotulo: os termos de maior peso, unidos por ``SEPARADOR_DO_ROTULO``.
    """

    topico: int
    x: float
    y: float
    proporcao: float
    rotulo: str


@dataclass(frozen=True)
class DistanciaEntreTopicos:
    """Divergência de Jensen-Shannon de um par de tópicos.

    Attributes:
        topico_a: o tópico de menor número.
        topico_b: o outro tópico.
        js: a divergência, sem raiz.
    """

    topico_a: int
    topico_b: int
    js: float


@dataclass(frozen=True)
class MapaDeTopicos:
    """Mapa calculado.

    Attributes:
        pontos: um ponto por tópico, em ordem numérica.
        distancias: um par por linha, com ``topico_a < topico_b``.
    """

    pontos: tuple[PontoDoMapa, ...]
    distancias: tuple[DistanciaEntreTopicos, ...]


def _nfc(texto: str) -> str:
    """Texto em ``NORMALIZACAO``."""
    return unicodedata.normalize(NORMALIZACAO, texto)


def _conferir_pesos(pesos: np.ndarray, nome: str) -> None:
    """Para quando há peso não finito, negativo ou linha que não soma 1.

    Args:
        pesos: matriz com uma distribuição por linha.
        nome: nome da matriz na mensagem.

    Raises:
        MatrixError: com o número da linha, sem forma nem identificador.
    """
    if not np.all(np.isfinite(pesos)):
        raise MatrixError(f"o {nome} tem peso não finito")
    if np.any(pesos < 0):
        raise MatrixError(f"o {nome} tem peso negativo")
    somas = pesos.sum(axis=1)
    fora = np.flatnonzero(np.abs(somas - 1.0) > TOLERANCIA_DA_SOMA)
    if fora.size:
        raise MatrixError(
            f"a linha {int(fora[0]) + 1} do {nome} soma {float(somas[fora[0]])!r}, "
            "não soma 1")


def montar_phi(linhas: Iterable[tuple[int, str, float]]) -> Phi:
    """Monta phi a partir das linhas ``(topico, forma, peso)``, em qualquer ordem.

    Args:
        linhas: uma linha por par de tópico e forma.

    Returns:
        O phi, com as formas em NFC e ordenadas.

    Raises:
        MatrixError: sem linha, par repetido depois da NFC, par faltando,
            peso não finito ou negativo, ou linha que não soma 1. A mensagem
            traz só contagens e números de linha, nunca a forma.
    """
    celulas: dict[tuple[int, str], float] = {}
    repetidas = 0
    for topico, forma, peso in linhas:
        chave = (topico, _nfc(forma))
        repetidas += chave in celulas
        celulas[chave] = peso
    if not celulas:
        raise MatrixError("o phi não tem linha")
    if repetidas:
        raise MatrixError(
            f"o phi repete {repetidas} par(es) de tópico e forma (em NFC)")
    topicos = tuple(sorted({t for t, _ in celulas}))
    formas = tuple(sorted({f for _, f in celulas}))
    if len(celulas) != len(topicos) * len(formas):
        raise MatrixError(
            f"o phi não tem o peso de todas as formas em todos os tópicos: "
            f"{len(celulas)} linhas, esperadas {len(topicos)} x {len(formas)}")
    pesos = np.array([[celulas[(t, f)] for f in formas] for t in topicos],
                     dtype=float)
    _conferir_pesos(pesos, "phi")
    return Phi(topicos=topicos, formas=formas, pesos=pesos)


def montar_theta(
    linhas: Iterable[tuple[str, int, float]], topicos: Sequence[int],
) -> Theta:
    """Monta theta a partir das linhas ``(doc_id, topico, peso)``.

    Args:
        linhas: uma linha por par de documento e tópico, em qualquer ordem.
        topicos: tópicos do phi, na ordem das colunas.

    Returns:
        O theta, com os documentos na ordem da primeira aparição.

    Raises:
        MatrixError: sem linha, par repetido, tópico fora do phi, par
            faltando, peso não finito ou negativo, ou linha que não soma 1.
            A mensagem não traz o identificador do documento.
    """
    coluna = {t: j for j, t in enumerate(topicos)}
    celulas: dict[tuple[str, int], float] = {}
    documentos: dict[str, None] = {}
    repetidas = fora = 0
    for doc_id, topico, peso in linhas:
        fora += topico not in coluna
        repetidas += (doc_id, topico) in celulas
        celulas[(doc_id, topico)] = peso
        documentos.setdefault(doc_id)
    if not celulas:
        raise MatrixError("o theta não tem linha")
    if repetidas:
        raise MatrixError(
            f"o theta repete {repetidas} par(es) de documento e tópico")
    if fora:
        raise MatrixError(f"o theta tem {fora} linha(s) de tópico fora do phi")
    if len(celulas) != len(documentos) * len(topicos):
        raise MatrixError(
            f"o theta não tem o peso de todos os tópicos em todos os "
            f"documentos: {len(celulas)} linhas, esperadas {len(documentos)} x "
            f"{len(topicos)}")
    pesos = np.array([[celulas[(d, t)] for t in topicos] for d in documentos],
                     dtype=float)
    _conferir_pesos(pesos, "theta")
    return Theta(documentos=tuple(documentos), topicos=tuple(topicos),
                 pesos=pesos)


def divergencia_js(p: np.ndarray, q: np.ndarray) -> float:
    """Divergência de Jensen-Shannon de duas distribuições, sem raiz.

    Args:
        p: pesos de um tópico.
        q: pesos de outro tópico, nas mesmas formas.

    Returns:
        ``0,5 soma p ln(p/m) + 0,5 soma q ln(q/m)``, com os pesos cortados em
        ``EPS`` por baixo e o resultado em zero por baixo.
    """
    p = np.maximum(p, EPS)
    q = np.maximum(q, EPS)
    m = 0.5 * (p + q)
    js = 0.5 * float(np.sum(p * np.log(p / m))) + 0.5 * float(
        np.sum(q * np.log(q / m)))
    return max(0.0, js)


def matriz_js(pesos: np.ndarray) -> np.ndarray:
    """Matriz simétrica das divergências entre as linhas, com a diagonal 0.

    Args:
        pesos: matriz tópico x forma.

    Returns:
        Matriz K x K.
    """
    k = pesos.shape[0]
    d = np.zeros((k, k))
    for i in range(k):
        for j in range(i + 1, k):
            d[i, j] = d[j, i] = divergencia_js(pesos[i], pesos[j])
    return d


def fixar_sinal(coordenadas: np.ndarray) -> np.ndarray:
    """Põe positiva, em cada eixo, a coordenada de maior valor absoluto.

    Args:
        coordenadas: matriz tópico x eixo.

    Returns:
        Cópia com cada eixo de sinal trocado quando o pivô (maior valor
        absoluto exato, empate pelo menor índice) é negativo.
    """
    fixadas = np.array(coordenadas, dtype=float)
    for eixo in range(fixadas.shape[1]):
        pivo = int(np.argmax(np.abs(fixadas[:, eixo])))
        if fixadas[pivo, eixo] < 0:
            fixadas[:, eixo] = -fixadas[:, eixo]
    return fixadas + 0.0


def pcoa(distancias: np.ndarray) -> np.ndarray:
    """Coordenadas principais em 2 dimensões da matriz de distâncias.

    Args:
        distancias: matriz K x K simétrica, diagonal 0.

    Returns:
        Matriz K x 2, sem zero negativo.
    """
    k = distancias.shape[0]
    if k == 1:
        return np.zeros((1, DIMENSOES))
    if k == 2:
        metade = distancias[0, 1] / 2
        return np.array([[metade, 0.0], [-metade, 0.0]]) + 0.0
    centro = np.eye(k) - np.full((k, k), 1.0 / k)
    b = -0.5 * centro @ (distancias * distancias) @ centro
    valores, vetores = np.linalg.eigh(b)
    ordem = np.argsort(valores)[::-1][:DIMENSOES]
    maiores = valores[ordem]
    maiores = np.where(maiores < LIMIAR_DO_AUTOVALOR, 0.0, maiores)
    return fixar_sinal(vetores[:, ordem] * np.sqrt(maiores))


def proporcoes(theta: Theta, n_tokens: Mapping[str, int]) -> np.ndarray:
    """Fração dos tokens atribuída a cada tópico.

    Args:
        theta: distribuição dos documentos sobre os tópicos.
        n_tokens: tokens ativos de cada documento.

    Returns:
        A proporção de cada tópico, na ordem de ``theta.topicos``.

    Raises:
        MatrixError: documento do theta sem tamanho, tamanho de documento
            fora do theta, tamanho negativo ou nenhum token.
    """
    sem_tamanho = sum(d not in n_tokens for d in theta.documentos)
    if sem_tamanho:
        raise MatrixError(
            f"{sem_tamanho} documento(s) do theta sem número de tokens")
    if len(n_tokens) != len(theta.documentos):
        raise MatrixError(
            "o número de tokens traz documento fora do theta; a LDA parece de "
            "outra rodada")
    # soma em ordem de documento, para não depender da ordem das linhas
    ordem = sorted(range(len(theta.documentos)), key=theta.documentos.__getitem__)
    tamanhos = np.array([n_tokens[theta.documentos[i]] for i in ordem],
                        dtype=float)
    if np.any(tamanhos < 0) or tamanhos.sum() <= 0:
        raise MatrixError("o número de tokens dos documentos não é positivo")
    frequencias = np.maximum(theta.pesos[ordem].T @ tamanhos, EPS)
    return frequencias / frequencias.sum()


def termos_de_maior_peso(
    formas: Sequence[str], pesos: np.ndarray, n: int,
) -> list[str]:
    """Os n termos de maior peso, empate pela forma em ordem de ponto de código.

    Args:
        formas: formas em NFC.
        pesos: peso de cada forma num tópico.
        n: termos a devolver.

    Returns:
        Até n formas, da de maior peso exato para a de menor.
    """
    ordem = sorted(range(len(formas)), key=lambda j: (-pesos[j], formas[j]))
    return [formas[j] for j in ordem[:n]]


def termos_do_tema(phi: Phi, topico: int) -> list[str]:
    """Termos do tema de um tópico, para as frases representativas.

    Args:
        phi: distribuição dos tópicos.
        topico: número do tópico.

    Returns:
        Os ``N_TERMOS_DO_TEMA`` termos de maior peso.
    """
    linha = phi.pesos[phi.topicos.index(topico)]
    return termos_de_maior_peso(phi.formas, linha, N_TERMOS_DO_TEMA)


def topicos_dominantes(theta: Theta) -> dict[str, int]:
    """Tópico de maior peso de cada documento.

    Args:
        theta: distribuição dos documentos sobre os tópicos.

    Returns:
        O tópico dominante de cada documento, pelo peso exato, com o empate
        no tópico de menor índice (o ``argmax`` do ``run_lda.py``).
    """
    indices = np.argmax(theta.pesos, axis=1)
    return {d: theta.topicos[int(i)] for d, i in zip(theta.documentos, indices)}


def calcular_mapa(
    phi: Phi, theta: Theta, n_tokens: Mapping[str, int],
) -> MapaDeTopicos:
    """Calcula o mapa entre os tópicos.

    Args:
        phi: distribuição dos tópicos sobre as formas.
        theta: distribuição dos documentos sobre os mesmos tópicos.
        n_tokens: tokens ativos de cada documento do theta.

    Returns:
        Os pontos e as distâncias.

    Raises:
        MatrixError: tópicos diferentes entre phi e theta, ou tamanhos que
            não casam com o theta.
    """
    if theta.topicos != phi.topicos:
        raise MatrixError("o theta e o phi não têm os mesmos tópicos")
    d = matriz_js(phi.pesos)
    coords = pcoa(d)
    prop = proporcoes(theta, n_tokens)
    pontos = tuple(
        PontoDoMapa(
            topico=t, x=float(coords[i, 0]), y=float(coords[i, 1]),
            proporcao=float(prop[i]),
            rotulo=SEPARADOR_DO_ROTULO.join(termos_de_maior_peso(
                phi.formas, phi.pesos[i], N_TERMOS_DO_ROTULO)))
        for i, t in enumerate(phi.topicos))
    k = len(phi.topicos)
    distancias = tuple(
        DistanciaEntreTopicos(phi.topicos[i], phi.topicos[j], float(d[i, j]))
        for i in range(k) for j in range(i + 1, k))
    return MapaDeTopicos(pontos=pontos, distancias=distancias)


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


def texto_do_mapa(mapa: MapaDeTopicos) -> str:
    """Texto do ``mapa_topicos.csv``.

    Args:
        mapa: mapa calculado.

    Returns:
        Uma linha por tópico, números com ``CASAS_DO_CSV`` casas.
    """
    return _csv(COLUNAS_DO_MAPA, (
        (p.topico, _decimal(p.x), _decimal(p.y), _decimal(p.proporcao), p.rotulo)
        for p in mapa.pontos))


def texto_das_distancias(mapa: MapaDeTopicos) -> str:
    """Texto do ``mapa_topicos_distancias.csv``.

    Args:
        mapa: mapa calculado.

    Returns:
        Um par por linha, com ``topico_a < topico_b``.
    """
    return _csv(COLUNAS_DAS_DISTANCIAS, (
        (d.topico_a, d.topico_b, _decimal(d.js)) for d in mapa.distancias))


def texto_das_frases(
    blocos: Iterable[tuple[int, Sequence[FrasePontuada]]],
) -> str:
    """Texto do ``mapa_topicos_frases.csv``, com o texto do corpus.

    Args:
        blocos: (tópico, frases selecionadas em ordem de escore) de cada
            tópico, na ordem de gravação.

    Returns:
        O CSV, com a ``posicao`` da frase no tópico a partir de 1. A frase
        vai entre aspas quando traz ``;``, aspas ou quebra de linha.
    """
    return _csv(COLUNAS_DAS_FRASES, (
        (topico, posicao, p.candidata.uce_id, p.candidata.texto,
         _decimal(p.escore), _decimal(p.pagerank), _decimal(p.sobreposicao),
         SEPARADOR_DOS_TERMOS.join(p.termos_casados))
        for topico, frases in blocos
        for posicao, p in enumerate(frases, start=1)))
