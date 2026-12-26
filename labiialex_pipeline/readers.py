"""Leitores de corpus em múltiplos formatos (.txt, .md, .pdf, .docx, .odt, .csv, .xlsx, .zip).

Formatos de um documento por arquivo retornam texto; planilhas (.csv/.xlsx)
expandem uma linha por documento, com as demais colunas viram variáveis.
"""

from __future__ import annotations

import codecs
import csv
import io
import re
import unicodedata
import warnings
import zipfile
import zlib
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import islice
from pathlib import Path
from xml.sax import SAXException

from .errors import CorpusImportError
from .tabela_de_nomes import Indicio, classificar_planilha, classificar_texto

#: Extensões em que cada arquivo é UM documento.
SINGLE_DOC_SUFFIXES: tuple[str, ...] = (".txt", ".text", ".md", ".markdown", ".pdf", ".docx", ".odt")
#: Extensões de planilha (uma linha = um documento).
SPREADSHEET_SUFFIXES: tuple[str, ...] = (".csv", ".tsv", ".xlsx")
#: Formato antigo do Excel, que o pipeline não lê e recusa pelo nome.
OLD_EXCEL_SUFFIX: str = ".xls"
#: Separadores aceitos no .csv, na ordem que desempata a contagem no cabeçalho.
CSV_DELIMITERS: tuple[str, ...] = (";", "\t", ",")
#: Separador do .csv de uma coluna: o caractere de controle que separa unidades
#: em ASCII, que não aparece em texto digitado.
ONE_COLUMN_DELIMITER: str = "\x1f"
#: Extensões compactadas.
ARCHIVE_SUFFIXES: tuple[str, ...] = (".zip",)

#: Começo do nome dos arquivos que o sistema cria e que nunca são documento:
#: ocultos (inclusive os ._nome do macOS) e a trava do Word (~$nome.docx).
SYSTEM_FILE_PREFIXES: tuple[str, ...] = (".", "~$")
#: Pasta que o Finder acrescenta ao .zip com os metadados do macOS.
MACOS_ARCHIVE_DIR: str = "__MACOSX"
#: Começo do nome dos arquivos de variáveis, que não são documento do corpus.
METADATA_PREFIX: str = "metadata"

#: Cabeçalho das tabelas que ligam código ou marcador ao nome real: a de
#: ``--chave`` (cópia de ``pseudonimos.CABECALHO_DA_CHAVE``, que importa este
#: módulo) e a da anonimização do texto.
KEY_HEADERS: tuple[tuple[str, ...], ...] = (
    ("codigo", "arquivo", "id_original"),
    ("forma", "marcador", "ocorrencias", "arquivos", "regra", "exemplo"),
)
#: Linhas não vazias do começo do arquivo onde o cabeçalho da chave é procurado.
KEY_HEADER_LINES: int = 2

MSG_TABELA_DE_NOMES = (
    "{arquivo} parece uma tabela que liga marcador (anon...) a nome real. Ela não "
    "pode ficar na pasta do corpus, porque os nomes entrariam na análise. Guarde a "
    "tabela em outra pasta. Se for dado do estudo, mude o título da "
    "coluna ou o começo dos códigos."
)

#: Codificações tentadas em arquivos de texto sem BOM.
_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

#: BOM e codificação que o lê. O do UTF-32 LE começa com o do UTF-16 LE, por
#: isso o UTF-32 vem antes.
_BOM_ENCODINGS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF32_LE, "utf-32"),
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
)

#: Byte que não aparece em texto de 8 bits, só em UTF-16 e UTF-32.
_NULL_BYTE: bytes = b"\x00"

#: Nomes prováveis de coluna de texto em planilhas (minúsculo).
_TEXT_COLUMN_HINTS = ("texto", "text", "conteudo", "conteúdo", "transcricao",
                      "transcrição", "fala", "resposta", "body", "content")
#: Nomes de coluna que trazem o id do documento em planilhas (minúsculo).
_ID_COLUMNS = ("id", "file", "doc_id", "documento")


#: Falantes descartados por padrão (moldura do grupo, não discurso dos participantes).
DEFAULT_DROP_SPEAKERS: tuple[str, ...] = (
    "moderador", "mediador", "palestrante", "entrevistador",
    "facilitador", "pesquisador", "coordenador", "apresentador",
)

#: Rótulo de falante no início de um parágrafo ("Participante 6:", "Moderador:"),
#: com a fala ao lado ou na linha seguinte. O critério é do ``_ler_turnos``.
_SPEAKER_RE = re.compile(
    r"^\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.\d ]{0,38}?)\s*:(?:\s|$)", re.UNICODE
)

