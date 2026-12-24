"""Testes da situação das análises: pronta, desatualizada e com falha."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import analises, registros, rodadas
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from labiialex_pipeline.manifesto import hashes_do_corpus
from test_interface_apoio import (
    DATA_DA_CHD,
    gravar,
    gravar_chd,
    gravar_preparo,
    montar_estudo,
)

DEPOIS = "2026-12-24T12:00:00-03:00"


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Um estudo novo."""
    return montar_estudo(tmp_path)


@pytest.fixture
def rodada(estudo: Estudo) -> Rodada:
    """Rodada preparada, com a CHD pronta."""
    nova = rodadas.criar(estudo, "Um")
    gravar_preparo(nova.saida, estudo.corpus)
    gravar_chd(nova.saida)
    return nova


def _situacao(rodada: Rodada, analise: str, vivas: tuple[str, ...] = ()) -> Any:
    return analises.calcular_situacoes(rodada, vivas)[analise]


def _registrar(rodada: Rodada, identificador: str, comando: str, situacao: str,
               **resto: Any) -> None:
    registros.gravar(rodada.registros, {
        "id": identificador, "comando": comando, "situacao": situacao,
        "criada_em": DEPOIS, "inicio": DEPOIS, "fim": DEPOIS, "passos": [],
        "mensagem": "Parou.", **resto})


def test_situacao_ready_and_not_run(rodada: Rodada) -> None:
    """Com manifesto depois da preparação, pronta. Sem, não rodada."""
    assert _situacao(rodada, "chd").situacao == "pronta"
    assert _situacao(rodada, "chd").rodada_em == DATA_DA_CHD
    assert _situacao(rodada, "lda").situacao == "nao_rodada"


def test_situacao_outdated_after_new_preparation(
    rodada: Rodada, estudo: Estudo,
) -> None:
    """Preparar de novo deixa a CHD e o que depende dela desatualizados."""
    gravar(rodada.saida / "afc_spec" / "manifesto_afc_spec.json", {"data": DEPOIS})
    gravar_preparo(rodada.saida, estudo.corpus, data="2026-12-24T11:00:00-03:00")
    assert _situacao(rodada, "chd").situacao == "desatualizada"
    afc = _situacao(rodada, "afc_spec")
    assert afc.situacao == "desatualizada" and "CHD" in afc.motivo


def test_situacao_outdated_after_new_chd(rodada: Rodada) -> None:
    """AFC anterior à CHD atual fica desatualizada."""
    gravar(rodada.saida / "afc_spec" / "manifesto_afc_spec.json",
           {"data": DATA_DA_CHD})
    assert _situacao(rodada, "afc_spec").situacao == "pronta"
    gravar_chd(rodada.saida, data=DEPOIS)
    assert "mudou" in _situacao(rodada, "afc_spec").motivo


def test_situacao_report_uses_file_date(rodada: Rodada) -> None:
    """O relatório não tem manifesto e vale a data do arquivo."""
    relatorio = rodada.saida / "report.html"
    gravar(relatorio, "<html>")
    assert _situacao(rodada, "report").situacao == "pronta"
    os.utime(relatorio, (0, 0))
    assert _situacao(rodada, "report").situacao == "desatualizada"


def test_situacao_failed_task(rodada: Rodada) -> None:
    """A falha mais nova que o resultado aparece com a mensagem."""
    _registrar(rodada, "t1", "chd", "falhou")
    chd = _situacao(rodada, "chd")
    assert (chd.situacao, chd.motivo) == ("falhou", "Parou.")
    _registrar(rodada, "t2", "chd", "concluida")
    assert _situacao(rodada, "chd").situacao == "pronta"
    assert _situacao(rodada, "chd").ultima_falha is None


def test_situacao_failed_step_of_complete_run(rodada: Rodada) -> None:
    """Passo que falhou na análise completa marca a análise dele."""
    _registrar(rodada, "t1", "run_all", "falhou", passos=[
        {"analise": "chd", "situacao": "concluido"},
        {"analise": "lda", "situacao": "falhou"},
        {"analise": "labbe", "situacao": "nao_rodou"}])
    assert _situacao(rodada, "chd").situacao == "pronta"
    assert _situacao(rodada, "lda").situacao == "falhou"
    assert _situacao(rodada, "labbe").situacao == "nao_rodada"


def test_situacao_interrupted_task_counts_as_failure(rodada: Rodada) -> None:
    """Registro aberto sem tarefa viva é de uma sessão que caiu."""
    _registrar(rodada, "t1", "lda", "rodando", fim=None)
    assert _situacao(rodada, "lda", ("t1",)).situacao == "nao_rodada"
    lda = _situacao(rodada, "lda")
    assert lda.situacao == "falhou" and "fechada" in lda.motivo


def test_situacao_kwic_keeps_ready_after_failed_search(rodada: Rodada) -> None:
    """Uma busca que falhou não apaga as buscas prontas."""
    gravar(rodada.saida / "kwic" / "manifesto_kwic_dor_lemma.json",
           {"data": DATA_DA_CHD, "parametros": {"query": "dor"}})
    _registrar(rodada, "t1", "kwic", "falhou")
    kwic = _situacao(rodada, "kwic")
    assert kwic.situacao == "pronta" and kwic.ultima_falha["tarefa"] == "t1"
    assert kwic.manifestos[0]["variante"] == "dor_lemma"


def test_situacao_run_all_with_failed_step_in_manifest(rodada: Rodada) -> None:
    """O manifesto do terminal com etapa falha também conta."""
    gravar(rodada.saida / "manifesto.json", {"data": DEPOIS, "etapas": [
        {"etapa": "chd", "ok": True}, {"etapa": "emocoes", "ok": False}]})
    completa = _situacao(rodada, "run_all")
    assert completa.situacao == "falhou" and "emocoes" in completa.motivo


def test_corpus_mudou(rodada: Rodada, estudo: Estudo) -> None:
    """Documento alterado depois da preparação é notado."""
    import json
    caminho = rodada.saida / "prepared.json"
    info = json.loads(caminho.read_text(encoding="utf-8"))
    info["corpus_sha256"] = hashes_do_corpus(estudo.corpus)
    gravar(caminho, info)
    assert not analises.conferir_corpus_mudou(rodada)
    (estudo.corpus / "A1.txt").write_text("outra", encoding="utf-8")
    assert analises.conferir_corpus_mudou(rodada)
