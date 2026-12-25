"""Concordâncias KWIC (keyword in context) com casamento consistente.

Corrige a divergência do original (concordancer.py sem dobra de acentos vs
kwic_engine.py com dobra): aqui o casamento é por LEMA por padrão, sensível a
acento (preserva pares mínimos do pt-BR), com modos alternativos explícitos.

O texto e a consulta passam pelas expressões do estudo (usuário e léxico), como
na matriz: "plano de saúde" e "plano_de_saúde" acham a expressão, e "plano" não
conta as ocorrências de dentro dela. A consulta de várias palavras que não é
expressão acha a sequência de palavras seguidas no texto.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from .corpus import Uci, text_tokens, text_tokens_by_clause
from .errors import ConfigError
from .expressoes import NUMERO, SEPARADORES_DE_TRECHO
from .lexique import Lexique
from .nome_de_arquivo import cortar_nome
from .preprocess import Preprocessor
from .tokenize import normalize_text, strip_accents, tokenize

#: Prefixo do nome do CSV da concordância.
KWIC_FILE_PREFIX: str = "kwic_"

#: Janela de contexto (tokens à esquerda/direita) padrão.
DEFAULT_WINDOW: int = 6

#: Modo em que a consulta é uma expressão regular casada com a forma inteira.
MODO_REGEX: str = "regex"

#: Modos de casamento aceitos pela concordância.
KWIC_MODES: tuple[str, ...] = ("lemma", "exact", MODO_REGEX)

#: Modo de casamento padrão do ``run_kwic.py`` e do ``run_all.py``.
DEFAULT_KWIC_MODE: str = "lemma"

#: Forma normal da consulta no nome do arquivo. Em NFC, a consulta digitada em
#: NFD (teclado do macOS, texto colado de PDF) dá o mesmo nome que em NFC.
QUERY_FILE_FORM: str = "NFC"

#: O que não é letra, dígito ou sublinhado no nome do arquivo vira ``_``.
_OUTSIDE_FILE_NAME = re.compile(r"[^\w]+")

#: Caracteres da expressão regular que entram no nome do arquivo. O resto da
#: expressão fica representado só pelo hash, e o nome não passa do limite de
#: 255 bytes dos sistemas de arquivos.
REGEX_STEM_MAX: int = 40

#: Hexadecimais do SHA-256 da expressão regular no nome do arquivo.
REGEX_HASH_CHARS: int = 8

MSG_CONSULTA_VAZIA = (
    "a consulta do --query está vazia. Informe uma palavra ou expressão."
)
#: Pontuação que separa duas palavras da consulta ("dor, medo").
_PONTUACAO_ENTRE_PALAVRAS = re.compile(
    rf"\w\W*[{re.escape(SEPARADORES_DE_TRECHO)}]\W*\w")
#: Aviso da consulta sem ocorrência. Não cita a consulta nem forma do corpus.
AVISO_SEM_OCORRENCIA = "a consulta não foi achada. Confira a grafia e o lema."
#: Complemento do aviso quando a consulta tem várias palavras.
AVISO_FRASE = " A frase não atravessa pontuação nem número."
#: Complemento do aviso quando a consulta tem dígito.
AVISO_NUMERO = (
    " O KWIC e a árvore de palavras não leem número: busque só a palavra."
)
#: Repetição de uma expressão regular (``{2}``), que não é número do texto.
_REPETICAO_DO_REGEX = re.compile(r"\{[\d,]*\}")
#: Aviso do modo ``regex`` quando a consulta tem espaço.
AVISO_FRASE_NO_REGEX = (
    "a consulta não foi achada. O modo regex compara com uma palavra ou "
    "expressão por vez: para achar uma frase, use o modo lemma ou o exact."
)
#: Aviso da árvore de palavras quando a consulta tem várias palavras.
AVISO_FRASE_NA_ARVORE = (
    "a consulta não foi achada. Com várias palavras, a árvore só acha a "
    "expressão que está no --expressions da preparação."
)
AVISO_OUTRO_ACENTO = (
    " O corpus tem palavra que só difere no acento: confira o acento da "
    "consulta."
)
MSG_REGEX_INVALIDA = (
    "expressão regular inválida no --query ({erro}). Confira parênteses, "
    "colchetes e quantificadores."
)
MSG_REGEX_FORA_UTF8 = (
    "expressão regular inválida no --query (caractere que não se codifica em "
    "UTF-8). Digite a expressão de novo ou cole-a de um texto em UTF-8."
)
#: Exceções com que o ``re`` recusa uma expressão além do ``re.error``:
#: repetição grande demais (``a{99999999999}``) e aninhamento fundo demais.
_RECUSAS_DO_RE: tuple[type[Exception], ...] = (
    re.error, OverflowError, RecursionError,
)
MSG_REGEX_CASA_VAZIO = (
    "a expressão regular do --query casa com a cadeia vazia (por exemplo "
    "'.*', 'a*' ou uma alternativa vazia). Ela casaria qualquer forma: use "
    "'.+' ou um padrão com pelo menos um caractere obrigatório."
)


def query_file_stem(query: str) -> str:
    """Converte a consulta na parte do nome de arquivo do KWIC e da árvore.

    Args:
        query: Consulta como veio da linha de comando.

    Returns:
        A consulta em NFC, com cada sequência fora de letra, dígito e
        sublinhado trocada por ``_``. "alimentação" em NFD dá "alimentação".
        Quem monta o nome do arquivo o corta com ``cortar_nome``.
    """
    return _OUTSIDE_FILE_NAME.sub("_", unicodedata.normalize(QUERY_FILE_FORM, query))


def kwic_file_name(query: str, mode: str) -> str:
    """Nome do CSV da concordância: ``kwic_<consulta em NFC>_<modo>.csv``.

    Args:
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        O nome do arquivo. Os dois modos da mesma consulta dão nomes distintos.
    """
    return f"{KWIC_FILE_PREFIX}{kwic_variant(query, mode)}.csv"


def kwic_figure_name(query: str, mode: str) -> str:
    """Nome da figura das ocorrências, ao lado do CSV da consulta.

    Args:
        query: consulta como veio da linha de comando.
        mode: modo de casamento.

    Returns:
        O nome do CSV com a extensão do PNG.
    """
    return f"{kwic_file_name(query, mode).removesuffix('.csv')}.png"


def kwic_variant(query: str, mode: str) -> str:
    """Parte variável do nome do CSV e do manifesto: ``<consulta NFC>_<modo>``.

    No modo ``regex`` a parte variável é ``<stem>_regex_<hash>``: o stem é o
    ``query_file_stem`` da expressão normalizada (``forma_regex``), cortado em
    ``REGEX_STEM_MAX`` caracteres, e o hash são os ``REGEX_HASH_CHARS``
    primeiros hexadecimais do SHA-256 da expressão normalizada em UTF-8. Duas
    expressões com o mesmo stem ("sa.de" e "sa-de") não dividem o arquivo.

    Args:
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        A consulta em NFC, como em ``query_file_stem``, seguida do modo, e no
        modo ``regex`` também do hash. Nos outros modos, a consulta com
        pontuação entre as palavras também leva o hash, porque não é a mesma
        consulta da frase sem pontuação. A parte longa é cortada
        (``cortar_nome``), sem perder o modo.
    """
    if mode != MODO_REGEX:
        stem = query_file_stem(query)
        if _PONTUACAO_ENTRE_PALAVRAS.search(query):
            nfc = unicodedata.normalize(QUERY_FILE_FORM, query)
            digest = hashlib.sha256(
                nfc.encode("utf-8", "surrogatepass")).hexdigest()
            stem = f"{stem[:REGEX_STEM_MAX]}_{digest[:REGEX_HASH_CHARS]}"
        return cortar_nome(stem, f"_{mode}")
    pattern = forma_regex(query)
    stem = query_file_stem(pattern)[:REGEX_STEM_MAX]
    digest = hashlib.sha256(_utf8_regex(pattern)).hexdigest()
    return cortar_nome(stem, f"_{MODO_REGEX}_{digest[:REGEX_HASH_CHARS]}")


def forma_regex(query: str) -> str:
    """Normaliza a expressão regular do modo ``regex`` como o texto.

    A expressão passa pela NFKC (``normalize_text``, a mesma do texto e da
    consulta dos outros modos), cuja saída já está em NFC, e perde os espaços
    das pontas. Não passa para minúsculas, porque isso mudaria classes como
    ``\\D`` e ``\\W``: a caixa fica com o ``re.IGNORECASE``.

    Args:
        query: Expressão como veio da linha de comando.

    Returns:
        A expressão que é compilada e que dá o nome do arquivo.
    """
    return normalize_text(query).strip()


def _utf8_regex(pattern: str) -> bytes:
    """Codifica a expressão em UTF-8 para o hash do nome do arquivo.

    Args:
        pattern: Expressão já normalizada por ``forma_regex``.

    Returns:
        Os bytes da expressão em UTF-8.

    Raises:
        ConfigError: se a expressão tem caractere fora do UTF-8 (surrogate
            vindo de um argumento com bytes inválidos).
    """
    try:
        return pattern.encode("utf-8")
    except UnicodeEncodeError as erro:
        raise ConfigError(MSG_REGEX_FORA_UTF8) from erro


def _compilar_regex(query: str) -> re.Pattern[str]:
    """Compila a expressão do modo ``regex`` e recusa a que casa com vazio.

    Args:
        query: Expressão como veio da linha de comando.

    Returns:
        A expressão compilada com ``re.IGNORECASE``, para casar por
        ``fullmatch`` com a forma inteira do token.

    Raises:
        ConfigError: se a expressão tem caractere fora do UTF-8, é recusada
            pelo módulo ``re`` (``re.error``, ``OverflowError`` ou
            ``RecursionError``) ou casa com a cadeia vazia (inclusive a
            expressão vazia).
    """
    pattern = forma_regex(query)
    _utf8_regex(pattern)
    try:
        compiled = re.compile(pattern, re.IGNORECASE)
    except _RECUSAS_DO_RE as erro:
        raise ConfigError(MSG_REGEX_INVALIDA.format(erro=erro)) from erro
    if compiled.fullmatch("") is not None:
        raise ConfigError(MSG_REGEX_CASA_VAZIO)
    return compiled


def validar_consulta(query: str, mode: str) -> None:
    """Confere a consulta antes de ler o corpus e de gravar.

    Os modos ``lemma`` e ``exact`` só recusam a consulta vazia.

    Args:
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Raises:
        ConfigError: consulta vazia ou só de espaço, e no modo ``regex`` também
            como em ``_compilar_regex``.
    """
    if mode == MODO_REGEX:
        _compilar_regex(query)
    elif not query.strip():
        raise ConfigError(MSG_CONSULTA_VAZIA)


def ocorre_com_outro_acento(
    ucis: list[Uci], processor: Preprocessor, query: str,
) -> bool:
    """Diz se o corpus tem forma ou lema que só difere da consulta no acento.

    Args:
        ucis: Documentos do corpus.
        processor: Pré-processador da preparação.
        query: Consulta como veio da linha de comando.

    Returns:
        True quando alguma forma ou lema, sem acento, é igual à consulta sem
        acento, e com acento é diferente dela. A consulta é comparada também
        com os espaços trocados por ``_``, como a expressão aparece no corpus.
    """
    alvo = processor.query_form(query)
    sem_acento = strip_accents(alvo)
    alvos = {sem_acento, "_".join(sem_acento.split())}
    tokens = {token for uci in ucis for token in text_tokens(uci.text, processor)}
    formas = tokens | {processor.lemma(token) for token in tokens}
    return any(forma != alvo and strip_accents(forma) in alvos
               for forma in formas)


def _palavras_da_consulta(processor: Preprocessor, query: str) -> list[str]:
    """Tokens da consulta, com as expressões da preparação fundidas."""
    return text_tokens(processor.query_form(query), processor)


def aviso_sem_ocorrencia(
    ucis: list[Uci], processor: Preprocessor, query: str,
    mode: str = DEFAULT_KWIC_MODE, arvore: bool = False,
) -> str:
    """Texto do aviso da consulta que não ocorre no corpus.

    Args:
        ucis: Documentos do corpus.
        processor: Pré-processador da preparação.
        query: Consulta como veio da linha de comando.
        mode: Modo de casamento, um de ``KWIC_MODES``.
        arvore: Verdadeiro na árvore de palavras, que não acha frase.

    Returns:
        O aviso, com a sugestão de conferir o acento quando há forma parecida.
        Não traz a consulta nem forma do corpus.
    """
    aviso = AVISO_SEM_OCORRENCIA
    if mode == MODO_REGEX:
        # em "mãe|pai" cada lado é uma palavra: só o espaço indica frase
        if len(query.split()) > 1:
            aviso = AVISO_FRASE_NO_REGEX
    elif len(_palavras_da_consulta(processor, query)) > 1:
        aviso = AVISO_FRASE_NA_ARVORE if arvore else aviso + AVISO_FRASE
    if NUMERO.search(_REPETICAO_DO_REGEX.sub("", query)):
        aviso += AVISO_NUMERO
    if ocorre_com_outro_acento(ucis, processor, query):
        aviso += AVISO_OUTRO_ACENTO
    return aviso


@dataclass
class KwicLine:
    uci_id: str
    variables: dict[str, str]
    left: str
    keyword: str
    right: str
    position: int


def _concordancia_da_frase(
    ucis: list[Uci], pre: Preprocessor, query: str, window: int,
    chave: Callable[[str], str],
) -> list[KwicLine]:
    """Linhas KWIC da consulta de várias palavras, como sequência no texto.

    A sequência segue as expressões do estudo: pontuação (``.?!:;,``) e número
    a interrompem, e quebra de linha, hífen, aspas e reticências não. As
    ocorrências não se sobrepõem.

    Args:
        ucis: Documentos do corpus.
        pre: Pré-processador da preparação.
        query: Consulta de duas ou mais palavras.
        window: Tokens de contexto de cada lado, contados das pontas.
        chave: O que se compara em cada token (o lema ou a própria forma).

    Returns:
        As linhas da concordância, na ordem dos documentos e do texto.
        Nenhuma quando a consulta traz pontuação ou número entre as palavras.
    """
    palavras, trechos_da_consulta = _tokens_com_trecho(pre.query_form(query), pre)
    if len(set(trechos_da_consulta)) > 1:
        return []
    alvo = [chave(palavra) for palavra in palavras]
    n = len(alvo)
    lines: list[KwicLine] = []
    for uci in ucis:
        tokens, trechos = _tokens_com_trecho(uci.text, pre)
        chaves = [chave(token) for token in tokens]
        pos = 0
        while pos + n <= len(tokens):
            fim = pos + n
            if chaves[pos:fim] != alvo or trechos[pos] != trechos[fim - 1]:
                pos += 1
                continue
            lines.append(
                KwicLine(
                    uci_id=uci.uci_id, variables=dict(uci.variables),
                    left=" ".join(tokens[max(0, pos - window): pos]),
                    keyword=" ".join(tokens[pos:fim]),
                    right=" ".join(tokens[fim: fim + window]), position=pos,
                )
            )
            pos = fim
    return lines


def _tokens_com_trecho(
    text: str, pre: Preprocessor,
) -> tuple[list[str], list[int]]:
    """Tokens do ``text_tokens`` e o trecho de cada um, entre pontuação e número."""
    tokens: list[str] = []
    trechos: list[int] = []
    primeiro = 0
    for parte in NUMERO.split(normalize_text(text)):
        novos, numeros = text_tokens_by_clause(parte, pre, SEPARADORES_DE_TRECHO)
        tokens.extend(novos)
        trechos.extend(primeiro + numero for numero in numeros)
        primeiro += max(numeros, default=0) + 1
    return tokens, trechos


def concordance(
    ucis: list[Uci],
    processor: "Preprocessor | Lexique",
    query: str,
    window: int = DEFAULT_WINDOW,
    mode: str = "lemma",
) -> list[KwicLine]:
    """Retorna linhas KWIC para ``query``.

    mode='lemma'  -> casa pelo lema (recomendado; agrupa flexões e sinônimos).
    mode='exact'  -> casa a forma exata (minúscula, com acento).
    mode='regex'  -> a consulta é uma expressão regular do módulo ``re``,
                     normalizada por ``forma_regex``, com ``re.IGNORECASE``,
                     casada por ``fullmatch`` com a forma inteira do token,
                     a mesma que o modo exato compara (com as expressões do
                     estudo fundidas). Cada forma distinta é casada uma vez.

    O texto e a consulta passam pelas expressões do estudo, como na matriz
    (``corpus.text_tokens`` e ``Preprocessor.query_form``). A expressão conta
    como um token só no contexto e na posição. A consulta de duas ou mais
    palavras que não é expressão acha a sequência delas no texto, pela regra
    do ``_concordancia_da_frase``. A consulta com sublinhado que nenhuma
    palavra do corpus tem é lida com espaço no lugar dele.

    Args:
        ucis: Documentos do corpus.
        processor: Pré-processador da preparação, ou só o léxico.
        query: Consulta: uma palavra, uma expressão com espaço ou sublinhado,
            ou uma frase.
        window: Tokens de contexto de cada lado.
        mode: Modo de casamento, um de ``KWIC_MODES``.

    Returns:
        As linhas da concordância, na ordem dos documentos e do texto.

    Raises:
        ValueError: se o modo não é um de ``KWIC_MODES``.
        ConfigError: no modo ``regex``, se a expressão é inválida ou casa com
            a cadeia vazia.
    """
    if mode not in KWIC_MODES:
        raise ValueError(f"modo desconhecido {mode!r}; use um de {KWIC_MODES}")
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    if mode == MODO_REGEX:
        casa = _casador_regex(_compilar_regex(query))
    else:
        query_norm = pre.query_form(query)

        def chave(token: str) -> str:
            return pre.lemma(token) if mode == "lemma" else token

        if len(_palavras_da_consulta(pre, query)) > 1:
            return _concordancia_da_frase(ucis, pre, query, window, chave)
        target = chave(query_norm)

        def casa(token: str) -> bool:
            return chave(token) == target

    lines: list[KwicLine] = []
    for uci in ucis:
        tokens = text_tokens(uci.text, pre)
        for pos, token in enumerate(tokens):
            if not casa(token):
                continue
            left = " ".join(tokens[max(0, pos - window): pos])
            right = " ".join(tokens[pos + 1: pos + 1 + window])
            lines.append(
                KwicLine(
                    uci_id=uci.uci_id, variables=dict(uci.variables),
                    left=left, keyword=token, right=right, position=pos,
                )
            )
    if not lines and mode != MODO_REGEX and "_" in query:
        return concordance(ucis, pre, query.replace("_", " "), window, mode)
    return lines


def contar_palavras(
    ucis: list[Uci], processor: "Preprocessor | Lexique",
) -> dict[str, int]:
    """Conta as palavras de cada documento, na conta da posição do KWIC.

    Args:
        ucis: Documentos do corpus.
        processor: Pré-processador da preparação, ou só o léxico.

    Returns:
        O total por documento, na ordem do corpus. A expressão do estudo conta
        como uma palavra.
    """
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    return {uci.uci_id: len(text_tokens(uci.text, pre)) for uci in ucis}


def _casador_regex(compiled: re.Pattern[str]) -> Callable[[str], bool]:
    """Casa a forma inteira com a expressão, uma vez por forma distinta.

    A memória por forma limita o número de casamentos ao vocabulário do
    corpus, e não ao número de ocorrências, o que reduz o custo de uma
    expressão lenta num corpus grande.

    Args:
        compiled: Expressão compilada por ``_compilar_regex``.

    Returns:
        Função que diz se o token casa por ``fullmatch``.
    """
    memoria: dict[str, bool] = {}

    def casa(token: str) -> bool:
        if token not in memoria:
            memoria[token] = compiled.fullmatch(token) is not None
        return memoria[token]

    return casa