#: Dois-pontos que não separam hora e minuto ("às 10:30").
_COLON = r"(?:(?<!\d):|:(?!\d))"
#: O que pode vir antes do rótulo em formato não reconhecido (horário, traço,
#: colchete, número de linha): tudo o que não é letra.
_BEFORE_LABEL = r"^[\W\d_]*"
#: O que vem depois do rótulo em formato não reconhecido: dois-pontos perto, ou
#: tabulação, traço, barra, parêntese ou o fim da linha logo em seguida.
_AFTER_LABEL = (
    r"\w*(?:[^:,\n]{0,38}" + _COLON
    + r"|\s*\d*\s*(?:\t|[-\u2013\u2014|/(\[]|$))"
)
#: Começo de linha com cara de rótulo de qualquer falante ("Dona Maria:",
#: "[00:02] Pai:", "Mãe (Ana):").
_ANY_LABEL_RE = re.compile(_BEFORE_LABEL + r"([^\W\d_][^:\n]{0,38})" + _COLON)
#: Rótulo com número e traço, sem dois-pontos ("P1 - Foi bom.").
_DASH_LABEL_RE = re.compile(r"^\s*[^\W\d_]+\s*\d+\s*[-\u2013\u2014]\s")
#: Traço ou marcador de lista antes da fala ("\u2013 O enjoo", "\u2022 fala").
_BULLET_LINE_RE = re.compile(
    r"^\s*[-\u2013\u2014\u2022\u00b7\u25aa\u25e6*]+(?=.*[^\W_])"
)
#: Rótulo entre parênteses, colchetes ou < >, com texto depois ("(Mãe) fala").
_BRACKET_LABEL_RE = re.compile(
    r"^\s*[(\[<]\s*([^\W\d_][^)\]>\n]{0,38})[)\]>](?=.*[^\W_])"
)
#: Rótulo seguido de tabulação, barra ou traço com espaço ("Ana - fala").
_SEPARATOR_LABEL_RE = re.compile(
    r"^\s*([^\W\d_][^:\t\n]{0,38}?)"
    r"(?:\t|\s+[-\u2013\u2014/]|[-\u2013\u2014/]\s)"
)
#: Palavra e número no começo da linha ("P1. fala", "Participante 6 fala").
_NUMBERED_LABEL_RE = re.compile(r"^\s*([^\W\d_]+\.?\s*\d+)")
#: Máximo de palavras do nome sozinho na linha, sem dois-pontos ("Dona Maria").
_MAX_NAME_WORDS = 4
#: Começo com dois-pontos depois do tamanho máximo do rótulo, sem fim de frase
#: no meio. Não fecha o turno, só entra no aviso.
_LONG_LABEL_RE = re.compile(r"^[\W\d_]*([^\W\d_])[^:\n.?!]{39,80}" + _COLON)
#: Linha curta que termina em dois-pontos.
_SHORT_COLON_LINE_RE = re.compile(r"^(?=.*[^\W\d_])\s*\S.{0,38}:\s*$")
#: Uma palavra e um número ("participante 6", "P1").
_WORD_AND_NUMBER_RE = re.compile(r"[^\W\d_]+\.?\s*\d+")
#: Ligações aceitas entre os nomes de um rótulo claro.
_NAME_CONNECTORS = frozenset({"de", "da", "do", "das", "dos", "e"})


#: Anotações do transcritor entre parênteses ou colchetes (ex.: "(inaudível)").
_ARTIFACT_BRACKETS = re.compile(r"[\(\[][^)\]\n]{0,60}[\)\]]")
#: Marcações soltas que nunca são conteúdo.
_ARTIFACT_WORDS = re.compile(r"(?i)\b(?:inaud[ií]vel|incompreens[ií]vel|ininteleg[ií]vel|ininteligível)\b")
#: Rótulos de fala residuais dentro do texto (ex.: "Participante 3", "Moderador").
_LABEL_WORDS = re.compile(
    r"(?i)\b(?:participante|moderador|palestrante|entrevistador[a]?|mediador[a]?)\s*\d*\b"
)


def limpar_anotacoes(text: str) -> tuple[str, dict[str, int]]:
    """Remove anotações de transcrição e rótulos residuais e conta o que saiu.

    Args:
        text: Texto do documento, já sem os turnos retirados.

    Returns:
        O texto limpo e as contagens: trechos entre parênteses ou colchetes e as
        palavras deles, marcas de transcrição ("inaudível") e rótulos de fala
        no meio do texto ("Participante 3").
    """
    words = sum(
        len(re.findall(r"[^\W\d_]+", match.group()))
        for match in _ARTIFACT_BRACKETS.finditer(text)
    )
    text, brackets = _ARTIFACT_BRACKETS.subn(" ", text)
    text, marks = _ARTIFACT_WORDS.subn(" ", text)
    text, labels = _LABEL_WORDS.subn(" ", text)
    return re.sub(r"[ \t]{2,}", " ", text), {
        "trechos_entre_parenteses": brackets,
        "palavras_entre_parenteses": words,
        "marcas_de_transcricao": marks,
        "rotulos_no_texto": labels,
    }


def clean_transcription_artifacts(text: str) -> str:
    """Remove anotações de transcrição e rótulos de fala residuais do texto."""
    return limpar_anotacoes(text)[0]


def _pattern_text(pattern: str) -> str:
    """Falante como texto literal. A letra sozinha não casa com palavra.

    "E" casa com "E", "E1" e "E.", e não com "Esposa" nem "E eu respondi".
    """
    letter = unicodedata.normalize("NFC", pattern).strip()
    if len(letter) == 1 and letter.isalpha():
        return rf"{letter}(?!\.*\s*\d*\s*[^\W\d_])"
    return re.escape(pattern)


def _speaker_regex(
    patterns: list[str] | tuple[str, ...] | None,
) -> re.Pattern[str] | None:
    """Expressão que casa o começo do rótulo com um dos falantes, como texto."""
    if not patterns:
        return None
    alternatives = "|".join(map(_pattern_text, patterns))
    return re.compile(r"(?i)^\s*(?:" + alternatives + r")")


def _is_speaker_label(label: str, drop_re: re.Pattern[str] | None) -> bool:
    """Rótulo de falante: uma palavra, com número ou um falante a descartar."""
    return (
        " " not in label
        or any(char.isdigit() for char in label)
        or (drop_re is not None and drop_re.match(label) is not None)
    )


def _only_names(words: list[str]) -> bool:
    """Só nomes com maiúscula e números, com ``de``, ``da`` ou ``e`` no meio."""
    return all(
        word[0].isupper() or word[0].isdigit()
        or (word in _NAME_CONNECTORS and position < len(words) - 1)
        for position, word in enumerate(words)
    )


