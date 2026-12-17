"""Análise de conceitos com dicionário manual: frequência e rede de conceitos.

O IRaMuTeQ 0.8a7 não tem análise de conceitos. A ideia (dicionário manual de
palavra para conceito, janela deslizante dentro do segmento, par de conceitos
com +1 por janela) vem do modo manual do ``cca_analysis.py`` do labiia_lex
1.20.1, reescrita sem copiar código. A definição é própria do projeto e está
no README (seção Conceitos com dicionário manual).

O pesquisador escreve um CSV ``conceito;termo``. Cada termo vira a forma da
matriz pelo mesmo caminho do ``--query`` das associações, e cada forma fica
num conceito só. Para uma janela de w lemas:

- A sequência de cada UCE é a dos lemas ativos, na ordem do texto. Todo lema
  ativo ocupa uma posição, tenha ou não conceito.
- Uma UCE de n lemas tem ``n - w + 1`` janelas, que começam em 1, 2, ... e
  deslizam de 1 em 1. Com n menor que w, a UCE vale como uma janela só, e
  sem lema nenhum não tem janela. A janela não atravessa UCE.
- Em cada janela vale o conjunto dos conceitos presentes. Cada par de
  conceitos distintos do conjunto ganha 1. Conceito repetido conta uma vez e
  nunca forma par consigo mesmo.
- ``ocorrencias`` de um conceito conta as posições com lema dele, e
  ``n_uce`` as UCEs com pelo menos uma dessas posições.

Os nomes dos conceitos ficam em NFC e a ordem é a dos pontos de código
(``sorted`` do Python), não a do idioma. As funções daqui não leem o corpus:
quem monta as sequências a partir da pasta preparada é o
``run_extras.py --what conceitos``.
"""

from __future__ import annotations

import csv
import unicodedata
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from labiialex_pipeline.errors import ConfigError
from labiialex_pipeline.preprocess import read_config_text
from labiialex_pipeline.similitude_exportacao import GrafoExportado

#: Janela quando o ``--janela`` não é dado, em lemas ativos.
JANELA_PADRAO = 10
#: Menor janela aceita: com 1 lema não há par.
JANELA_MINIMA = 2
#: Cabeçalho obrigatório do dicionário de conceitos.
COLUNAS_DO_DICIONARIO: tuple[str, str] = ("conceito", "termo")
#: Separador do dicionário. A vírgula vale quando o cabeçalho não tem o
#: ponto e vírgula.
SEPARADOR_PREFERIDO = ";"
SEPARADOR_ALTERNATIVO = ","
#: Caracteres que o nome do conceito não pode ter, porque quebram o CSV de
#: saída, que é separado por ponto e vírgula e não usa aspas.
PROIBIDOS_NO_CONCEITO: tuple[str, ...] = (";", '"')
#: Categoria Unicode dos caracteres de controle, que o XML do GEXF não aceita.
CATEGORIA_DE_CONTROLE = "Cc"
#: Forma de normalização dos nomes dos conceitos.
FORMA_NORMAL = "NFC"
#: Cabeçalhos dos CSV de saída.
COLUNAS_DA_FREQUENCIA: tuple[str, ...] = (
    "conceito", "n_termos", "ocorrencias", "n_uce")
COLUNAS_DAS_ARESTAS: tuple[str, ...] = ("conceito_a", "conceito_b", "janelas")
#: Separador dos CSV de saída.
SEPARADOR_DA_SAIDA = ";"
#: Primeira linha de dados do arquivo (a 1 é o cabeçalho).
PRIMEIRA_LINHA = 1


@dataclass(frozen=True)
class TermoDoDicionario:
    """Um par do dicionário de conceitos, com a linha do arquivo (de 1 em diante)."""

    linha: int
    conceito: str
    termo: str


@dataclass(frozen=True)
class DicionarioResolvido:
    """Dicionário depois da resolução dos termos para as formas da matriz.

    Attributes:
        conceito_da_forma: conceito de cada forma da matriz.
        linhas_fora: linhas dos termos cuja forma está fora da matriz.
        conceitos_fora: primeira linha de cada conceito sem termo na matriz.
    """

    conceito_da_forma: dict[str, str]
    linhas_fora: tuple[int, ...]
    conceitos_fora: tuple[int, ...]


