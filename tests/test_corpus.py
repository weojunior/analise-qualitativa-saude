# Requisitos: RN-02, RN-11, RNF-07, RN-10, RN-14, RN-15, RN-45, RN-47
"""Testes de caracterização da importação e da segmentação do corpus (corpus.py).

Os corpora são sintéticos e ficam em ``tmp_path``. O léxico é montado em
memória. A segmentação de referência é a do IRaMuTeQ 0.8a7 (``make_uces`` com o
``decouperlist``), que corta no melhor separador até ``uce_size + 15``
unidades. O algoritmo foi conferido no fonte oficial em 16/10/2026 e é igual ao
do clone do labiia_lex 1.0.9, de onde saem os cortes congelados em
``tests/fixtures/decouperlist``.

Os casos marcados com ``xfail`` estrito descrevem o comportamento desejado para
os defeitos achados em 16/10/2026. A correção remove a marca.
"""

from __future__ import annotations

import csv
import json
import time
import unicodedata
import zipfile
from collections import Counter
from pathlib import Path

import docx
import pandas as pd
import pytest

from labiialex_pipeline.corpus import (
    DEFAULT_UCE_SIZE,
    RESERVED_VARIABLES,
    Uci,
    build_lemma_states,
    conferir_variaveis,
    export_iramuteq_corpus,
    import_directory,
    import_directory_pseudonimizado,
    import_prepared,
    segment_uces,
    text_tokens,
    text_tokens_by_clause,
)
from labiialex_pipeline.errors import CorpusImportError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor
from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS
from labiialex_pipeline.relato_importacao import RelatoDaImportacao
from labiialex_pipeline.tokenize import tokenize

#: Folga do IRaMuTeQ acima do tamanho-alvo da UCE (max_len = ucesize + 15).
IRAMUTEQ_UCE_SLACK = 15

#: Cortes do decouperlist do clone do labiia_lex (origem no README da pasta).
DECOUPERLIST_CUTS = Path(__file__).parent / "fixtures" / "decouperlist" / "cortes.json"

#: Texto de cada unidade da fixture de cortes: palavra e número.
CUT_UNIT_TEXT = {"w": "criança", "0": "7"}

#: Fixture do estado do lema, com a saída do IRaMuTeQ 0.8a7 (README da pasta).
LEMMA_FIXTURE = Path(__file__).parent / "fixtures" / "lema"

#: Ordens do corpus do fixture do lema.
LEMMA_ORDERS = ("a", "b")

#: Começo da linha de cabeçalho de texto no formato do IRaMuTeQ.
STAR_LINE_PREFIX = "****"

#: Valor de ``act`` do IRaMuTeQ para lema ativo.
IRAMUTEQ_ACTIVE_ACT = "1"

#: Raiz do repositório, onde ficam os scripts ``run_*.py``.
REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def lexique() -> Lexique:
    """Léxico sintético com uma expressão e uma palavra suplementar."""
    forms = {
        "a": ("a", "art_def"),
        "criança": ("criança", "nom"),
        "comeu": ("comer", "ver"),
        "de": ("de", "pre"),
        "repente": ("repente", "nom"),
    }
    keys = {"art_def": 2, "nom": 1, "ver": 1, "pre": 2}
    return Lexique(forms, keys, {("de", "repente"): "de_repente"})


def _corpus(folder: Path, files: dict[str, str | bytes]) -> Path:
    """Grava os arquivos do corpus e devolve a pasta."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")
    return folder


def _zip(path: Path, members: dict[str, str | bytes]) -> Path:
    """Grava um .zip com os membros dados e devolve o caminho."""
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in members.items():
            archive.writestr(name, content)
    return path


def _summary(ucis: list[Uci]) -> list[tuple[str, dict[str, str], str]]:
    """Id, variáveis e texto de cada UCI, para comparar de uma vez."""
    return [(uci.uci_id, uci.variables, uci.text) for uci in ucis]


# --------------------------------------------------------- import_directory


def test_import_directory_reads_documents_in_name_order(tmp_path: Path) -> None:
    # Arrange
    files = {"b.txt": "Dois.", "a.md": "# Um", "c.text": "Três."}
    folder = _corpus(tmp_path / "c", files)

    # Act
    ucis = import_directory(folder)

    # Assert
    assert _summary(ucis) == [
        ("a", {"source": "a"}, "Um"),
        ("b", {"source": "b"}, "Dois."),
        ("c", {"source": "c"}, "Três."),
    ]


def test_import_directory_missing_folder_raises(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(CorpusImportError, match="inexistente"):
        import_directory(tmp_path / "nada")


def test_import_directory_without_supported_files_raises(tmp_path: Path) -> None:
    # Arrange
    files = {"a.doc": "x", "b.rtf": "y", "metadata.csv": "file\n"}
    folder = _corpus(tmp_path / "c", files)

    # Act / Assert
    with pytest.raises(CorpusImportError, match="Nenhum documento suportado"):
        import_directory(folder)


def test_import_directory_skips_unsupported_files_and_subfolders(
    tmp_path: Path,
) -> None:
    # Arrange
    folder = _corpus(
        tmp_path / "c", {"a.txt": "Um.", "b.doc": "x", "sub/c.txt": "Três."}
    )

    # Act
    ucis = import_directory(folder)

    # Assert: o doctor avisa sobre a subpasta, a importação só a ignora
    assert [uci.uci_id for uci in ucis] == ["a"]


@pytest.mark.parametrize(
    "name", ["metadata.csv", "Metadata.CSV", "metadata_v2.csv", "metadados.txt"]
)
def test_import_directory_ignores_metadata_prefix_on_top_level(
    tmp_path: Path, name: str
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", name: "file;grupo\na.txt;G1\n"})

    # Act
    ucis = import_directory(folder)

    # Assert: "metadados" também começa com "metad", mas não com "metadata"
    expected = ["a", "metadados"] if name == "metadados.txt" else ["a"]
    assert [uci.uci_id for uci in ucis] == expected


def test_import_directory_cleans_artifacts_and_filters_speakers(
    tmp_path: Path,
) -> None:
    # Arrange
    text = "Moderador: Como foi?\nParticipante 1: Foi bom (risos) [inaudível].\n"
    folder = _corpus(tmp_path / "c", {"a.txt": text})

    # Act
    filtered = import_directory(folder, drop_speakers=["moderador"])
    unfiltered = import_directory(folder)

    # Assert: sem o filtro, a limpeza tira só a palavra do rótulo
    assert filtered[0].text == "Foi bom ."
    assert unfiltered[0].text == " : Como foi?\n : Foi bom .\n"


@pytest.mark.parametrize(
    ("name_cell", "expected"),
    [("Mãe 1:", "Comeu bem."), ("Mãe 1", "")],
    ids=["nome-com-dois-pontos", "so-o-nome"],
)
def test_import_directory_speaker_filter_inside_docx_table(
    tmp_path: Path, name_cell: str, expected: str
) -> None:
    # Arrange: a fala da mãe está numa tabela depois da pergunta do moderador
    import docx

    folder = _corpus(tmp_path / "c", {})
    document = docx.Document()
    document.add_paragraph("Moderador: Como foi?")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = name_cell
    table.cell(0, 1).text = "Comeu bem."
    document.save(folder / "g1.docx")

    # Act
    ucis = import_directory(folder, drop_speakers=["moderador"])

    # Assert: sem os dois-pontos, a linha fica no turno do moderador e sai junto
    assert ucis[0].text == expected


def test_import_directory_expands_zip_recursively(tmp_path: Path) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {})
    _zip(folder / "lote.zip", {"x.txt": "Xis.", "sub/y.md": "Ypsilon.", "z.doc": "-"})

    # Act
    ucis = import_directory(folder)

    # Assert: a ordem é a do caminho dentro do .zip, e "sub/" vem antes de "x"
    assert _summary(ucis) == [
        ("y", {"source": "y"}, "Ypsilon."),
        ("x", {"source": "x"}, "Xis."),
    ]


def test_import_directory_reads_spreadsheet_rows_without_cleaning(
    tmp_path: Path,
) -> None:
    # Arrange
    sheet = "id;grupo;texto\nr1;A;Moderador: ela comeu (bem)\nr2;B;\n"
    folder = _corpus(tmp_path / "c", {"respostas.csv": sheet})

    # Act
    ucis = import_directory(folder, drop_speakers=["moderador"])

    # Assert: planilha não passa pelo filtro de turnos nem pela limpeza
    assert _summary(ucis) == [
        ("r1", {"grupo": "A"}, "Moderador: ela comeu (bem)"),
        ("r2", {"grupo": "B"}, ""),
    ]


def test_import_directory_spreadsheet_without_variables_uses_source(
    tmp_path: Path,
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"r.csv": "id,texto\nr1,oi\n"})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert _summary(ucis) == [("r1", {"source": "r1"}, "oi")]


def test_import_directory_reports_sheets_that_are_not_read(tmp_path: Path) -> None:
    """RN-30 Só a primeira aba entra, e a outra com dados é contada."""
    # Arrange: a terceira aba está vazia, como a que o Excel antigo criava
    pytest.importorskip("openpyxl")
    import pandas as pd

    folder = _corpus(tmp_path / "c", {})
    with pd.ExcelWriter(folder / "r.xlsx") as writer:
        pd.DataFrame({"texto": ["um"]}).to_excel(writer, sheet_name="A", index=False)
        pd.DataFrame({"texto": ["dois"]}).to_excel(writer, sheet_name="B", index=False)
        pd.DataFrame().to_excel(writer, sheet_name="C", index=False)
    relato = RelatoDaImportacao()

    # Act
    ucis = import_directory(folder, relato=relato)

    # Assert
    assert [uci.text for uci in ucis] == ["um"]
    (aviso,) = relato.avisos()
    assert "1 aba de planilha" in aviso


@pytest.mark.parametrize(
    ("header", "column", "warned"),
    [
        ("cod;relato", None, True), ("texto;resposta", None, True),
        ("cod;texto", None, False), ("id;relato", None, False),
        ("cod;relato", "relato", False),
    ],
    ids=["mais-longa", "dois-nomes-de-texto", "um-nome-de-texto", "so-o-id",
         "coluna-dada"],
)
def test_import_directory_reports_the_text_column_it_picked(
    tmp_path: Path, header: str, column: str | None, warned: bool,
) -> None:
    """RN-30 A escolha com mais de uma candidata sai pela posição, sem o nome."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"r.csv": f"{header}\nA;comeu bem hoje\n"})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, text_column=column, relato=relato)

    # Assert
    avisos = relato.avisos()
    assert bool(avisos) is warned
    if warned:
        assert "de 2" in avisos[0]
        assert "--text-column" in avisos[0]
        assert "relato" not in avisos[0]


