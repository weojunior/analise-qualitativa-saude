# Requisitos: RF-03
"""Testes da volta do resultado anterior quando a tarefa não termina."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import (
    analises,
    busca,
    catalogo,
    execucao,
    guarda,
    planos,
    registros,
)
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
    """RF-03 A CHD que falha ou é cancelada deixa a anterior igual, com as datas."""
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


def _plantar(rodada: Rodada, inventario: Any, **copias: str) -> Path:
    """Deixa uma guarda feita à mão, como a de um estudo adulterado."""
    pasta = rodada.pasta / guarda.PASTA_GUARDADA / "t9"
    (pasta / guarda.PASTA_DOS_ARQUIVOS).mkdir(parents=True)
    for nome, texto in copias.items():
        gravar(pasta / guarda.PASTA_DOS_ARQUIVOS / nome, texto)
    gravar(pasta / guarda.INVENTARIO, inventario)
    return pasta


@pytest.mark.parametrize("inventario", [
    {"pasta": "{fora}", "arquivos": {}}, {"pasta": "../../../../fora", "arquivos": {}},
    {"pasta": "chd/../../../../../fora", "arquivos": {}},
    {"pasta": "chd", "arquivos": {"../../../../../fora/novo": [1, 1]}},
    {"pasta": "chd", "arquivos": {"{fora}/novo": [1, 1]}},
    {"pasta": "chd", "arquivos": {"atalho/novo": [1, 1]}},
    {"pasta": "simi", "arquivos": {}}, {"pasta": "logs", "arquivos": {}},
    {"pasta": "chd", "arquivos": {}, "so": ["../dtm.csv"]},
    {"pasta": "chd", "arquivos": {}, "so": 5},
    {"pasta": ".", "arquivos": {"chd/novo": [1, 1]}},
    {"pasta": "chd", "arquivos": {}}, {"pasta": "chd", "arquivos": {"novo": 1}},
    {}, [], "", {"pasta": 5, "arquivos": []}, {"pasta": "chd"}, {"pasta": ["chd"]},
])
def test_forged_inventory_touches_nothing(
    rodada: Rodada, tmp_path: Path, inventario: Any,
) -> None:
    """Inventário que sai da saída, ou torto, não apaga, não move e não grava."""
    # Arrange
    gravar_chd(rodada.saida)
    fora = tmp_path / "fora"
    gravar(fora / "manuscrito.docx", "meu")
    (rodada.saida / "chd" / "atalho").symlink_to(fora)
    (rodada.saida / "simi").symlink_to(fora)
    texto = json.dumps(inventario) if inventario != "" else ""
    pasta = _plantar(rodada, texto.replace("{fora}", str(fora)), novo="plantado")
    antes = _fotografar(rodada.saida), _fotografar(fora)

    # Act
    guarda.recuperar(rodada, list)
    guarda.recuperar(rodada, list)

    # Assert
    assert (_fotografar(rodada.saida), _fotografar(fora)) == antes
    assert not pasta.exists()
    aviso = guarda.descrever_dano(rodada)
    assert aviso is not None and "t9.danificada" in aviso


@pytest.mark.parametrize("nome", ["t9", "t9.metade", ""])
def test_guard_folder_that_is_a_link_is_not_followed(
    rodada: Rodada, tmp_path: Path, nome: str,
) -> None:
    """A guarda trocada por um atalho não é lida nem apagada."""
    gravar(tmp_path / "fora" / "x.metade" / "manuscrito.docx", "meu")
    atalho = rodada.pasta / guarda.PASTA_GUARDADA / nome
    atalho.parent.mkdir(exist_ok=True)
    atalho.symlink_to(tmp_path / "fora")
    guarda.recuperar(rodada, list)
    assert (tmp_path / "fora" / "x.metade" / "manuscrito.docx").read_text() == "meu"
    assert guarda.descrever_dano(rodada) is not None


def test_round_without_damage_has_no_notice(rodada: Rodada) -> None:
    """Sem guarda recusada, não há recado."""
    assert guarda.descrever_dano(rodada) is None


def test_analysis_folder_that_is_a_link_is_refused(
    executor: Executor, estudo: Estudo, rodada: Rodada, tmp_path: Path,
) -> None:
    """Pasta de análise que aponta para fora não roda, e a frase diz por quê."""
    gravar(tmp_path / "fora" / "manuscrito.docx", "meu")
    (rodada.saida / "chd").symlink_to(tmp_path / "fora")
    feita = _terminar(executor, executor.enfileirar(estudo, rodada, "chd", {}))
    assert feita["situacao"] == "falhou" and "atalho" in feita["mensagem"]
    assert [p.name for p in (tmp_path / "fora").iterdir()] == ["manuscrito.docx"]


def test_record_with_another_id_is_ignored(rodada: Rodada) -> None:
    """O id lido do registro não vira nome de outro arquivo."""
    gravar(rodada.registros / "t9.json", {
        "id": "../../rodada", "comando": "chd", "situacao": "rodando", "passos": []})
    antes = (rodada.pasta / "rodada.json").read_bytes()
    registros.marcar_devolvida(rodada.registros, "t9")
    assert registros.listar(rodada.registros) == []
    assert (rodada.pasta / "rodada.json").read_bytes() == antes


def test_cancelled_kwic_keeps_the_search_made_meanwhile(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Cancelar um termo não apaga nem troca o CSV de outro termo."""
    buscador = busca.Buscador(executor.ambiente)
    buscador.buscar(rodada, "antiga")
    tarefa = executor.enfileirar(estudo, rodada, "kwic", {"query": "lenta"})
    _esperar(lambda: "gravou" in executor.descrever_tarefa(tarefa["id"])["linhas"])
    for termo in ("dor", "antiga"):
        buscador.buscar(rodada, termo)
    antes = _fotografar(rodada.saida)
    executor.cancelar(tarefa["id"])
    assert _terminar(executor, tarefa)["devolvida"] is True
    antes.pop("kwic/kwic_lenta_lemma.csv")
    antes.pop("kwic/manifesto_kwic_lenta_lemma.json")
    assert _fotografar(rodada.saida) == antes


def test_class_test_folder_that_is_a_link_is_refused(
    executor: Executor, estudo: Estudo, rodada: Rodada, tmp_path: Path,
) -> None:
    """O teste de classes não apaga pasta fora da rodada."""
    gravar(tmp_path / "fora" / "k3" / "manuscrito.docx", "meu")
    (rodada.pasta / "teste_classes").symlink_to(tmp_path / "fora")
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "testar_classes", {"de": 3, "ate": 3}))
    assert feita["situacao"] == "falhou" and "atalho" in feita["mensagem"]
    assert (tmp_path / "fora" / "k3" / "manuscrito.docx").read_text() == "meu"


@pytest.mark.parametrize("modo", ["lemma", "exact", "regex"])
def test_search_files_include_the_figure(modo: str) -> None:
    """RF-06 A busca que troca de lugar leva a figura junto do CSV."""
    csv, figura, manifesto = planos.listar_do_termo("dor", modo)
    assert Path(csv).with_suffix(".png") == Path(figura)
    assert manifesto.startswith("manifesto_kwic_")
