# Requisitos: RF-01
"""Testes da escrita em disco e da configuração da interface local."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from aqs_interface import arquivos, configuracao
from aqs_interface.erros import DadosInvalidos, NaoEncontrado


def test_gravar_atomico_replaces_content_and_leaves_no_temporary(
    tmp_path: Path,
) -> None:
    """A escrita troca o arquivo inteiro e não deixa temporário na pasta."""
    # Arrange
    destino = tmp_path / "lista.txt"
    destino.write_text("antes", encoding="utf-8")

    # Act
    arquivos.gravar_atomico(destino, "depois\n")

    # Assert
    assert destino.read_text(encoding="utf-8") == "depois\n"
    assert [p.name for p in tmp_path.iterdir()] == ["lista.txt"]


def test_gravar_atomico_keeps_old_file_when_replace_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Se a troca falha, o arquivo antigo fica inteiro e o temporário sai."""
    # Arrange
    destino = tmp_path / "lista.txt"
    destino.write_text("antes", encoding="utf-8")

    def falhar(*_: object) -> None:
        raise OSError("disco cheio")

    monkeypatch.setattr(os, "replace", falhar)

    # Act
    with pytest.raises(OSError):
        arquivos.gravar_atomico(destino, "depois")

    # Assert
    assert destino.read_text(encoding="utf-8") == "antes"
    assert [p.name for p in tmp_path.iterdir()] == ["lista.txt"]


def test_copiar_para_seguranca_keeps_every_version(tmp_path: Path) -> None:
    """Cada cópia tem nome próprio, mesmo no mesmo segundo."""
    # Arrange
    origem = tmp_path / "stopwords.txt"
    copias = tmp_path / "copias"

    # Act
    for texto in ("um", "dois"):
        origem.write_text(texto, encoding="utf-8")
        arquivos.copiar_para_seguranca(origem, copias)

    # Assert
    textos = sorted(p.read_text(encoding="utf-8") for p in copias.iterdir())
    assert textos == ["dois", "um"]


def test_copiar_para_seguranca_without_file_does_nothing(tmp_path: Path) -> None:
    """Sem arquivo anterior, não há o que copiar."""
    assert arquivos.copiar_para_seguranca(tmp_path / "x", tmp_path / "c") is None
    assert not (tmp_path / "c").exists()


@pytest.mark.parametrize("relativo", [
    "../segredo.txt", "/etc/passwd", "a/../../segredo.txt", "", ".", "nulo\0.txt",
])
def test_resolver_arquivo_refuses_path_outside_folder(
    tmp_path: Path, relativo: str,
) -> None:
    """Caminho que sai da pasta é tratado como arquivo inexistente."""
    # Arrange
    base = tmp_path / "saida"
    base.mkdir()
    (tmp_path / "segredo.txt").write_text("x", encoding="utf-8")

    # Act e Assert
    with pytest.raises(NaoEncontrado):
        arquivos.resolver_arquivo(base, relativo)


def test_resolver_arquivo_refuses_symlink_that_leaves_folder(tmp_path: Path) -> None:
    """Atalho simbólico só vale quando aponta para dentro da pasta."""
    # Arrange
    base = tmp_path / "saida"
    base.mkdir()
    (tmp_path / "segredo.txt").write_text("x", encoding="utf-8")
    (base / "dentro.txt").write_text("y", encoding="utf-8")
    (base / "fora").symlink_to(tmp_path / "segredo.txt")
    (base / "atalho").symlink_to(base / "dentro.txt")

    # Act e Assert
    with pytest.raises(NaoEncontrado):
        arquivos.resolver_arquivo(base, "fora")
    assert arquivos.resolver_arquivo(base, "atalho").name == "dentro.txt"


def test_configuracao_saves_folders_and_recent_studies(tmp_path: Path) -> None:
    """A configuração volta igual depois de gravada, sem perder outras chaves."""
    # Arrange
    caminho = tmp_path / "conf" / "interface.json"
    caminho.parent.mkdir()
    caminho.write_text('{"python": "/x/python"}', encoding="utf-8")
    config = configuracao.Configuracao(caminho)

    # Act
    config.gravar_pastas("/dic", None)
    config.registrar_recente(tmp_path / "a")
    config.registrar_recente(tmp_path / "b")
    config.registrar_recente(tmp_path / "a")

    # Assert
    lida = configuracao.Configuracao(caminho)
    assert lida.dicionarios == "/dic"
    assert lida.rscripts is None
    assert lida.recentes == [str(tmp_path / "a"), str(tmp_path / "b")]
    assert json.loads(caminho.read_text(encoding="utf-8"))["python"] == "/x/python"


def test_configuracao_unreadable_is_set_aside(tmp_path: Path) -> None:
    """Arquivo estragado vira cópia e a interface abre com a configuração vazia."""
    # Arrange
    caminho = tmp_path / "interface.json"
    caminho.write_text("{quebrado", encoding="utf-8")

    # Act
    config = configuracao.Configuracao(caminho)

    # Assert
    assert config.recentes == []
    copias = list((tmp_path / "copias").iterdir())
    assert copias[0].read_text(encoding="utf-8") == "{quebrado"


def test_configuracao_path_comes_from_environment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O AQS_CONFIG troca o caminho do arquivo."""
    monkeypatch.setenv("AQS_CONFIG", str(tmp_path / "x.json"))
    assert configuracao.caminho_padrao() == tmp_path / "x.json"


def test_dados_invalidos_carries_line_problems() -> None:
    """O erro de validação leva a lista de problemas para a resposta."""
    erro = DadosInvalidos("Corrija a lista.", [{"linha": 2, "mensagem": "vazia"}])
    assert erro.para_json() == {
        "erro": "Corrija a lista.", "motivo": None,
        "problemas": [{"linha": 2, "mensagem": "vazia"}],
    }
    assert erro.status == 422