def test_import_directory_reports_short_rows_of_the_csv(tmp_path: Path) -> None:
    # Arrange: a vírgula do cabeçalho não é separador, e a resposta com vírgula
    # perde o fim
    folder = _corpus(tmp_path / "c", {
        "r.csv": "O que achou, em geral?\nmuito boa\nboa, mas fria\n"})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, relato=relato)

    # Assert
    assert any("1 linha de planilha com menos colunas" in a for a in relato.avisos())


def test_import_directory_reports_files_and_folders_it_does_not_read(
    tmp_path: Path,
) -> None:
    """RN-30 Formato não lido, no topo e no .zip, e subpasta são contados."""
    # Arrange
    folder = _corpus(tmp_path / "c", {
        "a.txt": "Um.", "zq.doc": "x", ".oculto": "x", "sub/b.txt": "Dois."})
    _zip(folder / "lote.zip", {"c.txt": "Três.", "zq.rtf": "x", "metadata.csv": "x"})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, relato=relato)

    # Assert
    arquivos, subpastas = relato.avisos()
    assert "2 arquivos em formato não lido" in arquivos
    assert "1 subpasta" in subpastas
    assert "zq" not in arquivos


# ----------------------------------------------------------------- metadata


@pytest.mark.parametrize(
    "content",
    [
        "file;grupo;idade\na.txt;G1;30\nb.txt;G2;40\n",
        "file,grupo,idade\na.txt,G1,30\nb.txt,G2,40\n",
        "﻿planilha de variáveis;;\n;;\nFILE ; grupo ; idade\na.txt ; G1 ; 30\n"
        "b.txt;G2;40\n;G3;50\n",
    ],
    ids=["ponto-e-virgula", "virgula", "bom-lixo-antes-e-caixa"],
)
def test_import_directory_assigns_metadata_variables(
    tmp_path: Path, content: str
) -> None:
    # Arrange
    folder = _corpus(
        tmp_path / "c", {"a.txt": "Um.", "b.txt": "Dois.", "metadata.csv": content}
    )

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.variables for uci in ucis] == [
        {"grupo": "G1", "idade": "30"},
        {"grupo": "G2", "idade": "40"},
    ]


def test_import_directory_metadata_matches_case_and_missing_suffix(
    tmp_path: Path,
) -> None:
    # Arrange: caixa diferente, nome sem extensão e nome exato
    meta = "file;grupo\nA.TXT;G1\nb;G2\nc.txt;G3\n"
    folder = _corpus(
        tmp_path / "c",
        {"a.txt": "Um.", "b.txt": "Dois.", "c.txt": "Três.", "metadata.csv": meta},
    )
    relato = RelatoDaImportacao()

    # Act
    ucis = import_directory(folder, relato=relato)

    # Assert
    assert [uci.variables["grupo"] for uci in ucis] == ["G1", "G2", "G3"]
    assert relato.avisos() == []


@pytest.mark.parametrize("form", ["NFC", "NFD"])
def test_import_directory_metadata_matches_accents_in_any_unicode_form(
    tmp_path: Path, form: str,
) -> None:
    """O arquivo do Mac em NFD casa com o metadata.csv em NFC."""
    # Arrange
    folder = _corpus(tmp_path / "c", {
        unicodedata.normalize(form, "mãe.txt"): "Um.",
        "metadata.csv": "file;grupo\nmãe.txt;G1\n",
    })

    # Act / Assert
    assert import_directory(folder)[0].variables == {"grupo": "G1"}


def test_import_directory_reports_metadata_rows_and_documents_without_a_pair(
    tmp_path: Path,
) -> None:
    """RN-30 Linha sem arquivo e documento sem linha saem com as contagens."""
    # Arrange: o nome sem extensão serve a dois arquivos, então não casa
    folder = _corpus(tmp_path / "c", {
        "a.txt": "Um.", "b.txt": "Dois.", "g.txt": "Três.",
        "metadata.csv": "file;grupo\na.txt;G1\nzq1.docx;G2\nzq2.docx;G3\nG;G4\n",
    })
    _zip(folder / "lote.zip", {"G.md": "Quatro."})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, relato=relato)

    # Assert
    sem_arquivo, sem_linha = relato.avisos()
    assert "3 linhas do metadata.csv sem arquivo" in sem_arquivo
    assert "3 de 4 documentos sem linha no metadata.csv" in sem_linha
    assert "zq" not in sem_arquivo + sem_linha


@pytest.mark.parametrize("second", ["a.txt", "A.txt", "a"],
                         ids=["igual", "caixa", "sem-extensao"])