@dataclass(frozen=True)
class FrequenciaDoConceito:
    """Uma linha do ``conceitos_frequencia.csv``."""

    conceito: str
    n_termos: int
    ocorrencias: int
    n_uce: int


@dataclass(frozen=True)
class ArestaDeConceitos:
    """Uma linha do ``conceitos_arestas.csv``: ``conceito_a`` < ``conceito_b``."""

    conceito_a: str
    conceito_b: str
    janelas: int


@dataclass(frozen=True)
class RedeDeConceitos:
    """Resultado da análise de conceitos.

    Attributes:
        frequencias: uma por conceito, em ordem de ponto de código.
        arestas: pares com ``janelas`` > 0, em ordem de ``janelas``
            decrescente e depois dos nomes.
        n_uces: UCEs da entrada.
        n_janelas: janelas somadas sobre as UCEs.
    """

    frequencias: list[FrequenciaDoConceito]
    arestas: list[ArestaDeConceitos]
    n_uces: int
    n_janelas: int


# --------------------------------------------------------------- leitura

def ler_dicionario(caminho: str | Path) -> list[TermoDoDicionario]:
    """Lê o CSV ``conceito;termo`` do pesquisador.

    O arquivo passa pelo ``read_config_text`` (UTF-8, BOM descartado, RTF
    recusado, NFKC). Linhas vazias são ignoradas. A primeira linha preenchida
    é o cabeçalho ``conceito;termo``, sem diferença de maiúsculas, e dá o
    separador: ponto e vírgula, ou vírgula quando não há ponto e vírgula.
    Células vazias no fim da linha, que o Excel grava, são ignoradas. O
    conceito sai em NFC, sem espaço nas pontas e com as maiúsculas do arquivo.

    Args:
        caminho: arquivo do dicionário de conceitos.

    Returns:
        Os pares na ordem do arquivo, com o número da linha.

    Raises:
        ConfigError: arquivo ausente, ilegível, em RTF ou fora do UTF-8, sem o
            cabeçalho, com linha que não traz o par conceito e termo, ou com
            conceito que tem ponto e vírgula, aspas ou caractere de controle.
            A mensagem dá o número da linha, sem o conteúdo dela.
    """
    linhas = [(numero, texto) for numero, texto in enumerate(
        read_config_text(caminho).splitlines(), start=PRIMEIRA_LINHA)
        if texto.strip()]
    if not linhas:
        raise _erro_de_cabecalho()
    _, cabecalho = linhas[0]
    separador = (SEPARADOR_PREFERIDO if SEPARADOR_PREFERIDO in cabecalho
                 else SEPARADOR_ALTERNATIVO)
    if tuple(c.lower() for c in _celulas(cabecalho, separador)) != (
            COLUNAS_DO_DICIONARIO):
        raise _erro_de_cabecalho()
    return [_termo_da_linha(numero, texto, separador)
            for numero, texto in linhas[1:]]


def _celulas(texto: str, separador: str) -> list[str]:
    """Células da linha, sem espaço nas pontas e sem as vazias do fim."""
    celulas = [c.strip() for c in next(csv.reader([texto], delimiter=separador))]
    while celulas and not celulas[-1]:
        celulas.pop()
    return celulas


def _termo_da_linha(numero: int, texto: str, separador: str) -> TermoDoDicionario:
    """Par de uma linha de dados do dicionário.

    Raises:
        ConfigError: a linha não tem duas células preenchidas, ou o conceito
            tem um caractere de ``PROIBIDOS_NO_CONCEITO`` ou de controle.
    """
    celulas = _celulas(texto, separador)
    if len(celulas) != len(COLUNAS_DO_DICIONARIO) or not all(celulas):
        raise ConfigError(
            f"a linha {numero} do dicionário de conceitos não traz o par "
            f"conceito{separador}termo, com as duas colunas preenchidas")
    conceito, termo = celulas
    if any(c in conceito for c in PROIBIDOS_NO_CONCEITO):
        raise ConfigError(
            f"o conceito da linha {numero} do dicionário de conceitos tem "
            "ponto e vírgula ou aspas, que o CSV de saída não aceita")
    if any(unicodedata.category(c) == CATEGORIA_DE_CONTROLE for c in conceito):
        raise ConfigError(
            f"o conceito da linha {numero} do dicionário de conceitos tem "
            "caractere de controle, que o GEXF não aceita")
    return TermoDoDicionario(numero, _nfc(conceito), termo)


