"""Importação do corpus e segmentação UCI/UCE (terminologia IRaMuTeQ).

* UCI  -- unidade de contexto inicial: cada arquivo (uma entrevista/grupo focal).
* UCE  -- unidade de contexto elementar: segmento de ~``uce_size`` unidades,
  cortado no melhor separador como no IRaMuTeQ 0.8a7. É a unidade de análise
  da CHD de Reinert.

Metadados (variáveis) por arquivo: opcional ``metadata.csv`` no diretório do
corpus, com uma coluna ``file`` (nome do arquivo) e demais colunas como
variáveis (ex.: grupo, sexo, idade). Sem ele, cria-se a variável ``source``.
"""

from __future__ import annotations

import csv
import io
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Mapping
from typing import Any, NamedTuple

from .errors import CorpusImportError
from .lexique import Lexique
from .manifesto import conferir_codigos_do_corpus
from .pseudonimos import (
    CHAVE_PSEUDONIMIZAR,
    codigo_da_linha,
    mapear_arquivos,
    mapear_membros,
)
from .preprocess import Preprocessor, lemma_state_from_form
from .readers import (
    ARCHIVE_SUFFIXES,
    SINGLE_DOC_SUFFIXES,
    SPREADSHEET_SUFFIXES,
    Planilha,
    decode_text,
    expand_archive,
    contar_membros_nao_lidos,
    contar_rotulos_parecidos,
    filtrar_turnos,
    is_metadata_file,
    is_system_file,
    ler_planilha,
    limpar_anotacoes,
    read_single_document,
    recusar_excel_antigo,
)
from .relato_importacao import (
    LIMITE_DA_PERDA,
    MSG_VARIAVEIS_IGUAIS,
    RelatoDaImportacao,
)
from .tabela_de_nomes import Indicio, classificar_texto
from .tokenize import normalize_text, tokenize

#: Chave do ``prepared.json`` com a coluna de texto das planilhas escolhida na
#: preparação (None quando a escolha foi automática).
PREPARED_TEXT_COLUMN: str = "text_column"

#: Chave do ``prepared.json`` com o nome das colunas de texto escolhidas sem
#: ``--text-column``, uma por nome distinto. Só existe com planilha no corpus.
PREPARED_DETECTED_COLUMNS: str = "text_columns_detected"

#: Arquivo de variáveis lido no topo da pasta, sem diferenciar caixa.
METADATA_FILE: str = "metadata.csv"

#: Colunas que o pipeline grava nas tabelas por UCE e que uma variável do estudo
#: não pode ter como nome.
RESERVED_VARIABLES: tuple[str, ...] = (
    "n_tokens", "n_active", "uce_id", "uci_id", "classe_py", "classe_r",
)

#: Tamanho-alvo de uma UCE em número de unidades (padrão do IRaMuTeQ/config).
DEFAULT_UCE_SIZE: int = 40

#: Folga acima do alvo: a UCE tem no máximo ``uce_size + 15`` unidades
#: (make_uces do IRaMuTeQ 0.8a7, corpus.py:1658-1673).
UCE_SIZE_SLACK: int = 15

#: Peso de cada separador no corte da UCE (decouperlist, corpus.py:1202-1256).
SEPARATOR_WEIGHTS: dict[str, float] = {
    ".": 6.0, "?": 6.0, "!": 6.0, ":": 5.0, ";": 4.0, ",": 1.0,
}

#: Peso do corte depois de uma palavra ou de um número.
WORD_CUT_WEIGHT: float = 0.01

#: Marcador de fim de texto acrescentado à lista de unidades (prep_txtlist).
_END_MARK: str = "$"

#: Rótulo de palavra, número ou expressão na lista de unidades do corte. Só o
#: separador leva o próprio sinal como rótulo.
_WORD_LABEL: str = ""

#: Unidades do corte, sobre o texto em NFKC: palavra (a mesma expressão do
#: ``tokenize``), número, reticências e separador. O IRaMuTeQ apaga as
#: reticências antes do corte (``£$£`` fora do ``keep_caract``), então elas não
#: contam. O NFKC já trocou ``…`` por três pontos.
_UNIT_RE = re.compile(
    r"(?P<word>[^\W\d_]+(?:_[^\W\d_]+)*)"
    r"|(?P<number>\d+)"
    r"|(?P<ellipsis>\.\.\.)"
    r"|(?P<separator>[.?!:;,])",
    re.UNICODE,
)

#: Extensões de arquivo aceitas como documentos do corpus.
TEXT_SUFFIXES: tuple[str, ...] = (".txt", ".text")
DOCX_SUFFIXES: tuple[str, ...] = (".docx",)