def _is_clear_label(label: str, drop_re: re.Pattern[str] | None) -> bool:
    """Rótulo claro, o único que tira texto quando está sozinho na linha.

    É uma palavra com maiúscula ("Mãe"), uma palavra e um número ("P1") ou só
    nomes com maiúscula ("Dona Maria", "Participante 3 Ana"). O falante da lista
    vale como a primeira palavra. Em minúscula ("moderador:"), ele só abre turno
    com a fala ao lado, o que o ``_abrir_turno`` confere. Várias palavras todas
    em maiúsculas não bastam, porque a frase em caixa alta tem a mesma cara.

    Args:
        label: Rótulo, sem os dois-pontos.
        drop_re: Falantes a descartar.

    Returns:
        True quando o rótulo é claro.
    """
    listed = drop_re.match(label) if drop_re is not None else None
    if listed:
        rest = re.sub(r"^\w*\.?", "", label[listed.end():]).split()
    elif _WORD_AND_NUMBER_RE.fullmatch(label):
        return True
    else:
        first, *rest = label.split()
        if not first[0].isupper():
            return False
    has_names = any(word[0].isalpha() for word in rest)
    return _only_names(rest) and not (has_names and label.isupper())


@dataclass
class _Turno:
    """Turno em leitura.

    Attributes:
        falante: Rótulo, ou None no trecho sem rótulo.
        linhas: Linhas da fala.
        retirado: Se o falante está na lista.
        so_rotulo: Se o rótulo estava sozinho na linha.
        em_duvida: Se o rótulo da lista tem outras palavras em minúscula.
    """

    falante: str | None
    linhas: list[str]
    retirado: bool = False
    so_rotulo: bool = False
    em_duvida: bool = False


def _abrir_turno(
    line: str, current: _Turno, drop_re: re.Pattern[str] | None,
    listed_re: re.Pattern[str] | None,
) -> _Turno | None:
    """Diz se a linha abre um turno, pela tabela de rótulos (RN-47).

    Para tirar texto, o critério é estrito. Para fechar um turno retirado e
    voltar a guardar, é largo: o rótulo claro ("Dona Maria: fala") sempre fecha,
    e o turno aberto por um rótulo sozinho na linha fecha em mais formatos.

    Args:
        line: Linha do texto.
        current: Turno em curso.
        drop_re: Falantes a descartar.
        listed_re: Começo de linha com um deles, em qualquer formato.

    Returns:
        O turno novo, ou None quando a linha continua o turno em curso.
    """
    nfc = unicodedata.normalize("NFC", line)
    raw = _SPEAKER_RE.match(line)
    match = raw or _SPEAKER_RE.match(nfc)
    label = match.group(1).strip() if match else ""
    speech = match.string[match.end():] if match else ""
    alone = bool(_SHORT_COLON_LINE_RE.match(nfc)) and not speech.strip()
    clear = bool(label) and _is_clear_label(label, drop_re)

    if label and drop_re is not None and drop_re.match(label):
        # em minúscula e sozinho, é a palavra solta pela quebra de linha
        if (clear and not alone) or (label[0].isupper() and (clear or not alone)):
            return _Turno(label, [speech], True, alone, not clear)
        if current.so_rotulo and _closes_lone_label(nfc, drop_re, listed_re):
            return _Turno(None, [line])
        return None
    if alone and clear:
        return _Turno(label, [speech])
    # o que já era rótulo quando só valia o seguido de espaço
    known = (
        raw is not None and line[raw.end() - 1] != ":"
        and _is_speaker_label(label, drop_re)
    )
    if known and not alone and (clear or " " not in label):
        return _Turno(label, [speech])
    if not current.retirado:
        return None
    closes = current.so_rotulo and _closes_lone_label(nfc, drop_re, listed_re)
    if listed_re.match(nfc):
        return _Turno(None, [line]) if closes else None
    if known or (alone and label and _only_names(label.split())):
        return _Turno(None, [line])
    if clear:
        return _Turno(label, [speech])
    if current.so_rotulo and (alone or closes):
        return _Turno(None, [line])
    return None


def _ler_turnos(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None
) -> list[_Turno]:
    """Divide o texto em turnos, na ordem, com o que decidiu cada um."""
    drop_re = _speaker_regex(drop_patterns)
    listed_re = _listed_line_regex(drop_patterns)
    current = _Turno(None, [])
    turns = [current]
    for line in text.splitlines():
        opened = _abrir_turno(line, current, drop_re, listed_re)
        if opened is None:
            current.linhas.append(line)
        else:
            current = opened
            turns.append(current)
    return turns if turns[0].linhas else turns[1:]


def split_turns(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None = None
) -> list[tuple[str | None, str]]:
    """Divide um texto em turnos (falante, fala) pelos rótulos no início de linha.

    Com a fala ao lado, "Nome: " é rótulo quando tem uma palavra ("Mãe:"), um
    número no fim ou entre nomes ("Participante 6:") ou casa com um dos
    ``drop_patterns`` ("Pesquisadora Ana:" com "pesquisador"). Sozinho na linha,
    só o rótulo claro vale. Assim a fala relatada ("Ela me disse: come tudo.")
    fica inteira no texto.

    Args:
        text: Texto do documento.
        drop_patterns: Falantes a descartar, como em ``filter_speaker_turns``.

    Returns:
        Os turnos na ordem do texto. O trecho antes do primeiro rótulo e o que
        fecha um turno retirado sem ser rótulo vêm com falante None.
    """
    return [
        (turn.falante, "\n".join(turn.linhas))
        for turn in _ler_turnos(text, drop_patterns)
    ]


def filter_speaker_turns(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None
) -> tuple[str, int]:
    """Remove turnos cujo falante casa com ``drop_patterns``; retorna (texto, n_removidos).

    Cada padrão é texto literal e casa com o começo do rótulo, sem diferenciar
    caixa ("moderador" casa com "Moderadora 2"). Se nenhum falante for
    detectado no texto, devolve o texto original intacto.
    """
    filtro = filtrar_turnos(text, drop_patterns)
    return filtro.texto, filtro.retirados


@dataclass(frozen=True)
class TurnoRetirado:
    """O que saiu do texto num turno, para o pesquisador ler.

    Attributes:
        rotulo: Rótulo do falante, sem os dois-pontos.
        texto: Fala inteira, numa linha.
        em_paragrafos: Se há texto em mais de uma linha.
    """

    rotulo: str
    texto: str
    em_paragrafos: bool


