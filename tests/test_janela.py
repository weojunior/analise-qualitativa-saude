# Requisitos: RN-42, RNF-03
"""Testes do núcleo da janela deslizante (labiialex_pipeline/janela.py).

As contagens são conferidas contra o R base em ``tests/fixtures/janela``
(script ``r/janela_reference.R``, ``stats::filter`` conferido por ``embed``):
87 lemas inventados em 3 UCIs, tamanho 10 e passo 3, nos modos por UCI e
global, com a cobertura de cada unidade.
"""

from __future__ import annotations

import csv
import unicodedata
from pathlib import Path

import pytest

from labiialex_pipeline.errors import JanelaError, PipelineError
from labiialex_pipeline.janela import (
    COLUNAS,
    MAX_TERMOS,
    MODO_GLOBAL,
    MODO_POR_UCI,
    calcular_janelas,
    limites_das_janelas,
    linhas_do_csv,
    resolver_termos,
    separar_termos,
    validar_tamanho_e_passo,
)

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "janela"
#: Parâmetros do fixture (constantes do topo do script R).
TAMANHO = 10
PASSO = 3
TERMOS = ("bórnia", "cálvio", "dêmula")
#: Tolerância da proporção, uma divisão de inteiros.
TOLERANCIA = 1e-12


def _ler(nome: str) -> list[dict[str, str]]:
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _unidades() -> list[tuple[str, list[str]]]:
    """A sequência do fixture agrupada por UCI, na ordem do arquivo."""
    unidades: dict[str, list[str]] = {}
    for linha in _ler("sequencia.csv"):
        unidades.setdefault(linha["uci_id"], []).append(linha["lema"])
    return list(unidades.items())


def _comparar(obtido: list[tuple], esperado: list[dict[str, str]]) -> None:
    assert len(obtido) == len(esperado)
    for linha, ref in zip(obtido, esperado):
        dado = dict(zip(COLUNAS, linha))
        for coluna in COLUNAS:
            if coluna == "proporcao":
                assert float(dado[coluna]) == pytest.approx(
                    float(ref[coluna]), abs=TOLERANCIA)
            else:
                assert str(dado[coluna]) == ref[coluna], (coluna, ref)


@pytest.mark.parametrize(
    ("modo", "arquivo"),
    [(MODO_POR_UCI, "janela_r_por_uci.csv"), (MODO_GLOBAL, "janela_r_global.csv")],
)
def test_calcular_janelas_igual_ao_r_nos_dois_modos(modo: str, arquivo: str) -> None:
    """RN-42 As linhas dos dois modos são iguais às do R, proporção a 1e-12."""
    # Act
    resultado = calcular_janelas(_unidades(), TERMOS, TAMANHO, PASSO, modo)

    # Assert
    _comparar(linhas_do_csv(resultado), _ler(arquivo))


def test_calcular_janelas_cobertura_igual_a_do_r() -> None:
    """RN-42 A cobertura de cada unidade é igual à do R."""
    # Arrange
    esperado = _ler("cobertura_r.csv")

    # Act
    por_uci = calcular_janelas(_unidades(), TERMOS, TAMANHO, PASSO, MODO_POR_UCI)
    global_ = calcular_janelas(_unidades(), TERMOS, TAMANHO, PASSO, MODO_GLOBAL)

    # Assert
    obtido = [(MODO_POR_UCI, c) for c in por_uci.cobertura] + [
        (MODO_GLOBAL, c) for c in global_.cobertura]
    assert len(obtido) == len(esperado)
    for (modo, cob), ref in zip(obtido, esperado):
        assert modo == ref["modo"]
        assert cob.uci_id == ref["uci_id"]
        assert cob.n_lemas == int(ref["n_lemas"])
        assert cob.n_janelas == int(ref["n_janelas"])
        assert int(cob.janela_unica) == int(ref["janela_unica"])
        assert cob.lemas_cobertos == int(ref["lemas_cobertos"])
        assert cob.lemas_nao_cobertos == int(ref["lemas_nao_cobertos"])


