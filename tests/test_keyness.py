# Requisitos: RN-33, RNF-01
"""Testes do keyness de dois grupos (labiialex_pipeline/keyness.py).

A referência é o ``quanteda.textstats::textstat_keyness`` (0.97.2), gravado
pelo ``r/keyness_reference.R`` em ``tests/fixtures/keyness`` sobre contagens
sintéticas por UCE, nas oito combinações de medida e correção. A igualdade é
a 1e-10 e o teste roda sem o R. A conferência adicional usa o
``scipy.stats.chi2_contingency`` e o ``g2_tabela`` do projeto.
"""

from __future__ import annotations

import csv
import math
import unicodedata
from collections import Counter
from pathlib import Path
from random import Random

import pytest
from scipy.stats import chi2, chi2_contingency

from labiialex_pipeline.errors import ConfigError, PipelineError
from labiialex_pipeline.keyness import (
    COLUNAS_DO_CSV,
    CORRECAO_PADRAO,
    CORRECOES,
    EPSILON_DO_LOG,
    LADO_ALVO,
    LADO_REFERENCIA,
    MEDIDA_PADRAO,
    MEDIDAS,
    MIN_FREQ_PADRAO,
    TOP_PADRAO,
    FormaDoKeyness,
    acima_do_esperado,
    calcular_keyness,
    delta_de_yates,
    estatistica_da_tabela,
    fator_de_williams,
    formas_do_console,
    p_valor,
    texto_do_csv,
    validar_opcoes,
)
from labiialex_pipeline.ngramas_rede import g2_tabela

#: Pasta do fixture gerado pelo R.
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "keyness"
#: Nome da correção no R para cada correção da entrada.
CORRECAO_NO_R = {"padrao": "default", "nenhuma": "none", "yates": "yates",
                 "williams": "williams"}
#: Combinações que o fixture traz e que a entrada aceita (o chi2 com Williams
#: fica de fora: a entrada recusa, ver test_validar_opcoes_*).
COMBINACOES = [(medida, correcao) for medida in ("lr", "chi2")
               for correcao in ("padrao", "nenhuma", "yates", "williams")
               if (medida, correcao) != ("chi2", "williams")]
#: Tolerância absoluta da comparação com o R e com o scipy.
TOLERANCIA = 1e-10
#: Distância máxima entre o G2 do pacote (com o epsilon) e o G2 exato.
TOLERANCIA_DO_EPSILON = 1e-6
#: Sementes das permutações da entrada nos testes de ordem.
SEMENTES = (0, 1, 2, 3, 4)
#: Formas em que o Yates do pacote fica ligado no fixture (README do fixture).
FORMAS_COM_YATES = ("zelo", "ânimo", "gávea", "jôrmo")


def _ler(nome: str) -> list[dict[str, str]]:
    """Linhas de um CSV do fixture, com o cabeçalho como chave."""
    with (FIXTURE / nome).open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _contagens_por_grupo() -> tuple[Counter[str], Counter[str]]:
    """Ocorrências de cada forma no alvo e na referência do ``contagens.csv``."""
    grupos: dict[str, Counter[str]] = {"alvo": Counter(), "referencia": Counter()}
    for linha in _ler("contagens.csv"):
        grupos[linha["grupo"]][linha["forma"]] += int(linha["n"])
    return grupos["alvo"], grupos["referencia"]


def _referencia_do_r(medida: str, correcao: str) -> list[dict[str, str]]:
    """Saída do ``textstat_keyness`` para a combinação, na ordem do pacote."""
    return _ler(f"keyness_{medida}_{CORRECAO_NO_R[correcao]}.csv")


def _calcular(
    medida: str = MEDIDA_PADRAO, correcao: str = CORRECAO_PADRAO,
    min_freq: int = MIN_FREQ_PADRAO,
) -> list[FormaDoKeyness]:
    """Keyness do fixture inteiro."""
    alvo, referencia = _contagens_por_grupo()
    return calcular_keyness(alvo, referencia, medida, correcao, min_freq).formas


@pytest.mark.parametrize(("medida", "correcao"), COMBINACOES)
def test_calcular_keyness_equals_textstat_keyness(medida: str, correcao: str) -> None:
    """RNF-01 Estatística, p-valor, contagens e ordem iguais às do quanteda."""
    # Arrange
    esperado = _referencia_do_r(medida, correcao)

    # Act
    formas = _calcular(medida, correcao)

    # Assert
    assert [f.forma for f in formas] == [linha["forma"] for linha in esperado]
    for forma, linha in zip(formas, esperado):
        assert (forma.n_alvo, forma.n_referencia) == (
            int(linha["n_alvo"]), int(linha["n_referencia"]))
        assert forma.estatistica == pytest.approx(
            float(linha["estatistica"]), abs=TOLERANCIA, rel=0)
        assert forma.p_valor == pytest.approx(
            float(linha["p_valor"]), abs=TOLERANCIA, rel=0)