#: Extensões que viram documento, no topo da pasta e dentro do .zip.
_SUFIXOS_LIDOS: tuple[str, ...] = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES

#: Codificações tentadas ao ler .txt, em ordem.
_ENCODINGS: tuple[str, ...] = ("utf-8-sig", "utf-8", "cp1252", "latin-1")

#: Caracteres que quebram o dtm.csv (separador e fim de linha) se entram no id
#: do documento, que é o começo do id de cada UCE.
_FORBIDDEN_ID_CHARS: tuple[str, ...] = (";", "\n", "\r")


@dataclass
class Uce:
    """Segmento elementar de contexto."""

    uci_id: str
    index: int
    text: str
    tokens: list[str] = field(default_factory=list)
    active_lemmas: list[str] = field(default_factory=list)

    @property
    def uce_id(self) -> str:
        return f"{self.uci_id}__uce{self.index:04d}"


class _Unit(NamedTuple):
    """Unidade do corte: posição no texto e token (só de palavra e expressão)."""

    label: str
    start: int
    end: int
    token: str | None


@dataclass
class Uci:
    """Documento inteiro (uma entrevista/grupo) com suas variáveis."""

    uci_id: str
    variables: dict[str, str]
    text: str
    uces: list[Uce] = field(default_factory=list)


class LinhaDoMetadata(NamedTuple):
    """Linha do metadata.csv: posição no arquivo, nome e variáveis."""

    numero: int
    arquivo: str
    variaveis: dict[str, str]


def _load_metadata(meta_path: Path) -> list[LinhaDoMetadata]:
    """Lê o metadata.csv tolerando o que apps de planilha costumam fazer:
    separador vírgula ou ponto e vírgula, linhas-lixo antes do cabeçalho, quebra
    de linha dentro da célula, que vira espaço, e as codificações dos .txt
    (cp1252 do Excel no Windows, UTF-16 com BOM)."""
    text = decode_text(meta_path.read_bytes(), meta_path.name)
    delimiter = ";" if text.count(";") >= text.count(",") else ","
    # newline="" entrega ao csv a quebra de linha que está entre aspas
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    rows = [(reader.line_num, [_em_uma_linha(c) for c in r]) for r in reader]
    header_idx = next(
        (i for i, (_, r) in enumerate(rows)
         if any(c.lower() == "file" for c in r)),
        None,
    )
    if header_idx is None:
        raise CorpusImportError("metadata.csv precisa de uma coluna 'file'")
    header = rows[header_idx][1]
    file_col = next(j for j, c in enumerate(header) if c.lower() == "file")
    out: list[LinhaDoMetadata] = []
    for number, r in rows[header_idx + 1:]:
        if len(r) <= file_col or not r[file_col]:
            continue
        out.append(LinhaDoMetadata(number, r[file_col], {
            header[j]: r[j]
            for j in range(len(header))
            if j != file_col and j < len(r) and header[j]
        }))
    return out


def _em_uma_linha(celula: str) -> str:
    """Célula sem espaço nas pontas e com a quebra de linha trocada por espaço."""
    return " ".join(p for linha in celula.splitlines() if (p := linha.strip()))


def _normalizar_nome(nome: str) -> str:
    """Nome de arquivo em NFC e sem diferença de caixa, para comparar."""
    return unicodedata.normalize("NFC", nome).casefold()


def _achar_documento(arquivo: str, nomes: list[str]) -> str | None:
    """Acha o documento que uma linha do metadata.csv cita.

    Vale o nome exato, depois o nome em NFC sem diferenciar caixa e, por fim, o
    nome sem extensão. Nos dois últimos, só quando um documento serve.

    Args:
        arquivo: valor da coluna ``file``.
        nomes: nome de cada documento do corpus.

    Returns:
        O nome do documento, ou None.
    """
    if arquivo in nomes:
        return arquivo
    procurado = _normalizar_nome(arquivo)
    for candidatos in (
        [n for n in nomes if _normalizar_nome(n) == procurado],
        [n for n in nomes if _normalizar_nome(Path(n).stem) == procurado],
    ):
        if candidatos:
            return candidatos[0] if len(candidatos) == 1 else None
    return None


