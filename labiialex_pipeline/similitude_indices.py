"""Índices de associação entre formas da similitude, como no IRaMuTeQ 0.8a7.

Cada índice parte da tabela 2x2 de um par de formas sobre as UCEs: ``a`` conta
as UCEs com as duas formas, ``b`` e ``c`` as UCEs com só uma delas e ``d`` as
UCEs sem nenhuma, com ``n`` igual ao número de UCEs (``nrow``). O ``make.d``
do ``simi.R`` usa ``ncol`` e não entra aqui.

Os índices do IRaMuTeQ que vêm do ``proxy::simil`` (``PrintRScript.py``,
linhas 801 a 837) seguem as fórmulas do ``proxy`` 0.4.27, uma por função
``pr_*``. O ``proxy`` calcula só o triângulo inferior, e o ``as.dist`` do
oficial espelha esse triângulo. Por isso o Fager, o único índice assimétrico
da lista, usa no termo da raiz a frequência da forma de coluna anterior, e o
resultado depende da ordem das colunas, como no R. A referência congelada
está em ``tests/fixtures/similitude``.

O binomial vem em três índices de nomes distintos. O ``binomial`` é o
``binom.sim`` do ``Rscripts/simi.R`` oficial (linhas 64 a 91): a cauda
inferior ``binom.test(a - 1, n, p, "less")``, com ``p = (fi / n)(fj / n)``, e
0 quando ``a = 0``. Satura em 1,0 quando a cauda superior fica abaixo da
precisão da máquina, e os pares saturados empatam. O ``binomial_log`` é
``-log`` da cauda superior, ``-pbinom(a - 1, n, p, lower.tail = FALSE,
log.p = TRUE)``, com a mesma ordenação e sem saturar. O ``binomial_z`` é
``(a - esperado) / raiz(variância)``, com ``esperado = n p`` e ``variância =
esperado (1 - p)``, ideia do labiia_lex 1.20.1
(``src/analysis/similitude/matrix.py``, linhas 240 a 250) reescrita aqui, e
vale 0 com variância zero. Sem referência no R.

Os cinco índices anteriores ao B3-1 (``cooccurrence``, ``jaccard``, ``dice``,
``cosine`` e ``phi``) mantêm as fórmulas e os bits de antes, sem o espelho.

Depois do índice vem o tratamento dos valores especiais do oficial
(``tratar_valores_especiais``).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.special import logsumexp
from scipy.stats import binom

from labiialex_pipeline.errors import SimilitudeError

#: Nome Python de cada índice e o nome dele na lista ``indices_simi`` do
#: IRaMuTeQ 0.8a7 (``functions.py:47``). "pourcentage de cooccurrence" é
#: calculado como ``Russel``, e o ``cosine`` é o mesmo ``Ochiai``.
INDICES_IRAMUTEQ: dict[str, str | None] = {
    "cooccurrence": "cooccurrence",
    "prcooc": "pourcentage de cooccurrence",
    "russel": "Russel",
    "jaccard": "Jaccard",
    "kulczynski1": "Kulczynski1",
    "kulczynski2": "Kulczynski2",
    "mountford": "Mountford",
    "fager": "Fager",
    "simple_matching": "simple matching",
    "hamman": "Hamman",
    "faith": "Faith",
    "tanimoto": "Tanimoto",
    "dice": "Dice",
    "phi": "Phi",
    "stiles": "Stiles",
    "michael": "Michael",
    "mozley": "Mozley",
    "yule": "Yule",
    "yule2": "Yule2",
    "ochiai": "Ochiai",
    "cosine": "Ochiai",
    "simpson": "Simpson",
    "braun_blanquet": "Braun-Blanquet",
    "chi_squared": "Chi-squared",
    "phi_squared": "Phi-squared",
    "tschuprow": "Tschuprow",
    "cramer": "Cramer",
    "pearson": "Pearson",
    "binomial": "binomial",
    "binomial_log": None,
    "binomial_z": None,
}
#: Índices anteriores ao B3-1: fórmula e bits de antes, sem espelho.
INDICES_ANTERIORES = ("cooccurrence", "jaccard", "dice", "cosine", "phi")
#: Fator de n dentro do log do Stiles (``pr_Stiles`` do proxy).
STILES_CORRECAO = 0.5
#: Fator do Michael (``pr_Michael`` do proxy).
MICHAEL_FATOR = 4.0
#: Incremento do valor finito que substitui o infinito no oficial.
INFINITO_INCREMENTO = 1.0
#: Log da cauda superior abaixo do qual o ``binom.logsf`` deixa de ser exato:
#: a cauda se aproxima do subnormal (cerca de e elevado a -708) e chega a 0
#: abaixo de e elevado a -745. Daí para baixo a cauda é somada em escala log.
LOG_CAUDA_EXATA = -600.0
#: Valor do ``binomial`` saturado: a cauda superior sumiu na precisão da máquina.
BINOMIAL_SATURADO = 1.0
#: Coocorrência esperada abaixo da qual a aproximação normal do
#: ``binomial_z`` é fraca (regra usual de 5 esperados por célula).
COOCORRENCIA_ESPERADA_MINIMA = 5
#: Chaves do simi_comparison.json com a contagem de pares do aviso.
CAMPO_BINOMIAL_SATURADO = "binomial_saturated_pairs"
CAMPO_ESPERADA_BAIXA = "binomial_z_low_expected_pairs"
#: Avisos do binomial e do binomial_z.
AVISO_BINOMIAL_SATURADO = (
    "{pares} de {positivos} pares com coocorrência positiva têm binomial igual "
    "a 1,0 e empatam no topo da árvore; o binomial_log ordena esses pares sem "
    "saturar")
AVISO_ESPERADA_BAIXA = (
    "{pares} de {positivos} pares com coocorrência positiva têm coocorrência "
    "esperada menor que {minimo}; nesses pares o binomial_z é aproximação fraca")


@dataclass(frozen=True)
class AvisoIndice:
    """Aviso de um índice para o console e o simi_comparison.json.

    Attributes:
        campo: chave do json com a contagem de pares.
        pares: pares com coocorrência positiva que entram no aviso.
        positivos: pares com coocorrência positiva.
        mensagem: texto do aviso, ou None quando ``pares`` é 0.
    """

    campo: str
    pares: int
    positivos: int
    mensagem: str | None


@dataclass(frozen=True)
class Tabela2x2:
    """Tabela 2x2 de todos os pares de formas (matrizes forma x forma).

    Attributes:
        a: UCEs com as duas formas.
        b: UCEs com a forma da linha e sem a da coluna.
        c: UCEs com a forma da coluna e sem a da linha.
        d: UCEs sem nenhuma das duas.
        n: número de UCEs.
    """

    a: np.ndarray
    b: np.ndarray
    c: np.ndarray
    d: np.ndarray
    n: int


def tabela_2x2(cooc: np.ndarray, frequency: np.ndarray, n_uce: int) -> Tabela2x2:
    """Monta a tabela 2x2 de cada par a partir da coocorrência.

    Args:
        cooc: coocorrência forma x forma em UCEs (``a``), da matriz binária.
        frequency: número de UCEs em que cada forma aparece.
        n_uce: número de UCEs (``nrow`` da matriz binária, nunca ``ncol``).

    Returns:
        A tabela, com ``d = n_uce - a - b - c``.
    """
    a = cooc.astype(float)
    b = frequency[:, None] - a
    c = frequency[None, :] - a
    d = n_uce - a - b - c
    return Tabela2x2(a=a, b=b, c=c, d=d, n=n_uce)


def validar_indice(nome: str) -> str:
    """Confere se o nome do índice existe.

    Args:
        nome: nome Python do índice.

    Returns:
        O próprio nome.

    Raises:
        SimilitudeError: nome desconhecido, com a lista dos aceitos.
    """
    if nome not in INDICES_IRAMUTEQ:
        aceitos = ", ".join(INDICES_IRAMUTEQ)
        raise SimilitudeError(
            f"índice de associação desconhecido: '{nome}'. Aceitos: {aceitos}")
    return nome


def indice_cru(nome: str, tabela: Tabela2x2) -> np.ndarray:
    """Calcula o índice como o R, com NaN e infinitos onde o R os dá.

    Args:
        nome: nome Python do índice.
        tabela: tabela 2x2 de todos os pares.

    Returns:
        Matriz forma x forma simétrica. Fora dos índices anteriores, é o
        triângulo inferior espelhado, como o ``as.dist`` do oficial. A
        diagonal não é usada.

    Raises:
        SimilitudeError: nome desconhecido.
    """
    formula = _FORMULAS[validar_indice(nome)]
    with np.errstate(divide="ignore", invalid="ignore"):
        valores = formula(tabela)
    if nome in INDICES_ANTERIORES:
        return valores
    return _espelhar_triangulo_inferior(valores)


def tratar_valores_especiais(matriz: np.ndarray) -> np.ndarray:
    """Troca NaN e infinitos como o ``PrintRScript.py:839-865`` do oficial.

    NA e NaN viram 0. +Inf vira o máximo finito mais 1 quando esse máximo é
    positivo, senão 0, como no oficial. O -Inf vira sempre 0. No oficial, o
    ramo do -Inf testa ``maxmat < 0``, mas ``maxmat`` só é criada no ramo do
    +Inf. Com +Inf ela vale o máximo mais 1 (positivo) ou 0, nunca negativo,
    e o oficial leva o -Inf a 0. Sem +Inf o R pararia com "object 'maxmat'
    not found". Aqui o -Inf vai a 0 nos dois casos, o resultado observável do
    oficial quando ele roda sem erro.

    Args:
        matriz: índice cru, com a diagonal já em 0 como no ``as.dist``.

    Returns:
        Cópia da matriz, só com valores finitos.
    """
    tratada = np.array(matriz, dtype=float, copy=True)
    tratada[np.isnan(tratada)] = 0.0
    if np.isposinf(tratada).any():
        maximo = _extremo_finito(tratada, np.max)
        substituto = maximo + INFINITO_INCREMENTO if maximo > 0 else 0.0
        tratada[np.isposinf(tratada)] = substituto
    # PrintRScript.py:855-865: maxmat nunca é negativo, e o -Inf vai a 0
    tratada[np.isneginf(tratada)] = 0.0
    return tratada


def finalizar_matriz(cru: np.ndarray) -> np.ndarray:
    """Zera a diagonal e trata os valores especiais, nessa ordem.

    Args:
        cru: índice cru de ``indice_cru``.

    Returns:
        Matriz finita, simétrica e com diagonal 0, pronta para a árvore.
    """
    matriz = np.array(cru, dtype=float, copy=True)
    np.fill_diagonal(matriz, 0.0)
    return tratar_valores_especiais(matriz)


def matriz_indice(nome: str, tabela: Tabela2x2) -> np.ndarray:
    """Índice de associação final: cru, diagonal 0 e valores especiais tratados.

    Args:
        nome: nome Python do índice.
        tabela: tabela 2x2 de todos os pares.

    Returns:
        Matriz forma x forma finita, simétrica e com diagonal 0.

    Raises:
        SimilitudeError: nome desconhecido.
    """
    return finalizar_matriz(indice_cru(nome, tabela))


def contar_binomial_saturado(tabela: Tabela2x2, valores: np.ndarray) -> int:
    """Conta os pares com coocorrência positiva e ``binomial`` igual a 1,0.

    Args:
        tabela: tabela 2x2 de todos os pares.
        valores: ``binomial`` cru de ``indice_cru``.

    Returns:
        Número de pares (cada par uma vez) saturados.
    """
    return int((_pares_positivos(tabela) & (valores == BINOMIAL_SATURADO)).sum())


def contar_esperada_baixa(tabela: Tabela2x2) -> int:
    """Conta os pares com coocorrência positiva e esperada menor que o mínimo.

    Args:
        tabela: tabela 2x2 de todos os pares.

    Returns:
        Número de pares (cada par uma vez) com ``n p`` abaixo de
        ``COOCORRENCIA_ESPERADA_MINIMA``.
    """
    esperada = tabela.n * _probabilidade_conjunta(tabela)
    baixa = esperada < COOCORRENCIA_ESPERADA_MINIMA
    return int((_pares_positivos(tabela) & baixa).sum())


def aviso_do_indice(
    nome: str, tabela: Tabela2x2, valores: np.ndarray,
) -> AvisoIndice | None:
    """Aviso do ``binomial`` (pares saturados) e do ``binomial_z`` (esperada baixa).

    Args:
        nome: nome Python do índice.
        tabela: tabela 2x2 de todos os pares.
        valores: índice cru de ``indice_cru``.

    Returns:
        O aviso, com a mensagem só quando algum par entra nele, ou None para
        os demais índices.
    """
    positivos = int(_pares_positivos(tabela).sum())
    if nome == "binomial":
        pares = contar_binomial_saturado(tabela, valores)
        campo, modelo = CAMPO_BINOMIAL_SATURADO, AVISO_BINOMIAL_SATURADO
    elif nome == "binomial_z":
        pares = contar_esperada_baixa(tabela)
        campo, modelo = CAMPO_ESPERADA_BAIXA, AVISO_ESPERADA_BAIXA
    else:
        return None
    mensagem = (modelo.format(pares=pares, positivos=positivos,
                              minimo=COOCORRENCIA_ESPERADA_MINIMA)
                if pares else None)
    return AvisoIndice(campo=campo, pares=pares, positivos=positivos,
                       mensagem=mensagem)


def _pares_positivos(tabela: Tabela2x2) -> np.ndarray:
    """Triângulo inferior (cada par uma vez) com coocorrência positiva."""
    inferior = np.tril(np.ones(tabela.a.shape, dtype=bool), k=-1)
    return inferior & (tabela.a > 0)


def _probabilidade_conjunta(tabela: Tabela2x2) -> np.ndarray:
    """``p = (fi / n)(fj / n)``, como o ``make.bin`` do ``simi.R``."""
    return ((tabela.a + tabela.c) / tabela.n) * ((tabela.a + tabela.b) / tabela.n)


def _binomial(t: Tabela2x2) -> np.ndarray:
    """``binom.sim``: cauda inferior até ``a - 1``; 0 quando ``a = 0``."""
    return np.where(t.a > 0, binom.cdf(t.a - 1, t.n, _probabilidade_conjunta(t)),
                    0.0)


def _binomial_log(t: Tabela2x2) -> np.ndarray:
    """Menos o log da cauda superior a partir de ``a``; 0 quando ``a = 0``.

    O ``binom.logsf`` é o log da cauda já calculada em ponto flutuante e dá
    ``-inf`` quando ela some (abaixo de e elevado a -745). Nesses pares e nos
    da faixa subnormal, a cauda é somada termo a termo em escala log, como o
    ``pbinom(..., log.p = TRUE)`` do R.
    """
    p = _probabilidade_conjunta(t)
    with np.errstate(divide="ignore"):
        log_cauda = binom.logsf(t.a - 1, t.n, p)
    inexatos = (t.a > 0) & ~(log_cauda > LOG_CAUDA_EXATA)
    for linha, coluna in zip(*np.nonzero(inexatos)):
        log_cauda[linha, coluna] = _log_cauda_somada(
            int(t.a[linha, coluna]), t.n, float(p[linha, coluna]))
    return np.where(t.a > 0, -log_cauda, 0.0)


def _log_cauda_somada(a: int, n: int, p: float) -> float:
    """Log de P(X >= a) para X binomial(n, p), somado em escala log."""
    termos = binom.logpmf(np.arange(a, n + 1), n, p)
    return float(logsumexp(termos))


def _binomial_z(t: Tabela2x2) -> np.ndarray:
    """Escore z da coocorrência contra a esperada; 0 com variância zero."""
    p = _probabilidade_conjunta(t)
    esperada = t.n * p
    variancia = np.maximum(esperada * np.maximum(1.0 - p, 0.0), 0.0)
    return np.where(variancia > 0, (t.a - esperada) / np.sqrt(variancia), 0.0)


def _extremo_finito(
    matriz: np.ndarray, extremo: Callable[[np.ndarray], np.floating],
) -> float:
    """Máximo ou mínimo dos valores finitos, ou 0 sem nenhum finito."""
    finitos = matriz[np.isfinite(matriz)]
    return float(extremo(finitos)) if finitos.size else 0.0


def _espelhar_triangulo_inferior(valores: np.ndarray) -> np.ndarray:
    """Copia o triângulo inferior para o superior, como o ``as.dist`` do R."""
    inferior = np.tril(np.ones(valores.shape, dtype=bool), k=-1)
    return np.where(inferior, valores, valores.T)


def _qui_quadrado(t: Tabela2x2) -> np.ndarray:
    """Qui-quadrado da tabela do ``table(x, y)`` do R, sem correção.

    Quando uma das formas está em todas as UCEs (ou em nenhuma), o ``table``
    do R tem uma linha ou uma coluna só, e o qui-quadrado vale 0.
    """
    produto = (t.a + t.b) * (t.c + t.d) * (t.a + t.c) * (t.b + t.d)
    return np.where(produto == 0, 0.0,
                    t.n * (t.a * t.d - t.b * t.c) ** 2 / produto)


def _tabela_degenerada(t: Tabela2x2) -> np.ndarray:
    """Pares cujo ``table(x, y)`` no R não é 2x2 (forma constante)."""
    produto = (t.a + t.b) * (t.c + t.d) * (t.a + t.c) * (t.b + t.d)
    return produto == 0


def _stiles(t: Tabela2x2) -> np.ndarray:
    """``pr_Stiles``: a fórmula em log, termo a termo, como no proxy."""
    return (np.log(t.n)
            + 2 * np.log(np.abs(t.a * t.d - t.b * t.c) - STILES_CORRECAO * t.n)
            - np.log(t.a + t.b) - np.log(t.c + t.d)
            - np.log(t.a + t.c) - np.log(t.b + t.d))


def _yule(t: Tabela2x2) -> np.ndarray:
    """``pr_Yule``."""
    ad = t.a * t.d
    bc = t.b * t.c
    return (ad - bc) / (ad + bc)


def _yule2(t: Tabela2x2) -> np.ndarray:
    """``pr_Yule2``."""
    raiz_ad = np.sqrt(t.a * t.d)
    raiz_bc = np.sqrt(t.b * t.c)
    return (raiz_ad - raiz_bc) / (raiz_ad + raiz_bc)


def _ochiai(t: Tabela2x2) -> np.ndarray:
    """``pr_Ochiai``, igual ao ``cosine`` anterior ao B3-1."""
    return t.a / np.sqrt((t.a + t.b) * (t.a + t.c))


def _phi_anterior(t: Tabela2x2) -> np.ndarray:
    """Phi anterior ao B3-1: raiz do produto (o proxy multiplica as raízes)."""
    num = t.a * t.d - t.b * t.c
    den = np.sqrt((t.a + t.b) * (t.c + t.d) * (t.a + t.c) * (t.b + t.d))
    return num / den


def _tschuprow_ou_cramer(t: Tabela2x2) -> np.ndarray:
    """``pr_Tschuprow`` e ``pr_Cramer``, iguais numa tabela 2x2.

    Com a tabela degenerada, o R divide 0 por 0 (``nrow(tab) - 1`` vale 0) e
    dá NaN.
    """
    return np.where(_tabela_degenerada(t), np.nan,
                    np.sqrt(_qui_quadrado(t) / t.n))


def _pearson(t: Tabela2x2) -> np.ndarray:
    """``pr_Pearson``: raiz de qui / (n + qui)."""
    qui = _qui_quadrado(t)
    return np.sqrt(qui / (t.n + qui))


#: Fórmula de cada índice. As do proxy seguem a função ``pr_*`` citada.
_FORMULAS: dict[str, Callable[[Tabela2x2], np.ndarray]] = {
    "cooccurrence": lambda t: t.a.copy(),
    "prcooc": lambda t: t.a / t.n,                                # pr_RusselRao
    "russel": lambda t: t.a / t.n,                                # pr_RusselRao
    "jaccard": lambda t: t.a / (t.a + t.b + t.c),
    "kulczynski1": lambda t: t.a / (t.b + t.c),                   # pr_Kulczynski1
    "kulczynski2": lambda t: (t.a / (t.a + t.b) + t.a / (t.a + t.c)) / 2,
    "mountford": lambda t: 2 * t.a / (t.a * (t.b + t.c) + 2 * t.b * t.c),
    "fager": lambda t: (t.a / np.sqrt((t.a + t.b) * (t.a + t.c))  # pr_fagerMcgowan
                        - np.sqrt(t.a + t.c) / 2),
    "simple_matching": lambda t: (t.a + t.d) / t.n,               # pr_SimpleMatching
    "hamman": lambda t: (t.a + t.d - t.b - t.c) / t.n,            # pr_Hamman
    "faith": lambda t: (t.a + t.d / 2) / t.n,                     # pr_Faith
    "tanimoto": lambda t: (t.a + t.d) / (t.a + 2 * (t.b + t.c) + t.d),
    "dice": lambda t: 2 * t.a / (2 * t.a + t.b + t.c),
    "phi": _phi_anterior,
    "stiles": _stiles,
    "michael": lambda t: (MICHAEL_FATOR * (t.a * t.d - t.b * t.c)
                          / ((t.a + t.d) * (t.a + t.d)
                             + (t.b + t.c) * (t.b + t.c))),
    "mozley": lambda t: t.a * t.n / ((t.a + t.b) * (t.a + t.c)),  # pr_MozleyMargalef
    "yule": _yule,
    "yule2": _yule2,
    "ochiai": _ochiai,
    "cosine": _ochiai,
    "simpson": lambda t: t.a / np.minimum(t.a + t.b, t.a + t.c),
    "braun_blanquet": lambda t: t.a / np.maximum(t.a + t.b, t.a + t.c),
    "chi_squared": _qui_quadrado,                                 # pr_ChiSquared
    "phi_squared": lambda t: _qui_quadrado(t) / t.n,              # pr_PhiSquared
    "tschuprow": _tschuprow_ou_cramer,
    "cramer": _tschuprow_ou_cramer,
    "pearson": _pearson,
    "binomial": _binomial,
    "binomial_log": _binomial_log,
    "binomial_z": _binomial_z,
}

#: Nomes aceitos pelo ``--index``, na ordem da lista do IRaMuTeQ.
INDICES: tuple[str, ...] = tuple(INDICES_IRAMUTEQ)