def test_calcular_keyness_margins_are_taken_after_the_cut() -> None:
    """RN-33 Os tokens de cada grupo são os do keyness_margens.csv depois do corte."""
    # Arrange
    margens = {linha["grupo"]: linha for linha in _ler("keyness_margens.csv")}
    alvo, referencia = _contagens_por_grupo()

    # Act
    resultado = calcular_keyness(alvo, referencia)

    # Assert
    assert resultado.tokens_alvo == int(margens["alvo"]["tokens_apos_o_corte"])
    assert resultado.tokens_referencia == int(
        margens["referencia"]["tokens_apos_o_corte"])
    assert sum(alvo.values()) == int(margens["alvo"]["tokens_antes_do_corte"])
    assert resultado.formas_cortadas == 3


def test_calcular_keyness_default_correction_is_conditional_yates() -> None:
    """RN-33 O padrão é o Yates do pacote nas duas medidas, como no R."""
    # Arrange
    equivalencia = {(linha["medida"], linha["correcao_explicita"]): linha
                    for linha in _ler("keyness_equivalencia_default.csv")}

    # Act
    iguais = {medida: _calcular(medida, "padrao") == _calcular(medida, "yates")
              for medida in MEDIDAS}

    # Assert
    assert iguais == {"lr": True, "chi2": True}
    assert all(equivalencia[medida, "yates"]["default_identico_bit_a_bit"] == "sim"
               for medida in MEDIDAS)


def test_calcular_keyness_chi2_none_equals_scipy_chi2_contingency() -> None:
    """RN-33 O chi2 sem correção é o do scipy, em módulo, com o sinal de a > E."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    resultado = calcular_keyness(alvo, referencia, "chi2", "nenhuma")

    # Act
    diferencas = []
    for forma in resultado.formas:
        tabela = [[forma.n_alvo, forma.n_referencia],
                  [resultado.tokens_alvo - forma.n_alvo,
                   resultado.tokens_referencia - forma.n_referencia]]
        scipy_chi2 = chi2_contingency(tabela, correction=False).statistic
        diferencas.append(abs(abs(forma.estatistica) - scipy_chi2))

    # Assert
    assert max(diferencas) < TOLERANCIA


def test_calcular_keyness_chi2_yates_equals_scipy_where_the_package_corrects() -> None:
    """RN-33 Onde o pacote liga o Yates, o scipy com correção dá o mesmo."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    resultado = calcular_keyness(alvo, referencia, "chi2", "yates")

    # Act
    por_forma = {f.forma: f for f in resultado.formas}
    diferencas = []
    for nome in FORMAS_COM_YATES:
        forma = por_forma[nome]
        tabela = [[forma.n_alvo, forma.n_referencia],
                  [resultado.tokens_alvo - forma.n_alvo,
                   resultado.tokens_referencia - forma.n_referencia]]
        scipy_chi2 = chi2_contingency(tabela, correction=True).statistic
        diferencas.append(abs(abs(forma.estatistica) - scipy_chi2))

    # Assert
    assert max(diferencas) < TOLERANCIA


def test_calcular_keyness_lr_none_stays_within_1e6_of_exact_g2_tabela() -> None:
    """RN-33 Informativo: o epsilon do pacote afasta o G2 do exato em menos de 1e-6.

    O ``g2_tabela`` do projeto não tem o epsilon dentro do logaritmo e não
    bate a 1e-10 com o quanteda. Por isso o keyness reproduz o epsilon.
    """
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    resultado = calcular_keyness(alvo, referencia, "lr", "nenhuma")

    # Act
    diferencas = [
        abs(abs(f.estatistica) - g2_tabela(
            f.n_alvo, f.n_referencia, resultado.tokens_alvo - f.n_alvo,
            resultado.tokens_referencia - f.n_referencia))
        for f in resultado.formas]

    # Assert
    assert max(diferencas) < TOLERANCIA_DO_EPSILON
    assert min(diferencas) > TOLERANCIA


