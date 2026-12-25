# Requisitos: RF-01
"""Testes do ambiente: diagnóstico, pastas, variáveis e diálogos."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import ambiente, sistema
from aqs_interface.ambiente import Ambiente
from aqs_interface.configuracao import Configuracao
from aqs_interface.erros import Conflito, DadosInvalidos, ErroInterface


@pytest.fixture
def pastas(tmp_path: Path) -> tuple[Path, Path]:
    """Pastas com os dois arquivos procurados, de mentira."""
    dicionarios = tmp_path / "base" / "ira" / "dictionaries"
    rscripts = tmp_path / "base" / "ira" / "Rscripts"
    for pasta, nome in ((dicionarios, "lexique_pt.txt"), (rscripts, "CHD.R")):
        pasta.mkdir(parents=True)
        (pasta / nome).write_text("x", encoding="utf-8")
    return dicionarios, rscripts


@pytest.fixture
def sem_variaveis(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tira as variáveis do IRaMuTeQ da sessão."""
    for nome in ("LABIIALEX_DICT", "LABIIALEX_RSCRIPTS"):
        monkeypatch.delenv(nome, raising=False)


def test_verificar_returns_every_item(tmp_path: Path) -> None:
    """O diagnóstico traz também os itens OK e fica guardado no resumo."""
    atual = Ambiente(Configuracao(tmp_path / "c.json"))
    assert atual.resumir() == {"situacao": "verificando", "totais": None}
    resposta = atual.verificar()
    assert len(resposta["itens"]) == sum(resposta["totais"].values())
    assert atual.resumir()["totais"] == resposta["totais"]
    assert resposta["situacao"] in {"ok", "aviso", "falha"}


def test_gravar_pastas_changes_the_environment(
    tmp_path: Path, pastas: tuple[Path, Path], sem_variaveis: None,
) -> None:
    """As pastas gravadas valem para as tarefas e para o diagnóstico."""
    configuracao = Configuracao(tmp_path / "c.json")
    atual = Ambiente(configuracao)
    assert "LABIIALEX_DICT" not in atual.montar_variaveis()
    atual.gravar_pastas(str(pastas[0]), str(pastas[1]))
    assert atual.montar_variaveis()["LABIIALEX_DICT"] == str(pastas[0])
    caminhos = atual.verificar()["caminhos"]
    assert caminhos["dicionarios"] == {
        "caminho": str(pastas[0]), "origem": "configuração", "ok": True}
    assert Configuracao(tmp_path / "c.json").rscripts == str(pastas[1])


def test_gravar_pastas_refuses_folder_without_the_file(
    tmp_path: Path, pastas: tuple[Path, Path],
) -> None:
    """Pasta trocada é recusada e nada é gravado."""
    atual = Ambiente(Configuracao(tmp_path / "c.json"))
    with pytest.raises(DadosInvalidos) as erro:
        atual.gravar_pastas(str(pastas[1]), None)
    assert "lexique_pt.txt" in erro.value.problemas[0]["mensagem"]
    assert atual.configuracao.dicionarios is None


