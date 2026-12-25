# Requisitos: RF-02
"""Testes da lista que o programa não consegue ler: nada roda sem ela."""

from __future__ import annotations

from pathlib import Path

import pytest

from aqs_interface import (
    comparacao,
    listas,
    listas_da_rodada,
    planos,
    rodadas,
)
from aqs_interface.ambiente import Ambiente
from aqs_interface.erros import Conflito
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from labiialex_pipeline.preprocess import PreprocessConfig
from test_interface_apoio import montar_estudo, preparar

BINARIOS = {
    "binario": bytes(range(256)) * 9,
    "sem nulo": bytes(range(1, 256)) * 9,
    "utf16 sem marca": "casa\nmesa\n".encode("utf-16-le"),
    "rtf": rb"{\rtf1 casa}",
}


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Um estudo novo."""
    return montar_estudo(tmp_path)


@pytest.fixture
def rodada(estudo: Estudo) -> Rodada:
    """Rodada preparada com duas palavras tiradas."""
    nova = rodadas.criar(estudo, "Um")
    listas_da_rodada.gravar(
        nova, "stopwords", [{"palavra": "não"}, {"palavra": "mesa"}])
    preparar(nova, estudo)
    return nova


def _achar(rodada: Rodada, lista: str = "stopwords") -> Path:
    return rodada.pasta / "listas" / listas.ARQUIVOS[lista]


def _impedir(
    estudo: Estudo, rodada: Rodada, comando: str, monkeypatch: pytest.MonkeyPatch,
) -> str | None:
    pasta = estudo.pasta / "dicionario"
    pasta.mkdir(exist_ok=True)
    (pasta / "lexique_pt.txt").write_text("casa\n", encoding="utf-8")
    monkeypatch.setattr(Ambiente, "achar_dicionario", lambda _: pasta)
    return planos.achar_impedimento(
        estudo, rodada, planos.montar(estudo, rodada, comando, {}),
        Ambiente.__new__(Ambiente))


@pytest.mark.parametrize("codificacao", ["latin-1", "cp1252", "utf-16", "utf-8-sig"])
def test_list_saved_by_an_old_editor_is_read(
    estudo: Estudo, rodada: Rodada, codificacao: str,
) -> None:
    """A lista em Latin-1 vale igual, e a preparação recebe a cópia em UTF-8."""
    # Arrange
    _achar(rodada).write_bytes("não\ncoração\n".encode(codificacao))

    # Act
    lida = listas_da_rodada.descrever(rodada, "stopwords")
    copias = listas_da_rodada.montar_copias(rodada)
    listas_da_rodada.guardar_copias(copias)

    # Assert
    assert [i["palavra"] for i in lida["itens"]] == ["não", "coração"]
    assert lida["problemas"] == [] and not lida["ilegivel"]
    assert set(PreprocessConfig.load_stopwords(copias["stopwords"].caminho)) == {
        "não", "coração"}


def test_prepared_latin_1_list_has_no_pending_change(
    estudo: Estudo, rodada: Rodada,
) -> None:
    """O arquivo fica como a pessoa salvou, e nada consta como mudado."""
    _achar(rodada).write_bytes("não\n".encode("latin-1"))
    preparar(rodada, estudo)
    assert not listas_da_rodada.conferir_mudanca(rodada)
    assert _achar(rodada).read_bytes() == "não\n".encode("latin-1")


@pytest.mark.parametrize("conteudo", BINARIOS.values(), ids=BINARIOS)
@pytest.mark.parametrize("comando", ["prepare", "run_all"])
def test_unreadable_list_blocks_the_preparation(
    estudo: Estudo, rodada: Rodada, comando: str, conteudo: bytes,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RF-02 Sem ler a lista, preparar daria o resultado de uma lista vazia."""
    assert _impedir(estudo, rodada, comando, monkeypatch) is None
    _achar(rodada).write_bytes(conteudo)
    motivo = _impedir(estudo, rodada, comando, monkeypatch)
    assert motivo is not None and "a lista de palavras tiradas" in motivo
    assert "stopwords" not in motivo and "byte" not in motivo


