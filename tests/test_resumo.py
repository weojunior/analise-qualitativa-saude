# Requisitos: RN-31
"""Testes do resumo extrativo por tema (labiialex_pipeline/resumo.py).

A referência é o que o ``r/resumo_reference.R`` calcula por laço explícito
sobre as frases sintéticas de ``tests/fixtures/resumo``: Dice entre os
conjuntos de lemas, PageRank de 30 iterações, sobreposição com os termos do
tema e escore, de todas as frases, sem corte. O teste roda sem o R.
"""

from __future__ import annotations

import csv
import io
import unicodedata
from pathlib import Path
from random import Random

import numpy as np
import pytest

from labiialex_pipeline.errors import ConfigError
from labiialex_pipeline.reinert import CharacteristicTerm
from labiialex_pipeline.resumo import (
    AMORTECIMENTO,
    COLUNAS_DO_RESUMO,
    N_ITERACOES,
    N_TERMOS_DO_TEMA,
    FraseCandidata,
    FrasePontuada,
    matriz_de_similaridade,
    matriz_de_transicao,
    montar_candidatas,
    ordenar_frases,
    pagerank,
    pontuar_frases,
    selecionar_frases,
    termos_do_tema,
    texto_do_csv,
)

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "resumo"
#: Tolerância da igualdade com o R nos valores reais.
TOLERANCIA_R = 1e-10
#: Tolerância das contas feitas à mão no README do fixture.
TOLERANCIA_MAO = 1e-12


def _ler(nome: str) -> list[dict[str, str]]:
    """Linhas de um CSV do fixture, com o cabeçalho como chave."""
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _frases_por_tema() -> dict[str, list[FraseCandidata]]:
    """Frases do ``frases.csv`` por tema, na ordem do arquivo."""
    por_tema: dict[str, list[FraseCandidata]] = {}
    for linha in _ler("frases.csv"):
        por_tema.setdefault(linha["tema"], []).append(FraseCandidata(
            uce_id=linha["uce_id"], posicao=int(linha["posicao"]),
            texto=linha["lemas"], lemas=tuple(linha["lemas"].split(" "))))
    return por_tema


def _termos_por_tema() -> dict[str, list[str]]:
    """Termos do ``termos.csv`` por tema, na ordem do arquivo."""
    por_tema: dict[str, list[str]] = {}
    for linha in _ler("termos.csv"):
        por_tema.setdefault(linha["tema"], []).append(linha["termo"])
    return por_tema


def _pontuadas_por_tema() -> dict[str, list[FrasePontuada]]:
    """Frases pontuadas de cada tema do fixture, na ordem do arquivo."""
    termos = _termos_por_tema()
    return {tema: pontuar_frases(frases, termos[tema])
            for tema, frases in _frases_por_tema().items()}


def _referencia_por_tema() -> dict[str, list[dict[str, str]]]:
    """Linhas do ``resumo_r.csv`` por tema, na ordem do arquivo."""
    por_tema: dict[str, list[dict[str, str]]] = {}
    for linha in _ler("resumo_r.csv"):
        por_tema.setdefault(linha["tema"], []).append(linha)
    return por_tema


def _frase(uce_id: str, posicao: int, *lemas: str) -> FraseCandidata:
    """Frase candidata cujo texto é a própria lista de lemas."""
    return FraseCandidata(uce_id=uce_id, posicao=posicao, texto=" ".join(lemas),
                          lemas=tuple(lemas))


def _pagerank_em_laco(conjuntos: list[frozenset[str]]) -> list[float]:
    """PageRank pela mesma conta do R, frase a frase, em Python puro."""
    n = len(conjuntos)
    s = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j:
                den = len(conjuntos[i]) + len(conjuntos[j])
                s[i][j] = 2 * len(conjuntos[i] & conjuntos[j]) / den
    p = [[0.0] * n for _ in range(n)]
    for i in range(n):
        soma = 0.0
        for j in range(n):
            soma = soma + s[i][j]
        for j in range(n):
            p[i][j] = s[i][j] / soma if soma > 0 else 1 / n
    r = [1 / n] * n
    teleporte = (1 - AMORTECIMENTO) / n
    for _ in range(N_ITERACOES):
        novo = []
        for j in range(n):
            soma = 0.0
            for i in range(n):
                soma = soma + p[i][j] * r[i]
            novo.append(teleporte + AMORTECIMENTO * soma)
        r = novo
    return r


