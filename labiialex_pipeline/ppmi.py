"""PPMI dos pares de formas sobre a presença na UCE.

O IRaMuTeQ 0.8a7 não tem PMI de par de formas. A ideia (coocorrência por UCE
com a diagonal zerada e PPMI com suavização do contexto) vem do
``association_metrics.py`` do labiia_lex 1.20.1, reescrita sem copiar código.
A definição é própria do projeto, conferida contra a ``fcm`` do ``quanteda``
4.4 no ``tests/fixtures/ppmi``.

B é a matriz binária UCE x forma (``dtm.csv``) e C = BᵀB com a diagonal
zerada, o número de UCEs com as duas formas. ``total`` soma todas as entradas
de C (as duas metades). Para o par (i, j):

- p_ij = C_ij / total e p_i = (soma da linha i) / total;
- p_j = (soma da coluna j)^alpha / soma sobre k de (soma da coluna k)^alpha,
  a suavização do contexto (com alpha 1 não há suavização);
- PMI = log2(p_ij / (p_i p_j)), -Inf quando C_ij = 0, e PPMI = max(0, PMI).

O ``total`` se cancela no quociente p_ij / p_i = C_ij / (soma da linha i), e
por isso o PMI não muda com ele. Fica na conta para seguir a fórmula do
1.20.1 e do ``r/ppmi_reference.R`` passo a passo: não é defeito a corrigir.

O par vai em ordem de ponto de código das formas depois da NFC (``forma_a``
antes de ``forma_b``), e só o triângulo superior entra. Como p_i usa a linha e
p_j a coluna suavizada, o PPMI de (i, j) e o de (j, i) diferem quando alpha
é menor que 1. Entram os pares com PPMI > 0 (estrito) e C_ij de pelo menos
``min_cooc``, em ordem de PPMI decrescente, coocorrência decrescente,
``forma_a`` e ``forma_b``, e ficam os ``top`` primeiros. Ordem e corte usam o
valor exato, não o arredondado do CSV.

Este PMI não é o do RN-25 (``ngramas_rede``), que conta posições de n-grama,
não corta em zero e não suaviza.

As funções daqui não leem arquivo: quem lê o ``dtm.csv`` é o
``run_extras.py --what ppmi``.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from labiialex_pipeline.errors import ConfigError, MatrixError
from labiialex_pipeline.similitude import cooccurrence_matrix

#: Expoente padrão da suavização do contexto, o do labiia_lex 1.20.1.
ALPHA_PADRAO = 0.75
#: Maior alpha aceito: com 1 não há suavização.
ALPHA_MAXIMO = 1.0
#: Mínimo padrão de UCEs com as duas formas, o do labiia_lex 1.20.1.
MIN_COOC_PADRAO = 2
#: Pares gravados por padrão, o ``top_n`` do labiia_lex 1.20.1.
TOP_PADRAO = 200
#: Menor valor aceito para o ``--min-cooc`` e o ``--top``.
LIMITE_MINIMO = 1
#: Valores aceitos na matriz de presença.
VALORES_DA_MATRIZ = (0, 1)
#: Normalização das formas, a do pipeline (RN-01).
NORMALIZACAO = "NFC"
#: Cabeçalho, separador e casas decimais do CSV.
COLUNAS_DO_CSV = ("forma_a", "forma_b", "coocorrencia", "ppmi", "pmi")
SEPARADOR_DO_CSV = ";"
CASAS_DO_CSV = 6


@dataclass(frozen=True)
class ParDoPpmi:
    """Um par de formas da matriz.

    Attributes:
        forma_a: forma em NFC, antes de ``forma_b`` em ponto de código.
        forma_b: a outra forma, em NFC.
        coocorrencia: UCEs com as duas formas (C_ij).
        ppmi: max(0, pmi).
        pmi: log2(p_ij / (p_i p_j)), -Inf quando C_ij = 0.
    """

    forma_a: str
    forma_b: str
    coocorrencia: int
    ppmi: float
    pmi: float


@dataclass(frozen=True)
class ResultadoDoPpmi:
    """Pares selecionados e as contagens que o console mostra.

    Attributes:
        pares: os ``top`` primeiros pares que passam os cortes, em ordem.
        n_uces: linhas da matriz.
        n_formas: colunas da matriz.
        formas_sem_coocorrencia: formas sem nenhuma UCE em comum com outra
            (linha de soma zero), que ficam fora da conta.
        pares_com_coocorrencia: pares do triângulo superior com C_ij > 0.
        pares_que_passam: pares com PPMI > 0 e C_ij >= ``min_cooc``, antes do
            corte do ``top``.
    """

    pares: list[ParDoPpmi]
    n_uces: int
    n_formas: int
    formas_sem_coocorrencia: int
    pares_com_coocorrencia: int
    pares_que_passam: int


def validar_alpha(alpha: float) -> None:
    """Confere o expoente da suavização.

    Args:
        alpha: expoente da soma de cada coluna em p_j.

    Raises:
        ConfigError: alpha fora de (0, 1], infinito ou NaN.
    """
    # NaN falha nas duas comparações e o infinito na segunda
    if not 0 < alpha <= ALPHA_MAXIMO:
        raise ConfigError(f"o --alpha deve ser um número real maior que 0 e "
                          f"no máximo 1, e veio {alpha!r}")


def validar_opcoes(alpha: float, min_cooc: int, top: int) -> None:
    """Confere as opções da entrada antes de ler a matriz.

    Args:
        alpha: expoente da suavização do contexto.
        min_cooc: mínimo de UCEs com as duas formas.
        top: pares gravados.

    Raises:
        ConfigError: alpha fora de (0, 1], ``min_cooc`` ou ``top`` menor que 1.
    """
    validar_alpha(alpha)
    if min_cooc < LIMITE_MINIMO:
        raise ConfigError(f"o --min-cooc deve ser pelo menos {LIMITE_MINIMO}, "
                          f"e veio {min_cooc}")
    if top < LIMITE_MINIMO:
        raise ConfigError(f"o --top deve ser pelo menos {LIMITE_MINIMO}, "
                          f"e veio {top}")


def _conferir_matriz(
    matriz: np.ndarray, formas: Sequence[str] | None,
) -> np.ndarray:
    """Confere que a matriz é UCE x forma, com 0 e 1, uma coluna por forma.

    Args:
        matriz: matriz de presença.
        formas: forma de cada coluna, ou None para não conferir as colunas.

    Returns:
        A matriz como ``ndarray`` de inteiros.

    Raises:
        MatrixError: matriz sem duas dimensões, com valor fora de 0 e 1 ou com
            outro número de colunas.
    """
    matriz = np.asarray(matriz)
    if matriz.ndim != 2:
        raise MatrixError(f"a matriz de presença deve ter duas dimensões, e "
                          f"tem {matriz.ndim}")
    if formas is not None and matriz.shape[1] != len(formas):
        raise MatrixError(f"a matriz tem {matriz.shape[1]} colunas e "
                          f"{len(formas)} formas")
    if not np.isin(matriz, VALORES_DA_MATRIZ).all():
        raise MatrixError("a matriz de presença tem valor diferente de 0 e 1")
    return matriz.astype(np.int64)


def coocorrencia(matriz: np.ndarray) -> np.ndarray:
    """Coocorrência por UCE, C = BᵀB, com a diagonal zerada.

    Args:
        matriz: matriz binária UCE x forma.

    Returns:
        Matriz forma x forma de inteiros, simétrica, com C_ij = UCEs com as
        formas i e j e a diagonal 0.

    Raises:
        MatrixError: matriz sem duas dimensões ou com valor fora de 0 e 1.
    """
    binaria = _conferir_matriz(matriz, None)
    cooc, _ = cooccurrence_matrix(binaria)
    # contagens inteiras: a soma em ponto flutuante de 0 e 1 é exata
    cooc = np.rint(cooc).astype(np.int64)
    np.fill_diagonal(cooc, 0)
    return cooc


def _em_ordem_de_ponto_de_codigo(
    matriz: np.ndarray, formas: Sequence[str],
) -> tuple[np.ndarray, list[str]]:
    """Formas em NFC e colunas em ordem de ponto de código.

    Args:
        matriz: matriz binária UCE x forma.
        formas: forma de cada coluna.

    Returns:
        A matriz com as colunas reordenadas e as formas em NFC, na mesma
        ordem.

    Raises:
        MatrixError: matriz inválida ou duas colunas com a mesma forma em NFC.
    """
    binaria = _conferir_matriz(matriz, formas)
    em_nfc = [unicodedata.normalize(NORMALIZACAO, forma) for forma in formas]
    repetidas = sorted({forma for forma in em_nfc if em_nfc.count(forma) > 1})
    if repetidas:
        raise MatrixError(f"a matriz tem a mesma forma em mais de uma coluna "
                          f"depois da NFC: {', '.join(repetidas)}")
    ordem = sorted(range(len(em_nfc)), key=em_nfc.__getitem__)
    return binaria[:, ordem], [em_nfc[k] for k in ordem]


def pares_do_triangulo(
    matriz: np.ndarray, formas: Sequence[str], alpha: float, min_cooc: int = 0,
) -> list[ParDoPpmi]:
    """PMI e PPMI dos pares do triângulo superior, sem os cortes do PPMI.

    Com ``min_cooc`` 0 traz todos os pares, como a referência do R. A conta
    é feita par a par com ``math``, para que pares com as mesmas somas e a
    mesma coocorrência deem o mesmo valor bit a bit.

    Args:
        matriz: matriz binária UCE x forma, em qualquer ordem de linhas e
            colunas.
        formas: forma de cada coluna, em qualquer forma Unicode.
        alpha: expoente da suavização do contexto, em (0, 1].
        min_cooc: só os pares com C_ij de pelo menos este valor.

    Returns:
        Os pares (``forma_a`` antes de ``forma_b``) em ordem de ponto de
        código de ``forma_a`` e depois de ``forma_b``. Par com C_ij = 0 tem
        PMI -Inf e PPMI 0, sem dividir por zero.

    Raises:
        ConfigError: alpha fora de (0, 1] ou ``min_cooc`` negativo.
        MatrixError: matriz inválida ou forma repetida depois da NFC.
    """
    validar_alpha(alpha)
    if min_cooc < 0:
        raise ConfigError(f"a coocorrência mínima não pode ser negativa: "
                          f"{min_cooc}")
    binaria, nomes = _em_ordem_de_ponto_de_codigo(matriz, formas)
    return _pares(coocorrencia(binaria), nomes, alpha, min_cooc)


def _indices_dos_pares(
    cooc: np.ndarray, min_cooc: int,
) -> list[tuple[int, int]]:
    """Índices (i, j), i < j, com C_ij de pelo menos ``min_cooc``, em ordem."""
    if min_cooc == 0:
        n = cooc.shape[0]
        return [(i, j) for i in range(n) for j in range(i + 1, n)]
    linhas, colunas = np.nonzero(np.triu(cooc, k=1) >= min_cooc)
    return list(zip(linhas.tolist(), colunas.tolist()))


def _pares(
    cooc: np.ndarray, nomes: list[str], alpha: float, min_cooc: int,
) -> list[ParDoPpmi]:
    """Pares do triângulo superior sobre a coocorrência já ordenada.

    Args:
        cooc: coocorrência com a diagonal zerada, colunas em ponto de código.
        nomes: formas em NFC, na ordem das colunas.
        alpha: expoente da suavização do contexto.
        min_cooc: só os pares com C_ij de pelo menos este valor (0 ou mais).

    Returns:
        Os pares em ordem de ``forma_a`` e depois de ``forma_b``.
    """
    somas = [int(soma) for soma in cooc.sum(axis=1)]
    total = sum(somas)
    suaves = [float(soma) ** alpha for soma in somas]
    # soma corretamente arredondada: não depende da ordem das colunas
    soma_suave = math.fsum(suaves)
    pares = []
    # np.nonzero percorre a matriz por linha: a ordem já é a de forma_a e
    # depois de forma_b
    for i, j in _indices_dos_pares(cooc, min_cooc):
        c = int(cooc[i, j])
        if c == 0:
            # sem coocorrência (inclusive forma de linha de soma zero)
            pmi = -math.inf
        else:
            p_ij = c / total
            p_i = somas[i] / total
            p_j = suaves[j] / soma_suave
            pmi = math.log2(p_ij / (p_i * p_j))
        pares.append(ParDoPpmi(nomes[i], nomes[j], c, max(0.0, pmi), pmi))
    return pares


def _chave_da_ordem(par: ParDoPpmi) -> tuple[float, int, str, str]:
    """PPMI e coocorrência decrescentes, depois ``forma_a`` e ``forma_b``."""
    return (-par.ppmi, -par.coocorrencia, par.forma_a, par.forma_b)


def _passa(par: ParDoPpmi, min_cooc: int) -> bool:
    """PPMI > 0 estrito e coocorrência de pelo menos ``min_cooc``."""
    return par.ppmi > 0 and par.coocorrencia >= min_cooc


def selecionar_pares(
    pares: Sequence[ParDoPpmi], min_cooc: int, top: int,
) -> list[ParDoPpmi]:
    """Pares que passam os cortes, em ordem, e os ``top`` primeiros.

    Args:
        pares: pares de ``pares_do_triangulo``.
        min_cooc: mínimo de UCEs com as duas formas.
        top: pares que ficam.

    Returns:
        Os pares com PPMI > 0 e coocorrência de pelo menos ``min_cooc``, em
        ordem de PPMI decrescente, coocorrência decrescente, ``forma_a`` e
        ``forma_b`` (ponto de código), cortados em ``top``.
    """
    return sorted((p for p in pares if _passa(p, min_cooc)),
                  key=_chave_da_ordem)[:top]


def calcular_ppmi(
    matriz: np.ndarray, formas: Sequence[str], alpha: float, min_cooc: int,
    top: int,
) -> ResultadoDoPpmi:
    """PPMI dos pares de formas da matriz de presença.

    Matriz sem par que passe (uma forma, nenhuma UCE, nenhuma coocorrência)
    dá a lista vazia, sem erro: quem grava avisa.

    Args:
        matriz: matriz binária UCE x forma, em qualquer ordem de linhas e
            colunas.
        formas: forma de cada coluna, em qualquer forma Unicode.
        alpha: expoente da suavização do contexto, em (0, 1].
        min_cooc: mínimo de UCEs com as duas formas, 1 ou mais.
        top: pares que ficam, 1 ou mais.

    Returns:
        Os pares selecionados e as contagens da matriz.

    Raises:
        ConfigError: opção fora do intervalo.
        MatrixError: matriz inválida ou forma repetida depois da NFC.
    """
    validar_opcoes(alpha, min_cooc, top)
    binaria, nomes = _em_ordem_de_ponto_de_codigo(matriz, formas)
    cooc = coocorrencia(binaria)
    passam = [p for p in _pares(cooc, nomes, alpha, min_cooc)
              if _passa(p, min_cooc)]
    return ResultadoDoPpmi(
        pares=selecionar_pares(passam, min_cooc, top),
        n_uces=binaria.shape[0],
        n_formas=binaria.shape[1],
        formas_sem_coocorrencia=int((cooc.sum(axis=1) == 0).sum()),
        pares_com_coocorrencia=int((np.triu(cooc, k=1) > 0).sum()),
        pares_que_passam=len(passam),
    )


def texto_do_csv(pares: Sequence[ParDoPpmi]) -> str:
    """Texto do CSV dos pares, separador ``;``, LF e linha final.

    Args:
        pares: pares selecionados, já em ordem.

    Returns:
        O cabeçalho ``COLUNAS_DO_CSV`` e uma linha por par, com a
        coocorrência inteira e o PPMI e o PMI com seis casas.
    """
    linhas = [SEPARADOR_DO_CSV.join(COLUNAS_DO_CSV)]
    for par in pares:
        linhas.append(SEPARADOR_DO_CSV.join((
            par.forma_a, par.forma_b, str(par.coocorrencia),
            f"{par.ppmi:.{CASAS_DO_CSV}f}", f"{par.pmi:.{CASAS_DO_CSV}f}")))
    return "\n".join(linhas) + "\n"