def _casar_metadata(
    linhas: list[LinhaDoMetadata], nomes: list[str], relato: RelatoDaImportacao,
) -> dict[str, dict[str, str]]:
    """Liga cada documento às variáveis da linha dele no metadata.csv.

    Args:
        linhas: linhas do metadata.csv.
        nomes: nome de cada documento de arquivo do corpus.
        relato: recebe as contagens do que ficou sem par.

    Returns:
        As variáveis de cada documento que tem linha, pelo nome do arquivo.

    Raises:
        CorpusImportError: se duas linhas do mesmo arquivo têm valores
            diferentes. A mensagem dá o número das linhas.
    """
    vistas: dict[str, LinhaDoMetadata] = {}
    casadas: dict[str, dict[str, str]] = {}
    for linha in linhas:
        nome = _achar_documento(linha.arquivo, nomes)
        chave = nome if nome is not None else _normalizar_nome(linha.arquivo)
        anterior = vistas.setdefault(chave, linha)
        if anterior is not linha:
            if anterior.variaveis != linha.variaveis:
                raise CorpusImportError(
                    f"metadata.csv: as linhas {anterior.numero} e {linha.numero} "
                    "são do mesmo arquivo e têm valores diferentes. Deixe uma "
                    "linha por arquivo."
                )
            relato.metadata_repetidas += 1
        elif nome is None:
            relato.metadata_sem_arquivo += 1
        else:
            casadas[nome] = linha.variaveis
    relato.docs_sem_metadata = sum(nome not in casadas for nome in nomes)
    return casadas


def _check_document_ids(ids_and_sources: list[tuple[str, str]]) -> None:
    """Confere se cada id de documento é único e cabe no dtm.csv.

    O id da UCI é o começo do id de cada UCE, que o ``chd_reference.R`` lê como
    ``row.names`` do dtm.csv. Id repetido para o R, e ``;`` ou quebra de linha
    desalinham as colunas.

    Args:
        ids_and_sources: Id de cada UCI e o arquivo de onde veio, na ordem.

    Raises:
        CorpusImportError: com cada id problemático e os arquivos dele.
    """
    sources: dict[str, list[str]] = {}
    for uci_id, source in ids_and_sources:
        sources.setdefault(uci_id, []).append(source)
    problems: list[str] = []
    for uci_id, files in sources.items():
        listed = ", ".join(sorted(set(files)))
        if any(char in uci_id for char in _FORBIDDEN_ID_CHARS):
            problems.append(f"  {uci_id!r} tem ';' ou quebra de linha: {listed}")
        if len(files) > 1:
            problems.append(f"  {uci_id!r} se repete: {listed}")
    if problems:
        raise CorpusImportError(
            "O nome base de cada documento vira o id das UCEs e precisa ser "
            "único, sem ';' nem quebra de linha. Renomeie os arquivos (ou, na "
            "planilha, os valores da coluna de id):\n" + "\n".join(problems)
        )


def conferir_variaveis(
    ucis: list[Uci], colunas_de_planilha: Mapping[str, int] | None = None,
) -> list[str]:
    """Confere o nome das variáveis do estudo antes de gravar o uce_meta.csv.

    Args:
        ucis: Documentos importados, com as variáveis.
        colunas_de_planilha: Posição das variáveis que vêm de planilha. O aviso
            dá a posição no lugar do nome, porque sem cabeçalho a primeira linha
            de dados vira nome de coluna.

    Returns:
        Um aviso com as variáveis que só diferem na caixa ou na forma Unicode,
        ou a lista vazia.

    Raises:
        CorpusImportError: se uma variável tem nome de coluna do pipeline (ver
            ``RESERVED_VARIABLES``).
    """
    names = list(dict.fromkeys(name for uci in ucis for name in uci.variables))
    reserved = [name for name in names if name in RESERVED_VARIABLES]
    if reserved:
        raise CorpusImportError(
            f"Variável com nome reservado do pipeline: {', '.join(reserved)}. "
            "Renomeie a coluna no metadata.csv ou na planilha."
        )
    positions = colunas_de_planilha or {}
    groups: dict[str, list[str]] = {}
    for name in names:
        shown = f"coluna {positions[name]} da planilha" if name in positions else name
        groups.setdefault(_normalizar_nome(name), []).append(shown)
    repeated = [", ".join(group) for group in groups.values() if len(group) > 1]
    return [MSG_VARIAVEIS_IGUAIS.format(nomes="; ".join(repeated))] if repeated else []


#: Linha da chave de pseudônimos: código, arquivo (rótulo) e id original.
LinhaDaChave = tuple[str, str, str]


