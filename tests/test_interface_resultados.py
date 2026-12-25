# Requisitos: RF-04, RF-05
"""Testes da leitura de resultados, tabelas, formas e comparação."""

from __future__ import annotations

import json
import os
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from aqs_interface import (
    comparacao,
    leitura,
    listas_da_rodada,
    registros,
    resultados,
    rodadas,
)
from aqs_interface.erros import NaoEncontrado, RequisicaoInvalida
from aqs_interface.estudos import Estudo
from aqs_interface.rodadas import Rodada
from labiialex_pipeline import cores, reinert
from labiialex_pipeline.interpretacao import Interpretacao
from labiialex_pipeline.saida_etapa import aviso_de_apagados
from run_chd import fragile_counts
from test_interface_apoio import (
    DATA_DA_CHD,
    dar_nomes,
    gravar,
    gravar_chd,
    gravar_preparo,
    montar_estudo,
)


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Um estudo novo."""
    return montar_estudo(tmp_path)


@pytest.fixture
def rodada(estudo: Estudo) -> Rodada:
    """Rodada com preparação e CHD, com um trecho fora das classes."""
    nova = rodadas.criar(estudo, "Um")
    gravar_preparo(nova.saida, estudo.corpus)
    gravar_chd(nova.saida)
    chd = nova.saida / "chd"
    gravar(chd / "rotulos_classes.csv",
           "classe;n_uce;rotulo;termos\n1;3;dor / perna;dor\n2;1;medo;medo\n")
    gravar(chd / "chd_classes.csv",
           "uce_id;uci_id;sexo;n_tokens;n_active;classe_py;classe_r\n"
           "a0;A1;F;9;4;1;1\na1;A1;F;9;4;1;1\na2;A1;F;9;4;1;1\n"
           "b0;A2;M;9;4;2;2\nb1;A2;M;9;4;0;0\n")
    gravar(chd / "characteristic_terms.csv",
           "classe;forma;qui2;sinal;n_classe;n_total\n"
           "1;dor;9.5;+;3;3\n1;medo;4.0;-;0;1\n2;medo;5.0;+;1;1\n")
    gravar(chd / "typical_segments.csv",
           'classe;rank;uce_id;score;texto\n1;1;a0;9.5;"dor; na perna"\n'
           "1;2;a1;3;dor\n1;3;a2;3;dor\n2;1;b0;3;medo\n")
    return nova


def test_montar_chd_joins_everything_of_a_class(rodada: Rodada) -> None:
    """RF-04 A classe traz palavras, trecho com as variáveis e o nome dado."""
    dar_nomes(rodada, {"1": {"nome": "Dor", "nota": "x"}})
    ficha = resultados.montar(rodada, "chd")
    um, dois = ficha["classes"]
    assert (um["n_uce"], um["percentual"], um["nome"], um["nota"]) == (
        3, 75.0, "Dor", "x")
    assert um["termos"] == [
        {"forma": "dor", "qui2": 9.5, "n_classe": 3, "n_total": 3, "fragil": True}]
    assert um["antiperfil"][0]["forma"] == "medo"
    # ausente da classe, a forma não entra na conta do pipeline
    assert um["antiperfil"][0]["fragil"] is False
    assert um["trechos"][0] == {
        "rank": 1, "uce_id": "a0", "uci_id": "A1", "texto": "dor; na perna",
        "score": 9.5, "variaveis": {"sexo": "F"}, "palavras": None}
    assert (len(um["trechos"]), len(dois["trechos"])) == (3, 1)
    assert dois["nome"] is None
    assert ficha["divisao"] == rodadas.identificar_divisao(rodada)
    assert (ficha["n_total"], ficha["n_sem_classe"]) == (5, 1)
    assert (ficha["rand"], ficha["estabilidade"], ficha["reamostras"]) == (
        1.0, 0.5, 8)
    assert ficha["avisos"] == ["Classe 2 pequena."]
    assert ficha["figuras"][0]["arquivo"] == "chd/dendrogram.png"


def test_montar_chd_marks_the_words_of_the_segment(
    rodada: Rodada, tmp_path: Path,
) -> None:
    """Com o dicionário no lugar, o trecho diz as palavras que contam."""
    gravar(tmp_path / "lexique_pt.txt", "dores\tdor\tnom\n")
    gravar(tmp_path / "key.cfg", "[KEYS]\nnom=1\n")
    preparado = json.loads((rodada.saida / "prepared.json").read_text("utf-8"))
    gravar(rodada.saida / "prepared.json",
           {**preparado, "dictionaries": str(tmp_path)})
    gravar(rodada.saida / "chd" / "typical_segments.csv",
           "classe;rank;uce_id;score;texto\n1;1;a0;9.5;Dores e medo\n"
           "1;2;a1;3;x\n1;3;a2;3;x\n2;1;b0;3;x\n")
    um, _ = resultados.montar(rodada, "chd")["classes"]
    assert um["trechos"][0]["palavras"] == ["Dores"]


def test_montar_joins_the_warnings_of_the_task(rodada: Rodada) -> None:
    """O aviso que só saiu no registro da tarefa aparece, sem repetir."""
    pasta = rodada.saida / "extras"
    gravar(pasta / "manifesto_extras_ngrams_n2.json", {
        "data": DATA_DA_CHD, "avisos": ["Poucas UCEs."]})
    comum = {"comando": "ngrams", "criada_em": DATA_DA_CHD, "fim": DATA_DA_CHD,
             "passos": []}
    registros.gravar(rodada.registros, {
        **comum, "id": "t1", "ordem": 1, "situacao": "concluida",
        "avisos": [">>> AVISO: Poucas UCEs.", ">>> AVISO: O corpus mudou.",
                   f">>> AVISO: {aviso_de_apagados(Path('chd'), ['a.csv'])}"]})
    registros.gravar(rodada.registros, {
        **comum, "id": "t2", "ordem": 2, "situacao": "cancelada",
        "avisos": ["AVISO: de outra tentativa."]})
    assert resultados.montar(rodada, "ngrams")["avisos"] == [
        "Poucas UCEs.", "O corpus mudou."]


@pytest.mark.parametrize("na_classe", [1, 5, 6, 40])
@pytest.mark.parametrize("fora", [0, 1, 9, 30])
def test_fragil_follows_the_pipeline(na_classe: int, fora: int) -> None:
    """A marca é a mesma da conta que o pipeline faz nos avisos."""
    membros = np.array([True] * 50 + [False] * 40)
    presente = np.zeros((90, 1))
    presente[:na_classe] = presente[50:50 + fora] = 1
    termo, = reinert._signed_chi2_terms(presente, membros, ["dor"], 0.0)
    assert resultados.conferir_fragil(na_classe, na_classe + fora, 50, 90) == (
        fragile_counts({1: [termo]})[1] == 1)


def test_montar_analysis_not_run_is_empty(estudo: Estudo) -> None:
    """Análise não rodada responde com listas vazias, sem erro."""
    vazia = rodadas.criar(estudo, "Vazia")
    for analise in ("chd", "simi", "kwic"):
        ficha = resultados.montar(vazia, analise)
        assert ficha["situacao"] == "nao_rodada"
        assert ficha["figuras"] == ficha["tabelas"] == ficha["numeros"] == []


@pytest.mark.parametrize("analise", ["nada", "testar_classes"])
def test_montar_unknown_analysis(rodada: Rodada, analise: str) -> None:
    """Análise fora do catálogo dá 404."""
    with pytest.raises(NaoEncontrado):
        resultados.montar(rodada, analise)


def test_montar_assigns_each_file_to_the_most_specific_output(
    rodada: Rodada,
) -> None:
    """A tabela do R não entra como a do Python."""
    for nome in ("specificities_sexo.csv", "specificities_sexo_r.csv"):
        gravar(rodada.saida / "afc_spec" / nome, "forma;score\n")
    tabelas = resultados.montar(rodada, "afc_spec")["tabelas"]
    titulos = {t["arquivo"]: t["titulo"] for t in tabelas}
    assert len(titulos) == len(tabelas) == 2
    assert titulos["afc_spec/specificities_sexo_r.csv"] == "Especificidades pelo R"


@pytest.mark.parametrize(("valor", "rotulo"), [("A1", "documento"),
                                               ("jornal", "source")])
def test_corpus_without_variables_is_split_by_document(
    rodada: Rodada, valor: str, rotulo: str,
) -> None:
    """A coluna que o importador cria se chama "documento" na tela."""
    linha = {"uce_id": "a0", "uci_id": "A1", "source": valor, "n_tokens": "3"}
    assert resultados.separar_variaveis(linha) == {rotulo: valor}
    gravar(rodada.saida / "uce_meta.csv",
           f"uce_id;uci_id;source\na0;A1;{valor}\n")
    for nome in ("specificities_source.csv", "specificities_sexo_r.csv",
                 "afc_plane.png"):
        gravar(rodada.saida / "afc_spec" / nome, "x\n")
    ficha = resultados.montar(rodada, "afc_spec")
    assert {a["arquivo"].split("/")[1]: a["variavel"]
            for a in ficha["tabelas"] + ficha["figuras"]} == {
        "specificities_source.csv": rotulo, "specificities_sexo_r.csv": "sexo",
        "afc_plane.png": None}


def test_file_of_renamed_variable_says_the_variable(rodada: Rodada) -> None:
    """Barra e dois-pontos saem do nome do arquivo, e a tela diz a variável."""
    gravar(rodada.saida / "uce_meta.csv", "uce_id;uci_id;dor/alta;a:b\n")
    gravar(rodada.saida / "afc_spec" / "afc_spec_comparison.json",
           {"nomes_de_arquivo": {"dor/alta": "dor_alta_2"}})
    gravar(rodada.saida / "afc_spec" / "specificities_dor_alta_2.csv", "x\n")
    gravar(rodada.saida / "emotions" / "emotions_by_a_b.csv", "x\n")
    assert [resultados.montar(rodada, a)["tabelas"][0]["variavel"]
            for a in ("afc_spec", "emotions")] == ["dor/alta", "a:b"]


def test_network_without_links_has_no_communities(rodada: Rodada) -> None:
    """Zero vira frase, e a tela não diz "0 grupos"."""
    gravar(rodada.saida / "simi" / "simi_comparison.json",
           {"n_forms": 0, "n_communities": 0})
    numeros = {n["chave"]: n for n in resultados.montar(rodada, "simi")["numeros"]}
    assert (numeros["n_communities"]["valor"], numeros["n_communities"]["formato"]
            ) == ("sem comunidades", None)
    assert numeros["n_forms"]["valor"] == 0


def test_preparation_says_how_much_the_speaker_filter_took(rodada: Rodada) -> None:
    """A tela do preparo tem a conta das falas retiradas e a tabela delas."""
    assert resultados.montar(rodada, "prepare")["turnos_retirados"] is None
    gravar(rodada.saida / "auditoria_preparo.json", {"limpeza": {
        "turnos_retirados": 3, "palavras_retiradas": 25, "palavras_do_texto": 200}})
    gravar(rodada.saida / "turnos_retirados.csv", "documento;rotulo;texto\n")
    ficha = resultados.montar(rodada, "prepare")
    assert ficha["turnos_retirados"] == {
        "turnos": 3, "percentual_das_palavras": 12.5,
        "arquivo": "turnos_retirados.csv"}
    assert "turnos_retirados.csv" in [t["arquivo"] for t in ficha["tabelas"]]
    assert ficha["numeros"][-1]["valor"] == 3


def _interpretar(pasta: Path, etapa: str, variante: str | None, nomes: Any) -> Any:
    """Interpretação de mentira, que repete o que recebeu."""
    return Interpretacao(
        (f"{etapa}|{variante}|{nomes}",), "cuidado",
        {"chd/dendrogram.png": ("da figura",), f"kwic/{variante}.png": ("da busca",)})


def test_montar_brings_the_reading_of_the_pipeline(
    rodada: Rodada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A análise atual traz a interpretação, com os nomes dados às classes."""
    monkeypatch.setattr(leitura, "interpretar", _interpretar)
    dar_nomes(rodada, {"1": {"nome": "Dor", "nota": "x"}, "2": {"nota": "sem nome"}})
    gravar(rodada.saida / "chd" / "dendrogram.png", "png")
    ficha = resultados.montar(rodada, "chd")
    assert ficha["interpretacao"] == {
        "frases": ["chd|None|{'1': 'Dor'}"], "cautela": "cuidado"}
    assert [f["interpretacao"] for f in ficha["figuras"]] == [["da figura"]]
    assert resultados.montar(rodada, "prepare")["interpretacao"]["frases"]
    assert resultados.montar(rodada, "lda")["interpretacao"] is None
    assert leitura.ler_teste([]) is None
    gravar_preparo(rodada.saida, Path("x"), data="2026-12-24T11:00:00-03:00")
    velha = resultados.montar(rodada, "chd")
    assert velha["interpretacao"] is None
    assert all(f["interpretacao"] == [] for f in velha["figuras"])