def _erro_de_cabecalho() -> ConfigError:
    """Erro do dicionário sem o cabeçalho ``conceito;termo``."""
    return ConfigError(
        "o dicionário de conceitos precisa da primeira linha "
        f"{SEPARADOR_PREFERIDO.join(COLUNAS_DO_DICIONARIO)}")


def _nfc(texto: str) -> str:
    """O texto em ``FORMA_NORMAL``."""
    return unicodedata.normalize(FORMA_NORMAL, texto)


# ------------------------------------------------------------- resolução

def resolver_dicionario(
    termos: Sequence[TermoDoDicionario],
    resolver: Callable[[str], str],
    vocabulario: Collection[str],
) -> DicionarioResolvido:
    """Leva cada termo à forma da matriz e confere o dicionário.

    Args:
        termos: pares do ``ler_dicionario``.
        resolver: forma da matriz de um termo. No pipeline é o
            ``lemma(query_form(termo))``, como no ``--query`` das associações.
        vocabulario: formas da matriz.

    Returns:
        O conceito de cada forma da matriz, as linhas dos termos fora dela e
        a primeira linha de cada conceito que ficou sem termo.

    Raises:
        ConfigError: dois termos de conceitos diferentes caem na mesma forma,
            dentro ou fora da matriz, ou nenhum termo cai na matriz. A
            mensagem dá as linhas, sem o termo nem o conceito.
    """
    primeira: dict[str, TermoDoDicionario] = {}
    formas: list[str] = []
    for termo in termos:
        forma = resolver(termo.termo)
        anterior = primeira.setdefault(forma, termo)
        if anterior.conceito != termo.conceito:
            raise ConfigError(
                f"as linhas {anterior.linha} e {termo.linha} do dicionário de "
                "conceitos levam termos de conceitos diferentes à mesma forma; "
                "cada forma entra num conceito só")
        formas.append(forma)
    conceito_da_forma = {forma: termo.conceito for forma, termo in zip(formas, termos)
                         if forma in vocabulario}
    if not conceito_da_forma:
        raise ConfigError("nenhum termo do dicionário de conceitos está na "
                          "matriz; nada foi gravado")
    linhas_fora = tuple(termo.linha for forma, termo in zip(formas, termos)
                        if forma not in vocabulario)
    com_termo = set(conceito_da_forma.values())
    inicio: dict[str, int] = {}
    for termo in termos:
        inicio.setdefault(termo.conceito, termo.linha)
    conceitos_fora = tuple(linha for conceito, linha in inicio.items()
                           if conceito not in com_termo)
    return DicionarioResolvido(conceito_da_forma, linhas_fora, conceitos_fora)


# --------------------------------------------------------------- cálculo

def contar_janelas(n: int, janela: int) -> int:
    """Número de janelas de uma UCE de n lemas.

    Args:
        n: lemas ativos da UCE.
        janela: tamanho da janela.

    Returns:
        ``n - janela + 1`` quando n alcança a janela, 1 quando a UCE é menor
        que ela e 0 quando a UCE não tem lema.
    """
    if n == 0:
        return 0
    return max(n - janela + 1, 1)


def validar_janela(janela: int) -> None:
    """Confere o tamanho da janela.

    Args:
        janela: tamanho da janela, em lemas.

    Raises:
        ConfigError: janela menor que ``JANELA_MINIMA``.
    """
    if janela < JANELA_MINIMA:
        raise ConfigError(f"a janela precisa de {JANELA_MINIMA} lemas ou mais "
                          f"(recebeu {janela})")