def test_import_directory_metadata_repeated_row_with_other_values_raises(
    tmp_path: Path, second: str,
) -> None:
    """RNF-08 A linha repetida com outro valor para, com o número das linhas."""
    # Arrange
    folder = _corpus(tmp_path / "c", {
        "a.txt": "Um.", "metadata.csv": f"file;grupo\na.txt;G1\n{second};G2\n"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="linhas 2 e 3"):
        import_directory(folder)


def test_import_directory_metadata_identical_repeated_row_is_a_warning(
    tmp_path: Path,
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {
        "a.txt": "Um.", "metadata.csv": "file;grupo\na.txt;G1\nA.txt;G1\n"})
    relato = RelatoDaImportacao()

    # Act
    ucis = import_directory(folder, relato=relato)

    # Assert
    assert ucis[0].variables == {"grupo": "G1"}
    (aviso,) = relato.avisos()
    assert "1 linha repetida no metadata.csv" in aviso


@pytest.mark.parametrize("name", ["metadata.xlsx", "metadata_v2.csv"])
def test_import_directory_reports_metadata_that_is_not_read(
    tmp_path: Path, name: str,
) -> None:
    """RN-30 Só o metadata.csv é lido, e o outro arquivo de variáveis é avisado."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", name: b"x"})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, relato=relato)

    # Assert
    (aviso,) = relato.avisos()
    assert "salve como CSV" in aviso


def test_import_directory_metadata_without_file_column_raises(
    tmp_path: Path,
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": "nome;grupo\n"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="coluna 'file'"):
        import_directory(folder)


def test_import_directory_metadata_delimiter_follows_majority(
    tmp_path: Path,
) -> None:
    # Arrange: mais vírgulas no texto livre do que ponto e vírgula no arquivo
    meta = "file;obs\na.txt;mãe, avó, tia, prima, vizinha\n"
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": meta})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="coluna 'file'"):
        import_directory(folder)


def test_import_directory_reads_cp1252_metadata(tmp_path: Path) -> None:
    # Arrange
    meta = "file;grupo\na.txt;mães\n".encode("cp1252")
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": meta})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert ucis[0].variables == {"grupo": "mães"}


def test_import_directory_reads_utf16_metadata(tmp_path: Path) -> None:
    # Arrange
    meta = "file;grupo\r\na.txt;mães\r\n".encode("utf-16")
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": meta})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert ucis[0].variables == {"grupo": "mães"}


@pytest.mark.parametrize("quebra", ["\n", "\r\n", "\r", "\n \n"])
def test_import_directory_reads_a_line_break_in_a_metadata_cell_as_a_space(
    tmp_path: Path, quebra: str,
) -> None:
    """RN-30 As duas linhas da célula viravam uma palavra só."""
    # Arrange
    meta = (f'file;"faixa{quebra}etária";grupo\r\n'
            f'a.txt;"linha1{quebra}linha2";G1\r\nb.txt;x;G2\r\n').encode()
    folder = _corpus(
        tmp_path / "c", {"a.txt": "Um.", "b.txt": "Dois.", "metadata.csv": meta})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.variables for uci in ucis] == [
        {"faixa etária": "linha1 linha2", "grupo": "G1"},
        {"faixa etária": "x", "grupo": "G2"}]


def test_import_directory_metadata_with_null_bytes_raises(tmp_path: Path) -> None:
    # Arrange
    meta = "file;grupo\na.txt;G1\n".encode("utf-16-le")
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": meta})

    # Act / Assert
    with pytest.raises(CorpusImportError, match=r"metadata\.csv tem bytes nulos"):
        import_directory(folder)


@pytest.mark.parametrize("name", RESERVED_VARIABLES)
def test_conferir_variaveis_refuses_a_reserved_name(name: str) -> None:
    """RNF-08 A variável com nome de coluna do pipeline para, com o nome dela."""
    # Arrange
    ucis = [Uci("a", {"tema": "x"}, ""), Uci("b", {name: "x"}, "")]

    # Act / Assert
    with pytest.raises(CorpusImportError, match=name):
        conferir_variaveis(ucis)


def test_conferir_variaveis_warns_names_that_differ_only_in_case() -> None:
    # Arrange
    ucis = [Uci("a", {"Tema": "zq", "grupo": "x"}, ""), Uci("b", {"tema": "zq"}, "")]

    # Act
    (aviso,) = conferir_variaveis(ucis)

    # Assert
    assert "Tema, tema" in aviso
    assert "zq" not in aviso


def test_conferir_variaveis_gives_the_position_of_a_sheet_column(
    tmp_path: Path,
) -> None:
    """RN-10 Sem cabeçalho na planilha, o nome da coluna pode ser de pessoa."""
    # Arrange
    folder = _corpus(tmp_path / "c", {
        "r.csv": "texto;Maria Silva;maria silva\nfoi bom;x;y\n"})
    relato = RelatoDaImportacao()

    # Act
    (aviso,) = conferir_variaveis(
        import_directory(folder, relato=relato), relato.colunas_de_variavel)

    # Assert
    assert "coluna 2 da planilha, coluna 3 da planilha" in aviso
    assert "silva" not in aviso.lower()


# ------------------------------------------------------------------ defeitos


@pytest.mark.parametrize(
    ("files", "zip_members"),
    [
        pytest.param({"g1.txt": "Um.", "g1.md": "Dois."}, None, id="dois-sufixos"),
        pytest.param({"g1.txt": "Um."}, {"g1.txt": "Dois."}, id="topo-e-zip"),
        pytest.param({}, {"a/g1.txt": "Um.", "b/g1.txt": "Dois."},
                     id="subpastas-do-zip"),
        pytest.param({"g1; mães.txt": "Um."}, None, id="ponto-e-virgula"),
        pytest.param({"g1\nmães.txt": "Um."}, None, id="quebra-de-linha"),
        pytest.param({"g1.txt": "Um.", "r.csv": "id;texto\ng1;Dois.\n"}, None,
                     id="linha-de-planilha"),
    ],
)
def test_import_directory_rejects_ambiguous_document_ids(
    tmp_path: Path, files: dict[str, str], zip_members: dict[str, str] | None
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", files)
    if zip_members:
        _zip(folder / "lote.zip", zip_members)

    # Act / Assert
    with pytest.raises(CorpusImportError, match="g1"):
        import_directory(folder)


@pytest.mark.parametrize(
    ("files", "zip_members"),
    [
        pytest.param({"g1.txt": "Um."}, {"__MACOSX/._g1.txt": b"\x00\x05\x16\x07\x00"},
                     id="macosx-no-zip"),
        pytest.param({"g1.txt": "Um.", "._g1.txt": b"\x00\x05\x16\x07\x00"}, None,
                     id="appledouble-no-topo"),
        pytest.param({"g1.txt": "Um.", ".oculto.txt": "Lixo."}, None, id="oculto"),
        pytest.param({"g1.txt": "Um."}, {".git/x.txt": "Lixo."},
                     id="pasta-oculta-no-zip"),
    ],
)
def test_import_directory_ignores_macos_files(
    tmp_path: Path, files: dict[str, str | bytes], zip_members: dict[str, bytes] | None
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", files)
    if zip_members:
        _zip(folder / "lote.zip", zip_members)

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.uci_id for uci in ucis] == ["g1"]


@pytest.mark.parametrize("inside_zip", [False, True], ids=["topo", "zip"])
def test_import_directory_ignores_word_lock_file(
    tmp_path: Path, inside_zip: bool
) -> None:
    # Arrange: o Word grava ~$ com 162 bytes que não são um .docx
    lock = b"\x05" + "Autor".encode("utf-16-le").ljust(161, b"\x00")
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um."})
    if inside_zip:
        _zip(folder / "lote.zip", {"~$g1.docx": lock})
    else:
        (folder / "~$g1.docx").write_bytes(lock)

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.uci_id for uci in ucis] == ["g1"]


def test_import_directory_old_excel_file_raises(tmp_path: Path) -> None:
    """RNF-08 O .xls não é lido, e a mensagem pede para salvar em .xlsx."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um.", "r.xls": b"\xd0\xcf"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="r.xls.*xlsx"):
        import_directory(folder)


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("k.csv", "# aviso\ncodigo;arquivo;id_original\nE01;ana.txt;\n"),
        ("k.csv", "forma;marcador;ocorrencias;arquivos;regra;exemplo\nAna;x;1;1;;\n"),
        ("k.csv", '\ufeff"Codigo","Arquivo","id_original"\nE01,ana.txt,\n'),
        ("k.txt", "# aviso\ncodigo;arquivo;id_original\nE01;ana.txt;\n"),
    ],
    ids=["pseudonimos", "anonimizacao", "salva-pelo-excel", "txt"],
)
@pytest.mark.parametrize("inside_zip", [False, True], ids=["topo", "zip"])
def test_import_directory_refuses_a_key_in_the_corpus(
    tmp_path: Path, name: str, content: str, inside_zip: bool,
) -> None:
    """RN-45 A chave que liga código a nome real nunca vira documento."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um."})
    if inside_zip:
        _zip(folder / "lote.zip", {name: content})
    else:
        _corpus(folder, {name: content})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="chave") as caught:
        import_directory(folder)
    assert "ana.txt" not in str(caught.value)


FALA_COMPRIDA = "A comida do hospital chega fria e a criança não quer comer nada"
CHAVES_FEITAS_A_MAO = {
    "a.csv": "marcador;nome\nanonmae;Fulana Segredo\nanonpai;Beltrano\n",
    "b.csv": "nome,marcador\nFulana Segredo,ANONMAE\nBeltrano,anonpai\n",
    "c.csv": "anonmae;Fulana Segredo\nanonpai;Beltrano\nanontia;Sicrana\n",
    "d.tsv": "id\tnome\nanon1\tFulana Segredo\nanon2\tBeltrano\n",
    "e.csv": ("marcador;nome;obs\n" + "".join(
        f"anon{x};Fulana Segredo;pessoa citada pela mãe na segunda entrevista e de "
        "novo na terceira, quando fala da alta do hospital\n" for x in "abc")),
    "f.txt": "marcador;nome\nanonmae;Fulana Segredo\nanonpai;Beltrano\n",
    "g.txt": "anonmae = Fulana Segredo\nanonpai = Beltrano\n",
    "h.md": "| marcador | nome |\n| anonmae | Fulana Segredo |\n| anonpai | Beltrano |\n",
    # o marcador do começo com dois-pontos, que também é o jeito da transcrição
    "i.txt": "anonmae: Fulana Segredo\nanonpai: Beltrano da Silva\n",
    "j.txt": "Fulana Segredo - anonmae\nBeltrano - anonpai\n",
    "l.txt": "anonmae\nFulana Segredo\nanonpai\nBeltrano Silva\n",
    "m.txt": "".join(
        f"anon{x};Fulana {x.upper()}lves;pessoa citada pela mãe na segunda entrevista\n"
        for x in "abc"),
    "n.csv": "marcador;paciente;obs\n" + "".join(
        f"anon{x};Fulana {x.upper()}lves;{FALA_COMPRIDA}\n" for x in "abc"),
    "o.csv": "marcador;pessoa\nanon-mae;Fulana Segredo\nanon-pai;Beltrano\n",
    "p.csv": unicodedata.normalize(
        "NFD", "marcador;pessoa\nanonmãe;Fulana Segredo\nanonirmã;Beltrano\n"),
    "q.csv": "chave\nanonmae - Fulana Segredo\nanonpai - Beltrano Silva\n",
    "r.csv": "nome;marcador\nFulana Segredo;anonmae, anonesposa\nBeltrano;anonpai\n",
    # dois marcadores para a mesma pessoa
    "t.csv": "marcador;paciente;obs\n" + "".join(
        f"anon{x};Fulana Segredo;{FALA_COMPRIDA}\n" for x in "abc"),
    "u.txt": "".join(
        f"anon{x};Fulana Segredo;pessoa citada pela mãe\n" for x in "abc"),
    "s.csv": "id;nome completo;fala\nanon1;fulana segredo;" + FALA_COMPRIDA + "\n",
}


@pytest.mark.parametrize("name", sorted(CHAVES_FEITAS_A_MAO))
@pytest.mark.parametrize("inside_zip", [False, True], ids=["topo", "zip"])
def test_import_directory_refuses_a_handmade_table_of_names(
    tmp_path: Path, name: str, inside_zip: bool,
) -> None:
    """RN-45 A tabela de marcador e nome feita à mão para, sem mostrar valor."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um."})
    content = {name: CHAVES_FEITAS_A_MAO[name]}
    if inside_zip:
        _zip(folder / "lote.zip", content)
    else:
        _corpus(folder, content)

    # Act / Assert
    with pytest.raises(CorpusImportError, match="nome real") as caught:
        import_directory(folder)
    message = str(caught.value)
    assert name in message
    assert not {"Segredo", "Beltrano", "anonmae"} & set(message.split())


