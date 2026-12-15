"""Associações de palavra-chave por G2 sobre a presença na UCE.

O IRaMuTeQ 0.8a7 não tem colocação por G2. A ideia (G2 de Dunning sobre a
presença na UCE, de 1 a 6 termos focais) vem do
``keyword_associations_analysis.py`` do labiia_lex 1.20.1, reescrita sem
copiar código. A definição é própria do projeto e está no README (seção
Associações de palavra-chave por G2).

Unidade: as UCEs da matriz (``dtm.csv``), N = número de linhas. Evento:
presença da forma ativa. Para o foco f e cada outra forma c da matriz,
a = UCEs com f e c, b = f sem c, c' = c sem f, d = nenhuma das duas.
``g2`` = 2 soma O ln(O / E) sobre a tabela 2x2 (``ngramas_rede.g2_tabela``),
E = (a + b)(a + c') / N, sinal ``+`` quando a >= E e ``-`` quando a < E, e
``p_valor`` = cauda superior da qui-quadrado com 1 grau de liberdade. Entram
os dois sinais.
"""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

import numpy as np

from labiialex_pipeline.errors import ConfigError
from labiialex_pipeline.ngramas_rede import g2_tabela

#: Máximo de termos focais numa chamada.
MAX_FOCAIS = 6
#: Separador dos termos no ``--query``.
SEPARADOR_DOS_FOCOS = ","
#: Menor valor aceito para K e para a frequência mínima.
LIMITE_MINIMO = 1
#: Sinal da atração (ou independência, a = E) e da repulsão.
SINAL_ATRACAO = "+"
SINAL_REPULSAO = "-"
#: Forma de normalização Unicode do desempate (ordem de ponto de código).
NORMALIZACAO = "NFC"
#: Cabeçalho do CSV de cada foco.
COLUNAS_DAS_ASSOCIACOES: tuple[str, ...] = (
    "foco", "colocado", "g2", "sinal", "conjunto", "n_foco", "n_colocado",
    "n_uce", "esperado", "p_valor",
)
#: Separador do CSV.
SEPARADOR_DO_CSV = ";"
#: Casas decimais do ``g2`` e do ``esperado``; algarismos do ``p_valor``.
CASAS_DAS_ASSOCIACOES = 6
ALGARISMOS_DO_P_VALOR = 6


@dataclass(frozen=True)
class Associacao:
    """Tabela 2x2 e G2 de um par foco x colocado.

    Attributes:
        foco: forma focal, como está na matriz.
        colocado: outra forma da matriz.
        conjunto: a, UCEs com as duas formas.
        n_foco: a + b, UCEs com o foco.
        n_colocado: a + c', UCEs com o colocado.
        n_uce: N, UCEs da matriz.
        esperado: E = n_foco x n_colocado / N, o esperado da célula a.
        g2: razão de verossimilhança da tabela 2x2, sem corte em zero.
        sinal: ``+`` quando a >= E, ``-`` quando a < E.
        p_valor: cauda superior da qui-quadrado com 1 grau de liberdade.
    """

    foco: str
    colocado: str
    conjunto: int
    n_foco: int
    n_colocado: int
    n_uce: int
    esperado: float
    g2: float
    sinal: str
    p_valor: float

    @property
    def tabela(self) -> tuple[int, int, int, int]:
        """As células a, b, c' e d da tabela 2x2."""
        a = self.conjunto
        b = self.n_foco - a
        c = self.n_colocado - a
        return a, b, c, self.n_uce - a - b - c


def separar_focos(consulta: str) -> list[str]:
    """Termos focais do ``--query``, separados por vírgula.

    Args:
        consulta: o ``--query`` como veio da linha de comando.

    Returns:
        Os termos sem espaço nas pontas, na ordem, sem os vazios.

    Raises:
        ConfigError: nenhum termo, ou mais de ``MAX_FOCAIS``.
    """
    termos = [t.strip() for t in consulta.split(SEPARADOR_DOS_FOCOS) if t.strip()]
    if not termos:
        raise ConfigError(
            "informe --query com 1 a "
            f"{MAX_FOCAIS} termos separados por vírgula para as associações")
    if len(termos) > MAX_FOCAIS:
        raise ConfigError(
            f"--query com {len(termos)} termos; as associações aceitam até "
            f"{MAX_FOCAIS}")
    return termos


def _p_valor(g2: float) -> float:
    """Cauda superior da qui-quadrado com 1 grau de liberdade.

    Com 1 grau de liberdade, P(X > x) = erfc(raiz(x / 2)). Um ``g2`` negativo
    da ordem de 1e-15 conta como 0 só aqui, e o p-valor sai 1.
    """
    return math.erfc(math.sqrt(max(g2, 0.0) / 2))


