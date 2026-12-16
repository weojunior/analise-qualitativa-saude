"""Candidatos a expressão multipalavra a partir das formas de superfície.

O IRaMuTeQ 0.8a7 não detecta candidatos: aplica o dicionário fixo
``expression_pt.txt`` e conta segmentos repetidos sem índice de associação. A
ideia de exigir borda sem palavra vazia vem do ``multiword_candidates.py`` do
labiia_lex 1.20.1, reescrita sem copiar código. A definição é própria do
projeto e está no README (seção Candidatos a expressão multipalavra).

Sequência: os tokens de superfície de cada UCE (``Uce.tokens``), na ordem do
texto, com as palavras vazias, sem atravessar UCE. O ``Uce.tokens`` não traz
pontuação nem número, então ``pares_da_uce`` retokeniza o texto da UCE pelo
``corpus.text_tokens_by_clause`` e põe uma marca de quebra (token sem letra)
em cada sinal de pontuação (``.?!:;,``), reticências e número, com os mesmos
tokens do ``Uce.tokens``. O marcador de anonimização (a regra do
``Preprocessor.is_active``) também vira marca de quebra. Token sem letra ou
com sublinhado (expressão já fundida) quebra a sequência e não entra em
n-grama. As contagens, as margens por posição, o ``pmi`` e o ``g2`` vêm do
``ngramas_rede.associar_ngramas`` sobre todas as posições de n-grama dessas
sequências, antes do filtro de borda. A diferença para a rede de n-gramas é a
sequência: lá são as formas ativas, que pulam as palavras vazias.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from labiialex_pipeline.corpus import Uce, text_tokens_by_clause
from labiialex_pipeline.errors import NgramaError
from labiialex_pipeline.ngramas_rede import associar_ngramas, rotulo_ngrama
from labiialex_pipeline.preprocess import Preprocessor

#: Tamanhos dos candidatos, na ordem de gravação.
TAMANHOS_DOS_CANDIDATOS: tuple[int, ...] = (2, 3)
#: Marca de expressão já fundida ou de marcador: o token quebra a sequência.
MARCA_DE_EXPRESSAO = "_"
#: Token sem letra posto no lugar de pontuação, número e reticências.
MARCA_DE_QUEBRA = "."
#: Sinais que abrem um trecho novo no ``text_tokens_by_clause``.
SEPARADORES_DE_TRECHO = ".?!:;,"
#: Número e reticências, que o ``text_tokens_by_clause`` não separa. O número
#: segue o ``\d+`` do corte em UCEs, que encerra a fusão das expressões.
NUMERO = re.compile(r"\d+")
NUMERO_OU_RETICENCIAS = re.compile(r"\d+|\.\.\.")
#: Menor valor aceito para K e para a frequência mínima.
LIMITE_MINIMO = 1
#: Forma de normalização Unicode da expressão (ordem de ponto de código).
NORMALIZACAO = "NFC"
#: Cabeçalho do CSV dos candidatos.
COLUNAS_DOS_CANDIDATOS: tuple[str, ...] = (
    "expressao", "n", "frequencia", "n_uce", "pmi", "g2",
)
#: Separador do CSV.
SEPARADOR_DO_CSV = ";"
#: Casas decimais do ``pmi`` e do ``g2`` no CSV.
CASAS_DOS_CANDIDATOS = 6


@dataclass(frozen=True)
class Candidato:
    """Contagens e índices de um n-grama de superfície.

    Attributes:
        ngrama: tokens do n-grama, na ordem do texto.
        total: N, número de posições de n-grama das sequências.
        frequencia: quantas vezes o n-grama ocorre.
        n_uce: quantas UCEs têm ao menos uma ocorrência.
        pmi: informação mútua pontual, em base 2, com margens por posição.
        g2: razão de verossimilhança da tabela 2x2 (só bigramas).
        borda_ativa: o primeiro e o último token são formas ativas.
    """

    ngrama: tuple[str, ...]
    total: int
    frequencia: int
    n_uce: int
    pmi: float
    g2: float | None
    borda_ativa: bool

    @property
    def n(self) -> int:
        """Tamanho do n-grama."""
        return len(self.ngrama)

    @property
    def expressao(self) -> str:
        """Tokens separados por um espaço, em NFC."""
        return rotulo_ngrama(self.ngrama)


def _quebra(token: str) -> bool:
    """Token sem letra ou com sublinhado, que encerra a sequência."""
    return MARCA_DE_EXPRESSAO in token or not any(c.isalpha() for c in token)


def quebrar_sequencias(
    tokens: Sequence[tuple[str, bool]],
) -> list[list[tuple[str, bool]]]:
    """Sequências contíguas de uma UCE, sem os tokens que quebram.

    Args:
        tokens: (token, ativo) da UCE, na ordem do texto.

    Returns:
        As sequências não vazias, na ordem do texto.
    """
    sequencias: list[list[tuple[str, bool]]] = [[]]
    for token, ativo in tokens:
        if _quebra(token):
            sequencias.append([])
        else:
            sequencias[-1].append((token, ativo))
    return [s for s in sequencias if s]


def _trechos(
    texto: str, processor: Preprocessor, corte: re.Pattern[str],
) -> list[list[str]]:
    """Tokens de cada trecho do texto entre os cortes e os separadores."""
    trechos: list[list[str]] = []
    for parte in corte.split(texto):
        tokens, numeros = text_tokens_by_clause(
            parte, processor, SEPARADORES_DE_TRECHO)
        por_trecho: dict[int, list[str]] = {}
        for token, numero in zip(tokens, numeros):
            por_trecho.setdefault(numero, []).append(token)
        trechos.extend(por_trecho[numero] for numero in sorted(por_trecho))
    return trechos


def _juntar(trechos: list[list[str]]) -> list[str]:
    """Tokens dos trechos, na ordem, sem as marcas de quebra."""
    return [token for trecho in trechos for token in trecho]


def _e_marcador(token: str, processor: Preprocessor) -> bool:
    """Marcador de anonimização, pela mesma regra do ``is_active``.

    O ``Preprocessor.is_active`` trata como marcador o token que começa pelo
    ``anon_prefix`` e não está no dicionário (``preprocess.py``, primeiro
    filtro). A regra é repetida aqui porque o ``preprocess.py`` não a expõe.
    """
    prefixo = processor.cfg.anon_prefix
    return bool(prefixo) and token.startswith(prefixo) and not (
        processor.lex.is_known(token))


def pares_da_uce(uce: Uce, processor: Preprocessor) -> list[tuple[str, bool]]:
    """(token, ativo) da UCE, com uma marca de quebra entre os trechos.

    O texto da UCE é retokenizado com as expressões do estudo e cortado em
    número, reticências e ``SEPARADORES_DE_TRECHO``. Os tokens, sem as marcas,
    são os do ``Uce.tokens``. O marcador de anonimização vira marca de
    quebra, para não entrar no meio de um trigrama. Uma expressão do estudo
    pode atravessar reticências (o corte em UCEs não as conta); nesse caso a
    UCE é cortada só em número e separador, que encerram a fusão.

    Args:
        uce: UCE da segmentação da preparação.
        processor: ``Preprocessor`` da preparação, com o estado dos lemas.

    Returns:
        Os pares na ordem do texto, com ``(MARCA_DE_QUEBRA, False)`` entre os
        trechos e no lugar de cada marcador.

    Raises:
        NgramaError: os tokens dos trechos não reproduzem o ``Uce.tokens``.
    """
    trechos = _trechos(uce.text, processor, NUMERO_OU_RETICENCIAS)
    if _juntar(trechos) != uce.tokens:
        trechos = _trechos(uce.text, processor, NUMERO)
    if _juntar(trechos) != uce.tokens:
        # sem o uce_id: ele começa pelo nome do documento
        raise NgramaError(
            "os trechos do texto da UCE não reproduzem os tokens dela")
    pares: list[tuple[str, bool]] = []
    for trecho in trechos:
        if pares:
            pares.append((MARCA_DE_QUEBRA, False))
        pares.extend(
            (MARCA_DE_QUEBRA, False) if _e_marcador(token, processor)
            else (token, processor.is_active(token))
            for token in trecho)
    return pares


def _estados_das_formas(
    uces: Sequence[Sequence[tuple[str, bool]]],
) -> dict[str, bool]:
    """Estado ativo de cada forma, que não pode variar entre ocorrências.

    Raises:
        NgramaError: a mesma forma aparece ativa e inativa.
    """
    estados: dict[str, bool] = {}
    for uce in uces:
        for token, ativo in uce:
            if _quebra(token):
                continue
            if estados.setdefault(token, ativo) != ativo:
                raise NgramaError(
                    f"a forma {token!r} aparece ativa e inativa; o estado "
                    "ativo é da forma")
    return estados


def associar_candidatos(
    uces: Sequence[Sequence[tuple[str, bool]]], n: int,
) -> list[Candidato]:
    """Todos os n-gramas de superfície das UCEs, com contagens e índices.

    Args:
        uces: (token, ativo) de cada UCE, na ordem do texto.
        n: 2 (bigramas) ou 3 (trigramas).

    Returns:
        Um candidato por n-grama distinto, com e sem borda ativa, na ordem de
        ``ordenar_candidatos``. Lista vazia quando nenhuma sequência tem n
        tokens.

    Raises:
        NgramaError: ``n`` fora de ``TAMANHOS_DOS_CANDIDATOS`` ou forma com
            dois estados.
    """
    if n not in TAMANHOS_DOS_CANDIDATOS:
        raise NgramaError(
            f"candidatos a expressão com n = {n}; use "
            f"{' ou '.join(map(str, TAMANHOS_DOS_CANDIDATOS))}")
    estados = _estados_das_formas(uces)
    sequencias: list[list[str]] = []
    n_uce: Counter[tuple[str, ...]] = Counter()
    for uce in uces:
        desta_uce: set[tuple[str, ...]] = set()
        for sequencia in quebrar_sequencias(uce):
            tokens = [token for token, _ in sequencia]
            sequencias.append(tokens)
            desta_uce.update(tuple(tokens[i: i + n])
                             for i in range(len(tokens) - n + 1))
        n_uce.update(desta_uce)
    candidatos = [
        Candidato(
            ngrama=a.ngrama, total=a.total, frequencia=a.frequencia,
            n_uce=n_uce[a.ngrama], pmi=a.pmi, g2=a.g2,
            borda_ativa=estados[a.ngrama[0]] and estados[a.ngrama[-1]],
        )
        for a in associar_ngramas(sequencias, n)
    ]
    return ordenar_candidatos(candidatos)


def _chave_de_ordem(candidato: Candidato) -> tuple[int, int, str]:
    """Frequência e ``n_uce`` decrescentes, depois a expressão em NFC."""
    return (-candidato.frequencia, -candidato.n_uce,
            unicodedata.normalize(NORMALIZACAO, candidato.expressao))


def ordenar_candidatos(candidatos: Iterable[Candidato]) -> list[Candidato]:
    """Candidatos na ordem de gravação, que não depende da ordem recebida.

    Args:
        candidatos: candidatos de um mesmo tamanho.

    Returns:
        Frequência decrescente, ``n_uce`` decrescente e expressão em ordem de
        ponto de código depois da NFC. ``pmi`` e ``g2`` não decidem a ordem.
    """
    return sorted(candidatos, key=_chave_de_ordem)


def selecionar_candidatos(
    candidatos: Iterable[Candidato], top: int, min_freq: int,
) -> list[Candidato]:
    """Candidatos de borda ativa na frequência mínima, os K primeiros.

    Args:
        candidatos: saída de ``associar_candidatos``, de um tamanho só.
        top: K, quantos candidatos ficam.
        min_freq: frequência mínima do n-grama.

    Returns:
        Até K candidatos, na ordem de ``ordenar_candidatos``.

    Raises:
        NgramaError: K ou frequência mínima menores que ``LIMITE_MINIMO``.
    """
    if top < LIMITE_MINIMO or min_freq < LIMITE_MINIMO:
        raise NgramaError(
            f"--top e --min-freq devem ser inteiros a partir de {LIMITE_MINIMO}: "
            f"--top {top}, --min-freq {min_freq}")
    filtrados = [c for c in candidatos
                 if c.borda_ativa and c.frequencia >= min_freq]
    return ordenar_candidatos(filtrados)[:top]


def _decimal(valor: float) -> str:
    """Valor com ``CASAS_DOS_CANDIDATOS`` casas, sem o sinal de um zero.

    Um valor da ordem de -1e-15 arredonda para ``-0.000000``, e o R grava -0
    como 0. Só a escrita muda: o valor guardado não é cortado.
    """
    texto = f"{valor:.{CASAS_DOS_CANDIDATOS}f}"
    return texto[1:] if texto.startswith("-") and float(texto) == 0 else texto


def linhas_do_csv(candidatos: Iterable[Candidato]) -> list[str]:
    """Linhas do CSV dos candidatos, com o cabeçalho.

    Args:
        candidatos: bigramas e depois trigramas, na ordem de gravação.

    Returns:
        O cabeçalho e uma linha por candidato, sem quebra de linha. ``pmi`` e
        ``g2`` com seis casas (zero negativo sai sem sinal), ``g2`` vazio nos
        trigramas.
    """
    linhas = [SEPARADOR_DO_CSV.join(COLUNAS_DOS_CANDIDATOS)]
    for c in candidatos:
        campos = (
            c.expressao, str(c.n), str(c.frequencia), str(c.n_uce),
            _decimal(c.pmi), "" if c.g2 is None else _decimal(c.g2),
        )
        linhas.append(SEPARADOR_DO_CSV.join(campos))
    return linhas


def linhas_do_txt(candidatos: Iterable[Candidato]) -> list[str]:
    """Uma expressão por linha, no formato do ``--expressions``.

    Args:
        candidatos: bigramas e depois trigramas, na ordem de gravação.

    Returns:
        Os tokens de cada candidato separados por um espaço, em NFC.
    """
    return [c.expressao for c in candidatos]
