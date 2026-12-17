"""Perfil das classes da CHD igual ao do IRaMuTeQ 0.8a7 (``chd/perfil_oficial.csv``).

Transcreve a ``new.build.prof`` do ``Rscripts/chdfunct.R`` do IRaMuTeQ 0.8a7
(linhas 383 a 445) com ``lim = 2``, depois do filtro do
``make_and_write_profile`` do ``corpus.py`` (linhas 804 a 812):

1. A população são as UCEs classificadas (classe diferente de 0).
   ``x[forma, classe]`` é o número de UCEs da classe com a forma, ``rs`` a soma
   de ``x`` nas classes 1 a K e ``nst`` o número de UCEs classificadas.
2. Só entra a forma com ``rs`` de pelo menos 3, filtro que vem antes da conta.
3. O qui-quadrado é a soma dos quatro termos de Pearson da tabela 2x2, ``NaN``
   vira 0 na soma inteira, e o sinal é ``+`` só quando a contagem observada na
   classe passa estritamente da esperada.
4. Perfil: qui-quadrado assinado acima de ``lim``. Antiperfil: abaixo de
   ``-lim``. O percentual é arredondado em 2 casas e o qui-quadrado em 3 pelo
   algoritmo do ``round`` do R 4.x (``arredondar_como_r``), e o p-valor
   ``pchisq(|qui2|, 1, lower.tail = FALSE)`` sai sem arredondar.
5. O perfil vai por qui-quadrado arredondado decrescente e o antiperfil por
   qui-quadrado arredondado crescente, com o empate na ordem das linhas de
   ``x`` (``order`` do R é estável).

A ordem das linhas de ``x`` vem de fora. No oficial, é a das formas ativas do
``make_actives_nb`` (``corpus.py:779-781``), que ``ordenar_formas_oficial``
reproduz: frequência de ocorrência decrescente e, no empate, forma decrescente
por ponto de código.

O módulo não lê nem grava arquivo. O ``run_chd.py`` lê as frequências e grava o
CSV com as linhas de ``formatar_linhas``. O ``characteristic_terms.csv`` e o
limiar 3,84 do ``reinert.py`` não mudam.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np
from scipy import sparse
from scipy.special import log_ndtr
from scipy.stats import chi2 as distribuicao_qui2

from .errors import ChdError

#: Limiar do qui-quadrado assinado do perfil oficial (``lim = 2``).
LIMIAR_OFICIAL: float = 2.0
#: Mínimo de UCEs classificadas com a forma (``sum(line[1:]) >= 3``).
MIN_UCES_FORMA: int = 3
#: Casas do qui-quadrado e do percentual (``round`` do ``chdfunct.R``).
CASAS_QUI2: int = 3
CASAS_PERCENTUAL: int = 2
#: Base do percentual da forma na classe.
BASE_PERCENTUAL: float = 100.0
#: Graus de liberdade do qui-quadrado 2x2.
GRAUS_LIBERDADE: int = 1
#: Sem ao menos duas classes não há perfil.
MIN_CLASSES_PERFIL: int = 2
#: Valores da coluna ``tipo``.
TIPO_PERFIL: str = "perfil"
TIPO_ANTIPERFIL: str = "antiperfil"
#: Colunas do ``chd/perfil_oficial.csv``, na ordem.
COLUNAS_PERFIL_OFICIAL: tuple[str, ...] = (
    "classe", "tipo", "n_classe", "n_total", "percentual", "qui2", "forma",
    "p_valor",
)
#: Algarismos significativos do double (``DBL_DIG``): acima deles, o ``round``
#: do R devolve o valor sem mudar.
DIGITOS_DOUBLE: int = 15
#: Base decimal do arredondamento.
BASE_DECIMAL: float = 10.0
#: Formato dos valores arredondados: o menor texto que volta ao mesmo número,
#: como o ``sprintf("%.15g")`` do R (``74.07``, ``100``, ``-28.06``).
FORMATO_ARREDONDADO: str = ".15g"


@dataclass(frozen=True)
class LinhaPerfil:
    """Uma linha do perfil ou do antiperfil de uma classe."""

    classe: int
    tipo: str
    #: UCEs da classe com a forma (``obs1``).
    n_classe: int
    #: UCEs classificadas com a forma (``rs``).
    n_total: int
    #: ``round(obs1 / rs * 100, 2)``.
    percentual: float
    #: Qui-quadrado assinado, ``round(., 3)``.
    qui2: float
    forma: str
    #: ``pchisq(|qui2|, 1, lower.tail = FALSE)``, sem arredondar.
    p_valor: float
    #: Qui-quadrado assinado sem arredondar.
    qui2_exato: float
    #: Percentual sem arredondar.
    percentual_exato: float


def ordenar_formas_oficial(frequencias: Mapping[str, int]) -> list[str]:
    """Ordena as formas como o ``make_actives_nb`` do IRaMuTeQ 0.8a7.

    Args:
        frequencias: frequência de ocorrência de cada forma no corpus (soma da
            matriz de contagem UCE x forma em todas as UCEs).

    Returns:
        As formas por frequência decrescente e, no empate, por forma
        decrescente no ponto de código (``sorted([[freq, forma]],
        reverse=True)``).
    """
    pares = sorted(((freq, forma) for forma, freq in frequencias.items()),
                   reverse=True)
    return [forma for _, forma in pares]


def arredondar_como_r(valor: float, casas: int) -> float:
    """Arredonda como o ``round(valor, casas)`` do R 4.x (``fround.c``).

    O R escolhe, entre os dois decimais vizinhos de ``casas`` casas, o mais
    perto do ``valor`` em aritmética de ponto flutuante e, na distância igual,
    o de último dígito par. O ``round`` do Python arredonda pelo valor binário
    exato e diverge do R quando ``valor x 10^casas`` fica a menos de um ulp da
    meia unidade (``4.7774999999999999`` dá 4,778 no R e 4,777 no Python).

    Args:
        valor: número a arredondar, finito.
        casas: casas decimais, de 1 em diante.

    Returns:
        O valor arredondado, igual ao do R.
    """
    if valor == 0 or not math.isfinite(valor):
        return valor
    if valor < 0:
        return -arredondar_como_r(-valor, casas)
    expoente_binario = math.frexp(valor)[1] - 1          # logb(x) do C
    if casas + (expoente_binario + 0.5) * math.log10(2.0) > DIGITOS_DOUBLE:
        return valor
    potencia = BASE_DECIMAL ** casas
    escalado = potencia * valor
    piso = math.floor(escalado)
    abaixo = piso / potencia
    acima = math.ceil(escalado) / potencia
    distancia_acima = acima - valor
    distancia_abaixo = valor - abaixo
    if distancia_acima < distancia_abaixo or (
            distancia_acima == distancia_abaixo and piso % 2 == 1):
        return acima
    return abaixo


def p_valor_qui2(qui2: float) -> float:
    """P-valor do qui-quadrado com 1 grau de liberdade, como o ``pchisq`` do R.

    Usa o ``chi2.sf`` do scipy. Onde ele zera (qui2 a partir de cerca de
    1425) e o ``pchisq(qui2, 1, lower.tail = FALSE)`` do R ainda dá um
    subnormal, calcula ``2 x Phi(-raiz(qui2))`` em escala log
    (``log_ndtr``), que zera no mesmo ponto do R (perto de 1482).

    Args:
        qui2: qui-quadrado, maior ou igual a 0.

    Returns:
        A probabilidade da cauda superior.
    """
    p_valor = float(distribuicao_qui2.sf(qui2, GRAUS_LIBERDADE))
    if p_valor > 0 or qui2 <= 0:
        return p_valor
    return math.exp(math.log(2.0) + float(log_ndtr(-math.sqrt(qui2))))


def calcular_perfil_oficial(
    presenca: np.ndarray | sparse.spmatrix,
    formas: Sequence[str],
    classes: np.ndarray,
    n_classes: int,
    ordem: Sequence[str],
) -> list[LinhaPerfil]:
    """Calcula o perfil e o antiperfil de cada classe como a ``new.build.prof``.

    Args:
        presenca: matriz UCE x forma; valor acima de 0 é presença.
        formas: formas, na ordem das colunas de ``presenca``.
        classes: classe de cada UCE, na ordem das linhas, 0 para a UCE fora
            da classificação.
        n_classes: número de classes, numeradas de 1 a ``n_classes``.
        ordem: as mesmas formas, na ordem das linhas de ``x`` (decide o empate).

    Returns:
        As linhas por classe crescente e, em cada classe, as de perfil e depois
        as de antiperfil. Vazio com menos de ``MIN_CLASSES_PERFIL`` classes.

    Raises:
        ChdError: ``ordem`` não traz cada forma de ``formas`` uma vez.
    """
    _conferir_ordem(formas, ordem)
    if n_classes < MIN_CLASSES_PERFIL:
        return []
    x, nst, tamanhos, nomes = _contar_formas_por_classe(
        presenca, formas, np.asarray(classes), n_classes, ordem)
    linhas: list[LinhaPerfil] = []
    for classe in range(1, n_classes + 1):
        linhas.extend(_perfil_da_classe(x, nst, tamanhos[classe - 1], classe, nomes))
    return linhas


def formatar_linhas(linhas: Sequence[LinhaPerfil]) -> list[list[str]]:
    """Converte as linhas em texto, na ordem de ``COLUNAS_PERFIL_OFICIAL``.

    Args:
        linhas: saída de ``calcular_perfil_oficial``.

    Returns:
        Os campos de cada linha. O percentual e o qui-quadrado saem como o R
        grava o valor arredondado, e o p-valor com ``repr``, que relido dá o
        mesmo número.
    """
    return [
        [str(lin.classe), lin.tipo, str(lin.n_classe), str(lin.n_total),
         _formatar_arredondado(lin.percentual), _formatar_arredondado(lin.qui2),
         lin.forma, repr(lin.p_valor)]
        for lin in linhas
    ]


def _conferir_ordem(formas: Sequence[str], ordem: Sequence[str]) -> None:
    """Para se ``ordem`` não for uma permutação de ``formas``."""
    if len(ordem) != len(formas) or sorted(ordem) != sorted(formas):
        raise ChdError(
            "A ordem das formas do perfil oficial precisa trazer cada forma da "
            f"matriz uma vez ({len(ordem)} na ordem, {len(formas)} na matriz).")


def _contar_formas_por_classe(
    presenca: np.ndarray | sparse.spmatrix,
    formas: Sequence[str],
    classes: np.ndarray,
    n_classes: int,
    ordem: Sequence[str],
) -> tuple[np.ndarray, int, list[int], list[str]]:
    """Monta ``x`` (forma x classe) na ordem pedida, já com o filtro das 3 UCEs.

    Returns:
        ``x`` em ``float``, ``nst``, o número de UCEs de cada classe e os nomes
        das formas que ficaram, na ordem das linhas de ``x``.
    """
    matriz = presenca.toarray() if sparse.issparse(presenca) else np.asarray(presenca)
    classificadas = classes > 0
    presente = matriz[classificadas] > 0
    classe_da_uce = classes[classificadas]
    coluna = {forma: j for j, forma in enumerate(formas)}
    colunas = [coluna[forma] for forma in ordem]
    x = np.column_stack([
        presente[classe_da_uce == classe][:, colunas].sum(axis=0)
        for classe in range(1, n_classes + 1)
    ]).astype(float)
    tamanhos = [int((classe_da_uce == c).sum()) for c in range(1, n_classes + 1)]
    fica = x.sum(axis=1) >= MIN_UCES_FORMA
    nomes = [forma for forma, sim in zip(ordem, fica) if sim]
    return x[fica], int(classe_da_uce.size), tamanhos, nomes


def _perfil_da_classe(
    x: np.ndarray, nst: int, tamanho: int, classe: int, nomes: list[str],
) -> list[LinhaPerfil]:
    """Perfil e antiperfil de uma classe (``chdfunct.R:393-437``)."""
    rs = x.sum(axis=1)
    obs1 = x[:, classe - 1]
    obs2 = rs - obs1
    obs3 = tamanho - obs1
    obs4 = nst - (obs1 + obs2 + obs3)
    with np.errstate(divide="ignore", invalid="ignore"):
        exp1 = ((obs1 + obs3) * (obs1 + obs2)) / nst
        exp2 = ((obs2 + obs1) * (obs2 + obs4)) / nst
        exp3 = ((obs3 + obs4) * (obs3 + obs1)) / nst
        exp4 = ((obs4 + obs3) * (obs4 + obs2)) / nst
        qui = (((obs1 - exp1) ** 2) / exp1 + ((obs2 - exp2) ** 2) / exp2
               + ((obs3 - exp3) ** 2) / exp3 + ((obs4 - exp4) ** 2) / exp4)
    qui[np.isnan(qui)] = 0.0
    assinado = qui * np.where(obs1 > exp1, 1.0, -1.0)
    percentual = (obs1 / rs) * BASE_PERCENTUAL

    def linha(i: int, tipo: str) -> LinhaPerfil:
        return LinhaPerfil(
            classe=classe, tipo=tipo, n_classe=int(obs1[i]), n_total=int(rs[i]),
            percentual=arredondar_como_r(float(percentual[i]), CASAS_PERCENTUAL),
            qui2=arredondar_como_r(float(assinado[i]), CASAS_QUI2), forma=nomes[i],
            p_valor=p_valor_qui2(abs(float(assinado[i]))),
            qui2_exato=float(assinado[i]), percentual_exato=float(percentual[i]),
        )

    perfil = [linha(i, TIPO_PERFIL)
              for i in np.flatnonzero(assinado > LIMIAR_OFICIAL)]
    antiperfil = [linha(i, TIPO_ANTIPERFIL)
                  for i in np.flatnonzero(assinado < -LIMIAR_OFICIAL)]
    # sorted é estável: o empate no valor arredondado fica na ordem de x
    perfil.sort(key=lambda lin: -lin.qui2)
    antiperfil.sort(key=lambda lin: lin.qui2)
    return perfil + antiperfil


def _formatar_arredondado(valor: float) -> str:
    """Texto do valor arredondado, sem zero negativo (``-0`` vira ``0``)."""
    return format(0.0 if valor == 0 else valor, FORMATO_ARREDONDADO)
