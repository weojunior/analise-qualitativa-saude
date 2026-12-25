# Requisitos: RN-48, RN-49, RN-50, RF-04
"""Testes das rodadas: criar, achar, mudar, congelar e nomear classes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import comparacao, listas_da_rodada, preparo, rodadas
from aqs_interface.erros import (
    Conflito,
    DadosInvalidos,
    NaoEncontrado,
    RequisicaoInvalida,
)
from aqs_interface.estudos import Estudo
from test_interface_apoio import (
    DATA_DA_CHD,
    dar_nomes,
    gravar,
    gravar_chd,
    gravar_preparo,
    montar_estudo,
    preparar,
)


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Um estudo novo, sem rodada."""
    return montar_estudo(tmp_path)


def _editar(rodada: rodadas.Rodada, *palavras: str) -> None:
    listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": p} for p in palavras])


def test_garantir_primeira_creates_one_round(estudo: Estudo) -> None:
    """O estudo novo ganha uma rodada só, com as stopwords do projeto."""
    rodadas.garantir_primeira(estudo)
    rodadas.garantir_primeira(estudo)
    (rodada,) = rodadas.listar(estudo)
    assert rodada.id == "r01-calibracao"
    assert (rodada.pasta / "listas" / "stopwords.txt").read_bytes() == (
        rodadas.STOPWORDS_INICIAIS.read_bytes())
    assert listas_da_rodada.descrever(rodada, "sinonimos")["itens"] == []


def test_criar_numbers_and_names(estudo: Estudo) -> None:
    """O número segue o maior e o nome com acento e barra vira pasta simples."""
    rodadas.criar(estudo, "Um")
    dois = rodadas.criar(estudo, "Sem  ação / Nº 2")
    assert dois.id.startswith("r02-sem-acao-n")
    assert rodadas.descrever(dois)["nome"] == "Sem ação / Nº 2"


@pytest.mark.parametrize("nome", ["", "  ", "x" * 121, None, 3])
def test_criar_refuses_bad_name(estudo: Estudo, nome: Any) -> None:
    """Nome vazio, longo ou de outro tipo é recusado."""
    with pytest.raises(RequisicaoInvalida):
        rodadas.criar(estudo, nome)


def test_criar_from_round_copies_lists_options_and_before(estudo: Estudo) -> None:
    """A rodada derivada herda listas, opções e o antes da comparação."""
    # Arrange
    mae = rodadas.criar(estudo, "Mãe")
    _editar(mae, "casa")
    rodadas.atualizar(mae, {"opcoes": {"chd": {"n_classes": 5}}})
    gravar_preparo(mae.saida, estudo.corpus)

    # Act
    filha = rodadas.criar(estudo, "Filha", mae.id)

    # Assert
    lida = listas_da_rodada.descrever(filha, "stopwords")
    assert [i["palavra"] for i in lida["itens"]] == ["casa"]
    assert filha.ficha()["opcoes"] == {"chd": {"n_classes": 5}}
    assert filha.ficha()["origem"] == mae.id
    comparada = rodadas.ler_preparacao(filha)
    assert comparada["atual"] is None
    assert comparada["anterior"]["formas"][0]["forma"] == "dor"


def test_listar_finds_terminal_rounds_up_to_two_levels(estudo: Estudo) -> None:
    """Pasta preparada no terminal aparece, e as outras não."""
    for relativo in ("run_1", "saidas/run_2", "a/b/funda", ".oculta",
                     "corpus/dentro", "rodadas/r09-x/saida",
                     "rodadas/r09-x/teste_classes/k3"):
        gravar_preparo(estudo.pasta / relativo, estudo.corpus)
    (estudo.pasta / "atalho").symlink_to(estudo.pasta / "run_1")
    assert [r.id for r in rodadas.listar(estudo)] == [
        "ext:run_1", "ext:saidas/run_2"]


def test_terminal_round_is_read_only(estudo: Estudo) -> None:
    """RN-50 Rodada do terminal não aceita lista, nome nem opção."""
    gravar_preparo(estudo.pasta / "run_1", estudo.corpus)
    rodada = rodadas.obter(estudo, "ext:run_1")
    with pytest.raises(Conflito):
        _editar(rodada, "casa")
    with pytest.raises(Conflito):
        rodadas.atualizar(rodada, {"nome": "Outro"})
    assert not (rodada.pasta / "rodada.json").exists()