@dataclass(frozen=True)
class FiltroDeTurnos:
    """Resultado do filtro de turnos num documento.

    Attributes:
        texto: Texto sem os turnos retirados.
        retirados: Turnos retirados.
        rotulos_que_ficaram: Linhas do texto que ficou que começam com um
            falante da lista em formato que o filtro não reconhece.
        rotulos_que_sairam: Linhas dos turnos retirados com cara de rótulo ou
            de fala de outro falante, que o filtro não reconheceu e tirou junto.
        rotulos_em_duvida: Turnos retirados por rótulo da lista com outras
            palavras em minúscula ("Coordenadora do setor: ...").
        linhas_curtas_que_ficaram: Linhas do texto que ficou que terminam em
            dois-pontos e não são rótulo claro ("Mãe do paciente:").
        palavras: Palavras das falas, sem os rótulos.
        palavras_retiradas: Palavras das falas dos turnos retirados.
        turnos: Os turnos retirados, na ordem do texto.
        rotulos_repetidos: Rótulo e contagem de quem fala mais de uma vez,
            quando nenhum turno saiu e um deles pode ser quem entrevista.
    """

    texto: str
    retirados: int = 0
    rotulos_que_ficaram: int = 0
    rotulos_que_sairam: int = 0
    rotulos_em_duvida: int = 0
    linhas_curtas_que_ficaram: int = 0
    palavras: int = 0
    palavras_retiradas: int = 0
    turnos: tuple[TurnoRetirado, ...] = ()
    rotulos_repetidos: tuple[tuple[str, int], ...] = ()


def _listed_line_regex(
    patterns: list[str] | tuple[str, ...] | None,
) -> re.Pattern[str] | None:
    """Expressão da linha que começa com um dos falantes, em qualquer formato."""
    if not patterns:
        return None
    alternatives = "|".join(
        _pattern_text(unicodedata.normalize("NFC", p)) for p in patterns
    )
    return re.compile(rf"(?i){_BEFORE_LABEL}(?:{alternatives}){_AFTER_LABEL}")


def contar_rotulos_parecidos(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None
) -> int:
    """Conta as linhas que começam com um falante da lista, em qualquer formato.

    Args:
        text: Texto a conferir.
        drop_patterns: Falantes, como em ``filter_speaker_turns``.

    Returns:
        O número de linhas com cara de rótulo ("Moderador (Ana):",
        "[00:01:02] Moderador:", "Moderador" sozinho). A fala que só cita o
        falante ("Pesquisador veio aqui") não conta.
    """
    listed_re = _listed_line_regex(drop_patterns)
    if listed_re is None:
        return 0
    lines = unicodedata.normalize("NFC", text).splitlines()
    return sum(1 for line in lines if listed_re.match(line))


def _count_words(text: str) -> int:
    """Número de palavras, como sequências de letras."""
    return len(re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text)))


def _label_words(line: str) -> list[str]:
    """Palavras do começo da linha até os dois-pontos, ou a lista vazia."""
    match = _ANY_LABEL_RE.match(line)
    return re.findall(r"[^\W\d_]+", match.group(1)) if match else []


def _left_with_the_turn(line: str, listed_re: re.Pattern[str]) -> bool:
    """Linha de turno retirado que pode ser rótulo de outro falante."""
    if listed_re.match(line):
        # da lista, só a frase: "coordenadora do setor me falou:"
        words = _label_words(line)
        return not _only_names(words[1:]) if words else False
    words = _label_words(line)
    return (
        _SHORT_COLON_LINE_RE.match(line) is not None
        or _DASH_LABEL_RE.match(line) is not None
        or (bool(words) and words[0][0].isupper())
    )


def _label_without_colon(line: str) -> str:
    """Rótulo de falante sem dois-pontos no começo da linha, ou o texto vazio."""
    for label_re in (_BRACKET_LABEL_RE, _NUMBERED_LABEL_RE):
        match = label_re.match(line)
        if match:
            return match.group(1).strip()
    match = _SEPARATOR_LABEL_RE.match(line)
    label = (match.group(1) if match else line).strip()
    words = label.split()
    if not words or not label[0].isupper() or not _only_names(words):
        return ""
    if match is None and (len(words) > _MAX_NAME_WORDS or not label[-1].isalnum()):
        return ""
    return label


def _closes_lone_label(
    line: str, drop_re: re.Pattern[str], listed_re: re.Pattern[str]
) -> bool:
    """Diz se a linha fecha o turno retirado que um rótulo sozinho abriu.

    Quem transcreve com o rótulo numa linha e a fala na outra pode marcar a
    resposta de muitos jeitos, então o critério é largo e a linha fica inteira
    no texto. O próprio falante da lista ("Moderador 2") não fecha o turno. No
    turno com a fala ao lado, a mesma linha sai e entra no aviso.

    Args:
        line: Linha do texto, em NFC.
        drop_re: Falantes a descartar.
        listed_re: Começo de linha com um deles, em qualquer formato.

    Returns:
        True quando a linha volta a guardar o texto.
    """
    if _left_with_the_turn(line, listed_re):
        return True
    if listed_re.match(line):
        return False
    if _BULLET_LINE_RE.match(line):
        return True
    label = _label_without_colon(line)
    return bool(label) and drop_re.match(label) is None


def _has_long_label(line: str) -> bool:
    """Linha com dois-pontos depois do tamanho máximo de um rótulo."""
    match = _LONG_LABEL_RE.match(line)
    return match is not None and match.group(1).isupper()


def _repeated_labels(turns: list[_Turno]) -> tuple[tuple[str, int], ...]:
    """Rótulos que abrem mais de um turno, com a contagem.

    Fica vazio quando só há participantes numerados ("P1", "P2"), que é o
    grupo focal sem a fala do moderador.
    """
    counts = Counter(
        " ".join(turn.falante.split()) for turn in turns
        # em minúscula, só a letra sozinha ("e:"), e não a palavra da fala
        if turn.falante and (
            not turn.falante[0].islower()
            or len(re.findall(r"[^\W\d_]", turn.falante)) == 1)
    )
    repeated = {label: n for label, n in counts.items() if n > 1}
    stems = {re.sub(r"[\W\d_]+", "", label).casefold() for label in repeated}
    if len(stems) == 1 and all(label[-1].isdigit() for label in repeated):
        return ()
    return tuple(repeated.items())