def test_calcular_janelas_iscas_sem_acento_nao_contam() -> None:
    """RN-42 O casamento é pelo lema exato, sem dobrar acento."""
    # Arrange: só as iscas do fixture, nenhuma igual aos termos
    unidades = [("A", ["bornia", "bórnio", "calvio", "demula"])]

    # Act
    resultado = calcular_janelas(unidades, TERMOS, 4, 1, MODO_POR_UCI)

    # Assert
    assert [j.contagens for j in resultado.janelas] == [(0, 0, 0)]


def test_calcular_janelas_global_registra_as_fronteiras() -> None:
    # Act
    resultado = calcular_janelas(_unidades(), TERMOS, TAMANHO, PASSO, MODO_GLOBAL)

    # Assert
    assert [(f.uci_id, f.inicio, f.fim) for f in resultado.fronteiras] == [
        ("SIN01", 1, 41), ("SIN02", 42, 48), ("SIN03", 49, 87)]
    assert resultado.n_janelas_que_atravessam == 5


def test_calcular_janelas_por_uci_nao_atravessa_e_tem_as_fronteiras() -> None:
    # Act
    resultado = calcular_janelas(_unidades(), TERMOS, TAMANHO, PASSO, MODO_POR_UCI)

    # Assert
    assert {j.uci_id for j in resultado.janelas} == {"SIN01", "SIN02", "SIN03"}
    assert resultado.n_janelas_que_atravessam == 0
    assert len(resultado.fronteiras) == 3


def test_calcular_janelas_uci_sem_lema_fica_sem_janela() -> None:
    """RN-42 UCI sem lema ativo não tem janela, e a menor vira janela única."""
    # Arrange
    unidades = [("A", ["x", "bórnia"]), ("B", []), ("C", ["bórnia"])]

    # Act
    resultado = calcular_janelas(unidades, ("bórnia",), 2, 1, MODO_POR_UCI)

    # Assert
    assert [(j.uci_id, j.inicio, j.fim) for j in resultado.janelas] == [
        ("A", 1, 2), ("C", 1, 1)]
    vazia = resultado.cobertura[1]
    assert (vazia.n_lemas, vazia.n_janelas, vazia.janela_unica) == (0, 0, False)
    assert resultado.cobertura[2].janela_unica is True


def test_calcular_janelas_sem_lema_nenhum_para() -> None:
    with pytest.raises(JanelaError, match="nenhum lema ativo"):
        calcular_janelas([("A", []), ("B", [])], ("x",), 2, 1, MODO_POR_UCI)


def test_calcular_janelas_global_menor_que_a_janela_vira_janela_unica() -> None:
    # Arrange
    unidades = [("A", ["t", "x"]), ("B", ["t"])]

    # Act
    resultado = calcular_janelas(unidades, ("t",), 10, 2, MODO_GLOBAL)

    # Assert
    linhas = linhas_do_csv(resultado)
    assert linhas == [("A|B", 1, 1, 3, "t", 2, repr(2 / 3), 1)]
    assert resultado.cobertura[0].janela_unica is True


@pytest.mark.parametrize(
    ("n", "tamanho", "passo", "esperado"),
    [
        (0, 3, 1, []),
        (2, 3, 1, [(1, 2)]),
        (3, 3, 1, [(1, 3)]),
        (5, 3, 3, [(1, 3)]),
        (6, 3, 3, [(1, 3), (4, 6)]),
        (7, 3, 2, [(1, 3), (3, 5), (5, 7)]),
    ],
)
def test_limites_das_janelas_so_inteiras_em_base_1(
    n: int, tamanho: int, passo: int, esperado: list[tuple[int, int]],
) -> None:
    assert limites_das_janelas(n, tamanho, passo) == esperado