def import_directory(
    corpus_dir: str | Path,
    text_column: str | None = None,
    drop_speakers: list[str] | tuple[str, ...] | None = None,
    pseudonimizar: bool = False,
    relato: RelatoDaImportacao | None = None,
) -> list[Uci]:
    """Importa um diretório de corpus em múltiplos formatos e retorna as UCIs.

    Cada .txt/.md/.pdf/.docx/.odt vira uma UCI; cada linha de planilha
    (.csv/.xlsx/.tsv) vira uma UCI; arquivos .zip são extraídos e seu conteúdo
    incorporado. O ``metadata.csv`` (se houver) atribui variáveis aos arquivos
    de documento único pelo nome de arquivo, em NFC, sem diferenciar caixa, com
    ou sem a extensão. Arquivos ``metadata*`` e os do
    sistema (ocultos, ``._nome`` do macOS, trava ``~$`` do Word) ficam fora, no
    topo e dentro do .zip.

    ``drop_speakers``: se informado, remove dos documentos de texto os turnos
    cujo falante casa com esses padrões (ex.: moderador, palestrante).

    ``pseudonimizar``: troca o id e a variável ``source`` padrão pelo código do
    arquivo (RN-45, ver ``pseudonimos.py``), depois de casar o ``metadata.csv``
    pelo nome real. O texto não muda.

    ``relato``: se informado, recebe as contagens do que entrou e do que ficou
    de fora (ver ``relato_importacao.py``).

    Levanta ``CorpusImportError`` quando dois documentos têm o mesmo id (nome
    base do arquivo ou id da linha da planilha) ou quando o id tem ``;`` ou
    quebra de linha. Com ``pseudonimizar``, a conferência vale para os ids
    originais, para a opção não mudar o corpus aceito.
    """
    ucis, _ = _importar(corpus_dir, text_column, drop_speakers, pseudonimizar, relato)
    return ucis


def import_directory_pseudonimizado(
    corpus_dir: str | Path,
    text_column: str | None = None,
    drop_speakers: list[str] | tuple[str, ...] | None = None,
    relato: RelatoDaImportacao | None = None,
) -> tuple[list[Uci], list[LinhaDaChave]]:
    """Importa o corpus com os códigos e devolve também as linhas da chave.

    Args:
        corpus_dir: pasta do corpus.
        text_column: coluna de texto das planilhas, ou None.
        drop_speakers: falantes a remover dos documentos de texto, ou None.
        relato: recebe as contagens da importação, se informado.

    Returns:
        As UCIs, como ``import_directory(..., pseudonimizar=True)``, e uma
        linha ``(código, arquivo, id original)`` por arquivo do topo, membro de
        .zip e linha de planilha, em ordem de código. O arquivo é o rótulo das
        mensagens de erro (``lote.zip/membro`` no .zip), e o id original é o
        valor da coluna de id da planilha, ou vazio.

    Raises:
        CorpusImportError: como em ``import_directory``.
    """
    return _importar(corpus_dir, text_column, drop_speakers, True, relato)


def _listar_o_topo(corpus_dir: Path) -> list[Path]:
    """Arquivos do topo da pasta, fora os do sistema, em ordem de caminho."""
    return sorted(
        p for p in corpus_dir.iterdir() if p.is_file() and not is_system_file(p.name)
    )