@pytest.mark.parametrize("suffix", [".xlsx", ".docx"])
def test_import_directory_refuses_a_table_of_names_from_office(
    tmp_path: Path, suffix: str,
) -> None:
    """RN-45 A mesma tabela numa planilha do Excel ou numa tabela do Word."""
    # Arrange
    rows = [("marcador", "nome"), ("anonmae", "Fulana Segredo"),
            ("anonpai", "Beltrano")]
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um."})
    if suffix == ".xlsx":
        pd.DataFrame(rows[1:], columns=rows[0]).to_excel(
            folder / "k.xlsx", index=False)
    else:
        document = docx.Document()
        table = document.add_table(rows=0, cols=2)
        for row in rows:
            for cell, text in zip(table.add_row().cells, row):
                cell.text = text
        document.save(folder / "k.docx")

    # Act / Assert
    with pytest.raises(CorpusImportError, match="nome real") as caught:
        import_directory(folder)
    assert "Segredo" not in str(caught.value)


@pytest.mark.parametrize(("name", "content"), [
    # o código do participante começa por anon, e a fala é comprida
    ("a.csv", "id;texto\n" + "".join(
        f"anon{i};A comida do hospital chega fria e a criança não quer comer nada\n"
        for i in range(3))),
    # quem fala é um marcador
    ("b.txt", "anonmae: Ele comeu pouco.\nanonpai: Eu concordo.\n"),
    # um marcador numa lista de falas curtas
    ("c.csv", "id;resposta\n1;anonmae ajuda\n2;a comida\n3;o sabor\n"),
    ("d.txt", "anonmae chorou"),
    # "anonimo" é palavra comum, e não marcador
    ("f.csv", "autor;resposta\nanonimo;boa\nAnonimo;ruim\nanonima;boa\n"),
    ("e.csv", "mae;resposta\n" + "".join(
        f"anon{i};A comida do hospital chega fria e a criança não quer comer nada\n"
        for i in range(3))),
    # título com "nome" ou "original" que não é de pessoa
    ("g.csv", "id;texto_original\n" + "".join(
        f"anon{i};{FALA_COMPRIDA}\n" for i in range(3))),
    ("h.csv", "id;nome_hospital;fala\n" + "".join(
        f"anon{i};H{i};{FALA_COMPRIDA}\n" for i in range(3))),
    ("i.csv", "id;nome da unidade;fala\n" + "".join(
        f"anon{i};Pediatria Clínica;{FALA_COMPRIDA}\n" for i in range(3))),
    ("j.csv", "id;idioma original;fala\n" + "".join(
        f"anon{i};Português;{FALA_COMPRIDA}\n" for i in range(3))),
    # resposta curta, idade e nota
    ("k.csv", "id;idade;sexo;resposta\n" + "".join(
        f"anon{i};3{i};F;Gostei da comida\n" for i in range(3))),
    ("l.csv", "id;resposta\nanon1;Sim\nanon2;Não\nanon3;Talvez\n"),
    ("m.csv", "id;resposta\nanon1;Santa Casa\nanon2;Hospital Central\n"),
    ("n.csv", "id;nota\nanon1;7\nanon2;8\n"),
    ("o.csv", "id;resposta\nanon1;boa\n"),
    # transcrição com marcador numerado, com papel, com traço ou com horário
    ("p.txt", "anonmae 1: Foi boa.\nanonmae 2: Eu achei ruim.\nanonmae 1: Sim.\n"),
    ("q.txt", "Moderador: Como foi?\nAnonmae 1: Foi boa\nAnonmae 2: Eu achei ruim\n"),
    ("r.txt", "anonmae (mãe): Foi boa.\nanonpai (pai): Eu achei ruim.\n"),
    ("s.txt", "(anonmae) Foi boa.\n(anonpai) Eu achei ruim.\n"),
    ("t.txt", "anonmae - Foi boa.\nanonpai - Eu achei ruim.\n"),
    ("u.txt", "anonmae\tFoi boa.\nanonpai\tEu achei ruim.\n"),
    ("v.txt", "anonmae 00:12\nFoi boa.\nanonpai 00:20\nEu achei ruim, disse anonmae\n"),
    ("w.txt", unicodedata.normalize("NFD", "anonmãe: Foi boa.\nanonmãe: Sim.\n")),
    ("x.txt", "anonmae: Sim\nanonpai: Não\nanonmae: Sim\n"),
    ("y.txt", "anonmae: FOI MUITO BOM\nanonpai: EU ACHEI RUIM\n"
              "anonmae: ELE COMEU POUCO\nanonpai: CONCORDO\n"),
    ("z.txt", "anon1: Dona Maria\nanon2: Sim\nanon3: Não\n"),
    # papel ou profissão de quem fala, com nome de mais de uma palavra
    *((f"{titulo}.csv", f"id;{titulo};fala\n" + "".join(
        f"anon{i:02d};{valores[i % 3]};{FALA_COMPRIDA}\n" for i in range(n)))
      for titulo, valores in (
          ("profissional", ("Enfermeira", "Técnico de Enfermagem", "Médico")),
          ("responsavel", ("Mãe", "Pai", "Avó Materna")))
      for n in (3, 24)),
    *((f"{marcador}_{titulo}.csv", f"{marcador};{titulo};fala\n" + "".join(
        f"anon{i:02d};{valor};{FALA_COMPRIDA}\n"
        for i, valor in enumerate(valores)))
      for marcador in ("pseudonimo", "codinome", "marcador")
      for titulo, valores in (
          ("profissional", ("Enfermeira", "Médico", "Nutricionista")),
          ("cidade", ("Goiás", "Santos", "Recife")))),
    ("aa.csv", "id;Qual sua opinião\nanon1;COMIDA FRIA\nanon2;MUITO SAL\n"),
    ("ab.csv", "id;diagnostico\nanon1;Leucemia\nanon2;Tumor de Wilms\n"),
    ("ac.csv", "".join(f"anon{i};Barretos;{FALA_COMPRIDA}\n" for i in range(3))),
])
def test_import_directory_accepts_data_with_markers(
    tmp_path: Path, name: str, content: str,
) -> None:
    """RN-45 Dado anonimizado com marcador ou código anon não é chave."""
    # Arrange
    folder = _corpus(tmp_path / "c", {name: content})

    # Act / Assert
    assert import_directory(folder)