def filtrar_turnos(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None
) -> FiltroDeTurnos:
    """Remove os turnos dos falantes da lista e conta o que ficou em dúvida.

    Args:
        text: Texto do documento.
        drop_patterns: Falantes a retirar. Cada um é texto literal e casa com o
            começo do rótulo, sem diferenciar caixa. Uma letra só casa com ela
            mesma, com ou sem número ("E", "E1").

    Returns:
        O texto filtrado e as contagens. Sem nenhum rótulo reconhecido, o texto
        é o original.
    """
    drop_re = _speaker_regex(drop_patterns)
    listed_re = _listed_line_regex(drop_patterns)
    if drop_re is None or listed_re is None:
        return FiltroDeTurnos(text, palavras=_count_words(text))
    turns = _ler_turnos(text, drop_patterns)
    dropped = [turn for turn in turns if turn.retirado]
    kept = text
    if any(turn.falante for turn in turns):
        kept = "\n".join(
            "\n".join(turn.linhas) for turn in turns if not turn.retirado
        )
    kept_lines = unicodedata.normalize("NFC", kept).splitlines()
    removed = sum(_count_words("\n".join(turn.linhas)) for turn in dropped)
    return FiltroDeTurnos(
        texto=kept,
        palavras=_count_words(kept) + removed,
        palavras_retiradas=removed,
        retirados=len(dropped),
        rotulos_que_ficaram=contar_rotulos_parecidos(kept, drop_patterns),
        rotulos_que_sairam=sum(
            _closes_lone_label(line, drop_re, listed_re) or _has_long_label(line)
            for turn in dropped
            # a primeira linha é a fala que segue o próprio rótulo
            for line in unicodedata.normalize(
                "NFC", "\n".join(turn.linhas[1:])).splitlines()
        ),
        rotulos_em_duvida=sum(turn.em_duvida for turn in dropped),
        linhas_curtas_que_ficaram=sum(
            _SHORT_COLON_LINE_RE.match(line) is not None
            and listed_re.match(line) is None
            for line in kept_lines
        ),
        rotulos_repetidos=() if dropped else _repeated_labels(turns),
        turnos=tuple(
            TurnoRetirado(
                rotulo=turn.falante or "",
                texto=" ".join(" ".join(turn.linhas).split()),
                em_paragrafos=sum(bool(line.strip()) for line in turn.linhas) > 1,
            )
            for turn in dropped
        ),
    )


def is_system_file(name: str) -> bool:
    """Indica se o arquivo é do sistema (oculto ou trava do Word).

    Args:
        name: Nome do arquivo, sem a pasta.

    Returns:
        True para nome que começa com ponto ou com ``~$``.
    """
    return name.startswith(SYSTEM_FILE_PREFIXES)


def is_metadata_file(name: str) -> bool:
    """Indica se o arquivo é de variáveis (``metadata*``, sem diferenciar caixa).

    Args:
        name: Nome do arquivo, sem a pasta.

    Returns:
        True para nome que começa com ``metadata``.
    """
    return name.lower().startswith(METADATA_PREFIX)


def _unreadable(path: Path, exc: BaseException) -> CorpusImportError:
    """Erro do projeto para um arquivo que o leitor não conseguiu abrir."""
    return CorpusImportError(
        f"Não foi possível ler {path.name} ({type(exc).__name__}: {exc}). "
        "Confira se o arquivo abre no editor e se não é cópia temporária."
    )


def recusar_excel_antigo(name: str) -> None:
    """Para com erro quando o arquivo é um ``.xls``.

    Args:
        name: Nome do arquivo, como sai na mensagem.

    Raises:
        CorpusImportError: se o sufixo é ``.xls``.
    """
    if name.lower().endswith(OLD_EXCEL_SUFFIX):
        raise CorpusImportError(
            f"{name} está no formato antigo do Excel (.xls), que o pipeline não "
            "lê. Abra no Excel, salve como .xlsx e tire o .xls da pasta."
        )


def recusar_chave(lines: Iterable[str], name: str) -> None:
    """Para com erro quando o arquivo é uma chave de reidentificação.

    Args:
        lines: Linhas do arquivo. Só as primeiras são conferidas, porque a chave
            pode ter um aviso antes do cabeçalho.
        name: Nome do arquivo, como sai na mensagem.

    Raises:
        CorpusImportError: se uma das primeiras linhas é o cabeçalho de uma das
            ``KEY_HEADERS``, com qualquer separador aceito.
    """
    for line in islice((ln for ln in lines if ln.strip()), KEY_HEADER_LINES):
        cells = tuple(
            cell.strip(' "\ufeff').lower() for cell in re.split(r"[;,\t]", line)
        )
        if any(cells[: len(header)] == header for header in KEY_HEADERS):
            raise CorpusImportError(
                f"{name} é uma chave que liga código ou marcador ao nome real. "
                "Ela não pode ficar na pasta do corpus, porque viraria documento "
                "da análise. Guarde a chave em outra pasta."
            )


def _recusar_tabela_de_nomes(indicio: Indicio, name: str) -> None:
    """Para com erro quando o arquivo é a tabela de marcador e nome real.

    Args:
        indicio: Classificação do arquivo.
        name: Nome do arquivo, como sai na mensagem.

    Raises:
        CorpusImportError: sem mostrar nada do conteúdo.
    """
    if indicio is Indicio.TABELA:
        raise CorpusImportError(MSG_TABELA_DE_NOMES.format(arquivo=name))