def _importar(
    corpus_dir: str | Path,
    text_column: str | None,
    drop_speakers: list[str] | tuple[str, ...] | None,
    pseudonimizar: bool,
    relato: RelatoDaImportacao | None,
) -> tuple[list[Uci], list[LinhaDaChave]]:
    """Lê o corpus (ver ``import_directory``) e monta as linhas da chave."""
    corpus_dir = Path(corpus_dir)
    if not corpus_dir.is_dir():
        raise CorpusImportError(f"Diretório de corpus inexistente: {corpus_dir}")
    relato = relato if relato is not None else RelatoDaImportacao()
    relato.filtro_ativo = bool(drop_speakers)

    visible = _listar_o_topo(corpus_dir)
    meta_path = next(
        (p for p in visible if p.name.lower() == METADATA_FILE), None,
    )
    relato.metadata_nao_lidos = sum(
        is_metadata_file(p.name) and p != meta_path for p in visible
    )
    # lido antes dos documentos, para o erro dele sair primeiro
    metadata_rows = _load_metadata(meta_path) if meta_path is not None else None
    metadata: dict[str, dict[str, str]] = {}
    top_files = [p for p in visible if not is_metadata_file(p.name)]
    for path in top_files:
        recusar_excel_antigo(path.name)
    relato.arquivos_nao_lidos = sum(
        p.suffix.lower() not in _SUFIXOS_LIDOS + ARCHIVE_SUFFIXES for p in top_files
    )
    relato.subpastas = sum(
        p.is_dir() and not is_system_file(p.name) for p in corpus_dir.iterdir()
    )
    # o código é função pura dos nomes, igual na preparação e nas etapas
    codes = mapear_arquivos(p.name for p in visible) if pseudonimizar else {}
    key_rows: list[LinhaDaChave] = [
        (code, name, "") for name, code in codes.items()
    ]

    # cada arquivo com o rótulo que aparece nas mensagens de erro e o código
    worklist: list[tuple[Path, str, str | None]] = []
    tmp_dirs: list[Path] = []

    ucis: list[Uci] = []
    original_ids: list[str] = []
    sources: list[str] = []
    try:
        for path in top_files:
            if path.suffix.lower() in ARCHIVE_SUFFIXES:
                tmp = Path(tempfile.mkdtemp(prefix="labiialex_zip_"))
                tmp_dirs.append(tmp)
                members = [
                    (member, member.relative_to(tmp).as_posix())
                    for member in expand_archive(path, tmp)
                ]
                relato.arquivos_nao_lidos += contar_membros_nao_lidos(tmp)
                member_codes = (
                    mapear_membros(codes[path.name], [rel for _, rel in members])
                    if pseudonimizar else {}
                )
                for member, rel in members:
                    label = f"{path.name}/{rel}"
                    worklist.append((member, label, member_codes.get(rel)))
                    if pseudonimizar:
                        key_rows.append((member_codes[rel], label, ""))
            else:
                worklist.append((path, path.name, codes.get(path.name)))

        if metadata_rows is not None:
            metadata = _casar_metadata(
                metadata_rows,
                [path.name for path, _, _ in worklist
                 if path.suffix.lower() in SINGLE_DOC_SUFFIXES],
                relato,
            )
        for path, source, code in worklist:
            suffix = path.suffix.lower()
            if suffix in SPREADSHEET_SUFFIXES:
                sheet = ler_planilha(path, text_column)
                _relatar_planilha(relato, sheet, text_column, drop_speakers)
                for line, (doc_id, variables, text) in enumerate(
                    sheet.linhas, start=1,
                ):
                    uci_id = doc_id
                    if code is not None:
                        uci_id = codigo_da_linha(code, line)
                        key_rows.append(
                            (uci_id, source, doc_id if sheet.id_da_planilha else "")
                        )
                    ucis.append(Uci(uci_id=uci_id,
                                    variables=variables or {"source": uci_id},
                                    text=text))
                    original_ids.append(doc_id)
                    sources.append(source)
            elif suffix in SINGLE_DOC_SUFFIXES:
                uci_id = code if code is not None else path.stem
                text = read_single_document(path)
                relato.arquivos_com_nomes_em_duvida += (
                    classificar_texto(text) is Indicio.DUVIDA)
                text = _tirar_turnos(text, drop_speakers, relato, uci_id)
                text, removed = limpar_anotacoes(text)
                relato.limpeza.update(removed)
                variables = dict(metadata.get(path.name, {})) or {"source": uci_id}
                ucis.append(Uci(uci_id=uci_id, variables=variables, text=text))
                original_ids.append(path.stem)
                sources.append(source)
    finally:
        for tmp in tmp_dirs:
            shutil.rmtree(tmp, ignore_errors=True)

    if not ucis:
        raise CorpusImportError(
            f"Nenhum documento suportado em {corpus_dir} "
            "(.txt/.md/.pdf/.docx/.odt/.csv/.xlsx/.zip)."
        )
    _check_document_ids(list(zip(original_ids, sources)))
    return ucis, sorted(key_rows)


def _tirar_turnos(
    text: str, drop_speakers: list[str] | tuple[str, ...] | None,
    relato: RelatoDaImportacao, uci_id: str,
) -> str:
    """Filtra os turnos de um documento e soma as contagens ao relato."""
    filtro = filtrar_turnos(text, drop_speakers)
    relato.textos_retirados.extend(
        (uci_id, turno.rotulo, turno.texto) for turno in filtro.turnos
    )
    relato.turnos_em_paragrafos += sum(
        turno.em_paragrafos for turno in filtro.turnos
    )
    relato.docs_de_texto += 1
    relato.turnos_retirados += filtro.retirados
    relato.docs_com_turno_retirado += filtro.retirados > 0
    relato.rotulos_que_ficaram += filtro.rotulos_que_ficaram
    relato.docs_com_rotulo_que_ficou += filtro.rotulos_que_ficaram > 0
    relato.rotulos_que_sairam += filtro.rotulos_que_sairam
    relato.docs_com_rotulo_que_saiu += filtro.rotulos_que_sairam > 0
    relato.palavras_do_texto += filtro.palavras
    relato.palavras_retiradas += filtro.palavras_retiradas
    relato.docs_com_perda_grande += (
        filtro.palavras_retiradas > LIMITE_DA_PERDA * filtro.palavras
    )
    relato.rotulos_em_duvida += filtro.rotulos_em_duvida
    relato.docs_com_rotulo_em_duvida += filtro.rotulos_em_duvida > 0
    relato.linhas_curtas_que_ficaram += filtro.linhas_curtas_que_ficaram
    relato.docs_com_linha_curta += filtro.linhas_curtas_que_ficaram > 0
    relato.docs_com_rotulo_repetido += bool(filtro.rotulos_repetidos)
    relato.rotulos_repetidos.update(dict(filtro.rotulos_repetidos))
    return filtro.texto


