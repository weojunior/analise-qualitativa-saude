"""Leitores de corpus em múltiplos formatos (.txt, .md, .pdf, .docx, .odt, .csv, .xlsx, .zip).

Formatos de um documento por arquivo retornam texto; planilhas (.csv/.xlsx)
expandem uma linha por documento, com as demais colunas viram variáveis.
"""

from __future__ import annotations

import codecs
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.sax import SAXException

from .errors import CorpusImportError

#: Extensões em que cada arquivo é UM documento.
SINGLE_DOC_SUFFIXES: tuple[str, ...] = (".txt", ".text", ".md", ".markdown", ".pdf", ".docx", ".odt")
#: Extensões de planilha (uma linha = um documento).
SPREADSHEET_SUFFIXES: tuple[str, ...] = (".csv", ".tsv", ".xlsx", ".xls")
#: Extensões compactadas.
ARCHIVE_SUFFIXES: tuple[str, ...] = (".zip",)

#: Começo do nome dos arquivos que o sistema cria e que nunca são documento:
#: ocultos (inclusive os ._nome do macOS) e a trava do Word (~$nome.docx).
SYSTEM_FILE_PREFIXES: tuple[str, ...] = (".", "~$")
#: Pasta que o Finder acrescenta ao .zip com os metadados do macOS.
MACOS_ARCHIVE_DIR: str = "__MACOSX"
#: Começo do nome dos arquivos de variáveis, que não são documento do corpus.
METADATA_PREFIX: str = "metadata"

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


#: Falantes descartados por padrão (moldura do grupo, não discurso dos participantes).
DEFAULT_DROP_SPEAKERS: tuple[str, ...] = (
    "moderador", "mediador", "palestrante", "entrevistador",
    "facilitador", "pesquisador", "coordenador", "apresentador",
)

#: Candidato a rótulo de falante no início de um parágrafo ("Participante 6:",
#: "Moderador:", ...). Só vira rótulo pelo critério de ``_is_speaker_label``. O
#: rótulo pode estar sozinho na linha, com a fala na linha seguinte.
_SPEAKER_RE = re.compile(
    r"^\s*([A-Za-zÀ-ÿ][A-Za-zÀ-ÿ.\d ]{0,38}?)\s*:(?:\s|$)", re.UNICODE
)

#: O que pode vir antes do rótulo em formato não reconhecido (horário, traço,
#: colchete, número de linha): tudo o que não é letra.
_BEFORE_LABEL = r"^[\W\d_]*"
#: O que vem depois do rótulo em formato não reconhecido: dois-pontos perto, ou
#: tabulação, traço, barra, parêntese ou o fim da linha logo em seguida.
_AFTER_LABEL = r"\w*(?:[^:,\n]{0,38}:|\s*\d*\s*(?:\t|[-–—|/(\[]|$))"
#: Começo de linha com cara de rótulo de qualquer falante ("Dona Maria:",
#: "[00:02] Pai:", "Mãe (Ana):").
_ANY_LABEL_RE = re.compile(_BEFORE_LABEL + r"([^\W\d_][^:\n]{0,38}):")
#: Palavra curta que pode ficar em minúscula num nome ("Maria da Silva").
_SHORT_WORD_LEN = 3


#: Anotações do transcritor entre parênteses ou colchetes (ex.: "(inaudível)").
_ARTIFACT_BRACKETS = re.compile(r"[\(\[][^)\]\n]{0,60}[\)\]]")
#: Marcações soltas que nunca são conteúdo.
_ARTIFACT_WORDS = re.compile(r"(?i)\b(?:inaud[ií]vel|incompreens[ií]vel|ininteleg[ií]vel|ininteligível)\b")
#: Rótulos de fala residuais dentro do texto (ex.: "Participante 3", "Moderador").
_LABEL_WORDS = re.compile(
    r"(?i)\b(?:participante|moderador|palestrante|entrevistador[a]?|mediador[a]?)\s*\d*\b"
)


def clean_transcription_artifacts(text: str) -> str:
    """Remove anotações de transcrição e rótulos de fala residuais do texto."""
    text = _ARTIFACT_BRACKETS.sub(" ", text)
    text = _ARTIFACT_WORDS.sub(" ", text)
    text = _LABEL_WORDS.sub(" ", text)
    return re.sub(r"[ \t]{2,}", " ", text)


