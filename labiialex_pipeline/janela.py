"""Janela deslizante de termos: evolução de termos ao longo do corpus.

O IRaMuTeQ 0.8a7 não tem esta análise. A ideia (Rolling Window: uma janela
de tamanho fixo desliza com passo fixo e conta os termos de interesse em cada
posição) vem do ``rolling_window.py`` do labiia_lex 1.20.1, inspirado no
Lexos, reescrita sem copiar código. A definição é própria do projeto e está
no README (seção Janela deslizante de termos).

Para uma janela de ``tamanho`` lemas e um ``passo``:

- A sequência é a dos lemas ativos, na ordem do texto, com o estado do lema
  da preparação (RN-11). Todo lema ativo ocupa uma posição.
- Posições e janelas contam a partir de 1. A janela k cobre de
  ``inicio = 1 + (k - 1) x passo`` até ``fim = inicio + tamanho - 1``,
  inclusive, e só existe quando ``fim <= n`` (só janelas inteiras). Os lemas
  depois do fim da última janela são a cauda e ficam fora.
- Unidade com menos lemas que o tamanho vira uma janela única, de 1 a n
  (precedente do RN-32). Unidade sem lema ativo não tem janela.
- No modo ``por_uci`` (padrão) a unidade é a UCI e a janela não atravessa a
  fronteira entre UCIs. No modo ``global`` a unidade é o corpus concatenado
  na ordem dos documentos, como no 1.20.1, e o ``uci_id`` da janela lista as
  UCIs que ela toca, separadas por ``|``.
- ``contagem`` é o número de posições da janela cujo lema é igual ao termo,
  ``proporcao`` é a contagem dividida pelo tamanho efetivo da janela
  (``fim - inicio + 1``) e ``presenca`` é 1 quando a contagem passa de 0.

As funções daqui não leem o corpus: quem monta as sequências a partir da
pasta preparada é o ``run_janela.py``.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass
from itertools import accumulate

from labiialex_pipeline.errors import JanelaError

#: Modos da janela: por UCI (padrão, não atravessa a fronteira) e global.
MODO_POR_UCI = "por_uci"
MODO_GLOBAL = "global"
MODOS: tuple[str, ...] = (MODO_POR_UCI, MODO_GLOBAL)
#: Termos aceitos no ``--termos``, como nas associações.
MAX_TERMOS = 6
#: Separador dos termos no ``--termos``.
SEPARADOR_DOS_TERMOS = ","
#: Separador das UCIs tocadas por uma janela do modo global.
SEPARADOR_DAS_UCIS = "|"
#: Forma normal dos termos e dos lemas comparados.
FORMA_NORMAL = "NFC"
#: Menor tamanho e menor passo aceitos, em lemas.
MINIMO = 1
#: Colunas do CSV longo, na ordem.
COLUNAS: tuple[str, ...] = (
    "uci_id", "janela", "inicio", "fim", "termo", "contagem", "proporcao",
    "presenca")


@dataclass(frozen=True)
class TermoResolvido:
    """Termo do ``--termos`` e a forma (lema) com que ele casa."""

    termo: str
    forma: str


@dataclass(frozen=True)
class Janela:
    """Uma janela, com a contagem de cada termo na ordem dos termos."""

    uci_id: str
    numero: int
    inicio: int
    fim: int
    contagens: tuple[int, ...]


@dataclass(frozen=True)
class Cobertura:
    """Lemas dentro e fora das janelas de uma unidade."""

    uci_id: str
    n_lemas: int
    n_janelas: int
    janela_unica: bool
    lemas_cobertos: int
    lemas_nao_cobertos: int


@dataclass(frozen=True)
class Fronteira:
    """Posições (base 1, inclusivas) de uma UCI na sequência concatenada."""

    uci_id: str
    inicio: int
    fim: int


@dataclass(frozen=True)
class ResultadoDaJanela:
    """Janelas, cobertura e fronteiras de uma rodada."""

    modo: str
    tamanho: int
    passo: int
    termos: tuple[str, ...]
    janelas: list[Janela]
    cobertura: list[Cobertura]
    fronteiras: list[Fronteira]
    n_janelas_que_atravessam: int


def _nfc(texto: str) -> str:
    """O texto em NFC."""
    return unicodedata.normalize(FORMA_NORMAL, texto)


def validar_tamanho_e_passo(tamanho: int, passo: int) -> None:
    """Confere o tamanho e o passo da janela.

    Args:
        tamanho: o ``--tamanho``, em lemas.
        passo: o ``--passo``, em lemas.

    Raises:
        JanelaError: tamanho ou passo menor que 1, ou passo maior que o
            tamanho (deixaria lemas entre janelas sem cobertura).
    """
    if tamanho < MINIMO:
        raise JanelaError(f"o --tamanho deve ser pelo menos {MINIMO}; veio {tamanho}")
    if passo < MINIMO:
        raise JanelaError(f"o --passo deve ser pelo menos {MINIMO}; veio {passo}")
    if passo > tamanho:
        raise JanelaError(
            f"o --passo ({passo}) é maior que o --tamanho ({tamanho}); os "
            "lemas entre duas janelas ficariam fora de todas. Use um passo de "
            "no máximo o tamanho.")


def separar_termos(texto: str) -> list[str]:
    """Separa o ``--termos`` pela vírgula, em NFC e sem os espaços das pontas.

    Args:
        texto: o ``--termos`` como veio da linha de comando.

    Returns:
        Os termos não vazios, na ordem.

    Raises:
        JanelaError: nenhum termo ou mais de ``MAX_TERMOS``.
    """
    termos = [_nfc(t.strip()) for t in texto.split(SEPARADOR_DOS_TERMOS)]
    termos = [t for t in termos if t]
    if not termos:
        raise JanelaError("informe de 1 a 6 termos no --termos, separados por "
                          "vírgula")
    if len(termos) > MAX_TERMOS:
        raise JanelaError(f"o --termos aceita até {MAX_TERMOS} termos; vieram "
                          f"{len(termos)}")
    return termos


def resolver_termos(
    termos: Sequence[str],
    resolver: Callable[[str], str],
    vocabulario: Collection[str],
) -> tuple[list[TermoResolvido], list[str]]:
    """Forma de cada termo, resolvida como no KWIC, e os avisos.

    Args:
        termos: termos do ``--termos``.
        resolver: termo para forma (forma de busca e lema do dicionário).
        vocabulario: lemas ativos do corpus.

    Returns:
        Os termos que entram, sem forma repetida e na ordem, e os avisos dos
        termos fora dos lemas ativos ou repetidos, sem o marcador ``>>>``.

    Raises:
        JanelaError: nenhum termo está entre os lemas ativos.
    """
    resolvidos: list[TermoResolvido] = []
    avisos: list[str] = []
    for termo in termos:
        forma = _nfc(resolver(termo))
        if forma not in vocabulario:
            avisos.append(f"o termo {termo!r} (forma {forma!r}) está fora dos "
                          "lemas ativos do corpus; a janela segue sem ele.")
        elif forma in {r.forma for r in resolvidos}:
            avisos.append(f"o termo {termo!r} repete a forma {forma!r}; entra "
                          "uma vez só.")
        else:
            resolvidos.append(TermoResolvido(termo=termo, forma=forma))
    if not resolvidos:
        raise JanelaError("nenhum dos termos do --termos está entre os lemas "
                          "ativos do corpus")
    return resolvidos, avisos


def limites_das_janelas(n: int, tamanho: int, passo: int) -> list[tuple[int, int]]:
    """Início e fim (base 1, inclusivos) das janelas de uma sequência.

    Args:
        n: lemas da sequência.
        tamanho: tamanho da janela.
        passo: passo entre inícios.

    Returns:
        Os pares, em ordem. Vazio sem lema, ``[(1, n)]`` com n menor que o
        tamanho.
    """
    if n == 0:
        return []
    if n < tamanho:
        return [(1, n)]
    return [(inicio, inicio + tamanho - 1)
            for inicio in range(1, n - tamanho + 2, passo)]


def _janelas_da_unidade(
    rotulo: str, lemas: Sequence[str], ids: Sequence[str],
    termos: Sequence[str], tamanho: int, passo: int,
) -> tuple[list[Janela], Cobertura]:
    """Janelas e cobertura de uma sequência (uma UCI ou o corpus inteiro).

    A contagem vem da soma acumulada da presença de cada termo.

    Args:
        rotulo: ``uci_id`` da cobertura (vazio no modo global).
        lemas: lemas ativos da unidade, em NFC.
        ids: UCI de cada lema.
        termos: formas dos termos, em NFC.
        tamanho: tamanho da janela.
        passo: passo.

    Returns:
        As janelas e a cobertura.
    """
    limites = limites_das_janelas(len(lemas), tamanho, passo)
    acumuladas = [
        [0, *accumulate(int(lema == termo) for lema in lemas)] for termo in termos]
    janelas = []
    for numero, (inicio, fim) in enumerate(limites, start=1):
        tocadas = SEPARADOR_DAS_UCIS.join(dict.fromkeys(ids[inicio - 1: fim]))
        janelas.append(Janela(
            uci_id=tocadas, numero=numero, inicio=inicio, fim=fim,
            contagens=tuple(a[fim] - a[inicio - 1] for a in acumuladas)))
    cobertos = limites[-1][1] if limites else 0
    cobertura = Cobertura(
        uci_id=rotulo, n_lemas=len(lemas),
        n_janelas=len(limites), janela_unica=0 < len(lemas) < tamanho,
        lemas_cobertos=cobertos, lemas_nao_cobertos=len(lemas) - cobertos)
    return janelas, cobertura


def calcular_janelas(
    unidades: Sequence[tuple[str, Sequence[str]]],
    termos: Sequence[str],
    tamanho: int,
    passo: int,
    modo: str = MODO_POR_UCI,
) -> ResultadoDaJanela:
    """Conta os termos em cada janela, por UCI ou no corpus concatenado.

    Args:
        unidades: ``(uci_id, lemas ativos)`` de cada UCI, na ordem do corpus.
        termos: formas dos termos, na ordem da saída.
        tamanho: tamanho da janela, em lemas.
        passo: passo, em lemas.
        modo: ``MODO_POR_UCI`` ou ``MODO_GLOBAL``.

    Returns:
        As janelas, a cobertura de cada unidade (uma linha por UCI no modo
        por UCI, uma só no global) e as fronteiras das UCIs na sequência
        concatenada.

    Raises:
        JanelaError: modo desconhecido, tamanho ou passo inválidos, ou
            nenhum lema ativo em nenhuma UCI.
    """
    if modo not in MODOS:
        raise JanelaError(f"modo desconhecido {modo!r}; use um de {MODOS}")
    validar_tamanho_e_passo(tamanho, passo)
    formas = tuple(_nfc(t) for t in termos)
    sequencias = [(uci_id, [_nfc(lema) for lema in lemas])
                  for uci_id, lemas in unidades]
    if not any(lemas for _, lemas in sequencias):
        raise JanelaError("nenhum lema ativo no corpus; não há janela a contar")
    fronteiras = []
    posicao = 0
    for uci_id, lemas in sequencias:
        if lemas:
            fronteiras.append(Fronteira(uci_id, posicao + 1, posicao + len(lemas)))
        posicao += len(lemas)
    janelas: list[Janela] = []
    cobertura: list[Cobertura] = []
    if modo == MODO_POR_UCI:
        for uci_id, lemas in sequencias:
            das_uci, cob = _janelas_da_unidade(
                uci_id, lemas, [uci_id] * len(lemas), formas, tamanho, passo)
            janelas.extend(das_uci)
            cobertura.append(cob)
    else:
        todos = [lema for _, lemas in sequencias for lema in lemas]
        ids = [uci_id for uci_id, lemas in sequencias for _ in lemas]
        janelas, cob = _janelas_da_unidade("", todos, ids, formas, tamanho, passo)
        cobertura.append(cob)
    return ResultadoDaJanela(
        modo=modo, tamanho=tamanho, passo=passo, termos=formas, janelas=janelas,
        cobertura=cobertura, fronteiras=fronteiras,
        n_janelas_que_atravessam=sum(
            SEPARADOR_DAS_UCIS in j.uci_id for j in janelas))


def linhas_do_csv(resultado: ResultadoDaJanela) -> list[tuple]:
    """Linhas do CSV longo, uma por janela e termo, na ordem de ``COLUNAS``.

    A proporção sai com ``repr`` (o menor texto que volta ao mesmo float).

    Args:
        resultado: o cálculo.

    Returns:
        As linhas, na ordem das janelas e dos termos.
    """
    linhas = []
    for janela in resultado.janelas:
        efetivo = janela.fim - janela.inicio + 1
        for termo, contagem in zip(resultado.termos, janela.contagens):
            linhas.append((janela.uci_id, janela.numero, janela.inicio,
                           janela.fim, termo, contagem, repr(contagem / efetivo),
                           int(contagem > 0)))
    return linhas