def associar_foco(
    matriz: np.ndarray, formas: Sequence[str], foco: str,
) -> list[Associacao]:
    """G2 do foco com cada outra forma da matriz binária.

    Args:
        matriz: UCE x forma, 0 ou 1 (presença da forma ativa).
        formas: forma de cada coluna, na ordem da matriz.
        foco: forma focal, uma das ``formas``.

    Returns:
        Uma associação por outra forma, na ordem das colunas, sem corte.

    Raises:
        ConfigError: foco fora da matriz ou matriz sem UCE.
    """
    if foco not in formas:
        raise ConfigError(f"o foco {foco!r} está fora da matriz")
    presenca = np.asarray(matriz) > 0
    n_uce = int(presenca.shape[0])
    if n_uce == 0:
        raise ConfigError("a matriz não tem UCE para as associações")
    coluna_do_foco = presenca[:, list(formas).index(foco)]
    n_foco = int(coluna_do_foco.sum())
    conjuntos = presenca[coluna_do_foco].sum(axis=0)
    totais = presenca.sum(axis=0)
    associacoes = []
    for indice, colocado in enumerate(formas):
        if colocado == foco:
            continue
        a, n_colocado = int(conjuntos[indice]), int(totais[indice])
        b, c = n_foco - a, n_colocado - a
        esperado = n_foco * n_colocado / n_uce
        g2 = g2_tabela(a, b, c, n_uce - a - b - c)
        associacoes.append(Associacao(
            foco=foco, colocado=colocado, conjunto=a, n_foco=n_foco,
            n_colocado=n_colocado, n_uce=n_uce, esperado=esperado, g2=g2,
            sinal=SINAL_ATRACAO if a >= esperado else SINAL_REPULSAO,
            p_valor=_p_valor(g2),
        ))
    return associacoes


def _chave_de_desempate(associacao: Associacao) -> str:
    """Colocado em NFC, para o empate por ordem de ponto de código."""
    return unicodedata.normalize(NORMALIZACAO, associacao.colocado)


def selecionar_associacoes(
    associacoes: Iterable[Associacao], top: int, min_freq: int,
) -> list[Associacao]:
    """Colocados que chegam à frequência mínima, depois os K de maior G2.

    Args:
        associacoes: saída de ``associar_foco``.
        top: K, quantos colocados ficam.
        min_freq: mínimo de UCEs com o colocado.

    Returns:
        Até K associações, do maior ``g2`` para o menor, com os dois sinais e
        o empate decidido pelo colocado em ordem de ponto de código (NFC).

    Raises:
        ConfigError: K ou frequência mínima menores que ``LIMITE_MINIMO``.
    """
    if top < LIMITE_MINIMO or min_freq < LIMITE_MINIMO:
        raise ConfigError(
            f"--top e --min-freq devem ser inteiros a partir de {LIMITE_MINIMO}: "
            f"--top {top}, --min-freq {min_freq}")
    candidatas = [a for a in associacoes if a.n_colocado >= min_freq]
    candidatas.sort(key=lambda a: (-a.g2, _chave_de_desempate(a)))
    return candidatas[:top]


def _decimal(valor: float) -> str:
    """Valor com ``CASAS_DAS_ASSOCIACOES`` casas, sem o sinal de um zero.

    Um ``g2`` da ordem de -1e-15 arredonda para ``-0.000000``, e o R do
    fixture grava -0 como 0. Só a escrita muda: o valor guardado não é
    cortado.
    """
    texto = f"{valor:.{CASAS_DAS_ASSOCIACOES}f}"
    return texto[1:] if texto.startswith("-") and float(texto) == 0 else texto


def linhas_do_csv(associacoes: Iterable[Associacao]) -> list[str]:
    """Linhas do CSV de um foco, com o cabeçalho.

    Args:
        associacoes: as associações selecionadas, na ordem de gravação.

    Returns:
        O cabeçalho e uma linha por associação, sem quebra de linha. ``g2`` e
        ``esperado`` com seis casas (zero negativo sai sem sinal),
        ``p_valor`` com seis algarismos (``%g``).
    """
    linhas = [SEPARADOR_DO_CSV.join(COLUNAS_DAS_ASSOCIACOES)]
    for a in associacoes:
        campos = (
            a.foco, a.colocado, _decimal(a.g2), a.sinal,
            str(a.conjunto), str(a.n_foco), str(a.n_colocado), str(a.n_uce),
            _decimal(a.esperado),
            f"{a.p_valor:.{ALGARISMOS_DO_P_VALOR}g}",
        )
        linhas.append(SEPARADOR_DO_CSV.join(campos))
    return linhas