def _speaker_regex(
    patterns: list[str] | tuple[str, ...] | None,
) -> re.Pattern[str] | None:
    """Expressão que casa o começo do rótulo com um dos falantes, como texto."""
    if not patterns:
        return None
    alternatives = "|".join(re.escape(pattern) for pattern in patterns)
    return re.compile(r"(?i)^\s*(?:" + alternatives + r")")


def _is_speaker_label(label: str, drop_re: re.Pattern[str] | None) -> bool:
    """Rótulo de falante: uma palavra, com número ou um falante a descartar."""
    return (
        " " not in label
        or any(char.isdigit() for char in label)
        or (drop_re is not None and drop_re.match(label) is not None)
    )


def split_turns(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None = None
) -> list[tuple[str | None, str]]:
    """Divide um texto em turnos (falante, fala) pelos rótulos no início de linha.

    Um começo de linha "Nome: " só é rótulo quando tem uma palavra
    ("Moderador:", "Mãe:"), tem número ("Participante 6:") ou casa com um dos
    ``drop_patterns`` ("Pesquisadora Ana:" com "pesquisador"). Assim a fala
    relatada ("Ela me disse: come tudo.") fica inteira no texto.

    Args:
        text: Texto do documento.
        drop_patterns: Falantes a descartar, como em ``filter_speaker_turns``.

    Returns:
        Os turnos na ordem do texto. O trecho antes do primeiro rótulo vem com
        falante None.
    """
    drop_re = _speaker_regex(drop_patterns)
    turns: list[tuple[str | None, str]] = []
    speaker: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        match = _SPEAKER_RE.match(line)
        if match and _is_speaker_label(match.group(1).strip(), drop_re):
            if buf or speaker is not None:
                turns.append((speaker, "\n".join(buf)))
            speaker = match.group(1).strip()
            buf = [line[match.end():]]
        else:
            buf.append(line)
    if buf or speaker is not None:
        turns.append((speaker, "\n".join(buf)))
    return turns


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
class FiltroDeTurnos:
    """Resultado do filtro de turnos num documento.

    Attributes:
        texto: Texto sem os turnos retirados.
        retirados: Turnos retirados.
        rotulos_que_ficaram: Linhas do texto que ficou que começam com um
            falante da lista em formato que o filtro não reconhece.
        rotulos_que_sairam: Linhas dos turnos retirados com cara de rótulo de
            outro falante, que o filtro não reconheceu e tirou junto.
    """

    texto: str
    retirados: int
    rotulos_que_ficaram: int
    rotulos_que_sairam: int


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
    if not drop_patterns:
        return 0
    alternatives = "|".join(
        re.escape(unicodedata.normalize("NFC", p)) for p in drop_patterns
    )
    similar = re.compile(
        rf"(?i){_BEFORE_LABEL}(?:{alternatives}){_AFTER_LABEL}"
    )
    lines = unicodedata.normalize("NFC", text).splitlines()
    return sum(1 for line in lines if similar.match(line))


def _looks_like_other_label(line: str, drop_re: re.Pattern[str]) -> bool:
    """Linha com cara de rótulo de um falante fora da lista ("Dona Maria:")."""
    match = _ANY_LABEL_RE.match(line)
    if match is None or drop_re.match(match.group(1)):
        return False
    words = re.findall(r"[^\W\d_]+", match.group(1))
    return words[0][0].isupper() and all(
        word[0].isupper() or len(word) <= _SHORT_WORD_LEN for word in words
    )