def decode_text(data: bytes, name: str) -> str:
    """Decodifica os bytes de um arquivo de texto, sem mexer nas quebras de linha.

    Com BOM, vale a codificação dele (UTF-8, UTF-16 ou UTF-32). Sem BOM, o byte
    nulo só aparece em UTF-16 ou UTF-32, que não dá para ler com segurança.
    Os demais seguem a cadeia UTF-8, cp1252 e latin-1. O Mac Roman passa como
    cp1252, porque não há detecção segura.

    Args:
        data: Conteúdo do arquivo.
        name: Nome do arquivo, para a mensagem de erro.

    Returns:
        O texto, sem o BOM.

    Raises:
        CorpusImportError: com byte nulo sem BOM ou com bytes que não formam o
            texto da codificação do BOM.
    """
    for bom, encoding in _BOM_ENCODINGS:
        if data.startswith(bom):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError as exc:
                raise CorpusImportError(
                    f"Não foi possível decodificar {name} como {encoding}: {exc}"
                ) from exc
    if _NULL_BYTE in data:
        raise CorpusImportError(
            f"{name} tem bytes nulos e nenhum BOM, sinal de UTF-16 ou UTF-32 sem "
            "marca. Salve o arquivo de novo como UTF-8."
        )
    for encoding in _ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise CorpusImportError(f"Não foi possível decodificar {name}")


def _read_plain(path: Path) -> str:
    # \r\n e \r viram \n, como na leitura em modo texto do Python
    text = decode_text(path.read_bytes(), path.name)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    recusar_chave(text.split("\n"), path.name)
    return text


def _strip_markdown(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)        # blocos de código
    text = re.sub(r"`[^`]*`", " ", text)                           # código inline
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)              # imagens
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)           # links -> texto
    text = re.sub(r"^[#>\-\*\+\s]+", "", text, flags=re.MULTILINE)  # marcadores
    text = re.sub(r"[*~#]+", "", text)                             # ênfase
    # sublinhado de ênfase sai, e o do meio da palavra fica, como no tokenize
    text = re.sub(r"(?<![^\W_])(?<!_)_+|_+(?!_)(?![^\W_])", "", text)
    return text


def _read_pdf(path: Path) -> str:
    from pdfminer.high_level import extract_text
    from pdfminer.psparser import PSException
    try:
        return extract_text(str(path)) or ""
    except PSException as exc:
        raise _unreadable(path, exc) from exc


def _docx_table_lines(table) -> list[str]:
    """Uma linha por linha da tabela, com as células separadas por espaço.

    O ``row.cells`` repete a célula mesclada em cada coluna e linha que ela
    ocupa. Aqui ela entra uma vez, na primeira, pela identidade do ``w:tc``.

    Args:
        table: Tabela do python-docx.

    Returns:
        O texto de cada linha da tabela. Os parágrafos de uma célula ficam
        separados por espaço, e célula vazia não deixa espaço duplo.
    """
    seen: set[object] = set()
    lines: list[str] = []
    for row in table.rows:
        texts: list[str] = []
        for cell in row.cells:
            if cell._tc in seen:
                continue
            seen.add(cell._tc)
            text = " ".join(cell.text.splitlines())
            if text:
                texts.append(text)
        lines.append(" ".join(texts))
    return lines


def _read_docx(path: Path) -> str:
    import docx
    from docx.opc.exceptions import OpcError
    from docx.table import Table
    try:
        document = docx.Document(str(path))
    # o XMLSyntaxError do lxml é um SyntaxError
    except (OpcError, KeyError, SyntaxError, zipfile.BadZipFile) as exc:
        raise _unreadable(path, exc) from exc
    # parágrafos e tabelas na ordem do documento (iter_inner_content, >= 1.1)
    lines: list[str] = []
    for block in document.iter_inner_content():
        if isinstance(block, Table):
            lines.extend(_docx_table_lines(block))
        else:
            lines.append(block.text)
    return "\n".join(lines)


def _read_odt(path: Path) -> str:
    from odf.opendocument import load
    from odf.text import P
    from odf import teletype
    try:
        doc = load(str(path))
    except (KeyError, zipfile.BadZipFile, SAXException) as exc:
        raise _unreadable(path, exc) from exc
    return "\n".join(teletype.extractText(p) for p in doc.getElementsByType(P))


def read_single_document(path: Path) -> str:
    """Lê um arquivo de documento único e devolve o texto.

    Args:
        path: Arquivo do documento.

    Returns:
        O texto do documento.

    Raises:
        CorpusImportError: arquivo ilegível, em formato não suportado ou que é
            uma chave de reidentificação.
    """
    text = _read_by_suffix(path)
    _recusar_tabela_de_nomes(classificar_texto(text), path.name)
    return text