@pytest.mark.parametrize(("name", "content"), [
    ("a.txt", "anonmae: fulana segredo\nanonpai: beltrano\n"),
    ("b.txt", "anonmae = Fulana Segredo, mãe da criança\nanonpai = Beltrano, o pai\n"),
    ("c.csv", "id;resposta\nanon1;Santa Casa\nanon2;Hospital Central\n"),
    ("d.csv", "id;paciente\nanon1;Fulana Segredo\nanon2;Beltrano Silva\n"),
    ("e.txt", "anonmae: Fulana\nanonpai: Beltrano\n"),
    ("f.txt", "anonmae: FULANA SEGREDO\nanonpai: BELTRANO SILVA\n"),
])
def test_import_directory_warns_of_a_possible_table_of_names(
    tmp_path: Path, name: str, content: str,
) -> None:
    """RN-45 Sem certeza, a preparação segue e avisa, sem nome de arquivo."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um.", name: content})
    relato = RelatoDaImportacao()

    # Act
    import_directory(folder, relato=relato)

    # Assert
    (aviso,) = [a for a in relato.avisos() if "nome real" in a]
    assert aviso.startswith("1 arquivo ")
    assert not {"Segredo", "segredo", name, "Santa"} & set(aviso.split())


def test_import_directory_does_not_warn_of_names_in_a_transcript(
    tmp_path: Path,
) -> None:
    """RN-45 Transcrição com marcador no lugar do nome não gera o aviso."""
    folder = _corpus(tmp_path / "c", {
        "a.txt": "anonmae: Foi boa.\nanonpai: Ruim.\nanonmae: Sim.\n",
        "b.csv": "id;fala\nanon1;gostei\nanon2;gostei muito\n"})
    relato = RelatoDaImportacao()
    import_directory(folder, relato=relato)
    assert not [a for a in relato.avisos() if "nome real" in a]


@pytest.mark.parametrize("rotulo", ["E", "E1", "E 2", "e", "E."])
@pytest.mark.parametrize("junto", [" ", "\n"], ids=["ao-lado", "sozinho"])
def test_a_single_letter_drops_only_that_label(
    tmp_path: Path, rotulo: str, junto: str,
) -> None:
    """RN-47 Uma letra só casa com ela mesma, com ou sem número."""
    # Arrange
    if rotulo == "e" and junto == "\n":
        pytest.skip("em minúscula e sozinho não é rótulo claro (ROTEIRO, passo 1)")
    folder = _corpus(tmp_path / "c", {"a.txt": (
        f"{rotulo}:{junto}Pergunta um?\n"
        "P1: Eu falei com a médica.\nEla me disse: come tudo.\n"
        "E eu respondi: não consigo.\nEntão: chega.\n"
        "Esposa: Eu ajudo.\nE... aí ele falou: vem cá.\nE 2 mães disseram: não.\n"
        f"{rotulo}:{junto}Pergunta dois?\nP1: Certo.\n")})
    relato = RelatoDaImportacao()

    # Act
    (uci,) = import_directory(folder, drop_speakers=["E"], relato=relato)

    # Assert
    assert relato.turnos_retirados == 2
    assert "Pergunta" not in uci.text
    for fala in ("come tudo", "não consigo", "chega", "Eu ajudo", "vem cá", "2 mães", "Certo"):
        assert fala in uci.text


def test_a_long_run_of_joined_codes_is_read_in_a_moment(tmp_path: Path) -> None:
    """RN-45 A procura do marcador não trava com partes coladas."""
    # Arrange
    codigo = "anon" + "_1" * 5000
    folder = _corpus(tmp_path / "c", {
        "a.txt": f"{codigo}x: Foi boa\n{codigo}? Sim\n{codigo}\n"})

    # Act
    inicio = time.perf_counter()
    import_directory(folder)

    # Assert
    assert time.perf_counter() - inicio < 5


def _avisos_de_rotulo(folder: Path, drop: object = DEFAULT_DROP_SPEAKERS) -> list[str]:
    relato = RelatoDaImportacao()
    import_directory(folder, drop_speakers=drop, relato=relato)
    return [a for a in relato.avisos() if "Falantes a retirar" in a]


@pytest.mark.parametrize(
    "quem_pergunta", ["E", "Enfermeira", "Pesq", "E1", "Entrevistado"])
@pytest.mark.parametrize("junto", [" ", "\n"], ids=["ao-lado", "sozinho"])
def test_import_directory_warns_of_an_interviewer_label_that_stayed(
    tmp_path: Path, quem_pergunta: str, junto: str,
) -> None:
    """RN-47 Rótulo repetido sem turno retirado: a pergunta ficou na análise."""
    # Arrange
    texto = "".join(
        f"{quem_pergunta}:{junto}Como foi a comida?\nP1:{junto}Foi boa.\n"
        for _ in range(3))
    folder = _corpus(tmp_path / "c", {"a.txt": texto, "b.txt": texto})

    # Act
    (aviso,) = _avisos_de_rotulo(folder)

    # Assert: o aviso diz quantos e onde, e não tira nada
    assert "2 documentos" in aviso
    assert f"{quem_pergunta} (6)" in aviso and "P1 (6)" in aviso
    assert "--drop-speakers" in aviso
    assert "Como foi a comida" in import_directory(
        folder, drop_speakers=DEFAULT_DROP_SPEAKERS)[0].text


def test_import_directory_does_not_print_a_label_that_may_be_a_name(
    tmp_path: Path,
) -> None:
    """RN-10 O rótulo com nome de pessoa entra só na contagem."""
    # Arrange
    folder = _corpus(tmp_path / "c", {
        "a.txt": "E: Como foi?\nMarilda: Foi boa.\nE: E depois?\nMarilda: Também.\n"})

    # Act
    (aviso,) = _avisos_de_rotulo(folder)

    # Assert
    assert "E (2)" in aviso
    assert "Marilda" not in aviso
    assert "e mais 1 rótulo (1 pode ser nome de pessoa e não sai aqui)" in aviso


def test_import_directory_lists_only_the_most_frequent_labels(
    tmp_path: Path,
) -> None:
    """RN-47 Com muitos participantes, o aviso mostra quem mais fala e conta o resto."""
    # Arrange: 12 entrevistas, cada uma com um participante
    folder = _corpus(tmp_path / "c", {
        f"e{i:02d}.txt": f"E: Como foi?\nP{i}: Boa.\n" * 2 for i in range(1, 13)})

    # Act
    (aviso,) = _avisos_de_rotulo(folder)

    # Assert
    assert "repetido: E (24), P1 (2), P10 (2), P11 (2) e mais 9 rótulos." in aviso


@pytest.mark.parametrize(("texto", "drop"), [
    # o entrevistador já saiu
    ("Entrevistador: Como foi?\nP1: Boa.\nEntrevistador: E aí?\nP1: Boa.\n",
     DEFAULT_DROP_SPEAKERS),
    # grupo focal só com participantes numerados
    ("P1: Boa.\nP2: Ruim.\nP1: Boa.\nP2: Ruim.\n", DEFAULT_DROP_SPEAKERS),
    # a pessoa pediu para manter todos
    ("E: Como foi?\nP1: Boa.\nE: E aí?\nP1: Boa.\n", None),
    # cabeçalho de ficha, sem repetição
    ("Data: hoje\nLocal: casa\nA comida foi boa.\n", DEFAULT_DROP_SPEAKERS),
    ("A comida foi boa. Ela disse: come tudo.\n", DEFAULT_DROP_SPEAKERS),
])
def test_import_directory_does_not_warn_without_a_doubtful_label(
    tmp_path: Path, texto: str, drop: object,
) -> None:
    """RN-47 Sem rótulo repetido em dúvida, nenhum aviso."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"a.txt": texto})

    # Act / Assert
    assert _avisos_de_rotulo(folder, drop) == []


def test_import_directory_corrupt_docx_raises_corpus_error(tmp_path: Path) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.docx": b"isto nao e um docx"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="g1.docx"):
        import_directory(folder)


@pytest.mark.parametrize("name", ["METADATA.csv", "metadata_v2.csv"])
def test_import_directory_ignores_metadata_inside_zip(
    tmp_path: Path, name: str
) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {})
    _zip(folder / "lote.zip", {"g1.txt": "Um.", name: "file;grupo\ng1.txt;X\n"})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.uci_id for uci in ucis] == ["g1"]


