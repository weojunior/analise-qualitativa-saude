"""Testes de caracterização da importação e da segmentação do corpus (corpus.py).

Os corpora são sintéticos e ficam em ``tmp_path``. O léxico é montado em
memória. A segmentação de referência é a do IRaMuTeQ 0.8a7 reproduzida no
labiia_lex 1.0.9 (``core/corpus.py``, ``decouperlist``), que corta no melhor
separador até ``uce_size + 15`` tokens. Não foi conferida no fonte do IRaMuTeQ.

Os casos marcados com ``xfail`` estrito descrevem o comportamento desejado para
os defeitos achados em 16/10/2026. A correção remove a marca.
"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from labiialex_pipeline.corpus import (
    DEFAULT_UCE_SIZE,
    Uci,
    export_iramuteq_corpus,
    import_directory,
    segment_uces,
)
from labiialex_pipeline.errors import CorpusImportError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor

#: Folga do IRaMuTeQ acima do tamanho-alvo da UCE (max_len = ucesize + 15).
IRAMUTEQ_UCE_SLACK = 15

DUPLICATE_ID_REASON = (
    "Defeito 4: arquivos com o mesmo nome base viram UCIs com o mesmo id, e o "
    "R para no row.names duplicado do dtm.csv."
)
MACOS_FILES_REASON = (
    "Defeito 5: os arquivos ._ e a pasta __MACOSX que o Mac cria entram como "
    "documentos de bytes binários."
)
WORD_LOCK_REASON = (
    "Defeito 6: o arquivo de trava do Word (~$) derruba a importação com "
    "exceção do python-docx, fora da exceção do projeto."
)
ZIP_METADATA_REASON = (
    "Defeito 7: dentro do .zip só 'metadata.csv' exato fica fora, e outro "
    "metadata* vira documento. No topo, qualquer metadata* fica fora."
)
CP1252_METADATA_REASON = (
    "Defeito 9: o metadata.csv salvo pelo Excel em cp1252 quebra com "
    "UnicodeDecodeError, embora os .txt aceitem cp1252."
)
EXPORT_KEY_REASON = (
    "Defeito 13: a chave da variável com espaço quebra a linha de estrelas do "
    "IRaMuTeQ, porque só o valor troca espaço por hífen."
)
SEGMENT_CAP_REASON = (
    "Defeito 15: a UCE não tem teto. O IRaMuTeQ corta no melhor separador até "
    "uce_size + 15 tokens. Correção em sessão própria (porta do decouperlist)."
)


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


def test_import_directory_metadata_matches_exact_file_name(tmp_path: Path) -> None:
    # Arrange: caixa diferente e nome sem extensão não casam
    meta = "file;grupo\nA.txt;G1\nb;G2\nc.txt;G3\n"
    folder = _corpus(
        tmp_path / "c",
        {"a.txt": "Um.", "b.txt": "Dois.", "c.txt": "Três.", "metadata.csv": meta},
    )

    # Act
    ucis = import_directory(folder)

    # Assert
    assert [uci.variables for uci in ucis] == [
        {"source": "a"},
        {"source": "b"},
        {"grupo": "G3"},
    ]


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


@pytest.mark.xfail(strict=True, reason=CP1252_METADATA_REASON)
def test_import_directory_reads_cp1252_metadata(tmp_path: Path) -> None:
    # Arrange
    meta = "file;grupo\na.txt;mães\n".encode("cp1252")
    folder = _corpus(tmp_path / "c", {"a.txt": "Um.", "metadata.csv": meta})

    # Act
    ucis = import_directory(folder)

    # Assert
    assert ucis[0].variables == {"grupo": "mães"}


# ------------------------------------------------------------------ defeitos


@pytest.mark.parametrize(
    ("files", "zip_members"),
    [
        pytest.param({"g1.txt": "Um.", "g1.md": "Dois."}, None, id="dois-sufixos"),
        pytest.param({"g1.txt": "Um."}, {"g1.txt": "Dois."}, id="topo-e-zip"),
        pytest.param({}, {"a/g1.txt": "Um.", "b/g1.txt": "Dois."},
                     id="subpastas-do-zip"),
        pytest.param({"g1; mães.txt": "Um."}, None, id="ponto-e-virgula"),
    ],
)
@pytest.mark.xfail(strict=True, reason=DUPLICATE_ID_REASON)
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
    ],
)
@pytest.mark.xfail(strict=True, reason=MACOS_FILES_REASON)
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
@pytest.mark.xfail(strict=True, reason=WORD_LOCK_REASON)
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


@pytest.mark.xfail(strict=True, reason=WORD_LOCK_REASON)
def test_import_directory_corrupt_docx_raises_corpus_error(tmp_path: Path) -> None:
    # Arrange
    folder = _corpus(tmp_path / "c", {"g1.docx": b"isto nao e um docx"})

    # Act / Assert
    with pytest.raises(CorpusImportError, match="g1.docx"):
        import_directory(folder)


@pytest.mark.parametrize("name", ["METADATA.csv", "metadata_v2.csv"])
@pytest.mark.xfail(strict=True, reason=ZIP_METADATA_REASON)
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


# ------------------------------------------------------------- segment_uces


def _words(n: int, word: str = "criança") -> str:
    """Frase de ``n`` palavras iguais, sem pontuação."""
    return " ".join([word] * n)


def test_segment_uces_groups_sentences_until_target(lexique: Lexique) -> None:
    # Arrange
    uci = Uci("g1", {}, "A criança comeu. De repente comeu. A criança. Comeu.")

    # Act
    uces = segment_uces(uci, lexique, uce_size=4)

    # Assert
    assert [(u.uce_id, u.tokens, u.active_lemmas) for u in uces] == [
        ("g1__uce0000", ["a", "criança", "comeu", "de_repente", "comeu"],
         ["criança", "comer", "de_repente", "comer"]),
        ("g1__uce0001", ["a", "criança", "comeu"], ["criança", "comer"]),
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


def test_segment_uces_zero_size_makes_one_uce_per_sentence(lexique: Lexique) -> None:
    # Act
    uces = segment_uces(Uci("g1", {}, "A. Criança. Comeu."), lexique, uce_size=0)

    # Assert
    assert [u.text for u in uces] == ["A.", "Criança.", "Comeu."]


def test_segment_uces_last_sentence_overshoots_target(lexique: Lexique) -> None:
    # Arrange: duas frases de 30 tokens com alvo de 40
    text = f"{_words(30)}. {_words(30)}."

    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique, uce_size=40)

    # Assert
    assert [len(u.tokens) for u in uces] == [60]


def test_segment_uces_default_target_is_forty() -> None:
    # Assert
    assert DEFAULT_UCE_SIZE == 40


@pytest.mark.parametrize(
    "text",
    [
        pytest.param(_words(200), id="sem-pontuacao"),
        pytest.param(f"{_words(30)}. {_words(30)}.", id="duas-frases-de-30"),
    ],
)
@pytest.mark.xfail(strict=True, reason=SEGMENT_CAP_REASON)
def test_segment_uces_never_exceed_iramuteq_cap(lexique: Lexique, text: str) -> None:
    # Act
    uces = segment_uces(Uci("g1", {}, text), lexique, uce_size=40)

    # Assert
    assert max(len(u.tokens) for u in uces) <= 40 + IRAMUTEQ_UCE_SLACK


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


@pytest.mark.xfail(strict=True, reason=EXPORT_KEY_REASON)
def test_export_iramuteq_corpus_replaces_space_in_key(tmp_path: Path) -> None:
    # Arrange
    ucis = [Uci("a", {"faixa etaria": "30 a 40"}, "Texto.")]

    # Act
    path = export_iramuteq_corpus(ucis, tmp_path / "corpus.txt")

    # Assert
    assert path.read_text(encoding="utf-8").splitlines()[0] == (
        "**** *faixa-etaria_30-a-40"
    )
