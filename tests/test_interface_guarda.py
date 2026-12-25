"""Testes da volta do resultado anterior quando a tarefa não termina."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import analises, catalogo, execucao, guarda, registros
from aqs_interface.estudos import Estudo
from aqs_interface.execucao import Executor
from aqs_interface.rodadas import Rodada
from test_interface_apoio import gravar, gravar_chd
from test_interface_execucao import (  # noqa: F401 - fixtures do mesmo executor
    _esperar,
    _terminar,
    ambiente,
    clone,
    estudo,
    executor,
    rodada,
)

UM_DIA_EM_NS = 86_400_000_000_000


def _fotografar(pasta: Path) -> dict[str, tuple[bytes, int]]:
    """Conteúdo e data de cada arquivo da pasta."""
    return {p.relative_to(pasta).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in pasta.rglob("*") if p.is_file()}


def _envelhecer(pasta: Path) -> None:
    """Põe data de ontem nos arquivos, para a volta das datas aparecer."""
    for caminho in pasta.rglob("*"):
        ontem = caminho.stat().st_mtime_ns - UM_DIA_EM_NS
        os.utime(caminho, ns=(ontem, ontem))


def _parar(executor: Executor, tarefa: dict[str, Any]) -> dict[str, Any]:
    """Cancela a tarefa depois que ela estragou os arquivos."""
    _esperar(lambda: "estragado" in executor.descrever_tarefa(tarefa["id"])["linhas"])
    executor.cancelar(tarefa["id"])
    return _terminar(executor, tarefa)


@pytest.mark.parametrize("classes, cancelada", [(10, False), (11, True)])
def test_analysis_that_stops_gives_back_the_result(
    executor: Executor, estudo: Estudo, rodada: Rodada, classes: int, cancelada: bool,
) -> None:
    """A CHD que falha ou é cancelada deixa a anterior igual, com as datas."""
    _terminar(executor, executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4}))
    _envelhecer(rodada.saida / "chd")
    antes = _fotografar(rodada.saida)
    tarefa = executor.enfileirar(estudo, rodada, "chd", {"n_classes": classes})
    feita = _parar(executor, tarefa) if cancelada else _terminar(executor, tarefa)
    assert feita["situacao"] == ("cancelada" if cancelada else "falhou")
    assert _fotografar(rodada.saida) == antes
    chd = analises.calcular_situacoes(rodada)["chd"]
    assert chd.situacao == "pronta"
    assert chd.ultima_falha["cancelada"] is cancelada
    parcial = rodada.registros / f"{tarefa['id']}{guarda.SUFIXO_PARCIAL}"
    assert set(_fotografar(parcial)) == {"chd/comparison.json"}
    assert not any((rodada.pasta / guarda.PASTA_GUARDADA).iterdir())


def test_first_run_that_stops_goes_back_to_not_run(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Sem resultado antes, a análise volta a não rodada."""
    _parar(executor, executor.enfileirar(estudo, rodada, "chd", {"n_classes": 11}))
    chd = analises.calcular_situacoes(rodada)["chd"]
    assert (chd.situacao, chd.ultima_falha["cancelada"]) == ("nao_rodada", True)
    assert not (rodada.saida / "chd").exists()


@pytest.mark.parametrize("comando, minimo, cancelada", [
    ("prepare", 9, False), ("prepare", 8, True), ("run_all", 8, True),
])
def test_preparation_that_stops_gives_back_the_files(
    executor: Executor, estudo: Estudo, rodada: Rodada, comando: str, minimo: int,
    cancelada: bool,
) -> None:
    """A preparação interrompida, sozinha ou na completa, volta inteira."""
    _envelhecer(rodada.saida)
    antes = _fotografar(rodada.saida)
    tarefa = executor.enfileirar(estudo, rodada, comando, {"min_freq": minimo})
    _parar(executor, tarefa) if cancelada else _terminar(executor, tarefa)
    assert _fotografar(rodada.saida) == antes
    situacoes = analises.calcular_situacoes(rodada)
    assert situacoes["prepare"].situacao == "pronta"
    assert not (rodada.pasta / "preparacao_anterior.json").exists()
    assert _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {}))["situacao"] == "concluida"