def test_montar_variaveis_for_finder_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem língua nem pastas de programas na sessão, elas entram."""
    for nome in ("LC_ALL", "LC_CTYPE", "LANG"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("PATH", "/usr/bin")
    variaveis = Ambiente(Configuracao(tmp_path / "c.json")).montar_variaveis()
    assert variaveis["LANG"] == "pt_BR.UTF-8"
    assert variaveis["PATH"] == "/usr/bin:/usr/local/bin:/opt/homebrew/bin"
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    variaveis = Ambiente(Configuracao(tmp_path / "c.json")).montar_variaveis()
    assert variaveis["LANG"] == "en_US.UTF-8"


def test_montar_variaveis_says_the_python_that_draws(tmp_path: Path) -> None:
    """RF-06 O ambiente dos embeddings desenha com o Python da interface."""
    variaveis = Ambiente(Configuracao(tmp_path / "c.json")).montar_variaveis()
    assert variaveis["LABIIALEX_PYTHON"] == sys.executable


def test_procurar_pastas_finds_and_limits(
    tmp_path: Path, pastas: tuple[Path, Path],
) -> None:
    """Acha as duas pastas, ignora as ocultas e para no sexto nível."""
    for relativo in (".oculta", "tests/fixtures", "1/2/3/4/5/6/7"):
        funda = tmp_path / "base" / relativo
        funda.mkdir(parents=True)
        (funda / "CHD.R").write_text("x", encoding="utf-8")
    assert ambiente.procurar_pastas([tmp_path / "base"]) == {
        "dicionarios": [str(pastas[0])], "rscripts": [str(pastas[1])],
        "completa": True, "rscripts_ao_lado": None}
    assert not ambiente.procurar_pastas([tmp_path / "base"], tempo=-1)["completa"]


def test_procurar_pastas_puts_the_neighbour_first(
    tmp_path: Path, pastas: tuple[Path, Path],
) -> None:
    """Os Rscripts da mesma instalação do dicionário vêm primeiro."""
    outra = tmp_path / "base" / "a_copia" / "Rscripts"
    outra.mkdir(parents=True)
    (outra / "CHD.R").write_text("x", encoding="utf-8")
    base = [tmp_path / "base"]
    assert ambiente.procurar_pastas(base)["rscripts"][0] == str(outra)
    achadas = ambiente.procurar_pastas(base, dicionario=pastas[0])
    assert achadas["rscripts"] == [str(pastas[1]), str(outra)]
    assert achadas["rscripts_ao_lado"] == str(pastas[1])
    # fora das pastas procuradas também vale
    longe = ambiente.procurar_pastas([tmp_path / "nada"], dicionario=pastas[0])
    assert longe["rscripts"] == [str(pastas[1])]
    # dicionário que não está mais lá não indica nada
    (pastas[0] / "lexique_pt.txt").unlink()
    assert ambiente.procurar_pastas(
        base, dicionario=pastas[0])["rscripts_ao_lado"] is None


def test_ler_versao_reads_the_citation_file() -> None:
    """A versão vem do ``CITATION.cff``."""
    assert ambiente.ler_versao()["versao"][0].isdigit()


def _responder(monkeypatch: pytest.MonkeyPatch, codigo: int, saida: str,
               erro: str = "") -> list[list[str]]:
    chamadas: list[list[str]] = []

    def rodar(argumentos: list[str], **_: Any) -> subprocess.CompletedProcess[str]:
        chamadas.append(argumentos)
        return subprocess.CompletedProcess(argumentos, codigo, saida, erro)

    monkeypatch.setattr(subprocess, "run", rodar)
    return chamadas


def test_escolher_returns_path_and_keeps_title_out_of_the_script(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O título é argumento, então aspas nele não viram comando."""
    chamadas = _responder(monkeypatch, 0, "/Users/x/Meu estudo/\n")
    assert sistema.escolher('"; do shell script "ls') == "/Users/x/Meu estudo"
    assert chamadas[0][-1] == '"; do shell script "ls'
    assert not any("shell script" in parte for parte in chamadas[0][:-1])


def test_escolher_cancelled_and_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cancelar devolve None, e falha do diálogo vira erro com saída."""
    _responder(monkeypatch, 1, "", "User canceled. (-128)")
    assert sistema.escolher() is None
    _responder(monkeypatch, 1, "", "outro erro")
    with pytest.raises(ErroInterface, match="Escreva o caminho"):
        sistema.escolher()


def test_escolher_refuses_second_dialog(monkeypatch: pytest.MonkeyPatch) -> None:
    """Só um diálogo por vez."""
    _responder(monkeypatch, 0, "/x\n")
    with sistema._DIALOGO, pytest.raises(Conflito):
        sistema.escolher()


def test_revelar_failure_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    """Finder que não responde vira erro da interface."""
    def falhar(*_: Any, **__: Any) -> None:
        raise subprocess.CalledProcessError(1, "open")

    monkeypatch.setattr(subprocess, "run", falhar)
    with pytest.raises(ErroInterface):
        sistema.revelar(Path("/x"))
