# Requisitos: RF-03
"""Testes do catálogo contra os parsers dos scripts e contra o validador."""

from __future__ import annotations

import argparse
import importlib
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import catalogo
from aqs_interface.erros import DadosInvalidos, NaoEncontrado, RequisicaoInvalida
from labiialex_pipeline.argtypes import (
    finite_float,
    non_negative_int,
    positive_int,
)
from labiialex_pipeline.similitude_indices import INDICES

RAIZ = Path(__file__).resolve().parents[1]
#: Scripts que a interface não oferece, com o motivo.
SCRIPTS_FORA = {
    "run_doctor.py": "a tela Ambiente chama o diagnóstico direto",
    "run_interface.py": "é a própria interface",
}
COMANDOS = {c["id"]: c for c in catalogo.listar_comandos()}
COM_PARSER = [c for c in COMANDOS.values() if not c["interno"]]
TIPO_DO_PARSER = {
    positive_int: "inteiro", non_negative_int: "inteiro", int: "inteiro",
    finite_float: "decimal", float: "decimal", str: "texto", None: "texto",
}


class _Parou(Exception):
    """Interrompe o ``main`` do script com o parser já montado."""


def _tipo_do_parser(conversor: Any) -> str:
    """Tipo do catálogo que corresponde ao conversor da opção.

    O script pode ter conversor próprio, como o que recusa um tópico só.
    """
    if conversor in TIPO_DO_PARSER:
        return TIPO_DO_PARSER[conversor]
    return {int: "inteiro", float: "decimal"}[type(conversor("5"))]