# ------------------------------------------------------------ igualdade com o R


def test_pontuar_frases_matches_r_reference_within_tolerance() -> None:
    """RN-31 PageRank, sobreposição e escore iguais aos do R a 1e-10."""
    # Arrange
    referencia = _referencia_por_tema()

    # Act
    pontuadas = _pontuadas_por_tema()

    # Assert
    assert list(pontuadas) == list(referencia)
    for tema, linhas in referencia.items():
        assert len(pontuadas[tema]) == len(linhas)
        for p, linha in zip(pontuadas[tema], linhas):
            assert p.candidata.uce_id == linha["uce_id"]
            assert p.candidata.posicao == int(linha["posicao"])
            assert p.pagerank == pytest.approx(float(linha["pagerank"]),
                                               abs=TOLERANCIA_R, rel=0)
            assert p.sobreposicao == pytest.approx(
                float(linha["sobreposicao"]), abs=TOLERANCIA_R, rel=0)
            assert p.escore == pytest.approx(float(linha["escore"]),
                                             abs=TOLERANCIA_R, rel=0)


def test_pontuar_frases_matches_r_lemma_count_and_matched_terms_exactly() -> None:
    # Arrange
    referencia = _referencia_por_tema()

    # Act
    pontuadas = _pontuadas_por_tema()

    # Assert
    for tema, linhas in referencia.items():
        for p, linha in zip(pontuadas[tema], linhas):
            assert p.n_lemas == int(linha["n_lemas"])
            assert ", ".join(p.termos_casados) == linha["termos_casados"]


def test_ordenar_frases_matches_r_order_including_exact_ties() -> None:
    # Arrange
    referencia = _referencia_por_tema()

    # Act
    pontuadas = _pontuadas_por_tema()

    # Assert
    for tema, linhas in referencia.items():
        ordenadas = ordenar_frases(pontuadas[tema])
        ordem = {id(p): k for k, p in enumerate(ordenadas, start=1)}
        assert [ordem[id(p)] for p in pontuadas[tema]] == [
            int(linha["ordem"]) for linha in linhas]


@pytest.mark.parametrize(("tema", "primeira", "segunda"), [("1", 2, 3), ("2", 0, 1)])
def test_pontuar_frases_gives_bit_equal_scores_to_tied_sentences(
    tema: str, primeira: int, segunda: int,
) -> None:
    """Empate exato do README do fixture: mesma soma, na mesma ordem do R."""
    # Act
    pontuadas = _pontuadas_por_tema()[tema]

    # Assert
    assert pontuadas[primeira].escore == pontuadas[segunda].escore
    assert pontuadas[primeira].pagerank == pontuadas[segunda].pagerank


def test_ordenar_frases_breaks_tie_by_input_order_not_by_uce_id() -> None:
    # Arrange: no tema 2, SIN02__uce0007 vem antes de SIN02__uce0003
    pontuadas = _pontuadas_por_tema()["2"]

    # Act
    ordenadas = ordenar_frases(pontuadas)

    # Assert
    chaves = [(p.candidata.uce_id, p.candidata.posicao) for p in ordenadas]
    assert chaves[1:3] == [("SIN02__uce0007", 1), ("SIN02__uce0003", 1)]


def test_pontuar_frases_pagerank_of_each_theme_sums_to_one() -> None:
    # Act
    pontuadas = _pontuadas_por_tema()

    # Assert
    for lista in pontuadas.values():
        assert sum(p.pagerank for p in lista) == pytest.approx(1.0, abs=1e-12)


# --------------------------------------------------------- contas feitas à mão