def test_calcular_keyness_ties_by_code_point_and_a_equal_e_goes_negative() -> None:
    """RN-33 Empate por ponto de código (zelo antes de ânimo) e a = E com sinal -."""
    # Act
    formas = {(medida, correcao): _calcular(medida, correcao)
              for medida, correcao in COMBINACOES}

    # Assert
    for lista in formas.values():
        nomes = [f.forma for f in lista]
        assert nomes.index("zelo") + 1 == nomes.index("ânimo")
        ebano = lista[nomes.index("ébano")]
        assert ebano.lado == LADO_REFERENCIA
        assert math.copysign(1.0, ebano.estatistica) == -1.0
    assert _calcular("lr", "nenhuma")[6].estatistica == pytest.approx(
        -4.5000003700816694e-07, abs=TOLERANCIA, rel=0)


@pytest.mark.parametrize("semente", SEMENTES)
def test_calcular_keyness_same_result_for_permuted_input(semente: int) -> None:
    """RNF-01 A ordem de entrada das formas não muda nada, nem o empate."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    nomes = sorted(set(alvo) | set(referencia))
    Random(semente).shuffle(nomes)
    alvo_permutado = {nome: alvo[nome] for nome in nomes if alvo[nome]}
    referencia_permutada = {nome: referencia[nome] for nome in reversed(nomes)
                            if referencia[nome]}

    # Act
    permutado = calcular_keyness(alvo_permutado, referencia_permutada)

    # Assert
    assert permutado == calcular_keyness(alvo, referencia)


def test_calcular_keyness_nfd_input_gives_the_nfc_result() -> None:
    """RN-33 Forma em NFD vira NFC, e a forma em NFC e em NFD somam juntas."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    alvo_nfd = {unicodedata.normalize("NFD", f): n for f, n in alvo.items()}
    referencia_dividida = Counter(referencia)
    referencia_dividida["nácar"] -= 7
    referencia_dividida[unicodedata.normalize("NFD", "nácar")] = 7

    # Act
    resultado = calcular_keyness(alvo_nfd, referencia_dividida)

    # Assert
    assert resultado == calcular_keyness(alvo, referencia)
    assert all(unicodedata.is_normalized("NFC", f.forma) for f in resultado.formas)


def test_calcular_keyness_cut_is_on_total_frequency_and_keeps_three() -> None:
    """RN-33 Sai o total 2 (ônix, ínclito) e o total 1 (quérula), fica o total 3."""
    # Act
    nomes = {f.forma for f in _calcular()}

    # Assert
    assert "gávea" in nomes
    assert not {"ônix", "ínclito", "quérula"} & nomes
    assert len(_calcular(min_freq=1)) == 14


def test_calcular_keyness_sides_rates_and_only_target_or_reference_forms() -> None:
    """RN-33 Lado pelo sinal, taxa por milhão sobre os tokens depois do corte."""
    # Act
    por_forma = {f.forma: f for f in _calcular()}

    # Assert
    fulgor, jormo = por_forma["fúlgor"], por_forma["jôrmo"]
    assert (fulgor.lado, fulgor.n_alvo, fulgor.n_referencia) == (LADO_ALVO, 12, 0)
    assert (jormo.lado, jormo.n_alvo, jormo.n_referencia) == (
        LADO_REFERENCIA, 0, 10)
    assert fulgor.por_milhao_alvo == pytest.approx(12 / 100 * 1e6)
    assert jormo.por_milhao_referencia == pytest.approx(10 / 125 * 1e6)
    assert fulgor.estatistica > 0 > jormo.estatistica


