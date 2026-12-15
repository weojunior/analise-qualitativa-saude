# Requisitos: RN-25, RNF-08
"""Testes da associação e da rede de bigramas e trigramas (RN-25).

A referência é o que o ``r/ngram_assoc_reference.R`` calcula por laço
explícito sobre as sequências sintéticas de ``entrada_formas.csv``. O teste usa
a sequência do fixture como entrada pronta e roda sem o R. Outro teste liga a
mesma sequência, passada por ``Uce``, às contagens do ``extras.ngram_counts``.
"""

from __future__ import annotations

import math
import unicodedata
from pathlib import Path

import pandas as pd
import pytest

from labiialex_pipeline import extras
from labiialex_pipeline.corpus import Uce
from labiialex_pipeline.errors import NgramaError
from labiialex_pipeline.ngramas_rede import (
    MIN_FREQ_PADRAO,
    AssociacaoNgrama,
    arestas_da_rede,
    associar_ngramas,
    g2_tabela,
    rotulo_ngrama,
    selecionar_ngramas,
    sequencias_das_uces,
    validar_opcoes,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "ngramas"
#: Tolerância absoluta da comparação com o R.
TOLERANCIA = 1e-10
#: ``g2`` de ``sigm piro`` calculado à mão no README do fixture (6 casas).
G2_A_MAO_SIGM_PIRO = 13.289257
#: Pares que só se formam atravessando UCE, listados no README do fixture.
PARES_ENTRE_UCES = (
    "delta beta", "omic piro", "lamb zeta", "lamb ônix", "zeta taum", "lamb epsi",
)


def _sequencias() -> list[list[str]]:
    """Sequência de formas de cada UCE do fixture, na ordem do texto."""
    entrada = pd.read_csv(FIXTURES / "entrada_formas.csv", sep=";",
                          encoding="utf-8", dtype={"uce": str, "forma": str})
    entrada = entrada.sort_values(["uce", "posicao"], kind="stable")
    return [grupo["forma"].tolist()
            for _, grupo in entrada.groupby("uce", sort=False)]


def _referencia(nome: str) -> pd.DataFrame:
    """CSV do R (``bigramas`` ou ``trigramas``), na ordem do arquivo."""
    return pd.read_csv(FIXTURES / f"{nome}.csv", sep=";", encoding="utf-8",
                       dtype={"ngrama": str})


def _por_rotulo(associacoes: list[AssociacaoNgrama]) -> dict[str, AssociacaoNgrama]:
    """Associações indexadas pelo rótulo do n-grama."""
    return {rotulo_ngrama(a.ngrama): a for a in associacoes}


# ------------------------------------------------------- igualdade com o R


def test_associar_bigramas_equals_r_reference() -> None:
    """RN-25 Contagens, margens, tabela 2x2, PMI e G2 iguais aos do R."""
    # Arrange
    referencia = _referencia("bigramas")

    # Act
    associacoes = associar_ngramas(_sequencias(), 2)

    # Assert: mesma lista, na mesma ordem de bytes
    assert [rotulo_ngrama(a.ngrama) for a in associacoes] == list(
        referencia["ngrama"])
    for a, (_, linha) in zip(associacoes, referencia.iterrows()):
        assert a.total == linha["N"]
        assert a.frequencia == linha["f_xy"]
        assert a.margens == (linha["f_x_"], linha["f__y"])
        assert a.tabela == (linha["o11"], linha["o12"], linha["o21"], linha["o22"])
        assert a.pmi == pytest.approx(linha["pmi"], rel=0, abs=TOLERANCIA)
        assert a.g2 == pytest.approx(linha["g2"], rel=0, abs=TOLERANCIA)


def test_associar_trigramas_equals_r_reference() -> None:
    """RN-25 Contagens, margens por posição e PMI iguais aos do R, sem G2."""
    # Arrange
    referencia = _referencia("trigramas")

    # Act
    associacoes = associar_ngramas(_sequencias(), 3)

    # Assert
    assert [rotulo_ngrama(a.ngrama) for a in associacoes] == list(
        referencia["ngrama"])
    for a, (_, linha) in zip(associacoes, referencia.iterrows()):
        assert a.total == linha["N"]
        assert a.frequencia == linha["f_xyz"]
        assert a.margens == (linha["f_x__"], linha["f__y_"], linha["f___z"])
        assert a.pmi == pytest.approx(linha["pmi"], rel=0, abs=TOLERANCIA)
        assert a.tabela is None
        assert a.g2 is None


def test_associar_bigramas_g2_matches_hand_computed_case() -> None:
    """RN-25 O G2 de ``sigm piro`` bate com o cálculo à mão do README."""
    # Act
    sigm_piro = _por_rotulo(associar_ngramas(_sequencias(), 2))["sigm piro"]

    # Assert
    assert sigm_piro.tabela == (2, 1, 0, 51)
    assert sigm_piro.g2 == pytest.approx(G2_A_MAO_SIGM_PIRO, rel=0, abs=1e-6)
    assert sigm_piro.pmi == pytest.approx(math.log2(18), rel=0, abs=TOLERANCIA)


def test_g2_tabela_treats_zero_cell_as_zero() -> None:
    """RN-25 0 ln 0 = 0: célula vazia não dá NaN nem infinito."""
    # Act
    g2 = g2_tabela(2, 1, 0, 51)

    # Assert
    assert math.isfinite(g2)
    esperado = 2 * (2 * math.log(18) + math.log(9 / 26) + 51 * math.log(27 / 26))
    assert g2 == pytest.approx(esperado, rel=0, abs=TOLERANCIA)


def test_g2_tabela_of_independent_table_is_zero() -> None:
    """RN-25 Tabela com O igual a E dá G2 zero, sem corte nem ajuste."""
    # Act
    g2 = g2_tabela(1, 1, 1, 1)

    # Assert
    assert g2 == pytest.approx(0.0, rel=0, abs=TOLERANCIA)


def test_associar_ngramas_does_not_cross_uce() -> None:
    """RN-25 Par que só se forma atravessando UCE não conta."""
    # Act
    rotulos = set(_por_rotulo(associar_ngramas(_sequencias(), 2)))
    concatenada = set(_por_rotulo(associar_ngramas([sum(_sequencias(), [])], 2)))

    # Assert
    for par in PARES_ENTRE_UCES:
        assert par not in rotulos
        assert par in concatenada


def test_associar_ngramas_with_short_uces_counts_only_full_windows() -> None:
    """RN-25 UCE mais curta que n não gera n-grama nem posição."""
    # Act
    associacoes = associar_ngramas([["ana"], [], ["ana", "bia", "cris"]], 3)

    # Assert
    assert [(a.ngrama, a.total, a.frequencia) for a in associacoes] == [
        (("ana", "bia", "cris"), 1, 1),
    ]


def test_associar_ngramas_without_ngrams_returns_empty_list() -> None:
    # Act
    associacoes = associar_ngramas([["ana"], []], 2)

    # Assert
    assert associacoes == []


# ------------------------------------- ligação com a contagem do pipeline


@pytest.mark.parametrize("n", [2, 3])
def test_associar_ngramas_counts_equal_extras_ngram_counts(n: int) -> None:
    """RN-25 A sequência das UCEs dá as mesmas contagens do ``ngram_counts``.

    As formas do fixture entram como ``active_lemmas`` de ``Uce``, a mesma
    sequência que o ``run_extras.py --what ngrams`` conta.
    """
    # Arrange
    uces = [Uce(uci_id="SIN01", index=i, text=" ".join(seq), active_lemmas=seq)
            for i, seq in enumerate(_sequencias())]

    # Act
    associacoes = associar_ngramas(sequencias_das_uces(uces), n)

    # Assert
    contagens = extras.ngram_counts(uces, n=n)
    assert {a.ngrama: a.frequencia for a in associacoes} == dict(contagens)
    assert {a.total for a in associacoes} == {sum(contagens.values())}


def test_sequencias_das_uces_returns_active_lemmas_in_order() -> None:
    # Arrange
    uces = [Uce(uci_id="A", index=0, text="", active_lemmas=["ana", "bia"]),
            Uce(uci_id="A", index=1, text="", active_lemmas=[])]

    # Act
    sequencias = sequencias_das_uces(uces)

    # Assert
    assert sequencias == [["ana", "bia"], []]


# ------------------------------------------------------ validação das opções


@pytest.mark.parametrize(
    ("n", "indice", "trecho"),
    [(1, "pmi", "--n"), (4, "frequencia", "--n"), (2, "dice", "--indice"),
     (3, "g2", "g2")],
    ids=["n-1", "n-4", "indice-desconhecido", "g2-em-trigramas"],
)
def test_validar_opcoes_rejects_invalid_combination(
    n: int, indice: str, trecho: str,
) -> None:
    """RNF-08 n fora de 2 e 3, índice desconhecido e G2 em trigramas."""
    # Act
    with pytest.raises(NgramaError, match=trecho):
        validar_opcoes(n, indice)


@pytest.mark.parametrize(
    ("n", "indice"),
    [(2, "frequencia"), (2, "pmi"), (2, "g2"), (3, "frequencia"), (3, "pmi")],
)
def test_validar_opcoes_accepts_valid_combination(n: int, indice: str) -> None:
    # Act
    validar_opcoes(n, indice)


# ---------------------------------------------------- seleção para a rede


def test_selecionar_ngramas_drops_rare_and_keeps_top_by_index() -> None:
    """RN-25 Frequência mínima antes do corte, depois os K de maior índice."""
    # Arrange
    associacoes = associar_ngramas(_sequencias(), 2)

    # Act
    selecionados = selecionar_ngramas(associacoes, "pmi", 5, MIN_FREQ_PADRAO)

    # Assert: os 5 maiores PMI do bigramas.csv do R com f_xy >= 2. Os raros
    # gama kapa (PMI 3,75) e delta epsi (3,43) ficam fora
    assert [rotulo_ngrama(a.ngrama) for a in selecionados] == [
        "sigm piro", "kapa lamb", "delta omic", "piro kapa", "zeta ônix"]
    assert all(a.frequencia >= MIN_FREQ_PADRAO for a in selecionados)
    assert [a.pmi for a in selecionados] == sorted(
        (a.pmi for a in selecionados), reverse=True)


def test_selecionar_ngramas_default_min_freq_is_two() -> None:
    # Assert
    assert MIN_FREQ_PADRAO == 2


def test_selecionar_ngramas_with_min_freq_one_keeps_rare_ngram() -> None:
    """RN-25 Sem o filtro, o bigrama raro de PMI alto entra na rede."""
    # Arrange
    associacoes = associar_ngramas(_sequencias(), 2)

    # Act
    com_filtro = selecionar_ngramas(associacoes, "pmi", 3, 2)
    sem_filtro = selecionar_ngramas(associacoes, "pmi", 3, 1)

    # Assert
    assert min(a.frequencia for a in sem_filtro) == 1
    assert min(a.frequencia for a in com_filtro) >= 2


def test_selecionar_ngramas_breaks_tie_by_nfc_label() -> None:
    """RN-25 No empate do índice decide o n-grama em ordem alfabética (NFC).

    ``ônix`` chega em NFD e mesmo assim fica depois de ``zeta``, como em NFC.
    """
    # Arrange: três bigramas de frequência 2
    onix = unicodedata.normalize("NFD", "ônix")
    sequencias = [["zeta", "beta"], ["zeta", "beta"], [onix, "alfa"],
                  [onix, "alfa"], ["beta", "gama"], ["beta", "gama"]]
    associacoes = associar_ngramas(sequencias, 2)

    # Act
    selecionados = selecionar_ngramas(associacoes, "frequencia", 2, 2)

    # Assert
    assert [rotulo_ngrama(a.ngrama) for a in selecionados] == [
        "beta gama", "zeta beta"]


def test_selecionar_ngramas_returns_empty_when_nothing_reaches_min_freq() -> None:
    # Arrange
    associacoes = associar_ngramas([["ana", "bia"]], 2)

    # Act
    selecionados = selecionar_ngramas(associacoes, "frequencia", 10, 2)

    # Assert
    assert selecionados == []


@pytest.mark.parametrize(
    ("n", "indice", "vazia"),
    [(2, "dice", True), (2, "dice", False), (3, "g2", False)],
    ids=["desconhecido-lista-vazia", "desconhecido-com-ngramas",
         "g2-em-trigramas"],
)
def test_selecionar_ngramas_validates_index_even_without_candidates(
    n: int, indice: str, vazia: bool,
) -> None:
    """RNF-08 O índice é conferido antes do filtro, mesmo sem candidato.

    Com a lista vazia não há tamanho de n-grama, e só o nome é conferido.
    """
    # Arrange: com min_freq 99 nenhum n-grama chega ao filtro
    associacoes = [] if vazia else associar_ngramas(_sequencias(), n)

    # Act
    with pytest.raises(NgramaError, match=indice):
        selecionar_ngramas(associacoes, indice, 5, 99)


@pytest.mark.parametrize(("top", "min_freq"), [(0, 2), (5, 0)])
def test_selecionar_ngramas_rejects_non_positive_limits(
    top: int, min_freq: int,
) -> None:
    """RNF-08 K e frequência mínima menores que 1 param com ``NgramaError``."""
    # Arrange
    associacoes = associar_ngramas(_sequencias(), 2)

    # Act
    with pytest.raises(NgramaError):
        selecionar_ngramas(associacoes, "frequencia", top, min_freq)


def test_rotulo_ngrama_is_nfc() -> None:
    """RN-25 O rótulo do CSV sai em NFC, como os nós da rede."""
    # Act
    rotulo = rotulo_ngrama([unicodedata.normalize("NFD", "ônix"), "zeta"])

    # Assert
    assert rotulo == unicodedata.normalize("NFC", "ônix zeta")


def test_associacao_indice_reads_the_named_value() -> None:
    # Arrange
    sigm_piro = _por_rotulo(associar_ngramas(_sequencias(), 2))["sigm piro"]

    # Act and Assert
    assert sigm_piro.indice("frequencia") == 2
    assert sigm_piro.indice("pmi") == sigm_piro.pmi
    assert sigm_piro.indice("g2") == sigm_piro.g2


# ------------------------------------------------------------ arestas


def test_arestas_da_rede_of_bigrams_are_directed_with_the_index() -> None:
    """RN-25 Bigrama x y vira a aresta x para y com o valor do índice."""
    # Arrange
    associacoes = associar_ngramas([["ana", "bia"], ["ana", "bia"], ["bia", "ana"]], 2)

    # Act
    arestas = arestas_da_rede(associacoes, "frequencia")

    # Assert
    assert arestas == [("ana", "bia", 2.0), ("bia", "ana", 1.0)]


def test_arestas_da_rede_of_trigrams_sums_weight_on_each_edge() -> None:
    """RN-25 Trigrama x y z soma o peso em x para y e em y para z."""
    # Arrange: ana bia cris (2 vezes) e bia cris ana (1 vez)
    sequencias = [["ana", "bia", "cris"], ["ana", "bia", "cris"],
                  ["bia", "cris", "ana"]]
    associacoes = associar_ngramas(sequencias, 3)

    # Act
    arestas = arestas_da_rede(associacoes, "frequencia")

    # Assert: bia para cris recebe 2 + 1
    assert arestas == [("ana", "bia", 2.0), ("bia", "cris", 3.0),
                       ("cris", "ana", 1.0)]


def test_arestas_da_rede_without_ngrams_is_empty() -> None:
    # Act
    arestas = arestas_da_rede([], "pmi")

    # Assert
    assert arestas == []


def test_selecionar_ngramas_breaks_g2_tie_of_transposed_tables_by_label() -> None:
    """RN-25 Tabelas transpostas têm o mesmo G2, e o empate vai pelo rótulo.

    ``aa bb`` tem a tabela (4, 1, 2, 10) e ``zz yy`` a (4, 2, 1, 10), com
    N = 17. Somadas em ordem fixa, as quatro células davam G2 diferentes em
    1 ulp, e o ``zz yy`` passava à frente.
    """
    # Arrange: 4 aa bb, 1 aa cc, 2 dd bb; 4 zz yy, 2 zz ww, 1 vv yy; 3 gg hh
    sequencias = ([["aa", "bb"]] * 4 + [["aa", "cc"]] + [["dd", "bb"]] * 2
                  + [["zz", "yy"]] * 4 + [["zz", "ww"]] * 2 + [["vv", "yy"]]
                  + [["gg", "hh"]] * 3)
    associacoes = _por_rotulo(associar_ngramas(sequencias, 2))

    # Act
    selecionados = selecionar_ngramas(associacoes.values(), "g2", 2, 2)

    # Assert
    assert associacoes["aa bb"].tabela == (4, 1, 2, 10)
    assert associacoes["zz yy"].tabela == (4, 2, 1, 10)
    assert associacoes["aa bb"].g2 == associacoes["zz yy"].g2
    assert [rotulo_ngrama(a.ngrama) for a in selecionados] == ["gg hh", "aa bb"]
