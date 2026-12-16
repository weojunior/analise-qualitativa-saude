"""Keyness de dois grupos: o que distingue um alvo de uma referência.

O IRaMuTeQ 0.8a7 não tem keyness. A ideia (alvo contra o resto, G2 ou
qui-quadrado com sinal) vem do ``keyness_extra.py`` e do
``keyness_quanteda.R`` do labiia_lex 1.20.1, que chamam o
``quanteda.textstats::textstat_keyness``. Aqui a conta é reescrita em Python
para dar o mesmo que o ``textstat_keyness`` do 0.97.2 a 1e-10, conferido
contra o ``tests/fixtures/keyness``.

Para cada forma, a tabela 2x2 de ocorrências é: a = no alvo, b = na
referência, c = tokens do alvo menos a, d = tokens da referência menos b,
N = a + b + c + d e E = (a + b)(a + c) / N, o esperado de a. Os tokens de
cada grupo são somados depois do corte da frequência mínima, como o
``dfm_trim`` antes do ``textstat_keyness``.

- Sinal: + quando a > E (estrito), - nos outros casos, inclusive a = E.
- ``lr``: G2 = 2 soma O ln(O / E + 1e-9) nas quatro células. O epsilon
  dentro do logaritmo é o do pacote e deixa o G2 cerca de 4,5e-7 acima do
  exato (o ``ngramas_rede.g2_tabela`` é o exato).
- ``chi2``: N (|ad - bc| - N delta)^2 / ((a + b)(c + d)(a + c)(b + d)).
- Yates do pacote (``yates`` e ``padrao``): delta = 0,5 só quando
  |ad - bc| >= N / 2 e algum dos quatro esperados é menor que 5. Senão é 0.
  No ``lr`` as células andam delta na direção que aproxima de E.
- Williams (só ``lr``): o G2 sem Yates dividido por q.
- p-valor: 1 - F(|estatística|) da qui-quadrado com 1 grau de liberdade,
  como o pacote. Acima de cerca de 78 dá exatamente 0.

As funções daqui não leem o corpus: quem soma as ocorrências de cada grupo a
partir da pasta preparada é o ``run_extras.py --what keyness``.
"""

from __future__ import annotations

import math
import unicodedata
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass

from labiialex_pipeline.errors import ConfigError

#: Medidas aceitas: G2 (razão de verossimilhança) e qui-quadrado de Pearson.
MEDIDAS = ("lr", "chi2")
#: Medida padrão, a do labiia_lex 1.20.1.
MEDIDA_PADRAO = "lr"
#: Correções aceitas. ``padrao`` é o ``correction = "default"`` do pacote,
#: que no 0.97.2 equivale ao ``yates`` nas duas medidas (medido no R).
CORRECOES = ("padrao", "nenhuma", "yates", "williams")
CORRECAO_PADRAO = "padrao"
#: Correções que aplicam o Yates condicional do pacote.
CORRECOES_COM_YATES = ("padrao", "yates")
#: Correção que o qui-quadrado não aceita: o pacote multiplica por q.
CORRECAO_SO_DO_LR = "williams"
#: Frequência total mínima da forma (alvo mais referência), como o 1.20.1.
MIN_FREQ_PADRAO = 3
#: Formas que precisam passar o corte: com uma só, c + d = 0.
MINIMO_DE_FORMAS = 2
#: Formas de cada lado mostradas no console.
TOP_PADRAO = 20
#: Constante que o pacote soma dentro do logaritmo do G2.
EPSILON_DO_LOG = 1e-9
#: Deslocamento de cada célula na correção de Yates.
DELTA_DE_YATES = 0.5
#: Com algum esperado abaixo deste valor o Yates do pacote pode ligar.
ESPERADO_MINIMO_DE_YATES = 5.0
#: Divisor do termo da correção de Williams (6N).
DIVISOR_DE_WILLIAMS = 6.0
#: Escala da frequência relativa.
POR_MILHAO = 1_000_000
#: Valor de cada lado da coluna ``lado``.
LADO_ALVO = "alvo"
LADO_REFERENCIA = "referencia"
#: Cabeçalho do CSV.
COLUNAS_DO_CSV = ("forma", "estatistica", "p_valor", "n_alvo", "n_referencia",
                  "por_milhao_alvo", "por_milhao_referencia", "lado")
#: Casas decimais da estatística e das taxas no CSV.
CASAS_DO_CSV = 6
#: Algarismos significativos do p-valor no CSV.
ALGARISMOS_DO_P_VALOR = 6
#: Normalização das formas, a do pipeline (RN-01).
NORMALIZACAO = "NFC"


