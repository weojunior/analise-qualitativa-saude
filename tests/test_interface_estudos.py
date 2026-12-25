# Requisitos: RF-02, RN-48
"""Testes da abertura e da criação de estudos e da leitura do corpus."""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd
import pytest

from aqs_interface import corpus, estudos
from aqs_interface.erros import (
    Conflito,
    DadosInvalidos,
    NaoEncontrado,
    RequisicaoInvalida,
)
from labiialex_pipeline.corpus import _load_metadata, import_directory


@pytest.fixture()
def pasta(tmp_path: Path) -> Path:
    """Pasta com dois documentos em ``textos/`` e sem ``aqs_estudo.json``."""
    textos = tmp_path / "Estudo da mãe" / "textos"
    textos.mkdir(parents=True)
    (textos / "a.txt").write_text("um", encoding="utf-8")
    (textos / "b.txt").write_text("dois", encoding="utf-8")
    return textos.parent


@pytest.fixture()
def estudo(pasta: Path) -> estudos.Estudo:
    """Estudo aberto sobre a pasta de teste."""
    return estudos.abrir(pasta, "textos")


def test_abrir_without_study_file_lists_corpus_candidates(pasta: Path) -> None:
    """Sem ``aqs_estudo.json``, a abertura mostra as subpastas com documentos."""
    # Act
    candidatas = estudos.listar_candidatas(pasta)

    # Assert
    assert candidatas == [{"corpus": "textos", "documentos": 2}]
    assert not (pasta / "aqs_estudo.json").exists()


def test_terminal_output_is_not_a_corpus(tmp_path: Path) -> None:
    """Pasta com prepared.json é resultado, mesmo cheia de CSV e TXT."""
    for pasta, nome in (("corpus", "a.txt"), ("run_1", "forms.csv"),
                        ("run_1", "prepared.json")):
        (tmp_path / pasta).mkdir(exist_ok=True)
        (tmp_path / pasta / nome).write_text("x", encoding="utf-8")
    assert [c["corpus"] for c in estudos.listar_candidatas(tmp_path)] == ["corpus"]
    assert estudos.contar_documentos(tmp_path / "run_1") == 0


def test_abrir_with_corpus_writes_study_file(pasta: Path) -> None:
    """Escolhida a pasta do corpus, o estudo abre e abre de novo sozinho."""
    # Act
    aberto = estudos.abrir(pasta, "textos")

    # Assert
    assert aberto.nome == "Estudo da mãe"
    assert aberto.corpus == (pasta / "textos").resolve()
    assert estudos.abrir(pasta).id == aberto.id


def test_abrir_corpus_folder_itself_points_to_parent(pasta: Path) -> None:
    """Quem escolhe a própria pasta do corpus é mandado para a de cima."""
    with pytest.raises(RequisicaoInvalida, match="pasta de cima"):
        estudos.abrir(pasta / "textos", ".")


@pytest.mark.parametrize("corpus_pedido", ["../fora", "/tmp", "nada"])
def test_abrir_refuses_corpus_outside_study(pasta: Path, corpus_pedido: str) -> None:
    """O corpus precisa ser uma subpasta que existe."""
    (pasta.parent / "fora").mkdir()
    with pytest.raises(RequisicaoInvalida):
        estudos.abrir(pasta, corpus_pedido)


def test_abrir_missing_folder_says_what_to_do(tmp_path: Path) -> None:
    """Pasta que não existe mais dá erro de não encontrado."""
    with pytest.raises(NaoEncontrado, match="não existe"):
        estudos.abrir(tmp_path / "sumiu")


@pytest.mark.parametrize("nivel", [".", "sub/estudo"])
def test_study_inside_git_repository_is_refused(tmp_path: Path, nivel: str) -> None:
    """Estudo dentro de repositório Git é recusado, com a razão."""
    # Arrange
    (tmp_path / ".git").mkdir()
    pasta = tmp_path / nivel
    (pasta / "corpus").mkdir(parents=True)

    # Act e Assert
    with pytest.raises(Conflito, match="Git"):
        estudos.abrir(pasta, "corpus")
    with pytest.raises(Conflito, match="Git"):
        estudos.criar("Novo", pasta)


def test_git_check_follows_symlink(tmp_path: Path) -> None:
    """Atalho para dentro de um repositório não contorna a recusa."""
    # Arrange
    dentro = tmp_path / "repo" / "estudo"
    (dentro / "corpus").mkdir(parents=True)
    (tmp_path / "repo" / ".git").mkdir()
    (tmp_path / "atalho").symlink_to(dentro)

    # Act e Assert
    with pytest.raises(Conflito, match="Git"):
        estudos.abrir(tmp_path / "atalho", "corpus")