def test_matriz_de_similaridade_gives_dice_of_readme_and_zero_diagonal() -> None:
    # Arrange: frases 1 e 3 do tema 1 do README
    a = frozenset("bralho cérvio dôrim flíndo gárbal hémnia kélmo".split())
    b = frozenset("bralho cérvio kélmo lúnvio".split())

    # Act
    s = matriz_de_similaridade([a, b])

    # Assert
    assert s[0, 1] == pytest.approx(6 / 11, abs=TOLERANCIA_MAO)
    assert s[1, 0] == s[0, 1]
    assert s[0, 0] == 0.0 and s[1, 1] == 0.0


def test_pagerank_of_two_iterations_matches_hand_computation() -> None:
    # Arrange: A = {x, y}, B = {x, y, z}, C = {w}, C isolada
    conjuntos = [frozenset("xy"), frozenset("xyz"), frozenset("w")]
    s = matriz_de_similaridade(conjuntos)

    # Act
    r = pagerank(matriz_de_transicao(s), iteracoes=2)

    # Assert
    assert s[0, 1] == pytest.approx(0.8, abs=TOLERANCIA_MAO)
    np.testing.assert_allclose(
        r, [12.2725 / 27, 12.2725 / 27, 2.455 / 27], rtol=0, atol=TOLERANCIA_MAO)


def test_matriz_de_transicao_turns_zero_row_uniform_including_diagonal() -> None:
    # Arrange
    conjuntos = [frozenset("xy"), frozenset("xyz"), frozenset("w")]

    # Act
    p = matriz_de_transicao(matriz_de_similaridade(conjuntos))

    # Assert
    np.testing.assert_array_equal(p[2], [1 / 3, 1 / 3, 1 / 3])
    np.testing.assert_array_equal(p[0], [0.0, 1.0, 0.0])


def test_pagerank_of_single_sentence_is_one() -> None:
    # Act
    r = pagerank(matriz_de_transicao(matriz_de_similaridade([frozenset("x")])))

    # Assert
    assert r.tolist() == [1.0]


def test_pagerank_equals_explicit_loop_bit_for_bit() -> None:
    """A soma frase a frase do R, sem produto matricial, num tema maior."""
    # Arrange: 40 frases inventadas de 1 a 6 lemas, com frases isoladas
    sorteio = Random(5)
    vocabulario = [f"lêma{k}" for k in range(15)]
    conjuntos = [frozenset(sorteio.sample(vocabulario, sorteio.randint(1, 6)))
                 for _ in range(38)]
    conjuntos += [frozenset({"ísola"}), frozenset({"órfão"})]

    # Act
    r = pagerank(matriz_de_transicao(matriz_de_similaridade(conjuntos)))

    # Assert
    assert r.tolist() == _pagerank_em_laco(conjuntos)


# ----------------------------------------------------------- pontuar e ordenar


def test_pontuar_frases_counts_repeated_lemma_once() -> None:
    # Arrange
    frases = [_frase("U1", 1, "ábaco", "ábaco", "bólido"), _frase("U2", 1, "ábaco")]

    # Act
    pontuadas = pontuar_frases(frases, ["ábaco"])

    # Assert
    assert pontuadas[0].n_lemas == 2
    assert pontuadas[0].sobreposicao == 1.0


def test_pontuar_frases_lists_matched_terms_in_theme_order() -> None:
    # Arrange
    frases = [_frase("U1", 1, "cômodo", "ábaco", "bólido")]

    # Act
    pontuada = pontuar_frases(frases, ["bólido", "dândi", "ábaco"])[0]

    # Assert
    assert pontuada.termos_casados == ("bólido", "ábaco")
    assert pontuada.sobreposicao == pytest.approx(2 / 3)
    assert pontuada.escore == pontuada.pagerank + pontuada.sobreposicao


def test_pontuar_frases_without_sentences_returns_empty_list() -> None:
    # Act / Assert
    assert pontuar_frases([], ["ábaco"]) == []