@dataclass(frozen=True)
class FormaDoKeyness:
    """Uma forma na comparação do alvo com a referência.

    Attributes:
        forma: forma em NFC.
        estatistica: G2 ou qui-quadrado, com o sinal de a > E.
        p_valor: 1 - F(|estatistica|) da qui-quadrado com 1 grau de liberdade.
        n_alvo: ocorrências no alvo.
        n_referencia: ocorrências na referência.
        por_milhao_alvo: ocorrências por milhão de tokens do alvo.
        por_milhao_referencia: ocorrências por milhão de tokens da referência.
        lado: ``alvo`` quando a > E, ``referencia`` nos outros casos.
    """

    forma: str
    estatistica: float
    p_valor: float
    n_alvo: int
    n_referencia: int
    por_milhao_alvo: float
    por_milhao_referencia: float
    lado: str


@dataclass(frozen=True)
class ResultadoDoKeyness:
    """Formas ordenadas e as margens da comparação.

    Attributes:
        formas: em ordem de estatística decrescente (com sinal) e, no empate,
            de ponto de código da forma.
        tokens_alvo: ocorrências do alvo depois do corte.
        tokens_referencia: ocorrências da referência depois do corte.
        formas_cortadas: formas com ocorrência e frequência total abaixo do
            mínimo.
        min_freq: frequência total mínima usada.
    """

    formas: list[FormaDoKeyness]
    tokens_alvo: int
    tokens_referencia: int
    formas_cortadas: int
    min_freq: int


def _validar_medida_e_correcao(medida: str, correcao: str) -> None:
    """Confere a medida e a correção (ver ``validar_opcoes``)."""
    if medida not in MEDIDAS:
        raise ConfigError(f"medida desconhecida {medida!r}; use "
                          f"{' ou '.join(MEDIDAS)}")
    if correcao not in CORRECOES:
        raise ConfigError(f"correção desconhecida {correcao!r}; use "
                          f"{', '.join(CORRECOES)}")
    if correcao == CORRECAO_SO_DO_LR and medida != "lr":
        raise ConfigError(
            "a correção williams só vale com a medida lr: no chi2 o "
            "quanteda.textstats 0.97.2 multiplica a estatística por q")


def validar_opcoes(medida: str, correcao: str, min_freq: int) -> None:
    """Confere a medida, a correção e a frequência mínima.

    Args:
        medida: ``lr`` ou ``chi2``.
        correcao: uma de ``CORRECOES``.
        min_freq: frequência total mínima da forma.

    Raises:
        ConfigError: medida ou correção desconhecida, ``williams`` com
            ``chi2`` ou frequência mínima menor que 1.
    """
    _validar_medida_e_correcao(medida, correcao)
    if min_freq < 1:
        raise ConfigError("a frequência mínima precisa ser 1 ou mais")


def acima_do_esperado(a: int, b: int, c: int, d: int) -> bool:
    """Se a > E, com E = (a + b)(a + c) / N, comparado em inteiros.

    Args:
        a: ocorrências da forma no alvo.
        b: ocorrências da forma na referência.
        c: outras ocorrências do alvo.
        d: outras ocorrências da referência.

    Returns:
        True quando a passa do esperado (estrito). A conta em inteiros dá o
        mesmo que a divisão em ponto flutuante do pacote, porque a é inteiro e
        a = E só quando aN = (a + b)(a + c).
    """
    return a * (a + b + c + d) > (a + b) * (a + c)


def _esperados(a: int, b: int, c: int, d: int) -> tuple[float, ...]:
    """Esperado de cada célula (a, b, c, d) sob independência."""
    n = a + b + c + d
    return ((a + b) * (a + c) / n, (a + b) * (b + d) / n,
            (c + d) * (a + c) / n, (c + d) * (b + d) / n)


def delta_de_yates(a: int, b: int, c: int, d: int) -> float:
    """Deslocamento de Yates do pacote, condicional.

    Args:
        a: ocorrências da forma no alvo.
        b: ocorrências da forma na referência.
        c: outras ocorrências do alvo.
        d: outras ocorrências da referência.

    Returns:
        0,5 quando |ad - bc| >= N / 2 e algum esperado é menor que 5, e 0
        nos outros casos.
    """
    n = a + b + c + d
    if abs(a * d - b * c) < n / 2:
        return 0.0
    if min(_esperados(a, b, c, d)) < ESPERADO_MINIMO_DE_YATES:
        return DELTA_DE_YATES
    return 0.0