def analisar_conceitos(
    sequencias: Iterable[Sequence[str]],
    conceito_da_forma: Mapping[str, str],
    janela: int,
) -> RedeDeConceitos:
    """Frequência de cada conceito e janelas com cada par de conceitos.

    Args:
        sequencias: lemas ativos de cada UCE, na ordem do texto.
        conceito_da_forma: conceito de cada forma. ``n_termos`` conta as
            formas de cada conceito neste mapa.
        janela: tamanho da janela, em lemas.

    Returns:
        A rede, com todos os conceitos do mapa, inclusive os sem ocorrência.

    Raises:
        ConfigError: janela menor que ``JANELA_MINIMA``.
    """
    validar_janela(janela)
    mapa = {forma: _nfc(conceito) for forma, conceito in conceito_da_forma.items()}
    n_termos = Counter(mapa.values())
    ocorrencias: Counter[str] = Counter()
    n_uce: Counter[str] = Counter()
    pares: Counter[tuple[str, str]] = Counter()
    n_uces = n_janelas = 0
    for lemas in sequencias:
        posicoes = [mapa.get(lema) for lema in lemas]
        presentes = [c for c in posicoes if c is not None]
        ocorrencias.update(presentes)
        n_uce.update(set(presentes))
        n_uces += 1
        total = contar_janelas(len(posicoes), janela)
        n_janelas += total
        for inicio in range(total):
            conjunto = {c for c in posicoes[inicio:inicio + janela] if c is not None}
            pares.update(combinations(sorted(conjunto), 2))
    frequencias = [
        FrequenciaDoConceito(c, n_termos[c], ocorrencias[c], n_uce[c])
        for c in sorted(n_termos)]
    arestas = [ArestaDeConceitos(a, b, n) for (a, b), n in
               sorted(pares.items(), key=lambda item: (-item[1], item[0]))]
    return RedeDeConceitos(frequencias, arestas, n_uces, n_janelas)


# ----------------------------------------------------------------- saídas

def texto_da_frequencia(rede: RedeDeConceitos) -> str:
    """Texto do ``conceitos_frequencia.csv``, com o cabeçalho e LF.

    Args:
        rede: resultado de ``analisar_conceitos``.

    Returns:
        O cabeçalho ``COLUNAS_DA_FREQUENCIA`` e uma linha por conceito, na
        ordem de ``rede.frequencias``, cada linha terminada em ``\\n``.
    """
    linhas = [SEPARADOR_DA_SAIDA.join(COLUNAS_DA_FREQUENCIA)]
    linhas += [SEPARADOR_DA_SAIDA.join(
        (f.conceito, str(f.n_termos), str(f.ocorrencias), str(f.n_uce)))
        for f in rede.frequencias]
    return "".join(f"{linha}\n" for linha in linhas)


def texto_das_arestas(rede: RedeDeConceitos) -> str:
    """Texto do ``conceitos_arestas.csv``, com o cabeçalho e LF.

    Args:
        rede: resultado de ``analisar_conceitos``.

    Returns:
        O cabeçalho ``COLUNAS_DAS_ARESTAS`` e uma linha por par, na ordem de
        ``rede.arestas``, cada linha terminada em ``\\n``. Sem par, só o
        cabeçalho.
    """
    linhas = [SEPARADOR_DA_SAIDA.join(COLUNAS_DAS_ARESTAS)]
    linhas += [SEPARADOR_DA_SAIDA.join((a.conceito_a, a.conceito_b, str(a.janelas)))
               for a in rede.arestas]
    return "".join(f"{linha}\n" for linha in linhas)


def grafo_dos_conceitos(rede: RedeDeConceitos) -> GrafoExportado:
    """Grafo para o GEXF: conceito como forma, ocorrências e janelas como peso.

    Args:
        rede: resultado de ``analisar_conceitos``.

    Returns:
        Um nó por conceito, na ordem das frequências, sem comunidades, e uma
        aresta por par, na ordem das arestas.
    """
    posicao = {f.conceito: k for k, f in enumerate(rede.frequencias)}
    return GrafoExportado(
        formas=[f.conceito for f in rede.frequencias],
        frequencias=[f.ocorrencias for f in rede.frequencias],
        comunidades=None,
        arestas=[(posicao[a.conceito_a], posicao[a.conceito_b], float(a.janelas))
                 for a in rede.arestas])