def test_criar_from_terminal_copies_cited_lists(estudo: Estudo) -> None:
    """A rodada nova traz as listas e as opções que o terminal usou."""
    lista = estudo.pasta / "minhas.txt"
    lista.write_text("hospital\n", encoding="utf-8")
    saida = estudo.pasta / "run_1"
    gravar_preparo(saida, estudo.corpus, stopwords=str(lista), synonyms="/sumiu.csv",
                   adverbs_active=False)
    gravar_chd(saida, classes=6)

    nova = rodadas.criar(estudo, "Nova", "ext:run_1")

    assert listas_da_rodada.descrever(nova, "stopwords")["total"] == 1
    assert listas_da_rodada.descrever(nova, "sinonimos")["total"] == 0
    opcoes = nova.ficha()["opcoes"]
    assert opcoes["prepare"] == {"no_adverbs": True, "drop_speakers": "moderador"}
    assert opcoes["run_all"] == {"drop_speakers": "moderador"}
    assert opcoes["chd"] == {"n_classes": 6, "stability": True}


@pytest.fixture
def do_terminal(estudo: Estudo) -> rodadas.Rodada:
    """Rodada do terminal que usou uma lista de stopwords."""
    lista = estudo.pasta / "minhas.txt"
    lista.write_text("hospital\n", encoding="utf-8")
    gravar_preparo(estudo.pasta / "run_1", estudo.corpus, stopwords=str(lista))
    return rodadas.obter(estudo, "ext:run_1")


@pytest.mark.parametrize("mudar", [
    lambda lista: lista.write_text("outra\n", encoding="utf-8"), Path.unlink])
def test_terminal_list_that_changed_is_not_shown_as_used(
    estudo: Estudo, do_terminal: rodadas.Rodada, mudar: Any,
) -> None:
    """A lista de hoje não passa pela usada, nem na rodada nova nem lado a lado."""
    # Arrange
    antes = listas_da_rodada.descrever(do_terminal, "stopwords")
    assert (antes["total"], antes["perdida"]) == (1, False)
    assert rodadas.descrever_perdidas(do_terminal) == {
        "listas_perdidas": [], "aviso_ao_derivar": None}

    # Act
    mudar(estudo.pasta / "minhas.txt")

    # Assert
    lida = listas_da_rodada.descrever(do_terminal, "stopwords")
    assert (lida["itens"], lida["perdida"]) == ([], True)
    assert rodadas.MSG_LISTA_PERDIDA in lida["problemas"][0]["mensagem"]
    perdidas = rodadas.descrever_perdidas(do_terminal)
    assert perdidas["listas_perdidas"] == ["stopwords"]
    assert "palavras tiradas" in perdidas["aviso_ao_derivar"]
    nova = rodadas.criar(estudo, "Nova", do_terminal.id)
    assert listas_da_rodada.descrever(nova, "stopwords")["total"] == 0
    lado = comparacao.comparar([do_terminal, nova])["listas"]
    assert not lado["stopwords"]["iguais"] and not lado["stopwords"]["comparavel"]
    assert "não dá para comparar" in lado["stopwords"]["motivo"]
    assert lado["sinonimos"]["comparavel"] and lado["sinonimos"]["motivo"] is None


def test_terminal_list_without_record_is_shown_with_a_note(
    do_terminal: rodadas.Rodada,
) -> None:
    """Rodada de versão antiga não diz que lista usou, e a tela avisa."""
    gravar(do_terminal.saida / "manifesto_prepare.json", {"data": "x"})
    lida = listas_da_rodada.descrever(do_terminal, "stopwords")
    assert lida["total"] == 1 and not lida["perdida"]
    assert "conferir" in lida["problemas"][0]["mensagem"]


@pytest.mark.parametrize("identificador", ["../x", "r99", "ext:../fora", ""])
def test_obter_unknown_round(estudo: Estudo, identificador: str) -> None:
    """Só vale rodada da listagem, então caminho não escapa do estudo."""
    with pytest.raises(NaoEncontrado):
        rodadas.obter(estudo, identificador)


def test_listar_when_study_folder_vanished(estudo: Estudo) -> None:
    """Pasta do estudo movida com a interface aberta dá erro claro."""
    estudo.pasta.rename(estudo.pasta.with_name("Outro lugar"))
    with pytest.raises(NaoEncontrado, match="não existe mais"):
        rodadas.listar(estudo)