def test_each_search_has_its_own_reading(
    rodada: Rodada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Com várias buscas, cada uma traz a sua, e o topo é o da mais recente."""
    monkeypatch.setattr(leitura, "interpretar", _interpretar)
    for nome, minuto in (("dor_lemma", 5), ("medo_lemma", 6)):
        gravar(rodada.saida / "kwic" / f"manifesto_kwic_{nome}.json",
               {"data": f"2026-12-24T10:0{minuto}:00-03:00"})
    ficha = resultados.montar(rodada, "kwic")
    frases = [v["interpretacao"]["frases"][0] for v in ficha["variantes"]]
    assert frases == ["kwic|medo_lemma|{}", "kwic|dor_lemma|{}"]
    assert ficha["interpretacao"]["frases"] == frases[:1]


def test_montar_flags_files_older_than_the_preparation(rodada: Rodada) -> None:
    """Arquivo que sobrou de antes da preparação sai marcado."""
    figura = rodada.saida / "chd" / "dendrogram.png"
    assert not resultados.montar(rodada, "chd")["figuras"][0]["desatualizado"]
    os.utime(figura, (0, 0))
    assert resultados.montar(rodada, "chd")["figuras"][0]["desatualizado"]


@pytest.mark.parametrize(("analise", "nomes"), [
    ("wordtree", ["wordtree_dor_both.png"]),
    ("keyness", ["keyness_classe_1.png", "keyness_papel_mae.png"]),
    ("associacoes", ["associacoes_dor.png"]),
    ("conceitos", ["conceitos_frequencia.png", "conceitos_rede.png"]),
    ("ngrams", ["bigramas.png", "trigramas.png"]),
    ("ppmi", ["ppmi_pares.png"]),
    ("yake", ["yake_keyphrases.png"]),
])
def test_montar_brings_the_figures_of_the_word_analyses(
    rodada: Rodada, analise: str, nomes: list[str],
) -> None:
    """RF-06 A figura de cada análise de palavras chega à tela com a descrição."""
    for nome in nomes:
        (rodada.saida / "extras").mkdir(exist_ok=True)
        (rodada.saida / "extras" / nome).write_bytes(b"x")
    figuras = resultados.montar(rodada, analise)["figuras"]
    assert [f["arquivo"] for f in figuras] == [f"extras/{n}" for n in nomes]
    assert all(f["titulo"] and f["descricao"] for f in figuras)


@pytest.mark.parametrize(("variante", "arquivos"), [
    ("wordtree_dor_both", ["wordtree_dor_both.png", "wordtree_dor_both.txt"]),
    ("ngrams_n2", ["bigramas.csv", "bigramas.png"]),
])
def test_montar_keeps_the_figure_in_its_variant(
    rodada: Rodada, variante: str, arquivos: list[str],
) -> None:
    """RF-06 Com vários pedidos, a figura fica no resultado do pedido dela."""
    pasta = rodada.saida / "extras"
    gravar(pasta / f"manifesto_extras_{variante}.json", {"data": DATA_DA_CHD})
    for nome in arquivos:
        gravar(pasta / nome, "x")
    lida, = resultados.montar(rodada, variante.split("_")[0])["variantes"]
    assert sorted(lida["arquivos"]) == [f"extras/{n}" for n in arquivos]


def test_montar_lists_kwic_variants(rodada: Rodada) -> None:
    """Cada busca guardada é uma variante com o arquivo dela."""
    pasta = rodada.saida / "kwic"
    for termo in ("dor", "medo"):
        gravar(pasta / f"manifesto_kwic_{termo}_lemma.json",
               {"data": DATA_DA_CHD, "parametros": {"query": termo}})
        gravar(pasta / f"kwic_{termo}_lemma.csv", "uci_id\n")
    variantes = resultados.montar(rodada, "kwic")["variantes"]
    assert {v["variante"]: v["arquivos"] for v in variantes} == {
        "dor_lemma": ["kwic/kwic_dor_lemma.csv"],
        "medo_lemma": ["kwic/kwic_medo_lemma.csv"]}


def test_montar_tells_the_colours_of_each_variant(rodada: Rodada) -> None:
    """RF-07 Cada resultado guardado diz as cores com que foi desenhado."""
    pasta = rodada.saida / "extras"
    trocadas = {**cores.ORIGINAL.para_json(), "principal": "#8a1c6b"}
    gravar(pasta / "manifesto_extras_ngrams_n2.json", {"data": DATA_DA_CHD})
    gravar(pasta / "manifesto_extras_ngrams_n3.json",
           {"data": DATA_DA_CHD, cores.CHAVE_DO_MANIFESTO: trocadas})
    variantes = resultados.montar(rodada, "ngrams")["variantes"]
    assert {v["variante"]: v["cores"] for v in variantes} == {
        "ngrams_n2": cores.ORIGINAL.para_json(), "ngrams_n3": trocadas}


def test_descrever_formas_tells_the_lists(rodada: Rodada) -> None:
    """A forma diz em quais listas da rodada ela está."""
    (rodada.pasta / "listas" / "synonyms.csv").write_text(
        "variante,canonico\nmedos,medo\n", encoding="utf-8")
    formas = resultados.descrever_formas(rodada)
    assert formas["total"] == 2
    assert {f["forma"]: f["listas"] for f in formas["formas"]} == {
        "dor": [], "medo": ["sinonimos"]}


def test_ler_tabela_pages_and_types(rodada: Rodada) -> None:
    """A tabela sai em partes, com o total e o tipo de cada coluna."""
    tabela = resultados.ler_tabela(
        rodada, "chd/characteristic_terms.csv", inicio=1, limite=1)
    assert tabela["linhas"] == [["1", "medo", "4.0", "-", "0", "1"]]
    assert tabela["total"] == 3
    assert tabela["tipos"] == ["numero", "texto", "numero", "texto", "numero",
                               "numero"]


@pytest.mark.parametrize(("arquivo", "erro"), [
    ("../rodada.json", RequisicaoInvalida),
    ("../listas/synonyms.csv", NaoEncontrado),
    ("/etc/hosts.csv", NaoEncontrado),
    ("nada.csv", NaoEncontrado),
    ("chd", RequisicaoInvalida),
])
def test_ler_tabela_stays_inside_the_output(
    rodada: Rodada, arquivo: str, erro: type[Exception],
) -> None:
    """Só CSV de dentro da saída abre."""
    with pytest.raises(erro):
        resultados.ler_tabela(rodada, arquivo)


@pytest.mark.parametrize(("inicio", "limite"), [(-1, 5), (0, 0), (0, 10**6)])
def test_ler_tabela_refuses_bad_page(
    rodada: Rodada, inicio: int, limite: int,
) -> None:
    """Página fora dos limites é recusada."""
    with pytest.raises(RequisicaoInvalida):
        resultados.ler_tabela(rodada, "forms.csv", inicio, limite)


def test_comparar_shows_only_what_differs(rodada: Rodada, estudo: Estudo) -> None:
    """Números, opções, listas e formas lado a lado."""
    # Arrange
    outra = rodadas.criar(estudo, "Dois")
    listas_da_rodada.gravar(outra, "stopwords", [{"palavra": "medo"}])
    listas_da_rodada.gravar(outra, "sinonimos",
                            [{"variante": "dores", "canonico": "dor"}])
    gravar_preparo(outra.saida, estudo.corpus, formas=(("dor", 9, 4),),
                   min_token_len=3)

    # Act
    lado = comparacao.comparar([rodada, outra])

    # Assert
    formas = next(n for n in lado["numeros"] if n["chave"] == "n_active_forms")
    assert formas["valores"] == [2, 1]
    assert [(o["comando"], o["nome"], o["valores"]) for o in lado["opcoes"]
            if o["comando"] == "prepare"] == [("prepare", "min_token_len", [1, 3])]
    assert not lado["listas"]["stopwords"]["iguais"]
    assert lado["listas"]["sinonimos"]["so_em_cada"] == [[], ["dores → dor"]]
    assert lado["listas"]["expressoes"]["iguais"]
    assert lado["formas"] == {"so_em_cada": [["medo"], []], "em_comum": 1}


def test_comparar_says_which_analysis_did_not_run(
    rodada: Rodada, estudo: Estudo,
) -> None:
    """CHD que falta numa rodada é "não rodada", e o padrão não é diferença."""
    outra = rodadas.criar(estudo, "Dois")
    gravar_preparo(outra.saida, estudo.corpus)
    gravar(rodada.saida / "chd" / "manifesto_chd.json", {
        "data": DATA_DA_CHD, "parametros": {
            "n_classes": 5, "selecao": "k", "nbcl_p1": 10, "stability": False}})
    opcoes = comparacao.comparar([rodada, outra])["opcoes"]
    assert [(o["nome"], o["valores"]) for o in opcoes] == [
        ("n_classes", [5, "não rodada"])]
    # com as duas rodadas, o padrão calado é igual ao padrão escrito
    gravar(outra.saida / "chd" / "manifesto_chd.json", {
        "data": DATA_DA_CHD, "parametros": {"n_classes": 5, "nbcl_p1": None}})
    assert comparacao.comparar([rodada, outra])["opcoes"] == []


def test_comparar_same_expression_with_another_form_differs(
    estudo: Estudo,
) -> None:
    """A mesma expressão que vira outra palavra não é a mesma lista."""
    um, outra = (rodadas.criar(estudo, nome) for nome in ("Um", "Dois"))
    for uma, forma in ((um, "sofrimento"), (outra, "")):
        listas_da_rodada.gravar(uma, "expressoes", [
            {"expressao": "dor forte", "forma": forma}])
    lado = comparacao.comparar([um, outra])["listas"]["expressoes"]
    assert not lado["iguais"]
    assert lado["so_em_cada"] == [["dor forte → sofrimento"], ["dor forte"]]


def test_comparar_needs_different_rounds(rodada: Rodada) -> None:
    """Uma rodada só, ou a mesma duas vezes, não se compara."""
    for escolhidas in ([rodada], [rodada, rodada]):
        with pytest.raises(RequisicaoInvalida):
            comparacao.comparar(escolhidas)


def test_medir_png_reads_the_size_from_the_header(tmp_path: Path) -> None:
    """A página guarda o lugar da figura antes de ela carregar."""
    figura = tmp_path / "f.png"
    figura.write_bytes(resultados.CABECALHO_DO_PNG + struct.pack(">II", 1600, 900))

    assert resultados.medir_png(figura) == {"largura": 1600, "altura": 900}


@pytest.mark.parametrize("dados", [
    b"", b"isto nao e uma imagem de verdade", resultados.CABECALHO_DO_PNG + b"\x00",
    resultados.CABECALHO_DO_PNG + struct.pack(">II", 0, 900),
])
def test_medir_png_ignores_a_broken_file(tmp_path: Path, dados: bytes) -> None:
    """Figura cortada ou de outro formato aparece sem medida, e não com erro."""
    figura = tmp_path / "f.png"
    figura.write_bytes(dados)

    assert resultados.medir_png(figura) is None
    assert resultados.medir_png(tmp_path / "sumiu.png") is None


def test_new_figures_have_title_and_variable(rodada: Rodada) -> None:
    """RF-06 A figura por variável diz de qual ela é, e a do KWIC fica na busca."""
    gravar(rodada.saida / "uce_meta.csv", "uce_id;uci_id;dor/alta\n")
    for nome in ("lda/lda_palavras.png", "lda/lda_topicos_por_dor_alta.png",
                 "afc_spec/specificities_dor_alta.png"):
        gravar(rodada.saida / nome, "png")
    fichas = {f["arquivo"]: f for analise in ("lda", "afc_spec")
              for f in resultados.montar(rodada, analise)["figuras"]}
    assert {nome: f["variavel"] for nome, f in fichas.items()} == {
        "lda/lda_palavras.png": None, "lda/lda_topicos_por_dor_alta.png": "dor/alta",
        "afc_spec/specificities_dor_alta.png": "dor_alta"}
    assert fichas["lda/lda_palavras.png"]["titulo"] == "Palavras de cada tópico"
