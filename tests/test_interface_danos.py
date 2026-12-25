# Requisitos: RN-51
"""Testes com arquivo danificado: a rodada abre e diz qual é e o que refazer."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import (
    analises,
    comparacao,
    conferencia,
    corpus,
    listas_da_rodada,
    preparo,
    registros,
    resultados,
    rodadas,
    tabelas,
    teste_classes,
)
from aqs_interface.erros import ArquivoDanificado, Conflito
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from test_interface_apoio import gravar, gravar_chd, montar_estudo, preparar

Mudanca = Callable[[bytes], bytes]


def _cortar(dados: bytes) -> bytes:
    return dados[:len(dados) // 2]


def _tirar_ultima_linha(dados: bytes) -> bytes:
    return b"".join(dados.splitlines(keepends=True)[:-1])


DANOS: dict[str, Mudanca] = {
    "metade": _cortar, "vazio": lambda _: b"", "linha a menos": _tirar_ultima_linha,
    "utf16": lambda d: d.decode().encode("utf-16"),
    "utf16 sem marca": lambda d: d.decode().encode("utf-16-le"),
    "nulo": lambda d: d[:-2] + b"\0\n", "binario": lambda _: bytes(range(256)) * 9,
    "outra coluna": lambda d: b"x" + d, "texto no numero": lambda d: d.replace(
        b";3", b";tres"),
}


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Um estudo novo."""
    return montar_estudo(tmp_path)


@pytest.fixture
def rodada(estudo: Estudo) -> Rodada:
    """Rodada preparada, com a CHD inteira."""
    nova = rodadas.criar(estudo, "Um")
    preparar(nova, estudo)
    gravar_chd(nova.saida)
    chd = nova.saida / "chd"
    gravar(chd / "rotulos_classes.csv",
           "classe;n_uce;rotulo;termos\n1;3;dor;dor\n2;3;medo;medo\n")
    gravar(chd / "chd_classes.csv",
           "uce_id;uci_id;classe_py;classe_r\na0;A1;1;1\na1;A1;1;1\na2;A1;1;1\n"
           "b0;A2;3;3\n")
    gravar(chd / "characteristic_terms.csv",
           "classe;forma;qui2;sinal;n_classe;n_total\n"
           "1;dor;9.5;+;3;3\n2;medo;5.0;+;1;3\n")
    gravar(chd / "typical_segments.csv",
           "classe;rank;uce_id;score;texto\n"
           "1;1;a0;9.5;dor\n1;2;a1;3;dor\n1;3;a2;3;dor\n"
           "3;1;b0;1;medo\n")
    return nova


def _ler_tudo(estudo: Estudo, rodada: Rodada) -> None:
    """Chama as leituras que a tela faz. Só erro esperado pode sair."""
    rodadas.descrever(rodada)
    rodadas.ler_preparacao(rodada)
    rodadas.ler_nomes(rodada)
    analises.conferir_corpus(rodada)
    analises.calcular_situacoes(rodada)
    teste_classes.descrever(rodada)
    for lista in ("stopwords", "sinonimos", "expressoes"):
        listas_da_rodada.descrever(rodada, lista)
    resultados.montar(rodada, "chd")
    outra = rodadas.criar(estudo, "Outra", rodada.id)
    for leitura in (lambda: resultados.descrever_formas(rodada),
                    lambda: comparacao.comparar([rodada, outra]),
                    lambda: resultados.ler_tabela(rodada, "forms.csv")):
        try:
            leitura()
        except ArquivoDanificado as erro:
            assert "danificado" in str(erro)
        except Conflito as erro:
            assert "não terminou" in str(erro)


@pytest.mark.parametrize("dano", DANOS)
def test_damaged_forms_table(estudo: Estudo, rodada: Rodada, dano: str) -> None:
    """A rodada abre, e a preparação aponta o forms.csv."""
    caminho = rodada.saida / "forms.csv"
    caminho.write_bytes(DANOS[dano](caminho.read_bytes()))
    motivo = analises.calcular_situacoes(rodada)["prepare"].motivo
    assert motivo and "forms.csv" in motivo and "Prepare de novo" in motivo
    assert rodadas.ler_preparacao(rodada)["atual"]["danificado"] == motivo
    _ler_tudo(estudo, rodada)


@pytest.mark.parametrize("arquivo", [
    "chd_classes.csv", "characteristic_terms.csv", "typical_segments.csv",
    "rotulos_classes.csv"])
@pytest.mark.parametrize("dano", DANOS)
def test_damaged_class_table(
    estudo: Estudo, rodada: Rodada, arquivo: str, dano: str,
) -> None:
    """O resultado da CHD diz qual tabela está danificada e não inventa classe."""
    inteira = resultados.montar(rodada, "chd")
    assert inteira["danificado"] is None and len(inteira["classes"]) == 2
    caminho = rodada.saida / "chd" / arquivo
    caminho.write_bytes(DANOS[dano](caminho.read_bytes()))
    ficha = resultados.montar(rodada, "chd")
    assert ficha["danificado"] == f"chd/{arquivo}"
    assert arquivo in ficha["motivo"] and "Rode de novo" in ficha["motivo"]
    assert (ficha["situacao"], ficha["classes"]) == ("desatualizada", [])
    _ler_tudo(estudo, rodada)