def test_exemplo_is_the_only_study_allowed_in_repository(tmp_path: Path) -> None:
    """RN-48 O exemplo abre dentro do clone, e a pasta ao lado dele não."""
    # Arrange
    (tmp_path / ".git").mkdir()
    exemplo = tmp_path / "output" / "exemplo_interface"

    # Act
    aberto = estudos.abrir_exemplo(exemplo)

    # Assert
    assert len(corpus.listar_documentos(aberto.corpus)) == 12
    assert estudos.abrir(exemplo, exemplo=exemplo).id == aberto.id
    with pytest.raises(Conflito):
        estudos.criar("Outro", tmp_path / "output", exemplo=exemplo)


def test_criar_makes_folders_for_name_with_space_and_accent(tmp_path: Path) -> None:
    """Nome com espaço e acento vira a pasta do estudo."""
    # Act
    criado = estudos.criar("Alimentação no câncer infantil", tmp_path)

    # Assert
    assert criado.pasta.name == "Alimentação no câncer infantil"
    assert (criado.pasta / "corpus").is_dir()
    assert criado.nome == "Alimentação no câncer infantil"


@pytest.mark.parametrize("nome", ["", "  ", "a/b", "..", ".oculto", "a:b", "x\0y"])
def test_criar_refuses_invalid_name(tmp_path: Path, nome: str) -> None:
    """Nome que não serve para pasta é recusado."""
    with pytest.raises(RequisicaoInvalida):
        estudos.criar(nome, tmp_path)


def test_criar_does_not_touch_existing_folder(tmp_path: Path) -> None:
    """Pasta que já existe com conteúdo não é reaproveitada."""
    (tmp_path / "Novo").mkdir()
    (tmp_path / "Novo" / "x.txt").write_text("x", encoding="utf-8")
    with pytest.raises(Conflito):
        estudos.criar("Novo", tmp_path)


def test_descrever_corpus_lists_documents_and_problems(estudo: estudos.Estudo) -> None:
    """A leitura do corpus lista documentos, variáveis e problemas."""
    # Arrange
    (estudo.corpus / "vazio.txt").write_text("", encoding="utf-8")
    (estudo.corpus / "foto.jpg").write_bytes(b"x")
    (estudo.corpus / "a.docx").write_bytes(b"x")
    (estudo.corpus / "metadata.csv").write_text(
        "file,tema\na.txt,um\nsumiu.txt,dois\n", encoding="utf-8")

    # Act
    descricao = corpus.descrever(estudo.corpus)

    # Assert
    assert [d["nome"] for d in descricao["documentos"]] == [
        "a.docx", "a.txt", "b.txt", "vazio.txt"]
    assert descricao["metadata"]["colunas"] == ["file", "tema"]
    mensagens = " ".join(p["mensagem"] for p in descricao["problemas"])
    for trecho in ("sumiu.txt", "foto.jpg", "vazio.txt", "b.txt", "a.docx, a.txt"):
        assert trecho in mensagens


def test_gravar_metadata_is_read_back_by_the_pipeline(estudo: estudos.Estudo) -> None:
    """RF-02 A tabela gravada é a que o pipeline lê, e a versão antiga fica guardada."""
    # Arrange
    destino = estudo.corpus / "metadata.csv"
    destino.write_text("file;tema\na.txt;antigo\n", encoding="utf-8")

    # Act
    corpus.gravar_metadata(estudo, ["file", "tema"],
                           [["a.txt", "um, dois"], ["b.txt", ""]])

    # Assert
    lidas = {linha.arquivo: linha.variaveis for linha in _load_metadata(destino)}
    assert lidas == {"a.txt": {"tema": "um, dois"}, "b.txt": {"tema": ""}}
    copias = list((estudo.pasta / "copias").iterdir())
    assert "antigo" in copias[0].read_text(encoding="utf-8")
    assert not [p for p in estudo.corpus.iterdir() if p.name.startswith(".")]


def test_values_read_as_missing_are_announced(estudo: estudos.Estudo) -> None:
    """A tela avisa do texto que as análises leem como sem valor."""
    avisos = corpus.gravar_metadata(estudo, ["file", "grupo", "fase"], [
        ["a.txt", "NA", "nenhum"], ["b.txt", "null", "None"]])
    mensagens = [a["mensagem"] for a in avisos]
    assert [a["nivel"] for a in avisos] == ["aviso", "aviso"]
    assert "'grupo'" in mensagens[0] and "NA, null" in mensagens[0]
    assert "'fase'" in mensagens[1] and "None" in mensagens[1]
    assert all("sem valor" in m for m in mensagens)
    assert [p["mensagem"] for p in corpus.descrever(estudo.corpus)["problemas"]
            ] == mensagens
    assert not corpus.gravar_metadata(estudo, ["file", "grupo"], [
        ["a.txt", ""], ["b.txt", "não se aplica"]])


@pytest.mark.parametrize("texto", ["NA", "null", "nan", "N/A", "None", "na", "Nulo"])
def test_the_announcement_follows_the_reader(tmp_path: Path, texto: str) -> None:
    """A regra é a do leitor que o pipeline usa."""
    caminho = tmp_path / "uce_meta.csv"
    caminho.write_text(f"uce_id;v\na;{texto}\n", encoding="utf-8")
    lido = pd.read_csv(caminho, sep=";", dtype=str)["v"]
    assert corpus.achar_lidos_como_vazios([texto, "x", ""]) == (
        [texto] if lido.isna()[0] else [])