def _montar_parser(script: str, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Opções do script, pelo nome longo."""
    def parar(self: argparse.ArgumentParser, *_: Any, **__: Any) -> None:
        raise _Parou(self)

    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", parar)
    modulo = importlib.import_module(Path(script).stem)
    with pytest.raises(_Parou) as parou:
        modulo.main()
    return {a.option_strings[0]: a for a in parou.value.args[0]._actions
            if a.dest != "help"}


def test_catalogo_covers_every_script() -> None:
    """Todo script de análise está no catálogo ou na lista de fora."""
    scripts = {p.name for p in RAIZ.glob("run_*.py")} | {"report.py"}
    assert scripts - set(SCRIPTS_FORA) == {c["script"] for c in COMANDOS.values()}


@pytest.mark.parametrize("comando", COM_PARSER, ids=lambda c: c["id"])
def test_catalogo_matches_the_parser(
    comando: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Toda opção do script está no catálogo ou omitida, com tipo e padrão."""
    acoes = _montar_parser(comando["script"], monkeypatch)
    oferecidas = {o["opcao"]: o for o in comando["opcoes"]}
    omitidas = {o["opcao"]: o["motivo"] for o in comando["omitidas"]}
    assert set(oferecidas) | set(omitidas) == set(acoes)
    assert not set(oferecidas) & set(omitidas)
    assert all(omitidas.values())
    for nome, opcao in oferecidas.items():
        acao = acoes[nome]
        if isinstance(acao, argparse._StoreTrueAction):
            assert opcao["tipo"] == "marcador" and opcao["padrao"] is False
            continue
        padrao = opcao["padrao"]
        assert padrao == acao.default or (padrao is None and acao.default == ""), nome
        if acao.choices:
            assert [v["valor"] for v in opcao["valores"]] == list(acao.choices)
        elif opcao["tipo"] not in ("escolha", "arquivo"):
            assert opcao["tipo"] == _tipo_do_parser(acao.type), nome
        if acao.type is positive_int:
            assert opcao["minimo"] >= 1


def test_catalogo_minimum_is_accepted_by_the_parser(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O menor número que a tela deixa escolher não é recusado pelo script."""
    for comando in COM_PARSER:
        with monkeypatch.context() as troca:
            acoes = _montar_parser(comando["script"], troca)
        for opcao in comando["opcoes"]:
            if opcao["tipo"] == "inteiro" and opcao["minimo"] is not None:
                minimo = opcao["minimo"]
                assert acoes[opcao["opcao"]].type(str(minimo)) == minimo


def test_catalogo_required_options_are_marked(monkeypatch: pytest.MonkeyPatch) -> None:
    """Opção obrigatória do script é obrigatória no catálogo."""
    for comando in COM_PARSER:
        with monkeypatch.context() as troca:
            acoes = _montar_parser(comando["script"], troca)
        for opcao in comando["opcoes"]:
            if acoes[opcao["opcao"]].required:
                assert opcao["obrigatoria"], (comando["id"], opcao["opcao"])


def test_catalogo_indices_match_the_similarity_module() -> None:
    """Os índices da rede são os que o pipeline calcula."""
    oferecidos = next(o for o in COMANDOS["simi"]["opcoes"] if o["nome"] == "index")
    assert {v["valor"] for v in oferecidos["valores"]} == set(INDICES)


def test_catalogo_structure_is_consistent() -> None:
    """Dependências, grupos e números apontam para coisas que existem."""
    grupos = {g["id"] for g in catalogo.carregar()["grupos"]}
    for comando in COMANDOS.values():
        assert comando["grupo"] in grupos
        assert set(comando["depende_de"]) <= set(COMANDOS)
        nomes = [o["nome"] for o in comando["opcoes"]]
        assert len(nomes) == len(set(nomes))


def test_catalogo_texts_follow_the_style() -> None:
    """Nenhum texto tem travessão, código de achado nem ponto e vírgula solto."""
    def textos(no: Any) -> list[str]:
        if isinstance(no, dict):
            return [t for v in no.values() for t in textos(v)]
        if isinstance(no, list):
            return [t for v in no for t in textos(v)]
        return [no] if isinstance(no, str) else []

    for texto in textos(catalogo.carregar()):
        assert not re.search("[—–]|achado F\\d|; ", texto), texto
        assert "console" not in texto
        # o nome das opções e dos arquivos fica, e a palavra da tela é trecho
        assert not re.search(r"segmento|stopwords? ", texto, re.IGNORECASE), texto


def test_catalogo_claims_each_output_once() -> None:
    """Dois comandos não declaram o mesmo arquivo de saída."""
    donos: dict[str, list[str]] = defaultdict(list)
    for comando in COMANDOS.values():
        for saida in comando["saidas"]:
            donos[saida["arquivo"]].append(comando["id"])
    repetidos = {a: d for a, d in donos.items() if len(d) > 1}
    assert repetidos == {"report.html": ["run_all", "report"]}


def test_validar_opcoes_converts_values() -> None:
    """Número em texto vira número, e vazio conta como não informado."""
    chd = COMANDOS["chd"]
    assert catalogo.validar_opcoes(
        chd, {"n_classes": "5", "stability": True, "mincl": ""},
    ) == {"n_classes": 5, "stability": True}


@pytest.mark.parametrize(("comando", "opcoes", "nome"), [
    ("chd", {"n_classes": 1}, "n_classes"),
    ("chd", {"n_classes": "x"}, "n_classes"),
    ("chd", {"n_classes": 2.5}, "n_classes"),
    ("chd", {"n_classes": True}, "n_classes"),
    ("chd", {"selecao": "outra"}, "selecao"),
    ("chd", {"stability": "sim"}, "stability"),
    ("kwic", {}, "query"),
    ("kwic", {"query": "a\nb"}, "query"),
    ("simi", {"seuil": "nan"}, "seuil"),
    ("conceitos", {"conceitos": "relativo.csv"}, "conceitos"),
    ("conceitos", {"conceitos": "/nao/existe.csv"}, "conceitos"),
    ("testar_classes", {"de": 1, "ate": 4}, "de"),
])
def test_validar_opcoes_refuses_invalid(
    comando: str, opcoes: dict[str, Any], nome: str,
) -> None:
    """Valor inválido é recusado com o nome da opção."""
    with pytest.raises(DadosInvalidos) as erro:
        catalogo.validar_opcoes(COMANDOS[comando], opcoes)
    assert erro.value.problemas[0]["opcao"] == nome


def test_validar_opcoes_refuses_unknown_option() -> None:
    """Opção que o comando não tem é recusada, inclusive a pasta de saída."""
    with pytest.raises(RequisicaoInvalida):
        catalogo.validar_opcoes(COMANDOS["prepare"], {"out": "/tmp"})
    with pytest.raises(RequisicaoInvalida):
        catalogo.validar_opcoes(COMANDOS["prepare"], [])


def test_validar_opcoes_can_accept_partial() -> None:
    """Opção guardada na rodada pode estar incompleta."""
    assert catalogo.validar_opcoes(COMANDOS["kwic"], {}, exigir=False) == {}


def test_g2_only_with_pairs() -> None:
    """O G2 de trios é recusado no pedido, e não depois de rodar."""
    comando = catalogo.obter_comando("ngram_net")
    for opcoes in ({"indice": "g2"}, {"indice": "g2", "n": 2}, {"n": 3}):
        assert catalogo.validar_opcoes(comando, opcoes) == opcoes
    with pytest.raises(DadosInvalidos) as erro:
        catalogo.validar_opcoes(comando, {"indice": "g2", "n": 3})
    assert erro.value.problemas[0]["opcao"] == "indice"


def test_montar_argumentos_skips_defaults_and_protects_hyphen() -> None:
    """Só o que difere do padrão vai na linha, e o hífen não vira opção."""
    kwic = COMANDOS["kwic"]
    assert catalogo.montar_argumentos(
        kwic, {"query": "--out", "mode": "lemma", "window": 8},
    ) == ["--query=--out", "--window", "8"]
    nuvem = COMANDOS["wordcloud"]
    assert catalogo.montar_argumentos(nuvem, {}) == ["--what", "wordcloud"]


def test_obter_comando_unknown() -> None:
    """Comando fora do catálogo dá erro 404."""
    with pytest.raises(NaoEncontrado):
        catalogo.obter_comando("rm")


@pytest.mark.parametrize(("comando", "opcao"), [
    ("lda", "k"), ("lda", "n_terms"), ("run_all", "k")])
def test_topics_start_at_two(comando: str, opcao: str) -> None:
    """Um tópico ou uma palavra só não dá comparação."""
    ficha = catalogo.obter_comando(comando)
    with pytest.raises(DadosInvalidos):
        catalogo.validar_opcoes(ficha, {opcao: 1})
    assert catalogo.validar_opcoes(ficha, {opcao: 2}) == {opcao: 2}


def test_only_the_log_that_repeats_speech_is_marked_as_text() -> None:
    """O log do KWIC repete trechos. O da CHD só tem código e pontuação."""
    marcados = {s["arquivo"] for c in catalogo.listar_comandos() for s in c["saidas"]
                if s["arquivo"].startswith("logs/") and s["tem_texto_do_corpus"]}
    assert "logs/kwic_comida.log" in marcados
    assert "logs/chd.log" not in marcados