def test_round_with_analysis_is_frozen(estudo: Estudo) -> None:
    """RN-49 Depois da CHD, as listas não mudam. KWIC não congela."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_preparo(rodada.saida, estudo.corpus)
    gravar(rodada.saida / "kwic" / "manifesto_kwic_dor_lemma.json", {"data": "x"})
    _editar(rodada, "casa")
    gravar_chd(rodada.saida)
    with pytest.raises(Conflito, match="rodada nova"):
        _editar(rodada, "mesa")


def test_atualizar_validates_before_writing(estudo: Estudo) -> None:
    """Opção inválida não muda nada na rodada."""
    rodada = rodadas.criar(estudo, "Um")
    antes = (rodada.pasta / "rodada.json").read_bytes()
    for ruim, erro in [
        ({"nome": "Novo", "opcoes": {"chd": {"n_classes": 0}}}, DadosInvalidos),
        ({"opcoes": {"xyz": {}}}, NaoEncontrado),
        ({"saida": "/tmp"}, RequisicaoInvalida),
        ({"notas": 3}, RequisicaoInvalida),
    ]:
        with pytest.raises(erro):
            rodadas.atualizar(rodada, ruim)
    assert (rodada.pasta / "rodada.json").read_bytes() == antes


def test_atualizar_with_broken_file_keeps_copy(estudo: Estudo) -> None:
    """``rodada.json`` ilegível é copiado antes de ser trocado."""
    rodada = rodadas.criar(estudo, "Um")
    (rodada.pasta / "rodada.json").write_text("{quebrado", encoding="utf-8")
    rodadas.atualizar(rodada, {"notas": "x"})
    copia = next((rodada.pasta / "copias").iterdir())
    assert copia.read_text(encoding="utf-8") == "{quebrado"
    assert rodada.ficha()["notas"] == "x"


def test_broken_file_is_announced_with_the_copy(estudo: Estudo) -> None:
    """A rodada diz que perdeu nome e notas, e onde ficou o que havia."""
    rodada = rodadas.criar(estudo, "Um")
    assert rodadas.descrever_ficha(rodada) is None
    (rodada.pasta / "rodada.json").write_text('{"nome": "Um", "no', encoding="utf-8")
    antes = rodadas.descrever_ficha(rodada)
    assert antes and "danificado" in antes and "copias" in antes
    rodadas.atualizar(rodada, {"nome": "Outro"})
    depois = rodadas.descrever_ficha(rodada)
    copia, = (rodada.pasta / "copias").glob("rodada-*.json")
    assert depois and copia.name in depois
    assert '"no' in copia.read_text(encoding="utf-8")


def test_class_names_belong_to_one_chd(estudo: Estudo) -> None:
    """Nome dado a uma CHD não passa sozinho para a CHD seguinte."""
    # Arrange
    rodada = rodadas.criar(estudo, "Um")
    nomes = {"1": {"nome": "Dor", "nota": "ler A1"}}
    with pytest.raises(Conflito):
        dar_nomes(rodada, nomes)
    gravar_preparo(rodada.saida, estudo.corpus)
    gravar_chd(rodada.saida)
    dar_nomes(rodada, nomes)
    um = rodadas.identificar_divisao(rodada)
    assert rodadas.ler_nomes(rodada) == {
        "divisao": um, "nomes_classes": nomes, "nomes_de_outra_analise": False,
        "nomes_antigos": {}}

    # Act
    gravar_chd(rodada.saida, data="2026-12-24T11:00:00-03:00", classes=3)

    # Assert
    assert rodadas.identificar_divisao(rodada) != um
    lidos = rodadas.ler_nomes(rodada)
    assert (lidos["nomes_classes"], lidos["nomes_de_outra_analise"]) == ({}, True)
    assert lidos["nomes_antigos"] == nomes
    dar_nomes(rodada, {"2": {"nome": "Medo"}})
    lidos = rodadas.ler_nomes(rodada)
    assert lidos["nomes_classes"] == {"2": {"nome": "Medo", "nota": ""}}
    assert not lidos["nomes_de_outra_analise"]
    # os antigos continuam à mão até a pessoa dispensar
    assert lidos["nomes_antigos"] == nomes
    rodadas.atualizar(rodada, {"dispensar_nomes_antigos": True})
    lidos = rodadas.ler_nomes(rodada)
    assert lidos["nomes_antigos"] == {} and lidos["nomes_classes"]
    assert rodada.ficha()["nomes_guardados"][0]["nomes"] == nomes


def test_same_division_keeps_the_names(estudo: Estudo) -> None:
    """Rodar de novo com o mesmo resultado não tira os nomes."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    dar_nomes(rodada, {"1": {"nome": "Dor"}})
    gravar_chd(rodada.saida, data="2026-12-24T11:00:00-03:00")
    assert not rodadas.ler_nomes(rodada)["nomes_de_outra_analise"]