@pytest.mark.parametrize("termos", [[], ["ábaco", "ábaco"]])
def test_pontuar_frases_with_empty_or_repeated_terms_raises_config_error(
    termos: list[str],
) -> None:
    # Arrange
    frases = [_frase("U1", 1, "ábaco")]

    # Act / Assert
    with pytest.raises(ConfigError):
        pontuar_frases(frases, termos)


def test_pontuar_frases_with_sentence_without_lemma_raises_config_error() -> None:
    # Arrange
    frases = [_frase("U1", 1, "ábaco"), _frase("U1", 2)]

    # Act / Assert
    with pytest.raises(ConfigError, match="sem lema"):
        pontuar_frases(frases, ["ábaco"])


def test_selecionar_frases_keeps_first_n_in_score_order() -> None:
    # Arrange
    pontuadas = _pontuadas_por_tema()["3"]

    # Act
    escolhidas = selecionar_frases(pontuadas, 3)

    # Assert
    assert escolhidas == ordenar_frases(pontuadas)[:3]
    assert len(selecionar_frases(pontuadas, 50)) == len(pontuadas)


@pytest.mark.parametrize("n", [0, -1])
def test_selecionar_frases_with_n_below_one_raises_config_error(n: int) -> None:
    # Act / Assert
    with pytest.raises(ConfigError, match="--frases"):
        selecionar_frases(_pontuadas_por_tema()["1"], n)


# ------------------------------------------------------------ frases candidatas


def _lematizar_tudo(texto: str) -> list[str]:
    """Lematizador de teste: cada palavra minúscula com 3 letras ou mais."""
    return [p.strip(".!?;,").lower() for p in texto.split()
            if len(p.strip(".!?;,")) >= 3]


def test_montar_candidatas_splits_sentences_and_numbers_them_in_the_uce() -> None:
    # Arrange
    uces = [("U1", "Ábaco bólido. Cômodo dândi! Écran fúcsia"),
            ("U2", "Gênio hífen.")]

    # Act
    candidatas = montar_candidatas(uces, _lematizar_tudo)

    # Assert
    assert [(c.uce_id, c.posicao, c.texto) for c in candidatas] == [
        ("U1", 1, "Ábaco bólido."), ("U1", 2, "Cômodo dândi!"),
        ("U1", 3, "Écran fúcsia"), ("U2", 1, "Gênio hífen."),
    ]
    assert candidatas[0].lemas == ("ábaco", "bólido")


def test_montar_candidatas_drops_sentence_without_lemma_keeping_position() -> None:
    # Arrange: a segunda frase só tem palavras curtas
    uces = [("U1", "Ábaco bólido. É o. Cômodo dândi.")]

    # Act
    candidatas = montar_candidatas(uces, _lematizar_tudo)

    # Assert
    assert [(c.posicao, c.texto) for c in candidatas] == [
        (1, "Ábaco bólido."), (3, "Cômodo dândi.")]


def test_montar_candidatas_keeps_first_of_identical_sentences() -> None:
    # Arrange
    uces = [("U1", "Ábaco bólido. Cômodo dândi."), ("U2", "Ábaco bólido.")]

    # Act
    candidatas = montar_candidatas(uces, _lematizar_tudo)

    # Assert
    assert [(c.uce_id, c.posicao) for c in candidatas] == [("U1", 1), ("U1", 2)]


def test_montar_candidatas_gives_each_sentence_its_own_lemmas() -> None:
    # Arrange: o 1.20.1 daria às duas frases os lemas da UCE inteira
    uces = [("U1", "Ábaco bólido. Cômodo dândi.")]

    # Act
    candidatas = montar_candidatas(uces, _lematizar_tudo)

    # Assert
    assert [c.lemas for c in candidatas] == [
        ("ábaco", "bólido"), ("cômodo", "dândi")]


# -------------------------------------------------------------- termos do tema


def _termo(forma: str, qui2: float, sinal: str = "+") -> CharacteristicTerm:
    """Forma característica de uma classe, com contagens que não importam."""
    return CharacteristicTerm(form=forma, chi2=qui2, sign=sinal,
                              n_in_class=1, n_total=1)