def test_gravar_metadata_reports_file_missing_from_corpus(
    estudo: estudos.Estudo,
) -> None:
    """Linha de arquivo que não está no corpus vira aviso com o número da linha."""
    problemas = corpus.gravar_metadata(
        estudo, ["file", "tema"], [["a.txt", "x"], ["sumiu.txt", "y"], ["b.txt", "x"]])
    assert [(p["linha"], p["nivel"]) for p in problemas] == [(3, "aviso")]
    assert "sumiu.txt" in problemas[0]["mensagem"]


def test_names_are_matched_like_the_import(estudo: estudos.Estudo) -> None:
    """Caixa e extensão não importam, e a linha repetida igual só avisa."""
    corpus.gravar_metadata(estudo, ["file", "tema", "Tema"], [
        ["A.TXT", "x", "1"], ["b", "y", "2"], ["b.txt", "y", "2"]])
    lido = corpus.descrever(estudo.corpus)
    assert [linha[0] for linha in lido["metadata"]["linhas"]] == [
        "a.txt", "b.txt", "b.txt"]
    assert [(p["linha"], p["nivel"]) for p in lido["problemas"]] == [
        (1, "aviso"), (4, "aviso")]
    assert "só diferem na letra maiúscula" in lido["problemas"][0]["mensagem"]
    ucis = import_directory(estudo.corpus)
    assert {u.uci_id: u.variables["tema"] for u in ucis} == {"a": "x", "b": "y"}


def test_old_excel_is_an_error_and_zip_silences_missing_file(
    estudo: estudos.Estudo,
) -> None:
    """O .xls para a preparação, e o arquivo citado pode estar no .zip."""
    corpus.gravar_metadata(estudo, ["file", "tema"], [["dentro.txt", "x"]])
    assert any("dentro.txt" in p["mensagem"]
               for p in corpus.descrever(estudo.corpus)["problemas"])
    (estudo.corpus / "velha.xls").write_bytes(b"x")
    (estudo.corpus / "mais.zip").write_bytes(b"x")
    problemas = corpus.descrever(estudo.corpus)["problemas"]
    assert [p["nivel"] for p in problemas if ".xls" in p["mensagem"]] == ["erro"]
    assert not any("dentro.txt" in p["mensagem"] for p in problemas)


def test_repeated_line_with_other_values_is_refused(estudo: estudos.Estudo) -> None:
    """A preparação para neste caso, então a tela não grava."""
    with pytest.raises(DadosInvalidos) as erro:
        corpus.gravar_metadata(estudo, ["file", "tema"], [["a", "x"], ["a.txt", "y"]])
    assert "linha 2, com valores diferentes" in erro.value.problemas[0]["mensagem"]


def test_gravar_metadata_uses_file_name_from_disk(estudo: estudos.Estudo) -> None:
    """Nome em outra forma Unicode é trocado pelo nome que está no disco."""
    # Arrange
    nome = unicodedata.normalize("NFD", "mãe.txt")
    (estudo.corpus / nome).write_text("x", encoding="utf-8")
    no_disco = next(p.name for p in estudo.corpus.iterdir() if p.name.startswith("m"))

    # Act
    corpus.gravar_metadata(estudo, ["file", "tema"],
                           [[unicodedata.normalize("NFC", "mãe.txt"), "x"]])

    # Assert
    lidas = _load_metadata(estudo.corpus / "metadata.csv")
    assert [linha.arquivo for linha in lidas] == [no_disco]


@pytest.mark.parametrize(("colunas", "linhas"), [
    (["tema"], [["x"]]),
    (["file", "tema", "tema"], [["a.txt", "x", "y"]]),
    (["file", ""], [["a.txt", "x"]]),
    (["file", "uce_id"], [["a.txt", "x"]]),
    (["file", "tema"], [["a.txt", "x"], ["a.txt", "y"]]),
    (["file", "tema"], [["a.txt", "x\ny"]]),
    (["file", "tema"], [["a.txt"]]),
    (["file", "tema"], [["", "x"]]),
])
def test_gravar_metadata_refuses_invalid_table(
    estudo: estudos.Estudo, colunas: list[str], linhas: list[list[str]],
) -> None:
    """Tabela inválida não é gravada."""
    with pytest.raises(DadosInvalidos) as erro:
        corpus.gravar_metadata(estudo, colunas, linhas)
    assert erro.value.problemas
    assert not (estudo.corpus / "metadata.csv").exists()


def test_deleted_study_folder_raises_not_found(estudo: estudos.Estudo) -> None:
    """Pasta apagada com a interface aberta dá erro claro, não traceback."""
    # Arrange
    import shutil
    shutil.rmtree(estudo.pasta)

    # Act e Assert
    with pytest.raises(NaoEncontrado, match="não existe mais"):
        estudo.conferir()