def test_import_directory_repeated_id_lists_every_source(tmp_path: Path) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.txt": "Um.", "g2.txt": "Dois."})
    _zip(folder / "lote.zip", {"sub/g1.md": "Três.", "g3.txt": "Quatro."})

    # Act
    with pytest.raises(CorpusImportError) as caught:
        import_directory(folder)

    # Assert: só o id repetido aparece, com os dois arquivos
    message = str(caught.value)
    assert "g1.txt" in message
    assert "lote.zip/sub/g1.md" in message
    assert "g2" not in message
    assert "g3" not in message


# ------------------------------------------------------------- segment_uces


def _words(n: int, word: str = "criança") -> str:
    """Frase de ``n`` palavras iguais, sem pontuação."""
    return " ".join([word] * n)


def _token_counts(text: str, lexique: Lexique, uce_size: int = 40) -> list[int]:
    """Número de tokens de cada UCE do texto."""
    return [len(u.tokens) for u in segment_uces(Uci("g1", {}, text), lexique, uce_size)]


def test_segment_uces_text_within_cap_is_one_uce(lexique: Lexique) -> None:
    # Arrange: 10 unidades, abaixo do teto de 40 + 15
    uci = Uci("g1", {}, "A criança comeu. De repente comeu.\nA criança.")

    # Act
    uces = segment_uces(uci, lexique, uce_size=4)

    # Assert
    assert [(u.uce_id, u.text, u.tokens, u.active_lemmas) for u in uces] == [
        ("g1__uce0000", "A criança comeu. De repente comeu.\nA criança.",
         ["a", "criança", "comeu", "de_repente", "comeu", "a", "criança"],
         ["criança", "comer", "de_repente", "comer", "criança"]),
    ]
    assert uci.uces == uces


def test_segment_uces_accepts_preprocessor(lexique: Lexique) -> None:
    # Arrange
    pre = Preprocessor(lexique, PreprocessConfig(stopwords=frozenset({"comeu"})))
    uci = Uci("g1", {}, "A criança comeu.")

    # Act
    uces = segment_uces(uci, pre)

    # Assert
    assert uces[0].active_lemmas == ["criança"]


def test_segment_uces_empty_text_has_no_uces(lexique: Lexique) -> None:
    # Act
    uces = segment_uces(Uci("g1", {}, "  \n "), lexique)

    # Assert
    assert uces == []


def test_segment_uces_cuts_at_best_separator(lexique: Lexique) -> None:
    """RN-02 O corte cai no melhor separador."""
    # Arrange: o ponto na posição 30 vale 6 / 11 e vence qualquer palavra
    text = f"{_words(30)}. {_words(30)}."

    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique, uce_size=40)

    # Assert
    assert [u.text for u in uces] == [f"{_words(30)}.", f"{_words(30)}."]


def test_segment_uces_without_punctuation_cuts_at_target(lexique: Lexique) -> None:
    # Act
    counts = _token_counts(_words(200), lexique)

    # Assert: corta depois da unidade 40 (alvo), e o resto de 36 cabe no teto
    assert counts == [41, 41, 41, 41, 36]


def test_segment_uces_weighs_separator_by_distance(lexique: Lexique) -> None:
    # Arrange: vírgula no alvo (1 / 1) contra ponto a 10 unidades (6 / 11)
    text = f"{_words(30)}. {_words(9)}, {_words(30)}"

    # Act
    counts = _token_counts(text, lexique)

    # Assert
    assert counts == [39, 30]


def test_segment_uces_tie_keeps_later_separator(lexique: Lexique) -> None:
    """RN-02 No empate de separadores vale o último."""
    # Arrange: pontos a 5 unidades do alvo, antes e depois
    text = f"{_words(35)}. {_words(9)}. {_words(20)}"

    # Act
    counts = _token_counts(text, lexique)

    # Assert
    assert counts == [44, 20]


def test_segment_uces_numbers_count_as_units(lexique: Lexique) -> None:
    # Arrange: 50 palavras e 10 números passam do teto de 55 unidades
    text = f"{_words(50)} {' '.join(['7'] * 10)}"

    # Act
    counts = _token_counts(text, lexique)

    # Assert
    assert counts == [41, 9]


def test_segment_uces_keeps_number_only_uce(lexique: Lexique) -> None:
    # Arrange
    numbers = " ".join(["7"] * 20)

    # Act
    uces = segment_uces(Uci("g1", {}, f"{_words(40)}. {numbers}"), lexique)

    # Assert
    assert [(len(u.tokens), u.text) for u in uces] == [
        (40, f"{_words(40)}."), (0, numbers),
    ]


def test_segment_uces_line_break_does_not_separate(lexique: Lexique) -> None:
    # Act
    counts = _token_counts(f"{_words(30)}\n{_words(30)}", lexique)

    # Assert
    assert counts == [41, 19]


@pytest.mark.parametrize("ellipsis", ["...", "\u2026"], ids=["tres-pontos", "unicode"])
def test_segment_uces_ellipsis_is_not_a_unit(lexique: Lexique, ellipsis: str) -> None:
    # Act
    counts = _token_counts(f"{_words(30)}{ellipsis} {_words(30)}", lexique)

    # Assert
    assert counts == [41, 19]


def test_segment_uces_never_splits_expression(lexique: Lexique) -> None:
    # Arrange: "de repente" ocupa as unidades 40 e 41 antes da fusão
    text = f"{_words(40)} de repente {_words(20)}"

    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique)

    # Assert
    assert [len(u.tokens) for u in uces] == [41, 20]
    assert uces[0].tokens[-1] == "de_repente"


@pytest.mark.parametrize(
    "text", ["De, repente.", "De 3 repente."], ids=["virgula", "numero"]
)
def test_segment_uces_separator_or_number_breaks_expression(
    lexique: Lexique, text: str
) -> None:
    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique)

    # Assert
    assert uces[0].tokens == ["de", "repente"]


def test_segment_uces_text_is_nfkc(lexique: Lexique) -> None:
    # Act
    uces = segment_uces(Uci("g1", {}, "A \ufb01lha comeu."), lexique)

    # Assert
    assert (uces[0].text, uces[0].tokens) == ("A filha comeu.", ["a", "filha", "comeu"])


def test_segment_uces_texts_cover_whole_text(lexique: Lexique) -> None:
    # Arrange
    text = (
        f"{_words(25)}, {_words(20)}! «{_words(30)}» {_words(12)}? 3,5 "
        f"{_words(50)}; {_words(5)}: fim"
    )

    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique)

    # Assert
    assert len(uces) > 1
    assert "".join("".join(u.text.split()) for u in uces) == "".join(text.split())


def test_segment_uces_punctuation_only_piece_joins_previous_uce(
    lexique: Lexique,
) -> None:
    # Arrange: o corte cai no primeiro "!" e sobram 19 sinais sozinhos
    text = _words(40) + " !" * 20

    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique)

    # Assert
    assert [(len(u.tokens), u.text) for u in uces] == [(40, text.strip())]


def test_segment_uces_default_target_is_forty() -> None:
    """RN-02 O alvo padrão da UCE é de 40 unidades."""
    # Assert
    assert DEFAULT_UCE_SIZE == 40


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(_words(200), id="sem-pontuacao"),
        pytest.param(f"{_words(30)}. {_words(30)}.", id="duas-frases-de-30"),
    ],
)
def test_segment_uces_never_exceed_iramuteq_cap(lexique: Lexique, text: str) -> None:
    """RN-02 Nenhuma UCE passa do alvo mais a folga do IRaMuTeQ."""
    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique, uce_size=40)

    # Assert
    assert max(len(u.tokens) for u in uces) <= 40 + IRAMUTEQ_UCE_SLACK


def test_segment_uces_matches_frozen_decouperlist_cuts(lexique: Lexique) -> None:
    """RN-02 Os cortes coincidem com os congelados do decouperlist oficial."""
    # Arrange
    cases = json.loads(DECOUPERLIST_CUTS.read_text(encoding="utf-8"))

    # Act
    mismatches = [
        i for i, case in enumerate(cases)
        if _token_counts(
            " ".join(CUT_UNIT_TEXT.get(u, u) for u in case["unidades"].split()),
            lexique,
            case["uce_size"],
        ) != case["palavras_por_uce"]
    ]

    # Assert
    assert len(cases) == 300
    assert mismatches == []


# ------------------------------------------------------- build_lemma_states