@pytest.mark.parametrize("conteudo", BINARIOS.values(), ids=BINARIOS)
def test_unreadable_list_is_not_an_empty_list(
    rodada: Rodada, conteudo: bytes,
) -> None:
    """A tela sabe que não leu, sem caminho, byte ou palavra a devolver."""
    _achar(rodada).write_bytes(conteudo)
    lida = listas_da_rodada.descrever(rodada, "stopwords")
    assert lida["ilegivel"] and lida["tem_copia"]
    assert lida["pendentes"] == {"incluir": [], "retirar": []}
    [problema] = lida["problemas"]
    assert str(rodada.pasta) not in problema["mensagem"]
    assert "posição" not in problema["mensagem"]


def test_unreadable_list_is_never_overwritten(rodada: Rodada) -> None:
    """Gravar por cima perderia os itens que ninguém leu."""
    _achar(rodada).write_bytes(BINARIOS["binario"])
    with pytest.raises(Conflito, match="não pode ser lida"):
        listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": "casa"}])
    assert _achar(rodada).read_bytes() == BINARIOS["binario"]


def test_recuperar_brings_the_applied_list_and_keeps_the_bad_one(
    rodada: Rodada,
) -> None:
    """A última lista aplicada volta, e o arquivo ruim fica em ``copias``."""
    # Arrange
    _achar(rodada).write_bytes(BINARIOS["binario"])

    # Act
    listas_da_rodada.recuperar(rodada, "stopwords")

    # Assert
    lida = listas_da_rodada.descrever(rodada, "stopwords")
    assert [i["palavra"] for i in lida["itens"]] == ["não", "mesa"]
    assert not listas_da_rodada.conferir_mudanca(rodada)
    guardados = (_achar(rodada).parent / "copias").glob("stopwords-*.txt")
    assert BINARIOS["binario"] in [g.read_bytes() for g in guardados]


def test_recuperar_refuses_without_need_or_copy(rodada: Rodada) -> None:
    """Lista legível não é trocada, e sem cópia o motivo é dito."""
    with pytest.raises(Conflito, match="já pode ser lida"):
        listas_da_rodada.recuperar(rodada, "stopwords")
    _achar(rodada, "expressoes").write_bytes(BINARIOS["binario"])
    assert not listas_da_rodada.descrever(rodada, "expressoes")["tem_copia"]
    with pytest.raises(Conflito, match="Não há cópia"):
        listas_da_rodada.recuperar(rodada, "expressoes")


def test_unreadable_list_is_not_compared(estudo: Estudo, rodada: Rodada) -> None:
    """A comparação não trata a lista ilegível como vazia."""
    outra = rodadas.criar(estudo, "Dois", rodada.id)
    _achar(outra).write_bytes(BINARIOS["binario"])
    lado = comparacao.comparar([rodada, outra])["listas"]["stopwords"]
    assert not lado["comparavel"] and "Dois não pode ser lida" in lado["motivo"]


def test_list_tells_how_many_words_came_from_the_initial_one(tmp_path: Path) -> None:
    """A tela usa a conta para dizer de onde vieram as palavras já tiradas."""
    rodada = rodadas.criar(montar_estudo(tmp_path), "Um")
    lida = listas_da_rodada.descrever(rodada, "stopwords")
    assert 0 < lida["iniciais"] == lida["total"]
    listas_da_rodada.gravar(rodada, "stopwords", [
        *[{"palavra": i["palavra"]} for i in lida["itens"][1:]],
        {"palavra": "xilofone"}])
    outra = listas_da_rodada.descrever(rodada, "stopwords")
    assert outra["iniciais"] == outra["total"] - 1
    assert listas_da_rodada.descrever(rodada, "sinonimos")["iniciais"] == 0


def test_refused_change_does_not_ask_to_save() -> None:
    """A tela grava sozinha e não tem botão de salvar."""
    assert "salve" not in listas.MSG_LISTA.lower()