def _relatar_planilha(
    relato: RelatoDaImportacao, sheet: Planilha, text_column: str | None,
    drop_speakers: list[str] | tuple[str, ...] | None,
) -> None:
    """Soma ao relato as linhas, a coluna escolhida e o que ficou de fora."""
    relato.docs_de_planilha += len(sheet.linhas)
    relato.abas_nao_lidas += sheet.abas_nao_lidas
    relato.linhas_curtas += sheet.linhas_curtas
    relato.arquivos_com_nomes_em_duvida += sheet.pode_ter_nomes
    if not text_column and sheet.coluna_de_texto not in relato.colunas_detectadas:
        relato.colunas_detectadas.append(sheet.coluna_de_texto)
    if sheet.escolha_ambigua:
        relato.colunas_ambiguas.append((sheet.posicao_do_texto, len(sheet.colunas)))
    for position, name in enumerate(sheet.colunas, start=1):
        relato.colunas_de_variavel.setdefault(name, position)
    for _, _, text in sheet.linhas:
        rotulos = contar_rotulos_parecidos(text, drop_speakers)
        relato.rotulos_na_planilha += rotulos
        relato.docs_com_rotulo_na_planilha += rotulos > 0


def import_prepared(info: Mapping[str, Any]) -> list[Uci]:
    """Relê o corpus de uma pasta preparada como a preparação o leu.

    Usa a pasta, a coluna de texto das planilhas, o filtro de turnos e a
    pseudonimização que o ``prepared.json`` registra. Pasta preparada por
    versão anterior, sem a coluna, volta à escolha automática da coluna, e sem
    a chave ``pseudonimizar`` lê sem códigos.

    Args:
        info: conteúdo do ``prepared.json``.

    Returns:
        As UCIs, como ``import_directory`` as devolve.

    Raises:
        CorpusImportError: se o corpus não existe mais ou não pode ser lido.
        PseudonimizacaoError: na preparação pseudonimizada, se o corpus
            ganhou, perdeu ou trocou arquivos e os códigos se deslocaram.
    """
    conferir_codigos_do_corpus(info)
    return import_directory(
        info["corpus_dir"],
        text_column=info.get(PREPARED_TEXT_COLUMN),
        drop_speakers=info.get("turn_filter"),
        pseudonimizar=bool(info.get(CHAVE_PSEUDONIMIZAR, False)),
    )


def _star_part(text: str) -> str:
    """Chave ou valor da linha de estrelas, sem espaço (o IRaMuTeQ separa nele)."""
    return str(text).strip().replace(" ", "-")


def export_iramuteq_corpus(ucis: list[Uci], path: str | Path) -> Path:
    """Exporta o corpus limpo no formato de texto do IRaMuTeQ (linhas ****)."""
    path = Path(path)
    with path.open("w", encoding="utf-8") as handle:
        for uci in ucis:
            stars = " ".join(
                f"*{_star_part(key)}_{_star_part(value)}"
                for key, value in uci.variables.items() if str(value).strip()
            )
            handle.write(f"**** {stars}\n".rstrip() + "\n")
            handle.write(uci.text.strip() + "\n\n")
    return path


def _cut_units(
    chain: list[str], max_len: int, target: int
) -> tuple[bool, list[str], list[str]]:
    """Corta o começo da lista de unidades, como o ``decouperlist`` do IRaMuTeQ.

    Transcrição de ``decouperlist`` (IRaMuTeQ 0.8a7, corpus.py:1202-1256). Se o
    marcador de fim cabe na janela de ``max_len + 1`` unidades, o resto inteiro
    é a última UCE. Senão, de trás para a frente, fica a posição de maior peso
    dividido por ``abs(target - posição) + 1``, com desigualdade estrita.

    Args:
        chain: Rótulos das unidades restantes, terminados pelo marcador de fim.
        max_len: Tamanho máximo da UCE (``uce_size + 15``).
        target: Tamanho-alvo da UCE.

    Returns:
        Se houve corte, as unidades da UCE cortada e as que sobram.
    """
    found = False
    cut = 0
    max_len = min(max_len, len(chain) - 1)
    window = chain[: max_len + 1]
    if _END_MARK in window:
        found = True
        cut = window.index(_END_MARK) - 1
    else:
        best_weight, best_pos = 0.0, 0
        for pos in range(max_len, -1, -1):
            weight = SEPARATOR_WEIGHTS.get(window[pos], WORD_CUT_WEIGHT)
            best_score = best_weight / (abs(target - best_pos) + 1)
            if weight / (abs(target - pos) + 1) > best_score:
                best_weight, best_pos = weight, pos
                found = True
                cut = pos
    if found:
        piece = window[: cut + 1]
        return len(piece) > 0, piece, chain[cut + 1 :]
    return False, chain, []