def test_dismissed_before_naming_again(estudo: Estudo) -> None:
    """Dispensar antes do primeiro nome novo guarda, e a próxima troca avisa."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    dar_nomes(rodada, {"1": {"nome": "Dor"}})
    gravar_chd(rodada.saida, classes=3)
    rodadas.atualizar(rodada, {"dispensar_nomes_antigos": True})
    lidos = rodadas.ler_nomes(rodada)
    assert not lidos["nomes_antigos"] and not lidos["nomes_de_outra_analise"]
    assert rodada.ficha()["nomes_guardados"][0]["nomes"]["1"]["nome"] == "Dor"
    dar_nomes(rodada, {"1": {"nome": "Medo"}})
    gravar_chd(rodada.saida, classes=4)
    dar_nomes(rodada, {"1": {"nome": "Casa"}})
    assert rodadas.ler_nomes(rodada)["nomes_antigos"]["1"]["nome"] == "Medo"


@pytest.mark.parametrize("divisao", [None, "", "0" * 12, 3])
def test_names_of_another_division_are_refused(estudo: Estudo, divisao: Any) -> None:
    """Tela aberta antes de as classes mudarem não grava nada."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    dar_nomes(rodada, {"1": {"nome": "Dor"}})
    antes = (rodada.pasta / "rodada.json").read_bytes()
    with pytest.raises(Conflito, match="As classes mudaram"):
        rodadas.atualizar(rodada, {
            "nome": "Outro", "nomes_classes": {"1": {"nome": "Medo"}},
            "divisao": divisao})
    assert (rodada.pasta / "rodada.json").read_bytes() == antes


def test_names_saved_before_the_division_existed(estudo: Estudo) -> None:
    """Ficha antiga, só com a data da CHD, continua valendo."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    nomes = {"1": {"nome": "Dor", "nota": ""}}
    rodadas.gravar_ficha(rodada, {
        **rodada.ficha(), "nomes_classes": {"em": DATA_DA_CHD, "nomes": nomes}})
    assert rodadas.ler_nomes(rodada)["nomes_classes"] == nomes


@pytest.mark.parametrize("classe, nome", [
    ("99", "Dor"), ("0", "Dor"), ("²", "Dor"), ("1", "x" * 121),
    ("1", "Dor\u202eroD"), ("1", "Dor\x07"), ("1", "Dor\ud800")])
def test_class_names_refuse_what_the_report_cannot_show(
    estudo: Estudo, classe: str, nome: str,
) -> None:
    """Classe que não existe, nome longo e caractere invisível são recusados."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    with pytest.raises(RequisicaoInvalida):
        dar_nomes(rodada, {classe: {"nome": nome}})
    assert rodadas.ler_nomes(rodada)["nomes_classes"] == {}