def _read_by_suffix(path: Path) -> str:
    """Lê o documento com o leitor do formato dele."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".text"):
        return _read_plain(path)
    if suffix in (".md", ".markdown"):
        return _strip_markdown(_read_plain(path))
    if suffix == ".pdf":
        return _read_pdf(path)
    if suffix == ".docx":
        return _read_docx(path)
    if suffix == ".odt":
        return _read_odt(path)
    raise CorpusImportError(f"Formato de documento não suportado: {path}")


def _header_text(text: str) -> str:
    """Primeira linha não vazia do CSV, com as quebras de dentro das aspas."""
    text = text.lstrip("\r\n")
    quoted = False
    for position, char in enumerate(text):
        if char == '"':
            quoted = not quoted
        elif char in "\r\n" and not quoted:
            return text[:position]
    # aspas sem par: vale a primeira linha física
    return text if not quoted else text.splitlines()[0]


def _csv_records(text: str, delimiter: str) -> list[tuple[int, list[str]]]:
    """Registros do CSV com o número da linha, sem as linhas vazias."""
    # newline="" deixa o csv ver \r, \n e \r\n, como o pandas abre o arquivo
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    return [
        (reader.line_num, record) for record in reader
        if len(record) > 1 or (record and record[0].strip())
    ]


def _detect_delimiter(text: str) -> str:
    """Escolhe o separador do CSV entre ponto e vírgula, tabulação e vírgula.

    Conta cada separador no cabeçalho, fora das aspas. Com mais de um presente,
    como em "id;Qual a sua opinião, em geral", vale o que dá às linhas de dados
    o mesmo número de colunas do cabeçalho, depois o mais frequente no
    cabeçalho e, no empate, a ordem de ``CSV_DELIMITERS``.

    Args:
        text: Conteúdo do arquivo.

    Returns:
        O separador, ou ``ONE_COLUMN_DELIMITER`` sem nenhum no cabeçalho.
    """
    unquoted = re.sub(r'"[^"]*"', "", _header_text(text))
    counts = {d: unquoted.count(d) for d in CSV_DELIMITERS if d in unquoted}
    if len(counts) < 2:
        return next(iter(counts), ONE_COLUMN_DELIMITER)

    def score(delimiter: str) -> tuple[float, int]:
        (_, header), *rows = _csv_records(text, delimiter)
        matching = sum(len(row) == len(header) for _, row in rows)
        return matching / max(len(rows), 1), counts[delimiter]

    # o max fica com o primeiro no empate, e o dicionário segue a ordem
    return max(counts, key=score)


def _read_csv(text: str, name: str, delimiter: str | None):
    """Lê o texto de um .csv ou .tsv num quadro do pandas.

    Args:
        text: Conteúdo do arquivo.
        name: Nome do arquivo, para a mensagem de erro.
        delimiter: Separador, ou None para achar pelo cabeçalho.

    Returns:
        O quadro, com todas as colunas em texto, e o número de linhas com menos
        colunas do que o cabeçalho.

    Raises:
        CorpusImportError: arquivo vazio, aspas sem par, ou linha com mais
            colunas do que o cabeçalho.
    """
    import pandas as pd

    if not text.strip():
        raise CorpusImportError(f"Planilha vazia: {name}")
    try:
        delimiter = delimiter or _detect_delimiter(text)
        records = _csv_records(text, delimiter)
    except csv.Error as exc:
        raise CorpusImportError(
            f"Não foi possível ler {name} ({exc}). Abra a planilha e salve de "
            "novo como CSV UTF-8 ou .xlsx."
        ) from exc
    if not records:
        raise CorpusImportError(f"Planilha vazia: {name}")
    n_columns = len(records[0][1])
    for line, record in records[1:]:
        if any(cell.strip() for cell in record[n_columns:]):
            raise CorpusImportError(
                f"{name}: a linha {line} tem mais colunas do que o cabeçalho "
                f"({len(record)} e {n_columns}), sinal de separador solto no "
                "texto. Ponha o texto entre aspas, ou abra a planilha e salve "
                "como .xlsx."
            )
    with warnings.catch_warnings():
        # o aviso é das células a mais, que a conferência acima viu vazias
        warnings.simplefilter("ignore", pd.errors.ParserWarning)
        # index_col=False: a primeira coluna nunca vira índice das linhas
        try:
            frame = pd.read_csv(
                io.StringIO(text, newline=""), dtype=str, sep=delimiter,
                engine="python", index_col=False,
            )
        # EmptyDataError e UnicodeDecodeError são ValueError, como o ParserError
        except ValueError as exc:
            raise CorpusImportError(
                f"Não foi possível ler {name} ({type(exc).__name__}). Confira as "
                "aspas, que abrem no começo e fecham no fim do texto, ou abra a "
                "planilha e salve como .xlsx."
            ) from exc
    return frame, sum(len(record) < n_columns for _, record in records)


@dataclass(frozen=True)
class Planilha:
    """Conteúdo de uma planilha e o que a leitura decidiu ou deixou de fora.

    Attributes:
        linhas: ``(doc_id, variáveis, texto)`` de cada linha.
        id_da_planilha: Se o id veio de uma coluna.
        coluna_de_texto: Nome da coluna lida como texto.
        posicao_do_texto: Posição dessa coluna, a partir de 1.
        colunas: Nome de cada coluna, na ordem.
        escolha_ambigua: Se a coluna foi escolhida sozinha entre mais de uma
            candidata.
        abas_nao_lidas: Abas com conteúdo depois da primeira.
        linhas_curtas: Linhas do CSV com menos colunas do que o cabeçalho.
        pode_ter_nomes: Se parece, sem certeza, a tabela de marcador e nome.
    """

    linhas: list[tuple[str, dict[str, str], str]]
    id_da_planilha: bool
    coluna_de_texto: str
    posicao_do_texto: int
    colunas: tuple[str, ...]
    escolha_ambigua: bool
    abas_nao_lidas: int
    linhas_curtas: int
    pode_ter_nomes: bool = False


def _detect_text_column(frame, id_col: str | None) -> tuple[str, bool]:
    """Escolhe a coluna de texto e diz se havia mais de uma candidata."""
    lower = {c.lower(): c for c in frame.columns}
    hinted = [lower[hint] for hint in _TEXT_COLUMN_HINTS if hint in lower]
    if hinted:
        return hinted[0], len(hinted) > 1
    # heurística: coluna textual com maior comprimento médio
    best, best_len = None, -1.0
    for col in frame.columns:
        series = frame[col].astype(str)
        avg = series.str.len().mean()
        if avg > best_len:
            best, best_len = col, avg
    return best, any(c not in (best, id_col) for c in frame.columns)


def _read_excel(path: Path):
    """Lê a primeira aba do .xlsx e conta as demais que têm conteúdo."""
    import pandas as pd

    try:
        with pd.ExcelFile(path) as book:
            first, *others = book.sheet_names
            frame = pd.read_excel(book, sheet_name=first, dtype=str)
            unread = sum(
                len(pd.read_excel(book, sheet_name=name, header=None, nrows=1)) > 0
                for name in others
            )
    # o ParseError do XML é um SyntaxError
    except (ValueError, KeyError, SyntaxError, zipfile.BadZipFile) as exc:
        raise _unreadable(path, exc) from exc
    return frame, unread


def ler_planilha(path: Path, text_column: str | None = None) -> Planilha:
    """Lê uma planilha, com uma linha por documento.

    Args:
        path: Arquivo da planilha.
        text_column: Coluna de texto, ou None para a escolha automática.

    Returns:
        As linhas e o que a leitura decidiu. O id vem da coluna ``id``,
        ``file``, ``doc_id`` ou ``documento``. Sem ela, é
        ``<nome base>_linNNNN``.

    Raises:
        CorpusImportError: planilha ilegível, vazia, sem a coluna de texto ou
            que é uma chave de reidentificação.
    """
    recusar_excel_antigo(path.name)
    suffix = path.suffix.lower()
    unread = short = 0
    if suffix == ".xlsx":
        frame, unread = _read_excel(path)
        first_rows = [frame.columns, *frame.head(1).itertuples(index=False)]
        recusar_chave((";".join(map(str, row)) for row in first_rows), path.name)
    else:
        text = decode_text(path.read_bytes(), path.name)
        recusar_chave(text.splitlines(), path.name)
        frame, short = _read_csv(text, path.name, "\t" if suffix == ".tsv" else None)
    frame = frame.fillna("")
    # cabeçalho numérico do Excel, como 2024, vira texto
    frame.columns = [str(column) for column in frame.columns]
    if frame.empty:
        raise CorpusImportError(f"Planilha vazia: {path}")
    nomes = classificar_planilha(
        list(frame.columns),
        [frame.iloc[:, i].astype(str) for i in range(frame.shape[1])])
    _recusar_tabela_de_nomes(nomes, path.name)

    id_col = next((c for c in frame.columns if c.lower() in _ID_COLUMNS), None)
    text_col, ambiguous = text_column, False
    if not text_column:
        text_col, ambiguous = _detect_text_column(frame, id_col)
    if text_col not in frame.columns:
        raise CorpusImportError(f"Coluna de texto '{text_col}' não existe em {path}")

    var_cols = [c for c in frame.columns if c not in (text_col, id_col)]
    out: list[tuple[str, dict[str, str], str]] = []
    for i, row in frame.iterrows():
        doc_id = str(row[id_col]) if id_col else f"{path.stem}_lin{i + 1:04d}"
        variables = {c: str(row[c]) for c in var_cols}
        out.append((doc_id, variables, str(row[text_col])))
    return Planilha(
        linhas=out, id_da_planilha=id_col is not None, coluna_de_texto=text_col,
        posicao_do_texto=list(frame.columns).index(text_col) + 1,
        colunas=tuple(frame.columns), escolha_ambigua=ambiguous,
        abas_nao_lidas=unread, linhas_curtas=short,
        pode_ter_nomes=nomes is Indicio.DUVIDA,
    )


def read_spreadsheet(
    path: Path, text_column: str | None = None
) -> list[tuple[str, dict[str, str], str]]:
    """Lê uma planilha: cada linha vira (doc_id, variáveis, texto)."""
    return ler_planilha(path, text_column).linhas


def read_spreadsheet_with_ids(
    path: Path, text_column: str | None = None
) -> tuple[list[tuple[str, dict[str, str], str]], bool]:
    """Lê uma planilha e diz se o id das linhas veio de uma coluna.

    Args:
        path: Arquivo da planilha.
        text_column: Coluna de texto, ou None para a escolha automática.

    Returns:
        As linhas e se o id é da planilha (ver ``ler_planilha``).

    Raises:
        CorpusImportError: como em ``ler_planilha``.
    """
    planilha = ler_planilha(path, text_column)
    return planilha.linhas, planilha.id_da_planilha


def _is_ignored_member(relative: Path) -> bool:
    """Membro do .zip que não é documento: do sistema, do Finder ou metadata*."""
    if is_metadata_file(relative.name):
        return True
    return any(
        is_system_file(part) or part == MACOS_ARCHIVE_DIR for part in relative.parts
    )


def expand_archive(path: Path, dest_dir: Path) -> list[Path]:
    """Extrai um .zip e devolve os documentos suportados de dentro dele.

    Ficam fora os arquivos ``metadata*`` e os do sistema, pelo mesmo critério
    do topo da pasta do corpus, e tudo o que está em pasta oculta ou na
    ``__MACOSX`` do Finder.

    Args:
        path: Arquivo .zip.
        dest_dir: Pasta vazia onde o conteúdo é extraído.

    Returns:
        Os arquivos suportados, em ordem de caminho.

    Raises:
        CorpusImportError: se o .zip não abre ou traz um ``.xls``.
    """
    extracted: list[Path] = []
    try:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(dest_dir)
    except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
        raise _unreadable(path, exc) from exc
    except RuntimeError as exc:
        # senha, ou compressão que o zipfile não lê (NotImplementedError)
        raise CorpusImportError(
            f"Não foi possível extrair {path.name}: o arquivo tem senha ou usa "
            "uma compressão que o pipeline não lê. Extraia o conteúdo e ponha os "
            "arquivos na pasta do corpus, ou gere um .zip sem senha."
        ) from exc
    supported = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES
    for item in sorted(dest_dir.rglob("*")):
        if not item.is_file() or _is_ignored_member(item.relative_to(dest_dir)):
            continue
        recusar_excel_antigo(item.name)
        if item.suffix.lower() in supported:
            extracted.append(item)
    return extracted


def contar_membros_nao_lidos(dest_dir: Path) -> int:
    """Conta os arquivos extraídos de um .zip que o pipeline não lê.

    Args:
        dest_dir: Pasta onde o ``expand_archive`` extraiu o .zip.

    Returns:
        O número de arquivos em formato não lido, .zip interno incluído, sem os
        do sistema e os ``metadata*``.
    """
    supported = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES
    return sum(
        item.is_file()
        and item.suffix.lower() not in supported
        and not _is_ignored_member(item.relative_to(dest_dir))
        for item in dest_dir.rglob("*")
    )