def _star_corpus(path: Path) -> list[Uci]:
    """Uma UCI por texto de um corpus no formato do IRaMuTeQ (linhas ``****``)."""
    ucis: list[Uci] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith(STAR_LINE_PREFIX):
            ucis.append(Uci(f"t{len(ucis) + 1}", {}, ""))
        elif line.strip():
            ucis[-1].text += line + "\n"
    return ucis


def _reference(order: str) -> list[dict[str, str]]:
    """Linhas do estado esperado do IRaMuTeQ para a ordem dada."""
    path = LEMMA_FIXTURE / f"esperado_ordem_{order}.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter=";"))


@pytest.fixture
def lemma_lexique() -> Lexique:
    """Mini dicionário do fixture do estado do lema."""
    return Lexique.load(LEMMA_FIXTURE)


@pytest.mark.parametrize("order", LEMMA_ORDERS)
def test_build_lemma_states_matches_iramuteq_reference(
    lemma_lexique: Lexique, order: str
) -> None:
    """RN-11 O estado de cada lema é o do IRaMuTeQ 0.8a7 para a mesma ordem."""
    # Arrange
    ucis = _star_corpus(LEMMA_FIXTURE / f"corpus_ordem_{order}.txt")
    expected = {
        row["lema"]: row["act"] == IRAMUTEQ_ACTIVE_ACT for row in _reference(order)
    }

    # Act
    states = build_lemma_states(ucis, lemma_lexique)

    # Assert
    assert states == expected


@pytest.mark.parametrize("order", LEMMA_ORDERS)
def test_segment_uces_with_lemma_states_counts_every_form_of_active_lemma(
    lemma_lexique: Lexique, order: str
) -> None:
    """RN-11 Todas as formas do lema ativo contam na frequência do lema."""
    # Arrange
    ucis = _star_corpus(LEMMA_FIXTURE / f"corpus_ordem_{order}.txt")
    processor = Preprocessor(lemma_lexique)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    expected = {
        row["lema"]: int(row["freq"])
        for row in _reference(order)
        if row["act"] == IRAMUTEQ_ACTIVE_ACT
    }

    # Act
    uces = [uce for uci in ucis for uce in segment_uces(uci, processor)]

    # Assert
    assert Counter(lem for uce in uces for lem in uce.active_lemmas) == expected


def test_build_lemma_states_follows_order_of_ucis(lemma_lexique: Lexique) -> None:
    """RN-11 A primeira UCI do corpus decide o lema, e a ordem das UCIs conta."""
    # Arrange
    first = Uci("t1", {}, "faum fadois")
    second = Uci("t2", {}, "fadois faum")

    # Act
    forward = build_lemma_states([first, second], lemma_lexique)
    backward = build_lemma_states([second, first], lemma_lexique)

    # Assert
    assert (forward["lemaum"], backward["lemaum"]) == (True, False)


def test_build_lemma_states_reads_tokens_after_expression_fusion() -> None:
    """RN-11 A ordem é a do texto depois da fusão das expressões."""
    # Arrange: "fa um" vira "faum" (nom) antes de "fadois" (pre)
    forms = {"faum": ("lemaum", "nom"), "fadois": ("lemaum", "pre")}
    lexique = Lexique(forms, {"nom": 1, "pre": 2}, {("fa", "um"): "faum"})

    # Act
    states = build_lemma_states([Uci("t1", {}, "fa um fadois")], lexique)

    # Assert
    assert states == {"lemaum": True}


@pytest.mark.parametrize(
    ("text", "expected"),
    [("lemasup fasup", True), ("fasup lemasup", False)],
    ids=["desconhecida-primeiro", "forma-do-dicionario-primeiro"],
)
def test_build_lemma_states_unknown_form_joins_lemma_with_same_spelling(
    lemma_lexique: Lexique, text: str, expected: bool
) -> None:
    """RN-11 Forma desconhecida com a grafia de um lema entra nesse lema."""
    # Act
    states = build_lemma_states([Uci("t1", {}, text)], lemma_lexique)

    # Assert
    assert states == {"lemasup": expected}


def test_build_lemma_states_keys_are_dictionary_lemmas_before_synonyms(
    lemma_lexique: Lexique,
) -> None:
    """RN-11 O mapa usa o lema do dicionário, antes dos sinônimos do usuário."""
    # Arrange
    processor = Preprocessor(
        lemma_lexique, PreprocessConfig(synonyms={"lemaum": "outro"})
    )

    # Act
    states = build_lemma_states([Uci("t1", {}, "fadois faum")], processor)

    # Assert
    assert states == {"lemaum": False}


def test_production_callers_of_segment_uces_build_lemma_states() -> None:
    """RN-11 Todo script que segmenta o corpus monta o mapa do lema antes.

    Preparação, LDA, extras e sentimento refazem a segmentação. Se um deles
    não montasse o mapa, a matriz e a etapa usariam estados diferentes.
    """
    # Arrange
    scripts = sorted(REPO_ROOT.glob("run_*.py"))

    # Act
    missing = [
        path.name
        for path in scripts
        if "segment_uces(" in (text := path.read_text(encoding="utf-8"))
        and "build_lemma_states(" not in text
    ]

    # Assert
    assert len(scripts) > 0
    assert missing == []


# ---------------------------------------------------- export_iramuteq_corpus


def test_export_iramuteq_corpus_writes_star_lines(tmp_path: Path) -> None:
    # Arrange
    ucis = [
        Uci("a", {"grupo": "mães 1", "idade": " ", "sexo": "F"}, "  Texto um.\n"),
        Uci("b", {}, "Texto dois."),
    ]

    # Act
    path = export_iramuteq_corpus(ucis, tmp_path / "corpus.txt")

    # Assert: valor vazio fica fora, espaço do valor vira hífen
    assert path.read_text(encoding="utf-8") == (
        "**** *grupo_mães-1 *sexo_F\nTexto um.\n\n"
        "****\nTexto dois.\n\n"
    )


def test_export_iramuteq_corpus_replaces_space_in_key(tmp_path: Path) -> None:
    # Arrange: espaço nas bordas da chave sai, como no valor
    ucis = [Uci("a", {" faixa etaria ": "30 a 40"}, "Texto.")]

    # Act
    path = export_iramuteq_corpus(ucis, tmp_path / "corpus.txt")

    # Assert
    assert path.read_text(encoding="utf-8").splitlines()[0] == (
        "**** *faixa-etaria_30-a-40"
    )


# ---------------------------------------------- import_prepared (D2)


def _sheet_corpus(tmp_path: Path) -> Path:
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "sheet.csv").write_text(
        "id,depoimento,observacao_longa\n"
        "P1,comida fria,barulho barulho barulho barulho barulho barulho\n",
        encoding="utf-8",
    )
    return corpus


def test_import_prepared_uses_the_text_column_of_the_preparation(
    tmp_path: Path,
) -> None:
    """RNF-07 a etapa relê a planilha pela coluna da preparação."""
    # Arrange
    info = {"corpus_dir": str(_sheet_corpus(tmp_path)),
            "text_column": "depoimento", "turn_filter": None}

    # Act
    ucis = import_prepared(info)

    # Assert
    assert [uci.text for uci in ucis] == ["comida fria"]


def test_import_prepared_without_the_text_column_picks_it_automatically(
    tmp_path: Path,
) -> None:
    """RNF-07 pasta preparada sem a coluna volta à escolha automática."""
    # Arrange: prepared.json de versão anterior, sem a chave
    info = {"corpus_dir": str(_sheet_corpus(tmp_path))}

    # Act
    ucis = import_prepared(info)

    # Assert
    assert ucis[0].text.startswith("barulho")


# ------------------------------------------------ pseudonimização (RN-45)


def test_import_directory_pseudonimizado_troca_o_nome_pelo_codigo(
    tmp_path: Path,
) -> None:
    """RN-45 Documento vira E01, E02... pela ordem natural do nome."""
    # Arrange
    files = {"entrevista10.txt": "Dez.", "entrevista2.txt": "Dois."}
    folder = _corpus(tmp_path / "c", files)

    # Act
    ucis = import_directory(folder, pseudonimizar=True)

    # Assert: a ordem de leitura continua a do nome, só a numeração é natural
    assert _summary(ucis) == [
        ("E02", {"source": "E02"}, "Dez."),
        ("E01", {"source": "E01"}, "Dois."),
    ]


def test_import_directory_pseudonimizado_casa_o_metadata_pelo_nome_real(
    tmp_path: Path,
) -> None:
    """RN-45 metadata.csv continua casando pelo nome, e as variáveis ficam."""
    # Arrange
    files = {"Maria.txt": "Um.", "Joao.txt": "Dois.",
             "metadata.csv": "file;grupo\nMaria.txt;G1\n"}
    folder = _corpus(tmp_path / "c", files)

    # Act
    ucis = import_directory(folder, pseudonimizar=True)

    # Assert
    assert _summary(ucis) == [
        ("E01", {"source": "E01"}, "Dois."),
        ("E02", {"grupo": "G1"}, "Um."),
    ]