def fator_de_williams(a: int, b: int, c: int, d: int) -> float:
    """Fator q da correção de Williams, como o pacote o calcula.

    Args:
        a: ocorrências da forma no alvo.
        b: ocorrências da forma na referência.
        c: outras ocorrências do alvo.
        d: outras ocorrências da referência.

    Returns:
        1 quando alguma célula é zero. Senão
        1 + (N/(a+b) + N/(c+d) - 1)(N/(a+c) + N/(b+d) - 1) / (6N).
    """
    if a * b * c * d == 0:
        return 1.0
    n = a + b + c + d
    linhas = n / (a + b) + n / (c + d) - 1.0
    colunas = n / (a + c) + n / (b + d) - 1.0
    return 1.0 + linhas * colunas / (DIVISOR_DE_WILLIAMS * n)


def _g2_do_pacote(a: float, b: float, c: float, d: float) -> float:
    """G2 com o epsilon dentro do logaritmo, sem sinal.

    Uma célula com observado 0 soma 0 (0 vezes um logaritmo finito).
    """
    esperados = _esperados(a, b, c, d)
    termos = [observado * math.log(observado / esperado + EPSILON_DO_LOG)
              for observado, esperado in zip((a, b, c, d), esperados)]
    return 2.0 * sum(termos)


def _g2_com_yates(a: int, b: int, c: int, d: int, delta: float) -> float:
    """G2 do pacote com as células deslocadas em direção ao esperado."""
    passo = -delta if a * d - b * c > 0 else delta
    return _g2_do_pacote(a + passo, b - passo, c - passo, d + passo)


def _qui2_do_pacote(a: int, b: int, c: int, d: int, delta: float) -> float:
    """Qui-quadrado de Pearson com o Yates do pacote, sem sinal."""
    n = a + b + c + d
    numerador = n * (abs(a * d - b * c) - n * delta) ** 2
    return numerador / ((a + b) * (c + d) * (a + c) * (b + d))


def estatistica_da_tabela(
    a: int, b: int, c: int, d: int, medida: str, correcao: str,
) -> float:
    """Estatística com sinal de uma tabela 2x2, como o ``textstat_keyness``.

    Args:
        a: ocorrências da forma no alvo.
        b: ocorrências da forma na referência.
        c: outras ocorrências do alvo.
        d: outras ocorrências da referência.
        medida: ``lr`` ou ``chi2``.
        correcao: uma de ``CORRECOES`` (``williams`` só com ``lr``).

    Returns:
        O G2 ou o qui-quadrado, positivo quando a > E e negativo nos outros
        casos (a = E dá -0,0 no ``chi2`` e o resíduo do epsilon no ``lr``).

    Raises:
        ConfigError: combinação inválida (``validar_opcoes``).
    """
    _validar_medida_e_correcao(medida, correcao)
    sinal = 1.0 if acima_do_esperado(a, b, c, d) else -1.0
    delta = delta_de_yates(a, b, c, d) if correcao in CORRECOES_COM_YATES else 0.0
    if medida == "chi2":
        return sinal * _qui2_do_pacote(a, b, c, d, delta)
    valor = _g2_com_yates(a, b, c, d, delta) if delta else _g2_do_pacote(a, b, c, d)
    if correcao == CORRECAO_SO_DO_LR:
        valor /= fator_de_williams(a, b, c, d)
    return sinal * valor


def p_valor(estatistica: float) -> float:
    """p-valor do pacote: 1 - F(|estatística|), qui-quadrado com 1 g.l.

    Com 1 grau de liberdade, F(x) = 1 - erfc(raiz(x / 2)). A subtração
    repete a perda de dígitos do ``1 - pchisq`` do pacote: acima de cerca de
    50 o valor se afasta da cauda superior e acima de cerca de 78 dá 0.

    Args:
        estatistica: G2 ou qui-quadrado, com sinal.

    Returns:
        O p-valor.
    """
    acumulada = 1.0 - math.erfc(math.sqrt(abs(estatistica) / 2.0))
    return 1.0 - acumulada


def _somar_em_nfc(contagens: Mapping[str, int]) -> Counter[str]:
    """Contagens por forma em NFC, somando as grafias que viram a mesma."""
    soma: Counter[str] = Counter()
    for forma, n in contagens.items():
        soma[unicodedata.normalize(NORMALIZACAO, forma)] += n
    return soma


