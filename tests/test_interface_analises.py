# Requisitos: RN-51, RNF-06
"""Testes da situação das análises: pronta, desatualizada e com falha."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import (
    analises,
    comparacao,
    planos,
    registros,
    resultados,
    rodadas,
)
from aqs_interface.ambiente import Ambiente
from aqs_interface.configuracao import Configuracao
from aqs_interface.erros import Conflito
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from labiialex_pipeline.manifesto import hashes_do_corpus
from labiialex_pipeline.situacao_etapas import situar_etapas
from test_interface_apoio import (
    DATA_DA_CHD,
    gravar,
    gravar_chd,
    gravar_preparo,
    montar_estudo,
    preparar,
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
    assert chd.situacao == "falhou" and "Parou." in chd.motivo
    assert chd.incompleta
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


def test_incomplete_classes_are_not_a_result(rodada: Rodada, estudo: Estudo) -> None:
    """CHD pela metade não dá classes nem serve ao relatório e à comparação."""
    preparar(rodada, estudo)
    (rodada.saida / "chd" / "manifesto_chd.json").unlink()
    assert _situacao(rodada, "chd").incompleta
    ficha = resultados.montar(rodada, "chd")
    assert (ficha["classes"], ficha["incompleta"]) == ([], True)
    assert ficha["rand"] is None and ficha["danificado"] is None
    for comando, opcoes in (("report", {}), ("keyness", {"classe": 1})):
        plano = planos.montar(estudo, rodada, comando, opcoes)
        motivo = planos.achar_impedimento(
            estudo, rodada, plano, Ambiente(Configuracao(estudo.pasta / "c.json")))
        assert "não terminou" in motivo, comando
    outra = rodadas.criar(estudo, "Outra")
    with pytest.raises(Conflito, match="não terminou"):
        comparacao.comparar([rodada, outra])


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
    assert analises.conferir_corpus(rodada) == (False, None)
    (estudo.corpus / "A1.txt").write_text("outra", encoding="utf-8")
    assert analises.conferir_corpus(rodada) == (True, None)


# ------------------------------------------- a mesma resposta do relatório

ANTES = "2026-12-24T09:00:00-03:00"
#: Manifesto, comando do catálogo e data. A do preparo é 10:00, a da CHD 10:01.
ETAPAS = (
    ("afc_spec/manifesto_afc_spec.json", "afc_spec"),
    ("lda/manifesto_lda.json", "lda"),
    ("extras/manifesto_extras_mapa_topicos.json", "mapa_topicos"),
    ("extras/manifesto_extras_heatmap.json", "heatmap"),
    ("extras/manifesto_extras_ngrams_n2.json", "ngrams"),
    ("kwic/manifesto_kwic_dor_lemma.json", "kwic"),
)


def _gravar_etapas(saida: Path, data: str = "2026-12-24T10:05:00-03:00") -> None:
    for manifesto, _ in ETAPAS:
        gravar(saida / manifesto, {"data": data, "parametros": {}})


def _fora(rodada: Rodada) -> set[str]:
    """Análises desatualizadas, conferidas contra a função do pipeline."""
    situacoes = analises.calcular_situacoes(rodada)
    do_pipeline = {s.etapa if s.etapa != "extras" else s.variante
                   for s in situar_etapas(rodada.saida)
                   if s.situacao in ("desatualizada", "incompleta")}
    da_tela = {a for a, s in situacoes.items()
               if s.situacao == "desatualizada" and s.variantes}
    assert da_tela == {n.replace("ngrams_n2", "ngrams") for n in do_pipeline}
    assert all(situacoes[a].motivo for a in da_tela)
    return da_tela


def test_equivalence_all_current(rodada: Rodada) -> None:
    """RN-51 Tudo depois da preparação: nada fora, e sem aviso."""
    _gravar_etapas(rodada.saida)
    assert _fora(rodada) == set()
    assert _situacao(rodada, "kwic").motivo is None


def test_equivalence_prepared_again(rodada: Rodada, estudo: Estudo) -> None:
    """Preparação refeita: tudo fora."""
    _gravar_etapas(rodada.saida)
    gravar_preparo(rodada.saida, estudo.corpus, data=DEPOIS)
    assert _fora(rodada) == {"chd", *(analise for _, analise in ETAPAS)}


def test_equivalence_chd_again(rodada: Rodada) -> None:
    """CHD refeita sem a AFC: saem a AFC e o mapa de calor."""
    _gravar_etapas(rodada.saida)
    gravar_chd(rodada.saida, data=DEPOIS)
    assert _fora(rodada) == {"afc_spec", "heatmap"}


def test_equivalence_topics_again(rodada: Rodada) -> None:
    """Tópicos refeitos sem o mapa entre tópicos."""
    _gravar_etapas(rodada.saida)
    gravar(rodada.saida / "lda" / "manifesto_lda.json", {"data": DEPOIS})
    assert _fora(rodada) == {"mapa_topicos"}


def test_equivalence_without_preparation_manifest(rodada: Rodada) -> None:
    """Sem a data da preparação, tudo pronto, com o aviso."""
    _gravar_etapas(rodada.saida)
    (rodada.saida / "manifesto_prepare.json").unlink()
    assert _fora(rodada) == set()
    afc = _situacao(rodada, "afc_spec")
    assert afc.situacao == "pronta" and "não traz a data" in afc.motivo


def test_incomplete_step_with_and_without_task(rodada: Rodada) -> None:
    """Arquivos sem manifesto: desatualizada, em curso ou com falha."""
    gravar(rodada.saida / "simi" / "simi_nodes.csv", "a;b\n")
    assert _fora(rodada) == {"simi"}
    _registrar(rodada, "t1", "simi", "rodando")
    em_curso = _situacao(rodada, "simi", ("t1",))
    assert em_curso.situacao == "nao_rodada" and "em curso" in em_curso.motivo
    _registrar(rodada, "t1", "simi", "falhou")
    assert _situacao(rodada, "simi").situacao == "falhou"


def test_one_old_search_does_not_spoil_the_new_one(rodada: Rodada) -> None:
    """Uma busca antiga vira aviso, e a atual segue pronta."""
    _gravar_etapas(rodada.saida)
    gravar(rodada.saida / "kwic" / "manifesto_kwic_medo_lemma.json", {"data": ANTES})
    kwic = _situacao(rodada, "kwic")
    assert kwic.situacao == "pronta" and "1 de 2" in kwic.motivo
    assert {v.nome: v.situacao for v in kwic.variantes} == {
        "dor_lemma": "pronta", "medo_lemma": "desatualizada"}