def test_class_name_is_one_line(estudo: Estudo) -> None:
    """Quebra de linha colada no nome vira espaço."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    dar_nomes(rodada, {"1": {"nome": " Dor\n na\tperna\u2028", "nota": "a\nb"}})
    assert rodadas.ler_nomes(rodada)["nomes_classes"] == {
        "1": {"nome": "Dor na perna", "nota": "a\nb"}}


@pytest.mark.parametrize("nomes", [[], {"um": {}}, {"1": "Dor"}, {"1": {"nome": 3}}])
def test_class_names_refuse_wrong_shape(estudo: Estudo, nomes: Any) -> None:
    """Nome fora do formato é recusado."""
    rodada = rodadas.criar(estudo, "Um")
    gravar_chd(rodada.saida)
    with pytest.raises(RequisicaoInvalida):
        dar_nomes(rodada, nomes)


def test_using_a_number_keeps_the_other_options(estudo: Estudo) -> None:
    """Trocar o número de classes não desliga a estabilidade da última CHD."""
    rodada = rodadas.criar(estudo, "Um")
    # veio da análise completa: só o manifesto sabe as opções
    gravar_chd(rodada.saida, classes=4)
    rodadas.atualizar(rodada, {"opcoes": {"chd": {"n_classes": 5}}})
    assert rodada.ficha()["opcoes"]["chd"] == {"n_classes": 5, "stability": True}
    rodadas.atualizar(rodada, {"opcoes": {"chd": {"stability": None}}})
    assert rodada.ficha()["opcoes"]["chd"] == {"n_classes": 5}
    # o formulário da preparação manda só o que difere do padrão
    rodadas.atualizar(rodada, {"opcoes": {"prepare": {"min_freq": 5}}})
    rodadas.atualizar(rodada, {"opcoes": {"prepare": {"uce_size": 30}}})
    assert rodada.ficha()["opcoes"]["prepare"] == {"uce_size": 30}


def test_descrever_lista_marks_pending_changes(estudo: Estudo) -> None:
    """Item novo fica sem ``aplicada`` e a diferença sai em ``pendentes``."""
    # Arrange
    rodada = rodadas.criar(estudo, "Um")
    _editar(rodada, "casa", "mesa")
    antes = listas_da_rodada.descrever(rodada, "stopwords")
    assert not antes["preparada"] and not any(i["aplicada"] for i in antes["itens"])
    preparar(rodada, estudo)
    assert not listas_da_rodada.conferir_mudanca(rodada)

    # Act
    _editar(rodada, "mesa", "porta")

    # Assert
    lida = listas_da_rodada.descrever(rodada, "stopwords")
    assert {i["palavra"]: i["aplicada"] for i in lida["itens"]} == {
        "mesa": True, "porta": False}
    assert lida["pendentes"] == {"incluir": [{"palavra": "porta"}],
                                 "retirar": [{"palavra": "casa"}]}
    assert listas_da_rodada.conferir_mudanca(rodada)


def test_manifest_hash_wins_over_lost_copy(estudo: Estudo) -> None:
    """Sem a cópia aplicada, o hash do manifesto ainda diz que nada mudou."""
    rodada = rodadas.criar(estudo, "Um")
    _editar(rodada, "casa")
    preparar(rodada, estudo)
    listas_da_rodada.montar_copias(rodada)["stopwords"].caminho.unlink()
    assert not listas_da_rodada.conferir_mudanca(rodada)


def test_montar_argumentos_skips_empty_lists(estudo: Estudo) -> None:
    """Lista vazia não vira opção na linha de comando."""
    rodada = rodadas.criar(estudo, "Um")
    copias = listas_da_rodada.montar_copias(rodada)
    assert list(copias) == ["stopwords"]
    assert listas_da_rodada.montar_argumentos(copias) == [
        "--stopwords", str(copias["stopwords"].caminho)]


def test_guardar_copias_restores_a_changed_copy(estudo: Estudo) -> None:
    """Cópia mexida à mão volta ao conteúdo que o nome da pasta promete."""
    copias = listas_da_rodada.montar_copias(rodadas.criar(estudo, "Um"))
    listas_da_rodada.guardar_copias(copias)
    copia = copias["stopwords"]
    copia.caminho.write_text("outra", encoding="utf-8")
    listas_da_rodada.guardar_copias(copias)
    assert copia.caminho.read_bytes() == copia.conteudo


def test_comparar_preparacoes_lists_forms_in_and_out() -> None:
    """Entram e saem as formas entre as mais frequentes."""
    antes = {"formas": [{"forma": "a"}, {"forma": "b"}]}
    agora = {"formas": [{"forma": "b"}, {"forma": "c"}]}
    comparada = preparo.comparar(agora, antes)
    assert (comparada["entraram"], comparada["sairam"]) == (["c"], ["a"])


def test_round_json_is_plain_json(estudo: Estudo) -> None:
    """O ``rodada.json`` guarda acento legível."""
    rodada = rodadas.criar(estudo, "Início")
    texto = (rodada.pasta / "rodada.json").read_text(encoding="utf-8")
    assert "Início" in texto and json.loads(texto)["origem"] is None