def _piece_lengths(labels: list[str], uce_size: int) -> list[int]:
    """Número de unidades de cada UCE, pelo laço do ``make_uces`` do IRaMuTeQ.

    Args:
        labels: Rótulos das unidades do texto, sem o marcador de fim.
        uce_size: Tamanho-alvo da UCE.

    Returns:
        Quantas unidades cada corte consome, na ordem. A soma é ``len(labels)``.
    """
    lengths: list[int] = []
    max_len = uce_size + UCE_SIZE_SLACK
    found, piece, rest = _cut_units(labels + [_END_MARK], max_len, uce_size)
    while found:
        lengths.append(len(piece))
        found, piece, rest = _cut_units(rest, max_len, uce_size)
    last = [label for label in piece if label != _END_MARK]
    if last:
        lengths.append(len(last))
    return lengths


def _text_units(text: str, pre: Preprocessor) -> list[_Unit]:
    """Unidades do texto, com as expressões já fundidas em uma unidade cada.

    Palavra e número contam uma unidade, e cada sinal separador conta outra. A
    quebra de linha não separa, porque o IRaMuTeQ junta as linhas do texto com
    espaço. As expressões são fundidas antes do corte, como o
    ``make_expression`` do IRaMuTeQ, e por isso nunca ficam partidas entre duas
    UCEs. Separador e número interrompem a expressão.

    Args:
        text: Texto da UCI, já em NFKC.
        pre: Pré-processador com as expressões do léxico e do usuário.

    Returns:
        As unidades, na ordem do texto.
    """
    units: list[_Unit] = []
    run: list[_Unit] = []

    def flush() -> None:
        if not run:
            return
        merged, sizes = pre.apply_expressions_grouped([u.token for u in run])
        k = 0
        for token, size in zip(merged, sizes):
            units.append(
                _Unit(_WORD_LABEL, run[k].start, run[k + size - 1].end, token)
            )
            k += size
        run.clear()

    for match in _UNIT_RE.finditer(text):
        kind = match.lastgroup
        if kind == "word":
            run.extend(
                _Unit(_WORD_LABEL, match.start(), match.end(), token)
                for token in tokenize(match.group())
            )
        elif kind == "number":
            flush()
            units.append(_Unit(_WORD_LABEL, match.start(), match.end(), None))
        elif kind == "separator":
            flush()
            units.append(_Unit(match.group(), match.start(), match.end(), None))
    flush()
    return units


def text_tokens_by_clause(
    text: str, processor: Preprocessor, breaks: str = "",
) -> tuple[list[str], list[int]]:
    """Tokens do texto com as expressões fundidas e o trecho de cada um.

    Os tokens saem como na matriz: o texto passa pela NFKC e as expressões do
    usuário e do léxico são fundidas pelas mesmas unidades da segmentação em
    UCEs, de modo que separador e número interrompem a expressão. Sem
    expressões, os tokens são os de ``tokenize(text)``.

    Args:
        text: Texto a tokenizar.
        processor: Pré-processador com as expressões do estudo.
        breaks: Separadores (entre ``.?!:;,``) que abrem um trecho novo.
            Vazio, todos os tokens ficam no trecho 0.

    Returns:
        Os tokens, na ordem do texto, e o número do trecho de cada um.
    """
    tokens: list[str] = []
    trechos: list[int] = []
    trecho = 0
    for unit in _text_units(normalize_text(text), processor):
        if unit.token is not None:
            tokens.append(unit.token)
            trechos.append(trecho)
        elif unit.label in breaks and unit.label != _WORD_LABEL:
            trecho += 1
    return tokens, trechos


def text_tokens(text: str, processor: Preprocessor) -> list[str]:
    """Tokens do texto com as expressões fundidas, como na matriz.

    Args:
        text: Texto a tokenizar.
        processor: Pré-processador com as expressões do estudo.

    Returns:
        Os tokens, na ordem do texto. A palavra de dentro de uma expressão
        não aparece sozinha.
    """
    return text_tokens_by_clause(text, processor)[0]