def test_calcular_keyness_empty_side_after_the_cut_raises() -> None:
    """RN-33 Sem token no alvo ou na referência depois do corte: erro, sem forma."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()

    # Act / Assert
    with pytest.raises(ConfigError, match="alvo"):
        calcular_keyness({}, referencia)
    with pytest.raises(ConfigError, match="referência"):
        calcular_keyness(alvo, {"ônix": 1})
    with pytest.raises(ConfigError):
        calcular_keyness({"ônix": 1}, {"ônix": 1})


@pytest.mark.parametrize(("medida", "correcao"), COMBINACOES)
def test_calcular_keyness_one_form_after_the_cut_raises(
    medida: str, correcao: str,
) -> None:
    """RN-33 Uma forma só depois do corte: erro, não divisão por zero.

    Com uma forma, c = d = 0, a margem c + d é zero e o esperado da célula d
    também.
    """
    # Act / Assert
    with pytest.raises(ConfigError, match="1 forma"):
        calcular_keyness({"x": 3, "y": 1}, {"x": 2}, medida, correcao, 3)


@pytest.mark.parametrize(("medida", "correcao"), [
    ("pmi", "padrao"), ("lr", "exata"), ("chi2", "williams")])
def test_validar_opcoes_rejects_unknown_and_chi2_with_williams(
    medida: str, correcao: str,
) -> None:
    """RN-33 Medida ou correção fora da lista, e o chi2 com Williams, são erro."""
    # Act / Assert
    with pytest.raises(ConfigError):
        validar_opcoes(medida, correcao, MIN_FREQ_PADRAO)


def test_validar_opcoes_rejects_min_freq_below_1() -> None:
    """RN-33 Frequência mínima 0 é erro."""
    # Act / Assert
    with pytest.raises(ConfigError, match="frequência mínima"):
        validar_opcoes(MEDIDA_PADRAO, CORRECAO_PADRAO, 0)


def test_validar_opcoes_errors_derive_from_the_pipeline_base() -> None:
    """RN-33 O erro é da classe-base do pipeline, para o código 2 do main()."""
    # Act / Assert
    with pytest.raises(PipelineError):
        calcular_keyness({"ônix": 5}, {"ônix": 5}, "chi2", "williams")


def test_padroes_are_the_ones_of_the_brief() -> None:
    """RN-33 lr, Yates condicional, corte 3 e 20 formas de cada lado no console."""
    # Assert
    assert (MEDIDA_PADRAO, CORRECAO_PADRAO, MIN_FREQ_PADRAO, TOP_PADRAO) == (
        "lr", "padrao", 3, 20)
    assert MEDIDAS == ("lr", "chi2")
    assert CORRECOES == ("padrao", "nenhuma", "yates", "williams")
    assert EPSILON_DO_LOG == 1e-9


@pytest.mark.parametrize(("a", "b", "c", "d", "delta"), [
    (5, 3, 95, 122, 0.5),     # zelo: |ad - bc| >= N/2 e esperado < 5
    (4, 5, 96, 120, 0.0),     # ébano: ad - bc = 0
    (18, 7, 82, 118, 0.0),    # cântaro: esperados todos >= 5
    (1, 2, 10, 10, 0.0),      # esperado < 5, mas |ad - bc| < N/2
    (1, 0, 1, 2, 0.5),        # |ad - bc| = N/2 exato e esperado < 5: liga
    (10, 0, 0, 10, 0.0),      # menor esperado = 5 exato: não liga
])
def test_delta_de_yates_only_when_both_conditions_hold(
    a: int, b: int, c: int, d: int, delta: float,
) -> None:
    """RN-33 Yates condicional: as duas condições do quanteda precisam valer."""
    # Act / Assert
    assert delta_de_yates(a, b, c, d) == delta


@pytest.mark.parametrize(("a", "b", "c", "d", "acima"), [
    (4, 5, 96, 120, False),   # ébano: a = E = 4
    (12, 0, 88, 125, True),   # fúlgor
    (0, 10, 100, 115, False),  # jôrmo
])
def test_acima_do_esperado_is_strict(
    a: int, b: int, c: int, d: int, acima: bool,
) -> None:
    """RN-33 a > E estrito: a igual ao esperado fica do lado da referência."""
    # Act / Assert
    assert acima_do_esperado(a, b, c, d) is acima


@pytest.mark.parametrize(("a", "b", "c", "d"), [(12, 0, 88, 125), (0, 10, 100, 115)])
def test_fator_de_williams_is_1_with_a_zero_cell(
    a: int, b: int, c: int, d: int,
) -> None:
    """RN-33 Com uma célula zero, q = 1."""
    # Act / Assert
    assert fator_de_williams(a, b, c, d) == 1.0


def test_fator_de_williams_formula() -> None:
    """RN-33 q = 1 + (N/r1 + N/r2 - 1)(N/c1 + N/c2 - 1) / 6N."""
    # Arrange
    a, b, c, d = 5, 3, 95, 122
    n = a + b + c + d

    # Act
    q = fator_de_williams(a, b, c, d)

    # Assert
    assert q == pytest.approx(
        1 + (n / 8 + n / 217 - 1) * (n / 100 + n / 125 - 1) / (6 * n))


def test_estatistica_da_tabela_lr_williams_divides_by_q() -> None:
    """RN-33 No lr, o Williams divide o G2 sem correção por q."""
    # Arrange
    a, b, c, d = 5, 3, 95, 122

    # Act
    sem = estatistica_da_tabela(a, b, c, d, "lr", "nenhuma")
    com = estatistica_da_tabela(a, b, c, d, "lr", "williams")

    # Assert
    assert com == pytest.approx(sem / fator_de_williams(a, b, c, d), rel=1e-15)


@pytest.mark.parametrize("valor", [0.0, 0.5, 3.84, 20.3, 40.0])
def test_p_valor_equals_upper_tail_where_both_agree(valor: float) -> None:
    """RN-33 Até 40 o p-valor do pacote e a cauda superior coincidem."""
    # Act / Assert
    assert p_valor(valor) == pytest.approx(chi2.sf(valor, 1), rel=1e-6)
    assert p_valor(-valor) == p_valor(valor)


@pytest.mark.parametrize(("valor", "esperado"), [
    (60.0, "9.4369e-15"), (70.0, "1.11022e-16"), (80.0, "0")])
def test_p_valor_is_one_minus_cdf_like_the_package(valor: float, esperado: str) -> None:
    """RN-33 Acima de 50 vale 1 - F, como o pacote, e vira 0 a partir de 70,14.

    Os valores esperados são os do R (``1 - pchisq``) medidos pelo conferente.
    """
    # Act / Assert
    assert f"{p_valor(valor):.6g}" == esperado
    assert p_valor(valor) == 1.0 - chi2.cdf(valor, 1)


@pytest.mark.parametrize(("valor", "zero"), [
    (70.13, False), (70.14, True), (-70.14, True)])
def test_p_valor_turns_zero_from_70_14_like_the_package(
    valor: float, zero: bool,
) -> None:
    """RN-33 O p-valor vira 0 a partir de 70,14, como o 1 - pchisq do R.

    O último valor não zero no R é o de 70,13 (medido pela revisão 1).
    """
    # Act / Assert
    assert (p_valor(valor) == 0.0) is zero
    assert p_valor(valor) == 1.0 - chi2.cdf(abs(valor), 1)


def test_texto_do_csv_has_header_six_decimals_and_unsigned_zero() -> None:
    """RN-33 Cabeçalho do brief, seis casas, p-valor em %.6g e zero sem sinal."""
    # Arrange
    resultado = calcular_keyness(*_contagens_por_grupo(), "chi2", "nenhuma")

    # Act
    linhas = texto_do_csv(resultado).splitlines()

    # Assert
    assert linhas[0] == ";".join(COLUNAS_DO_CSV) == (
        "forma;estatistica;p_valor;n_alvo;n_referencia;por_milhao_alvo;"
        "por_milhao_referencia;lado")
    assert linhas[1] == "fúlgor;15.845070;6.87454e-05;12;0;120000.000000;0.000000;alvo"
    assert "ébano;0.000000;1;4;5;40000.000000;40000.000000;referencia" in linhas
    assert len(linhas) == 12
    assert not any(";-0.000000;" in linha for linha in linhas)


def test_texto_do_csv_lr_epsilon_residue_prints_as_unsigned_zero() -> None:
    """RN-33 O -4,5e-07 de ébano no lr sai 0.000000, sem o sinal."""
    # Arrange
    resultado = calcular_keyness(*_contagens_por_grupo(), "lr", "nenhuma")

    # Act
    linhas = texto_do_csv(resultado).splitlines()

    # Assert
    assert any(linha.startswith("ébano;0.000000;") for linha in linhas)


def test_texto_do_csv_is_byte_identical_for_permuted_input() -> None:
    """RNF-01 O CSV não depende da ordem das formas na entrada."""
    # Arrange
    alvo, referencia = _contagens_por_grupo()
    invertido = dict(reversed(list(alvo.items())))

    # Act / Assert
    assert texto_do_csv(calcular_keyness(invertido, referencia)) == texto_do_csv(
        calcular_keyness(alvo, referencia))


def test_formas_do_console_takes_top_of_each_side() -> None:
    """RN-33 Do alvo as primeiras, da referência as mais negativas primeiro."""
    # Arrange
    resultado = calcular_keyness(*_contagens_por_grupo())

    # Act
    do_alvo, da_referencia = formas_do_console(resultado, 2)

    # Assert
    assert [f.forma for f in do_alvo] == ["fúlgor", "cântaro"]
    assert [f.forma for f in da_referencia] == ["jôrmo", "dólmen"]
    todos = formas_do_console(resultado, TOP_PADRAO)
    assert len(todos[0]) + len(todos[1]) == len(resultado.formas)