def test_termos_do_tema_keeps_first_positive_forms_by_chi2() -> None:
    # Arrange: 15 formas positivas e uma negativa de qui-quadrado maior
    termos = [_termo(f"fórma{k:02d}", 100.0 - k) for k in range(15)]
    termos.append(_termo("negatíva", 500.0, "-"))

    # Act
    tema = termos_do_tema(termos)

    # Assert
    assert N_TERMOS_DO_TEMA == 12
    assert tema == [f"fórma{k:02d}" for k in range(12)]


def test_termos_do_tema_drops_corpus_markers_and_digits() -> None:
    # Arrange
    termos = [_termo("_ctx", 90.0), _termo("anon_", 80.0), _termo("2024", 70.0),
              _termo("plano_saúde", 60.0), _termo("ônibus", 50.0)]

    # Act / Assert
    assert termos_do_tema(termos) == ["plano_saúde", "ônibus"]


def test_termos_do_tema_filters_before_cutting_at_twelve() -> None:
    """RN-31 Os 12 termos são os 12 primeiros que passam no filtro do rótulo."""
    # Arrange: 14 formas positivas, as duas de maior qui-quadrado são marcadores
    termos = [_termo("_ctx", 200.0), _termo("2024", 150.0)]
    termos += [_termo(f"fórma{k:02d}", 100.0 - k) for k in range(12)]

    # Act
    tema = termos_do_tema(termos)

    # Assert
    assert tema == [f"fórma{k:02d}" for k in range(12)]


def test_termos_do_tema_breaks_tie_by_nfc_code_point_order() -> None:
    # Arrange: em NFD, "émbolo" viria antes de "fígado" ("e" < "f"); em NFC,
    # "é" (U+00E9) vem depois de "f"
    embolo = unicodedata.normalize("NFD", "émbolo")
    termos = [_termo(embolo, 10.0), _termo("fígado", 10.0), _termo("bem", 10.0)]

    # Act / Assert
    assert termos_do_tema(termos) == ["bem", "fígado", embolo]


# ------------------------------------------------------------------------- CSV


def test_texto_do_csv_has_header_ranks_and_six_decimals() -> None:
    # Arrange
    pontuadas = _pontuadas_por_tema()
    resumo = [(1, selecionar_frases(pontuadas["1"], 2)),
              (3, selecionar_frases(pontuadas["3"], 1))]

    # Act
    texto = texto_do_csv(resumo)

    # Assert
    linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    assert linhas[0] == list(COLUNAS_DO_RESUMO)
    assert COLUNAS_DO_RESUMO == ("classe", "posicao", "uce_id", "frase", "escore",
                                 "pagerank", "sobreposicao", "termos_casados")
    assert [(c, p) for c, p, *_ in linhas[1:]] == [("1", "1"), ("1", "2"), ("3", "1")]
    primeira = resumo[0][1][0]
    assert linhas[1][2:] == [
        primeira.candidata.uce_id, primeira.candidata.texto,
        f"{primeira.escore:.6f}", f"{primeira.pagerank:.6f}",
        f"{primeira.sobreposicao:.6f}", ", ".join(primeira.termos_casados)]
    assert texto.endswith("\n") and "\r" not in texto


def test_texto_do_csv_quotes_sentence_with_separator_and_quote() -> None:
    # Arrange: frase que termina em ";" e traz aspas
    frase = FraseCandidata(uce_id="U1", posicao=1, texto='O "ábaco" quebrou;',
                           lemas=("ábaco",))
    resumo = [(2, pontuar_frases([frase], ["ábaco"]))]

    # Act
    texto = texto_do_csv(resumo)

    # Assert
    linhas = list(csv.reader(io.StringIO(texto), delimiter=";"))
    assert len(linhas[1]) == len(COLUNAS_DO_RESUMO)
    assert linhas[1][3] == 'O "ábaco" quebrou;'


def test_texto_do_csv_without_classes_has_only_header() -> None:
    # Act / Assert
    assert texto_do_csv([]) == ";".join(COLUNAS_DO_RESUMO) + "\n"