@pytest.mark.parametrize("arquivo", [
    "prepared.json", "manifesto_prepare.json", "chd/manifesto_chd.json",
    "chd/comparison.json"])
@pytest.mark.parametrize("conteudo", [
    "", "{", "[]", "3", '{"data": 5}', '{"data": "2026-13-45T99:00"}',
    '{"data": "xx26-12-24T10:00:00-03:00", "preprocess": []}',
    '{"preprocess": {"stopwords": 3}, "corpus_dir": 4}'])
def test_damaged_json(
    estudo: Estudo, rodada: Rodada, arquivo: str, conteudo: str,
) -> None:
    """JSON quebrado, de outro tipo ou com data impossível não fecha a tela."""
    gravar(rodada.saida / arquivo, conteudo)
    _ler_tudo(estudo, rodada)
    if arquivo in ("prepared.json", "manifesto_prepare.json"):
        assert arquivo in (conferencia.conferir_danos(rodada.saida) or "")
        assert analises.calcular_situacoes(rodada)["prepare"].situacao == (
            "desatualizada")


def test_damaged_summary_of_another_analysis(rodada: Rodada) -> None:
    """O resumo cortado de outra análise também marca o resultado."""
    resumo = rodada.saida / "afc_spec" / "afc_spec_comparison.json"
    gravar(rodada.saida / "afc_spec" / "manifesto_afc_spec.json", {
        "etapa": "afc_spec", "data": "2026-12-24T10:02:00-03:00", "avisos": [],
        "parametros": {}})
    gravar(resumo, "{}")
    assert resultados.montar(rodada, "afc_spec")["danificado"] is None
    gravar(resumo, '{"a": ')
    ficha = resultados.montar(rodada, "afc_spec")
    assert ficha["danificado"] == "afc_spec/afc_spec_comparison.json"
    assert ficha["situacao"] == "desatualizada" and "Rode de novo" in ficha["motivo"]


def test_half_written_file_of_a_running_task_is_not_damage(rodada: Rodada) -> None:
    """Enquanto a tarefa grava, a tela diz que ela está em curso."""
    for arquivo in ("forms.csv", "chd/chd_classes.csv"):
        caminho = rodada.saida / arquivo
        caminho.write_bytes(_cortar(caminho.read_bytes()))
    registros.gravar(rodada.registros, {
        "id": "t1", "comando": "run_all", "situacao": "rodando", "passos": [
            {"analise": "prepare", "situacao": "rodando"},
            {"analise": "chd", "situacao": "pendente"}]})
    assert analises.calcular_situacoes(rodada, ["t1"])["prepare"].motivo is None
    ficha = resultados.montar(rodada, "chd", ["t1"])
    assert (ficha["danificado"], ficha["motivo"]) == (None, analises.MSG_EM_CURSO)


def test_nan_in_json_reads_as_missing(rodada: Rodada) -> None:
    """O navegador não aceita NaN, então o número sai como ausente."""
    gravar(rodada.saida / "chd" / "comparison.json",
           '{"stability": {"stability": NaN}}')
    assert resultados.montar(rodada, "chd")["estabilidade"] is None


@pytest.mark.parametrize("dados", [
    "file;sexo\nA1.txt;F\n".encode("utf-16-le"), b"file;sexo\nA1.txt;F\n\0\0",
    b"\xff\xfe\x00", b""])
def test_damaged_metadata_is_a_problem_of_the_corpus(
    estudo: Estudo, dados: bytes,
) -> None:
    """A tela do corpus abre e diz o que há com o metadata.csv."""
    (estudo.corpus / "metadata.csv").write_bytes(dados)
    lido = corpus.descrever(estudo.corpus)
    assert len(lido["documentos"]) == 2
    assert any("metadata.csv" in p["mensagem"] and p["nivel"] == "erro"
               for p in lido["problemas"])


@pytest.mark.parametrize("registro", [
    "{", "[]", '{"id": "t1"}', '{"id": 3, "comando": "chd", "situacao": "falhou"}',
    '{"id": "t1", "comando": "chd", "situacao": "falhou", "passos": 4}',
    '{"id": "t1", "comando": "chd", "situacao": "falhou", "passos": [],'
    ' "fim": "ontem", "ordem": "x"}'])
def test_damaged_task_record_is_ignored(
    estudo: Estudo, rodada: Rodada, registro: str,
) -> None:
    """Registro de tarefa quebrado não derruba a rodada."""
    gravar(rodada.registros / "t1.json", registro)
    _ler_tudo(estudo, rodada)


def test_damaged_before_is_ignored(estudo: Estudo, rodada: Rodada) -> None:
    """Resumo anterior de outro formato não entra na comparação."""
    gravar(rodada.pasta / rodadas.ARQUIVO_ANTERIOR, {"formas": [1]})
    assert rodadas.ler_preparacao(rodada)["anterior"] is None


def test_ler_csv_missing_file_is_empty(tmp_path: Path) -> None:
    """Arquivo ausente é análise não rodada, e não dano."""
    assert tabelas.ler_csv(tmp_path, "nada.csv", ("a",), "Rode.") == []
    assert preparo.resumir(tmp_path) is None
