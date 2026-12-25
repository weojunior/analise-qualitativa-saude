# Requisitos: RF-03, RN-51
"""Testes do que se sabe de uma tarefa depois que a interface caiu."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import analises, registros, rodadas
from aqs_interface.rodadas import Rodada
from test_interface_apoio import gravar, montar_estudo, preparar

INICIO = "2026-12-24T21:27:00-03:00"
ULTIMA = datetime.fromisoformat("2026-12-24T21:29:30-03:00")
PASSOS = [("checagem do ambiente", None), ("preparacao", "prepare"), ("chd", "chd"),
          ("similitude", "simi"), ("relatorio", "report")]
LOG = """=== checagem do ambiente: pulada (--sem-checagem) ===

=== preparacao ===
  [ok] log: preparacao.log

=== chd ===
"""


@pytest.fixture
def rodada(tmp_path: Path) -> Rodada:
    """Rodada com a análise completa interrompida na CHD."""
    estudo = montar_estudo(tmp_path)
    nova = rodadas.criar(estudo, "Um")
    preparar(nova, estudo)
    registros.gravar(nova.registros, _montar_registro())
    log = nova.registros / "t1.log"
    gravar(log, LOG)
    os.utime(log, (ULTIMA.timestamp(), ULTIMA.timestamp()))
    return nova


def _montar_registro(**mudancas: Any) -> dict[str, Any]:
    passos = [{"nome": nome, "analise": analise, "titulo": nome, "inicio": None,
               "situacao": "pendente"} for nome, analise in PASSOS]
    return {"id": "t1", "comando": "run_all", "situacao": "rodando", "ordem": 1,
            "criada_em": INICIO, "inicio": INICIO, "fim": None, "passos": passos,
            **mudancas}


def _ler_situacoes(registro: dict[str, Any]) -> list[str]:
    return [p["situacao"] for p in registro["passos"]]


def test_interrupted_task_tells_what_really_finished(rodada: Rodada) -> None:
    """Os passos saem da saída copiada, e nenhum fica "na fila"."""
    lido = registros.listar(rodada.registros)[0]
    assert _ler_situacoes(lido) == [
        "concluido", "concluido", "cancelado", "nao_rodou", "nao_rodou"]
    assert datetime.fromisoformat(lido["fim"]) == ULTIMA
    assert lido["situacao"] == "falhou"
    assert lido["mensagem"].endswith(registros.MSG_O_QUE_VALE)


@pytest.mark.parametrize(("data", "esperado"), [
    ("2026-12-24T21:30:00-03:00", "concluido"),
    ("2026-12-24T21:00:00-03:00", "cancelado")])
def test_step_that_finished_alone_counts(
    rodada: Rodada, data: str, esperado: str,
) -> None:
    """O manifesto novo prova que o passo em curso terminou sem a interface."""
    gravar(rodada.saida / "chd" / "manifesto_chd.json", {"data": data})
    assert _ler_situacoes(registros.listar(rodada.registros)[0])[2] == esperado


def test_step_in_course_makes_the_analysis_unfinished(rodada: Rodada) -> None:
    """Classes consta como parada, e não como nunca rodada."""
    falha = analises.calcular_situacoes(rodada)["chd"].ultima_falha
    assert falha is not None and falha["tarefa"] == "t1"
    assert analises.calcular_situacoes(rodada)["simi"].ultima_falha is None


def test_closing_the_leftover_task_tells_the_same(rodada: Rodada) -> None:
    """Encerrar a tarefa de outra sessão guarda os passos e a mesma frase."""
    registros.encerrar_orfa(rodada.registros, _montar_registro())
    lido = registros.listar(rodada.registros)[0]
    assert _ler_situacoes(lido) == [
        "concluido", "concluido", "cancelado", "nao_rodou", "nao_rodou"]
    assert lido["mensagem"].endswith(registros.MSG_O_QUE_VALE)


def test_task_without_output_ends_where_it_began(rodada: Rodada) -> None:
    """Sem a saída copiada, a hora do fim é a do começo."""
    (rodada.registros / "t1.log").unlink()
    lido = registros.listar(rodada.registros)[0]
    assert lido["fim"] == INICIO
    assert set(_ler_situacoes(lido)) == {"nao_rodou"}


def test_the_page_uses_the_same_sentence() -> None:
    """A confirmação, a tela e o servidor dizem a mesma coisa."""
    pagina = Path(registros.__file__).parent / "estatico" / "js" / "frases.js"
    assert f'"{registros.MSG_O_QUE_VALE}"' in pagina.read_text(encoding="utf-8")