@pytest.mark.parametrize(
    ("sheet", "ids_originais"),
    [("id;grupo;texto\nAna;A;oi\nBia;B;tchau\n", ["Ana", "Bia"]),
     ("grupo;texto\nA;oi\nB;tchau\n", ["", ""])],
    ids=["com-coluna-id", "sem-coluna-id"],
)
def test_import_directory_pseudonimizado_numera_as_linhas_da_planilha(
    tmp_path: Path, sheet: str, ids_originais: list[str],
) -> None:
    """RN-45 Cada linha vira <código>_linNNNN, e o id da coluna vai à chave."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"respostas.csv": sheet})

    # Act
    ucis, linhas = import_directory_pseudonimizado(folder)

    # Assert: as variáveis da planilha ficam como o usuário escreveu
    assert _summary(ucis) == [
        ("E01_lin0001", {"grupo": "A"}, "oi"),
        ("E01_lin0002", {"grupo": "B"}, "tchau"),
    ]
    assert linhas == [
        ("E01", "respostas.csv", ""),
        ("E01_lin0001", "respostas.csv", ids_originais[0]),
        ("E01_lin0002", "respostas.csv", ids_originais[1]),
    ]


def test_import_directory_pseudonimizado_planilha_so_com_id_usa_o_codigo(
    tmp_path: Path,
) -> None:
    """RN-45 Sem outra variável, source é o código da linha, não o id."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"r.csv": "id,texto\nAna,oi\n"})

    # Act
    ucis = import_directory(folder, pseudonimizar=True)

    # Assert
    assert _summary(ucis) == [("E01_lin0001", {"source": "E01_lin0001"}, "oi")]


def test_import_directory_pseudonimizado_numera_os_membros_do_zip(
    tmp_path: Path,
) -> None:
    """RN-45 Membro vira <código do zip>_NN, e planilha no zip ganha _linNNNN."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "notas.rtf": "-",
                                     "metadata.csv": "file;g\n"})
    _zip(folder / "lote.zip", {"x10.txt": "Dez.", "x2.txt": "Dois.",
                               "sub/r.csv": "id;texto\nAna;oi\n"})

    # Act
    ucis, linhas = import_directory_pseudonimizado(folder)

    # Assert: a leitura segue o caminho (sub/ antes de x10 antes de x2)
    assert _summary(ucis) == [
        ("E01", {"source": "E01"}, "Um."),
        ("E02_01_lin0001", {"source": "E02_01_lin0001"}, "oi"),
        ("E02_03", {"source": "E02_03"}, "Dez."),
        ("E02_02", {"source": "E02_02"}, "Dois."),
    ]
    assert linhas == [
        ("E01", "a.txt", ""),
        ("E02", "lote.zip", ""),
        ("E02_01", "lote.zip/sub/r.csv", ""),
        ("E02_01_lin0001", "lote.zip/sub/r.csv", "Ana"),
        ("E02_02", "lote.zip/x2.txt", ""),
        ("E02_03", "lote.zip/x10.txt", ""),
        ("O01", "metadata.csv", ""),
        ("O02", "notas.rtf", ""),
    ]


def test_import_directory_pseudonimizado_mantem_a_recusa_de_id_repetido(
    tmp_path: Path,
) -> None:
    """RN-45 A opção não muda o corpus aceito, e o erro cita o nome real."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"r.csv": "id;texto\nAna;oi\nAna;tchau\n"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="r.csv"):
        import_directory(folder, pseudonimizar=True)


def test_import_directory_sem_a_opcao_nao_muda(tmp_path: Path) -> None:
    """RN-45 Sem a opção, os ids continuam os nomes."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"Maria.txt": "Um."})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert _summary(ucis) == [("Maria", {"source": "Maria"}, "Um.")]


@pytest.mark.parametrize(
    ("registro", "esperado"),
    [({"pseudonimizar": True}, "E01"), ({}, "Maria")],
    ids=["pseudonimizada", "sem-a-chave"],
)
def test_import_prepared_refaz_a_troca_registrada_no_prepared(
    tmp_path: Path, registro: dict[str, bool], esperado: str,
) -> None:
    """RN-45 A etapa que relê o corpus recebe os mesmos códigos."""
    # Arrange
    folder = _corpus(tmp_path / "c", {"Maria.txt": "Um."})
    info = {"corpus_dir": str(folder), **registro}

    # Act
    ucis = import_prepared(info)

    # Assert
    assert [uci.uci_id for uci in ucis] == [esperado]


# --------------------------------- D23: tipo fora do key.cfg (chave 0)


@pytest.fixture
def lexique_with_key_zero() -> Lexique:
    """Léxico com tipos fora do key.cfg, como conj e "adj " no lexique_pt."""
    forms = {
        "criança": ("criança", "nom"),
        "e": ("e", "conj"),
        "bonito": ("bonito", "adj "),
        "bonita": ("bonito", "adj"),
        "que": ("que", "pro_int"),
    }
    return Lexique(forms, {"nom": 1, "adj": 1, "con": 2, "pro": 2}, {})


def test_segment_uces_keeps_key_zero_forms_out_of_the_matrix_but_in_the_tokens(
    lexique_with_key_zero: Lexique,
) -> None:
    """RN-11 Como o act 0 do IRaMuTeQ: fora da matriz, dentro das ocorrências."""
    # Arrange
    uci = Uci("U1", {}, "criança e criança que bonito")

    # Act
    uces = segment_uces(uci, lexique_with_key_zero)

    # Assert
    assert uces[0].tokens == ["criança", "e", "criança", "que", "bonito"]
    assert uces[0].active_lemmas == ["criança", "criança"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("bonito e bonita", False), ("bonita e bonito", True)],
    ids=["primeira-forma-chave-0", "primeira-forma-ativa"],
)
def test_build_lemma_states_follows_the_key_of_the_first_form(
    lexique_with_key_zero: Lexique, text: str, expected: bool,
) -> None:
    """RN-11 O lema criado por forma de chave 0 fica fora, com todas as formas."""
    # Act
    states = build_lemma_states([Uci("U1", {}, text)], lexique_with_key_zero)

    # Assert
    assert states["bonito"] is expected


# ---------------------------------- D13: tokens com as expressões fundidas


def _processador_com_expressao() -> Preprocessor:
    """Pré-processador sem formas, com a expressão "plano de saúde"."""
    config = PreprocessConfig(
        user_expressions={("plano", "de", "saúde"): "plano_de_saúde"},
    )
    return Preprocessor(Lexique({}, {}, {}), config)


@pytest.mark.parametrize(
    "text",
    ["O plano, de saúde: 3 dias.", "ﬁlho  bem_estar\nmãe 12x", ""],
    ids=["pontuacao", "nfkc-sublinhado-numero", "vazio"],
)
def test_text_tokens_without_expressions_gives_the_tokens_of_tokenize(
    text: str,
) -> None:
    """RN-15 Sem expressões, os tokens são os do tokenize."""
    # Arrange
    processor = Preprocessor(Lexique({}, {}, {}))

    # Act
    result = text_tokens(text, processor)

    # Assert
    assert result == tokenize(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("o plano de saúde cobre", ["o", "plano_de_saúde", "cobre"],
                     id="funde"),
        pytest.param("o plano, de saúde", ["o", "plano", "de", "saúde"],
                     id="virgula-interrompe"),
        pytest.param("o plano 2 de saúde", ["o", "plano", "de", "saúde"],
                     id="numero-interrompe"),
    ],
)
def test_text_tokens_fuses_the_expression_like_the_matrix(
    text: str, expected: list[str],
) -> None:
    """RN-15 A expressão é fundida, e separador e número a interrompem."""
    # Arrange
    processor = _processador_com_expressao()

    # Act
    result = text_tokens(text, processor)

    # Assert
    assert result == expected


def test_text_tokens_by_clause_numbers_the_clauses_at_the_given_breaks() -> None:
    """RN-14 Os trechos da negação saem dos separadores pedidos."""
    # Arrange
    processor = _processador_com_expressao()

    # Act
    tokens, trechos = text_tokens_by_clause(
        "não, o plano de saúde: bom. fim", processor, ",:",
    )

    # Assert
    assert tokens == ["não", "o", "plano_de_saúde", "bom", "fim"]
    assert trechos == [0, 1, 1, 2, 2]