def build_lemma_states(
    ucis: list[Uci], processor: "Preprocessor | Lexique"
) -> dict[str, bool]:
    """Estado ativo ou suplementar de cada lema do corpus, como o IRaMuTeQ 0.8a7.

    O lema recebe o estado da classe da primeira forma dele encontrada no
    corpus, e todas as formas do lema passam a ter esse estado (RN-11). A ordem
    é a das UCIs e, dentro de cada uma, a do texto depois da tokenização e da
    fusão das expressões. É a ordem em que o ``add_word`` do IRaMuTeQ insere as
    formas (corpus.py:88-110), que o ``make_lems_from_dict`` percorre para criar
    os lemas (corpus.py:372-394). O ``Lem`` guarda a classe da forma que o cria
    (corpus.py:1190-1199), e o ``parse_active`` decide o estado por essa classe
    (corpus.py:755-768).

    O lema é o do dicionário, antes dos sinônimos do usuário. Forma fora do
    dicionário tem lema igual a ela mesma e, como no IRaMuTeQ, entra no lema do
    dicionário que tiver a mesma grafia. A preparação e as etapas que refazem a
    segmentação chamam esta função sobre o corpus inteiro, para que todas usem
    o mesmo estado.

    Args:
        ucis: Todas as UCIs do corpus, na ordem da importação.
        processor: Pré-processador (ou léxico simples) que funde as expressões.

    Returns:
        Lema do dicionário e estado: verdadeiro se ativo, falso se suplementar.
    """
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    states: dict[str, bool] = {}
    seen: set[str] = set()
    for uci in ucis:
        for unit in _text_units(normalize_text(uci.text), pre):
            token = unit.token
            if token is None or token in seen:
                continue
            seen.add(token)
            entry = pre.lex.lookup(token)
            if entry.lemme not in states:
                states[entry.lemme] = lemma_state_from_form(entry)
    return states


def segment_uces(
    uci: Uci, processor: "Preprocessor | Lexique", uce_size: int = DEFAULT_UCE_SIZE
) -> list[Uce]:
    """Segmenta uma UCI em UCEs como o IRaMuTeQ 0.8a7 (ocorrências, ``douce``).

    Porta do ``make_uces`` com o ``decouperlist``. Palavra, número, expressão e
    cada sinal separador contam uma unidade. A UCE corta no separador de maior
    peso (. ? ! 6, : 5, ; 4, , 1, entre palavras 0,01) dividido pela distância
    ao alvo, e nunca passa de ``uce_size + 15`` unidades. Texto que cabe nesse
    teto vira uma UCE só. A quebra de linha não separa, e as reticências não
    contam. Trecho só de pontuação não vira UCE, e o texto dele fica na UCE
    vizinha.

    ``processor`` pode ser um ``Preprocessor`` (com configuração de domínio) ou
    um ``Lexique`` simples (configuração padrão, comportamento original). O
    estado de cada forma vem do mapa do lema do ``Preprocessor``, montado antes
    por ``build_lemma_states`` sobre o corpus inteiro. Sem mapa, vale a classe da
    própria forma.

    Args:
        uci: Documento a segmentar. Recebe as UCEs em ``uci.uces``.
        processor: Léxico ou pré-processador que funde expressões e escolhe as
            formas ativas.
        uce_size: Tamanho-alvo da UCE, em unidades.

    Returns:
        As UCEs, com o texto de cada uma recortado do texto em NFKC.
    """
    pre = processor if isinstance(processor, Preprocessor) else Preprocessor(processor)
    text = normalize_text(uci.text)
    units = _text_units(text, pre)
    pieces: list[tuple[int, int, list[str]]] = []
    start = 0
    pos = 0
    for n_units in _piece_lengths([u.label for u in units], uce_size):
        chunk = units[pos : pos + n_units]
        pos += n_units
        if all(u.label in SEPARATOR_WEIGHTS for u in chunk):
            # o make_uces descarta a UCE só de pontuação; o texto vai à anterior
            if pieces:
                pieces[-1] = (pieces[-1][0], chunk[-1].end, pieces[-1][2])
                start = chunk[-1].end
            continue
        tokens = [u.token for u in chunk if u.token is not None]
        pieces.append((start, chunk[-1].end, tokens))
        start = chunk[-1].end
    uces: list[Uce] = []
    for index, (begin, end, tokens) in enumerate(pieces):
        if index == len(pieces) - 1:
            end = len(text)  # o que vem depois da última unidade fica na última UCE
        uces.append(
            Uce(
                uci_id=uci.uci_id,
                index=index,
                text=text[begin:end].strip(),
                tokens=tokens,
                active_lemmas=[pre.lemma(t) for t in tokens if pre.is_active(t)],
            )
        )
    uci.uces = uces
    return uces