def calcular_keyness(
    n_alvo: Mapping[str, int], n_referencia: Mapping[str, int],
    medida: str = MEDIDA_PADRAO, correcao: str = CORRECAO_PADRAO,
    min_freq: int = MIN_FREQ_PADRAO,
) -> ResultadoDoKeyness:
    """Keyness de cada forma do alvo contra a referência.

    Args:
        n_alvo: ocorrências de cada forma no alvo.
        n_referencia: ocorrências de cada forma na referência.
        medida: ``lr`` ou ``chi2``.
        correcao: uma de ``CORRECOES``.
        min_freq: frequência total mínima (alvo mais referência) da forma.

    Returns:
        As formas que passam o corte, ordenadas, e as margens. A ordem de
        entrada das formas e a grafia NFC ou NFD não mudam o resultado.

    Raises:
        ConfigError: opção inválida, alvo ou referência sem token depois do
            corte, ou menos de duas formas depois do corte. A mensagem traz
            só contagens.
    """
    validar_opcoes(medida, correcao, min_freq)
    alvo, referencia = _somar_em_nfc(n_alvo), _somar_em_nfc(n_referencia)
    totais = {forma: alvo[forma] + referencia[forma]
              for forma in set(alvo) | set(referencia)}
    mantidas = sorted(forma for forma, total in totais.items() if total >= min_freq)
    cortadas = sum(1 for total in totais.values() if 0 < total < min_freq)
    tokens_alvo = sum(alvo[forma] for forma in mantidas)
    tokens_referencia = sum(referencia[forma] for forma in mantidas)
    if tokens_alvo == 0:
        raise ConfigError(f"o alvo fica sem token com a frequência mínima "
                          f"{min_freq} ({len(mantidas)} formas mantidas)")
    if tokens_referencia == 0:
        raise ConfigError(f"a referência fica sem token com a frequência mínima "
                          f"{min_freq} ({len(mantidas)} formas mantidas)")
    if len(mantidas) < MINIMO_DE_FORMAS:
        # com uma forma, c = d = 0 e a margem c + d zera o esperado de d
        raise ConfigError(f"só {len(mantidas)} forma passa a frequência mínima "
                          f"{min_freq}; o keyness precisa de pelo menos "
                          f"{MINIMO_DE_FORMAS}")
    formas = []
    for forma in mantidas:
        a, b = alvo[forma], referencia[forma]
        tabela = (a, b, tokens_alvo - a, tokens_referencia - b)
        valor = estatistica_da_tabela(*tabela, medida, correcao)
        formas.append(FormaDoKeyness(
            forma=forma, estatistica=valor, p_valor=p_valor(valor),
            n_alvo=a, n_referencia=b,
            por_milhao_alvo=a / tokens_alvo * POR_MILHAO,
            por_milhao_referencia=b / tokens_referencia * POR_MILHAO,
            lado=LADO_ALVO if acima_do_esperado(*tabela) else LADO_REFERENCIA))
    # estatística decrescente; no empate, ponto de código (mantidas já em NFC)
    formas.sort(key=lambda f: (-f.estatistica, f.forma))
    return ResultadoDoKeyness(
        formas=formas, tokens_alvo=tokens_alvo,
        tokens_referencia=tokens_referencia, formas_cortadas=cortadas,
        min_freq=min_freq)


def _decimal(valor: float) -> str:
    """Seis casas, com o zero sempre sem sinal (-0.000000 vira 0.000000)."""
    texto = f"{valor:.{CASAS_DO_CSV}f}"
    return texto.lstrip("-") if float(texto) == 0 else texto


def texto_do_csv(resultado: ResultadoDoKeyness) -> str:
    """Texto do CSV do keyness, separador ``;``, LF e linha final.

    Args:
        resultado: saída de ``calcular_keyness``.

    Returns:
        O cabeçalho ``COLUNAS_DO_CSV`` e uma linha por forma, na ordem do
        resultado. Estatística e taxas com seis casas, p-valor com seis
        algarismos significativos, zero sem sinal.
    """
    linhas = [";".join(COLUNAS_DO_CSV)]
    for f in resultado.formas:
        linhas.append(";".join((
            f.forma, _decimal(f.estatistica),
            f"{f.p_valor:.{ALGARISMOS_DO_P_VALOR}g}", str(f.n_alvo),
            str(f.n_referencia), _decimal(f.por_milhao_alvo),
            _decimal(f.por_milhao_referencia), f.lado)))
    return "\n".join(linhas) + "\n"


def formas_do_console(
    resultado: ResultadoDoKeyness, top: int,
) -> tuple[list[FormaDoKeyness], list[FormaDoKeyness]]:
    """Formas de cada lado que o console mostra.

    Args:
        resultado: saída de ``calcular_keyness``.
        top: quantas de cada lado.

    Returns:
        As ``top`` primeiras do lado do alvo, na ordem do resultado, e as
        ``top`` de estatística mais negativa do lado da referência, da mais
        negativa para a menos negativa.
    """
    do_alvo = [f for f in resultado.formas if f.lado == LADO_ALVO]
    da_referencia = [f for f in reversed(resultado.formas)
                     if f.lado == LADO_REFERENCIA]
    return do_alvo[:top], da_referencia[:top]