def filtrar_turnos(
    text: str, drop_patterns: list[str] | tuple[str, ...] | None
) -> FiltroDeTurnos:
    """Remove os turnos dos falantes da lista e conta o que ficou em dúvida.

    Args:
        text: Texto do documento.
        drop_patterns: Falantes a retirar. Cada um é texto literal e casa com o
            começo do rótulo, sem diferenciar caixa.

    Returns:
        O texto filtrado e as contagens. Sem nenhum rótulo reconhecido, o texto
        é o original.
    """
    drop_re = _speaker_regex(drop_patterns)
    if drop_re is None:
        return FiltroDeTurnos(text, 0, 0, 0)
    turns = split_turns(text, drop_patterns)
    dropped = [body for spk, body in turns if spk and drop_re.match(spk)]
    kept = text
    if any(spk for spk, _ in turns):
        kept = "\n".join(
            body for spk, body in turns if not (spk and drop_re.match(spk))
        )
    taken = sum(
        _looks_like_other_label(line, drop_re)
        for body in dropped
        # a primeira linha é a fala que segue o próprio rótulo
        for line in unicodedata.normalize("NFC", body).splitlines()[1:]
    )
    return FiltroDeTurnos(
        kept, len(dropped), contar_rotulos_parecidos(kept, drop_patterns), taken,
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
    return text.replace("\r\n", "\n").replace("\r", "\n")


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
    except (OpcError, KeyError, zipfile.BadZipFile) as exc:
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
    """Lê um arquivo de documento único e devolve o texto."""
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


def _detect_text_column(frame) -> str:
    lower = {c.lower(): c for c in frame.columns}
    for hint in _TEXT_COLUMN_HINTS:
        if hint in lower:
            return lower[hint]
    # heurística: coluna textual com maior comprimento médio
    best, best_len = None, -1.0
    for col in frame.columns:
        series = frame[col].astype(str)
        avg = series.str.len().mean()
        if avg > best_len:
            best, best_len = col, avg
    return best


def read_spreadsheet(
    path: Path, text_column: str | None = None
) -> list[tuple[str, dict[str, str], str]]:
    """Lê uma planilha: cada linha vira (doc_id, variáveis, texto)."""
    rows, _ = read_spreadsheet_with_ids(path, text_column)
    return rows


def read_spreadsheet_with_ids(
    path: Path, text_column: str | None = None
) -> tuple[list[tuple[str, dict[str, str], str]], bool]:
    """Lê uma planilha e diz se o id das linhas veio de uma coluna.

    Args:
        path: Arquivo da planilha.
        text_column: Coluna de texto, ou None para a escolha automática.

    Returns:
        As linhas, como em ``read_spreadsheet``, e True quando a planilha tem
        coluna ``id``, ``file``, ``doc_id`` ou ``documento``. Sem ela, o id é
        ``<nome base>_linNNNN``.

    Raises:
        CorpusImportError: planilha ilegível, vazia ou sem a coluna de texto.
    """
    import pandas as pd

    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xls"):
        try:
            frame = pd.read_excel(path, dtype=str)
        except (ValueError, KeyError, zipfile.BadZipFile) as exc:
            raise _unreadable(path, exc) from exc
    else:
        sep = "\t" if suffix == ".tsv" else None
        text = decode_text(path.read_bytes(), path.name)
        # newline="" deixa o csv ver \r, \n e \r\n, como o pandas abre o arquivo
        buffer = io.StringIO(text, newline="")
        frame = pd.read_csv(buffer, dtype=str, sep=sep, engine="python")
    frame = frame.fillna("")
    if frame.empty:
        raise CorpusImportError(f"Planilha vazia: {path}")

    text_col = text_column or _detect_text_column(frame)
    if text_col not in frame.columns:
        raise CorpusImportError(f"Coluna de texto '{text_col}' não existe em {path}")

    id_col = next((c for c in frame.columns if c.lower() in ("id", "file", "doc_id", "documento")), None)
    var_cols = [c for c in frame.columns if c not in (text_col, id_col)]
    out: list[tuple[str, dict[str, str], str]] = []
    for i, row in frame.iterrows():
        doc_id = str(row[id_col]) if id_col else f"{path.stem}_lin{i + 1:04d}"
        variables = {c: str(row[c]) for c in var_cols}
        out.append((doc_id, variables, str(row[text_col])))
    return out, id_col is not None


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
        CorpusImportError: se o .zip não abre.
    """
    extracted: list[Path] = []
    try:
        with zipfile.ZipFile(path) as archive:
            archive.extractall(dest_dir)
    except zipfile.BadZipFile as exc:
        raise _unreadable(path, exc) from exc
    supported = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES
    for item in sorted(dest_dir.rglob("*")):
        if (
            item.is_file()
            and item.suffix.lower() in supported
            and not _is_ignored_member(item.relative_to(dest_dir))
        ):
            extracted.append(item)
    return extracted