def test_complete_run_keeps_what_finished(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Depois da preparação pronta não há volta, e a etapa parada aparece."""
    _parar(executor, executor.enfileirar(estudo, rodada, "run_all", {"n_classes": 11}))
    situacoes = analises.calcular_situacoes(rodada)
    assert situacoes["prepare"].situacao == "pronta"
    chd = situacoes["chd"]
    assert (chd.situacao, chd.incompleta) == ("falhou", True)
    assert chd.motivo.startswith(analises.MSG_NAO_TERMINOU)
    assert (rodada.saida / "chd" / "comparison.json").read_text() == "pela metade"


def _abandonar(rodada: Rodada, processo: dict[str, Any] | None = None) -> None:
    """Deixa a pasta como fica se o computador desliga no meio da CHD."""
    comando = catalogo.obter_comando("chd")
    guarda.guardar(rodada, "t1", comando)
    (rodada.saida / "chd" / "manifesto_chd.json").unlink()
    gravar(rodada.registros / "t1.json", {
        "id": "t1", "comando": "chd", "titulo": "CHD", "opcoes": {}, "ordem": 1,
        "situacao": "rodando", "codigo": None, "mensagem": None, "avisos": [],
        "criada": execucao.agora_iso(), "inicio": execucao.agora_iso(), "fim": None,
        "comando_terminal": "", "arquivos": [], "processo": processo, "passos": [
            {"nome": "chd", "titulo": "CHD", "analise": "chd",
             "situacao": "rodando", "inicio": None}]})


def test_recuperar_after_a_power_cut(rodada: Rodada) -> None:
    """A abertura seguinte devolve o resultado e fecha o registro."""
    gravar_chd(rodada.saida)
    antes = _fotografar(rodada.saida)
    _abandonar(rodada)
    guarda.recuperar(rodada, lambda: ["t1"])
    assert _fotografar(rodada.saida) != antes, "a tarefa viva não é abandonada"
    guarda.recuperar(rodada, list)
    assert _fotografar(rodada.saida) == antes
    assert registros.listar(rodada.registros)[0]["situacao"] == "falhou"
    chd = analises.calcular_situacoes(rodada)["chd"]
    assert chd.situacao == "pronta" and "fechada" in chd.ultima_falha["mensagem"]


def test_recuperar_waits_for_the_process_of_another_session(
    rodada: Rodada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Enquanto o processo de outra sessão roda, nada volta."""
    gravar_chd(rodada.saida)
    _abandonar(rodada, {"pid": 1})
    monkeypatch.setattr(registros.processos, "conferir_vivo", lambda ficha: True)
    durante = _fotografar(rodada.saida)
    guarda.recuperar(rodada, list)
    assert _fotografar(rodada.saida) == durante


def test_recuperar_drops_an_unfinished_copy(rodada: Rodada) -> None:
    """Cópia feita pela metade não volta por cima do resultado bom."""
    gravar_chd(rodada.saida)
    antes = _fotografar(rodada.saida)
    metade = rodada.pasta / guarda.PASTA_GUARDADA / f"t1{guarda.SUFIXO_PELA_METADE}"
    gravar(metade / guarda.PASTA_DOS_ARQUIVOS / "comparison.json", "x")
    guarda.recuperar(rodada, list)
    assert _fotografar(rodada.saida) == antes and not metade.exists()


def test_devolver_can_be_repeated(rodada: Rodada) -> None:
    """Volta interrompida no meio termina na segunda vez."""
    gravar_chd(rodada.saida)
    antes = _fotografar(rodada.saida)
    guardada = guarda.guardar(rodada, "t1", catalogo.obter_comando("chd"))
    copia = guardada.pasta / guarda.PASTA_DOS_ARQUIVOS / "comparison.json"
    copia.replace(rodada.saida / "chd" / "comparison.json")
    (rodada.saida / "chd" / "chd_classes.csv").unlink()
    guardada.devolver()
    assert _fotografar(rodada.saida) == antes