def test_calcular_janelas_n_igual_ao_tamanho_nao_e_janela_unica() -> None:
    # Act
    resultado = calcular_janelas([("A", ["t"] * 3)], ("t",), 3, 1, MODO_POR_UCI)

    # Assert
    cob = resultado.cobertura[0]
    assert (cob.n_janelas, cob.janela_unica, cob.lemas_nao_cobertos) == (1, False, 0)


def test_calcular_janelas_contagem_igual_ao_laco_por_fatia() -> None:
    # Arrange: sequência com o termo em posições irregulares
    lemas = [("t" if i % 7 in (0, 3) else "x") for i in range(53)]

    # Act
    resultado = calcular_janelas([("A", lemas)], ("t",), 9, 4, MODO_POR_UCI)

    # Assert
    for janela in resultado.janelas:
        fatia = lemas[janela.inicio - 1: janela.fim]
        assert janela.contagens == (fatia.count("t"),)


def test_calcular_janelas_compara_os_termos_em_nfc() -> None:
    # Arrange: o lema em NFD casa com o termo em NFC
    nfd = unicodedata.normalize("NFD", "bórnia")

    # Act
    resultado = calcular_janelas([("A", [nfd, "x"])], ("bórnia",), 2, 1,
                                 MODO_POR_UCI)

    # Assert
    assert resultado.janelas[0].contagens == (1,)


def test_linhas_do_csv_proporcao_zero_sem_sinal() -> None:
    # Act
    resultado = calcular_janelas([("A", ["x", "y"])], ("t",), 2, 1, MODO_POR_UCI)

    # Assert
    assert linhas_do_csv(resultado) == [("A", 1, 1, 2, "t", 0, "0.0", 0)]


@pytest.mark.parametrize(
    ("tamanho", "passo", "trecho"),
    [(0, 1, "--tamanho"), (3, 0, "--passo"), (3, 4, "maior que o --tamanho")],
)
def test_validar_tamanho_e_passo_recusa_valor_invalido(
    tamanho: int, passo: int, trecho: str,
) -> None:
    with pytest.raises(JanelaError, match=trecho):
        validar_tamanho_e_passo(tamanho, passo)


def test_validar_tamanho_e_passo_aceita_passo_igual_ao_tamanho() -> None:
    validar_tamanho_e_passo(5, 5)


def test_janela_error_e_erro_do_pipeline() -> None:
    assert issubclass(JanelaError, PipelineError)


def test_separar_termos_tira_espacos_vazios_e_poe_em_nfc() -> None:
    # Arrange
    texto = " " + unicodedata.normalize("NFD", "saúde") + " ,, dor ,"

    # Act
    termos = separar_termos(texto)

    # Assert
    assert termos == ["saúde", "dor"]


@pytest.mark.parametrize("texto", ["", " , ,"])
def test_separar_termos_sem_termo_para(texto: str) -> None:
    with pytest.raises(JanelaError, match="--termos"):
        separar_termos(texto)


def test_separar_termos_mais_de_seis_para() -> None:
    texto = ",".join(f"t{i}" for i in range(MAX_TERMOS + 1))
    with pytest.raises(JanelaError, match=f"até {MAX_TERMOS}"):
        separar_termos(texto)


def test_resolver_termos_avisa_fora_e_repetido() -> None:
    # Arrange
    resolver = {"Dores": "dor", "dor": "dor", "fome": "fome", "zz": "zz"}.get

    # Act
    resolvidos, avisos = resolver_termos(
        ["Dores", "zz", "dor", "fome"], resolver, {"dor", "fome", "x"})

    # Assert
    assert [(r.termo, r.forma) for r in resolvidos] == [
        ("Dores", "dor"), ("fome", "fome")]
    assert len(avisos) == 2
    assert "fora dos lemas ativos" in avisos[0]
    assert "repete" in avisos[1]


def test_resolver_termos_todos_fora_para() -> None:
    with pytest.raises(JanelaError, match="nenhum dos termos"):
        resolver_termos(["a", "b"], lambda t: t, {"x"})
