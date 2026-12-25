# Requisitos: RN-26, RNF-08
"""Testes do chd_tabelas.py: divisões do dendrograma e estabilidade por par."""

from __future__ import annotations

from pathlib import Path

from labiialex_pipeline import chd_tabelas

#: Raiz dividida em (classes 1 e 3) e (classe 2), e depois 1 de 3.
ARVORE = [
    {"children": [1, 2], "chi2": 90.123456, "size": 10, "order": 1},
    {"children": [3, 4], "chi2": 40.0, "size": 7, "order": 2},
    {"children": None, "chi2": None, "size": 3, "order": 0, "label": 2},
    {"children": None, "chi2": None, "size": 5, "order": 0, "label": 3},
    {"children": None, "chi2": None, "size": 2, "order": 0, "label": 1},
]


def test_gravar_divisoes_escreve_as_classes_de_cada_lado(tmp_path: Path) -> None:
    caminho = tmp_path / "divisoes.csv"
    chd_tabelas.gravar_divisoes(ARVORE, caminho)
    assert caminho.read_text(encoding="utf-8") == (
        "ordem;qui2;lado_a;lado_b;n_a;n_b\n1;90.1235;1 3;2;7;3\n2;40.0;3;1;5;2\n")


def test_listar_divisoes_segue_a_ordem_e_nao_a_posicao_do_no() -> None:
    trocada = [dict(no) for no in ARVORE]
    trocada[0]["order"], trocada[1]["order"] = 2, 1
    assert [d.ordem for d in chd_tabelas.listar_divisoes(trocada)] == [1, 2]


def test_gravar_divisoes_de_corpus_sem_divisao_so_tem_o_cabecalho(
    tmp_path: Path,
) -> None:
    caminho = tmp_path / "divisoes.csv"
    chd_tabelas.gravar_divisoes(
        [{"children": None, "chi2": None, "size": 4, "order": 0, "label": 1}], caminho)
    assert caminho.read_text(encoding="utf-8") == "ordem;qui2;lado_a;lado_b;n_a;n_b\n"


def test_gravar_pares_deixa_vazio_o_par_sem_medida(tmp_path: Path) -> None:
    caminho = tmp_path / "estabilidade_pares.csv"
    chd_tabelas.gravar_pares({(1, 2): 0.75004, (1, 1): None}, caminho)
    assert caminho.read_text(encoding="utf-8") == (
        "classe_a;classe_b;proporcao\n1;1;\n1;2;0.75\n")
