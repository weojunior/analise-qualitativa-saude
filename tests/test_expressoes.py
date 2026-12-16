# Requisitos: RN-29
"""Testes dos candidatos a expressão multipalavra (labiialex_pipeline/expressoes.py).

A referência é o que o ``r/expressoes_reference.R`` calcula por laço explícito
sobre as sequências sintéticas ``tests/fixtures/expressoes/tokens.csv``: todos
os bigramas e trigramas das sequências quebradas, com frequência, ``n_uce``,
``pmi``, ``g2`` e a marca de borda ativa, sem corte. O teste roda sem o R.
"""

from __future__ import annotations

import csv
import unicodedata
from pathlib import Path
from random import Random

import pytest

from labiialex_pipeline.corpus import (
    Uce,
    Uci,
    build_lemma_states,
    import_directory,
    segment_uces,
)
from labiialex_pipeline.errors import NgramaError
from labiialex_pipeline.expressoes import (
    COLUNAS_DOS_CANDIDATOS,
    MARCA_DE_QUEBRA,
    Candidato,
    associar_candidatos,
    linhas_do_csv,
    linhas_do_txt,
    ordenar_candidatos,
    _e_marcador,
    pares_da_uce,
    quebrar_sequencias,
    selecionar_candidatos,
)
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "expressoes"
#: Dicionário sintético dos testes de preparação e textos do fixture do lema.
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Corpus sintético do repositório.
CORPUS_SYNTH = Path(__file__).resolve().parent.parent / "corpus_synth"
#: Tolerância absoluta da comparação com o R.
TOLERANCIA = 1e-10
#: Valores calculados à mão no README do fixture, com seis casas.
PMI_A_MAO_AGUA_LIMPA = 4.857981
PMI_A_MAO_FORTE_JARDIM_FLORIDO = 7.097642
G2_A_MAO_VENTO_FORTE = 3.859746
#: N de cada tamanho no fixture (posições de n-grama das sequências quebradas).
TOTAL_DO_FIXTURE = {2: 58, 3: 43}
#: Pares que só existiriam sem a quebra ou atravessando UCE (README do fixture).
AUSENTES = (
    "ferro 123", "123 pão", "ferro 2024", "2024 mesa", "ferro mesa",
    "amargo mal_estar", "mal_estar café", "forte mal_estar", "forte café",
    "plano_ficticio luz", "silêncio noite", "água noite",
)
#: Seleção esperada do README do fixture com ``--min-freq 2``.
BIGRAMAS_MIN_FREQ_2 = (
    "jardim florido", "café amargo", "rio azul", "azul claro", "forte jardim",
    "luz solar", "mesa forte", "noite fria", "pão quente", "vento forte",
    "água limpa", "amargo forte", "vento vento",
)
TRIGRAMAS_MIN_FREQ_2 = (
    "caminho de ferro", "forte jardim florido", "rio azul claro",
    "café amargo forte",
)
#: Sementes das permutações da entrada nos testes de ordem.
SEMENTES = (0, 1, 2, 3, 4)


def _uces_do_fixture() -> list[list[tuple[str, bool]]]:
    """Pares (token, ativo) de cada UCE do ``tokens.csv``, na ordem do texto."""
    with (FIXTURES / "tokens.csv").open(encoding="utf-8", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo, delimiter=";"))
    por_uce: dict[str, list[tuple[int, str, bool]]] = {}
    for linha in linhas:
        por_uce.setdefault(linha["uce_id"], []).append(
            (int(linha["posicao"]), linha["token"], linha["ativo"] == "1"))
    return [[(token, ativo) for _, token, ativo in sorted(tokens)]
            for _, tokens in sorted(por_uce.items())]


def _referencia() -> list[dict[str, str]]:
    """Linhas do ``candidatos_r.csv``, na ordem do arquivo."""
    with (FIXTURES / "candidatos_r.csv").open(encoding="utf-8",
                                              newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def _todos() -> list[Candidato]:
    """Bigramas e depois trigramas do fixture, sem corte."""
    uces = _uces_do_fixture()
    return associar_candidatos(uces, 2) + associar_candidatos(uces, 3)


def _candidato(
    expressao: str, frequencia: int, n_uce: int, *, pmi: float = 1.0,
    g2: float | None = 1.0, borda_ativa: bool = True,
) -> Candidato:
    """Candidato montado à mão, para os testes de ordem e de formato."""
    ngrama = tuple(expressao.split(" "))
    return Candidato(ngrama=ngrama, total=50, frequencia=frequencia,
                     n_uce=n_uce, pmi=pmi,
                     g2=g2 if len(ngrama) == 2 else None,
                     borda_ativa=borda_ativa)


# ------------------------------------------------------- igualdade com o R


def test_associar_candidatos_equals_r_reference_row_by_row() -> None:
    """RN-29 Expressão, contagens, pmi, g2 e borda iguais aos do R, na ordem do R."""
    # Arrange
    referencia = _referencia()

    # Act
    candidatos = _todos()

    # Assert: mesmas linhas, na ordem do arquivo do R
    assert [c.expressao for c in candidatos] == [r["expressao"] for r in referencia]
    for c, r in zip(candidatos, referencia):
        assert c.n == int(r["n"])
        assert c.frequencia == int(r["frequencia"])
        assert c.n_uce == int(r["n_uce"])
        assert c.borda_ativa == (r["borda_ativa"] == "1")
        assert c.pmi == pytest.approx(float(r["pmi"]), rel=0, abs=TOLERANCIA)
        if c.n == 2:
            assert c.g2 == pytest.approx(float(r["g2"]), rel=0, abs=TOLERANCIA)
        else:
            assert c.g2 is None and r["g2"] == ""


@pytest.mark.parametrize("n", [2, 3])
def test_associar_candidatos_total_is_count_of_ngram_positions(n: int) -> None:
    # Act
    candidatos = associar_candidatos(_uces_do_fixture(), n)

    # Assert
    assert {c.total for c in candidatos} == {TOTAL_DO_FIXTURE[n]}
    assert sum(c.frequencia for c in candidatos) == TOTAL_DO_FIXTURE[n]


def test_associar_candidatos_matches_hand_computed_cases() -> None:
    """RN-29 Os três cálculos à mão do README do fixture."""
    # Act
    por_expressao = {c.expressao: c for c in _todos()}

    # Assert
    assert por_expressao["água limpa"].pmi == pytest.approx(
        PMI_A_MAO_AGUA_LIMPA, abs=1e-6)
    assert por_expressao["forte jardim florido"].pmi == pytest.approx(
        PMI_A_MAO_FORTE_JARDIM_FLORIDO, abs=1e-6)
    assert por_expressao["vento forte"].g2 == pytest.approx(
        G2_A_MAO_VENTO_FORTE, abs=1e-6)


def test_associar_candidatos_leaves_out_pairs_across_breaks_and_uces() -> None:
    # Act
    expressoes = {c.expressao for c in _todos()}

    # Assert
    assert expressoes.isdisjoint(AUSENTES)
    assert not any("_" in e for e in expressoes)
    assert {"vitamina b12", "b12 forte"} <= expressoes


def test_associar_candidatos_counts_repeats_in_one_uce_once_in_n_uce() -> None:
    # Act
    por_expressao = {c.expressao: c for c in _todos()}

    # Assert
    assert (por_expressao["café amargo forte"].frequencia,
            por_expressao["café amargo forte"].n_uce) == (2, 1)
    assert (por_expressao["vento vento"].frequencia,
            por_expressao["vento vento"].n_uce) == (2, 1)
    assert (por_expressao["café amargo"].frequencia,
            por_expressao["café amargo"].n_uce) == (3, 2)


def test_associar_candidatos_does_not_depend_on_uce_order() -> None:
    # Arrange
    uces = _uces_do_fixture()
    esperado = associar_candidatos(uces, 2)
    invertidas = list(reversed(uces))

    # Act
    candidatos = associar_candidatos(invertidas, 2)

    # Assert
    assert candidatos == esperado


@pytest.mark.parametrize("n", [1, 4])
def test_associar_candidatos_with_invalid_n_raises_ngrama_error(n: int) -> None:
    # Act / Assert
    with pytest.raises(NgramaError):
        associar_candidatos(_uces_do_fixture(), n)


def test_associar_candidatos_with_form_in_two_states_raises_ngrama_error() -> None:
    # Arrange: a mesma forma ativa numa UCE e inativa noutra
    uces = [[("dor", True), ("forte", True)], [("dor", False), ("forte", True)]]

    # Act / Assert
    with pytest.raises(NgramaError, match="dor"):
        associar_candidatos(uces, 2)


def test_associar_candidatos_without_ngrams_returns_empty_list() -> None:
    # Arrange
    uces = [[("dor", True)], [("123", False), ("dor", True)]]

    # Act / Assert
    assert associar_candidatos(uces, 2) == []


# ------------------------------------------------------- quebra


@pytest.mark.parametrize(
    ("tokens", "esperado"),
    [
        ([("a", True), ("b", True)], [["a", "b"]]),
        ([("a", True), ("123", False), ("b", True)], [["a"], ["b"]]),
        ([("a", True), ("mal_estar", True), ("b", True)], [["a"], ["b"]]),
        ([("a", True), ("...", False), ("b", True)], [["a"], ["b"]]),
        ([("vitamina", True), ("b12", True)], [["vitamina", "b12"]]),
        ([("123", False), ("_x_", False)], []),
        ([], []),
    ],
)
def test_quebrar_sequencias_breaks_at_tokens_without_letter_or_with_underscore(
    tokens: list[tuple[str, bool]], esperado: list[list[str]],
) -> None:
    # Act
    sequencias = quebrar_sequencias(tokens)

    # Assert
    assert [[token for token, _ in s] for s in sequencias] == esperado


# ------------------------------------------------------- ordem


@pytest.mark.parametrize("semente", SEMENTES)
def test_ordenar_candidatos_follows_r_order_from_any_input_order(
    semente: int,
) -> None:
    """RN-29 A ordem não vem da entrada: frequência, n_uce e expressão decidem."""
    # Arrange
    candidatos = _todos()
    bigramas = [c for c in candidatos if c.n == 2]
    embaralhados = bigramas[:]
    Random(semente).shuffle(embaralhados)

    # Act
    ordenados = ordenar_candidatos(embaralhados)

    # Assert
    assert ordenados == bigramas


def test_ordenar_candidatos_uses_n_uce_before_the_expression() -> None:
    # Arrange: "a b" vence pela expressão, "z y" pelo n_uce
    entrada = [_candidato("a b", 3, 2), _candidato("z y", 3, 3)]

    # Act / Assert
    assert [c.expressao for c in ordenar_candidatos(entrada)] == ["z y", "a b"]


def test_ordenar_candidatos_uses_frequency_before_n_uce() -> None:
    # Arrange: "z y" vence pelo n_uce, "a b" pela frequência
    entrada = [_candidato("z y", 3, 3), _candidato("a b", 4, 1)]

    # Act / Assert
    assert [c.expressao for c in ordenar_candidatos(entrada)] == ["a b", "z y"]


def test_ordenar_candidatos_breaks_tie_by_expression_in_code_point_order() -> None:
    # Arrange: entrada em ordem inversa, empate de frequência e de n_uce
    entrada = [_candidato("água limpa", 2, 2), _candidato("vento forte", 2, 2),
               _candidato("azul claro", 2, 2)]

    # Act / Assert
    assert [c.expressao for c in ordenar_candidatos(entrada)] == [
        "azul claro", "vento forte", "água limpa"]


def test_ordenar_candidatos_compares_expressions_in_nfc() -> None:
    """RN-29 Em NFD, "água" começaria por "a" e viria antes de "vento"."""
    # Arrange
    nfd = unicodedata.normalize("NFD", "água limpa")
    entrada = [_candidato(nfd, 2, 2), _candidato("vento forte", 2, 2)]

    # Act
    ordenados = ordenar_candidatos(entrada)

    # Assert
    assert [c.expressao for c in ordenados] == ["vento forte", "água limpa"]
    assert ordenados[1].expressao == unicodedata.normalize("NFC", "água limpa")


def test_ordenar_candidatos_ignores_pmi_and_g2() -> None:
    # Arrange
    entrada = [_candidato("b c", 2, 2, pmi=9.0, g2=9.0),
               _candidato("a b", 2, 2, pmi=0.1, g2=0.1)]

    # Act / Assert
    assert [c.expressao for c in ordenar_candidatos(entrada)] == ["a b", "b c"]


# ------------------------------------------------------- seleção


@pytest.mark.parametrize(
    ("n", "esperado"), [(2, BIGRAMAS_MIN_FREQ_2), (3, TRIGRAMAS_MIN_FREQ_2)])
def test_selecionar_candidatos_keeps_active_borders_and_min_freq(
    n: int, esperado: tuple[str, ...],
) -> None:
    # Arrange
    candidatos = associar_candidatos(_uces_do_fixture(), n)

    # Act
    selecionados = selecionar_candidatos(candidatos, top=30, min_freq=2)

    # Assert
    assert tuple(c.expressao for c in selecionados) == esperado
    assert all(c.borda_ativa for c in selecionados)


def test_selecionar_candidatos_with_min_freq_3() -> None:
    # Arrange
    uces = _uces_do_fixture()

    # Act
    bigramas = selecionar_candidatos(associar_candidatos(uces, 2), 30, 3)
    trigramas = selecionar_candidatos(associar_candidatos(uces, 3), 30, 3)

    # Assert
    assert [c.expressao for c in bigramas] == [
        "jardim florido", "café amargo", "rio azul"]
    assert [c.expressao for c in trigramas] == ["caminho de ferro"]


def test_selecionar_candidatos_keeps_the_top_k_after_ordering() -> None:
    # Arrange
    candidatos = associar_candidatos(_uces_do_fixture(), 2)
    embaralhados = candidatos[:]
    Random(7).shuffle(embaralhados)

    # Act
    selecionados = selecionar_candidatos(embaralhados, top=5, min_freq=2)

    # Assert
    assert tuple(c.expressao for c in selecionados) == BIGRAMAS_MIN_FREQ_2[:5]


def test_selecionar_candidatos_keeps_middle_inactive_trigram() -> None:
    # Arrange
    candidatos = associar_candidatos(_uces_do_fixture(), 3)

    # Act
    selecionados = selecionar_candidatos(candidatos, top=30, min_freq=2)

    # Assert
    assert "caminho de ferro" in {c.expressao for c in selecionados}
    assert "o rio azul" not in {c.expressao for c in selecionados}


@pytest.mark.parametrize(("top", "min_freq"), [(0, 2), (30, 0)])
def test_selecionar_candidatos_with_invalid_limits_raises_ngrama_error(
    top: int, min_freq: int,
) -> None:
    # Act / Assert
    with pytest.raises(NgramaError):
        selecionar_candidatos(_todos(), top, min_freq)


# ------------------------------------------------------- saídas


def test_colunas_dos_candidatos_follow_the_brief() -> None:
    assert COLUNAS_DOS_CANDIDATOS == (
        "expressao", "n", "frequencia", "n_uce", "pmi", "g2")


def test_linhas_do_csv_writes_six_decimals_and_empty_g2_in_trigrams() -> None:
    # Arrange
    candidatos = [_candidato("vento forte", 2, 2, pmi=2.0506260730699681,
                             g2=3.8597464644902408),
                  _candidato("caminho de ferro", 3, 3, pmi=6.9456389137956771)]

    # Act
    linhas = linhas_do_csv(candidatos)

    # Assert
    assert linhas == [
        "expressao;n;frequencia;n_uce;pmi;g2",
        "vento forte;2;2;2;2.050626;3.859746",
        "caminho de ferro;3;3;3;6.945639;",
    ]


def test_linhas_do_csv_writes_tiny_negative_values_as_unsigned_zero() -> None:
    # Arrange
    candidatos = [_candidato("a b", 2, 2, pmi=-1e-15, g2=-1e-15)]

    # Act
    linhas = linhas_do_csv(candidatos)

    # Assert
    assert linhas[1] == "a b;2;2;2;0.000000;0.000000"


def test_linhas_do_csv_keeps_the_sign_of_a_real_negative_pmi() -> None:
    # Arrange
    candidatos = [_candidato("a b", 2, 2, pmi=-0.5, g2=0.25)]

    # Act / Assert
    assert linhas_do_csv(candidatos)[1] == "a b;2;2;2;-0.500000;0.250000"


def test_linhas_do_csv_without_candidates_is_only_the_header() -> None:
    assert linhas_do_csv([]) == ["expressao;n;frequencia;n_uce;pmi;g2"]


def test_linhas_do_txt_reloads_as_the_same_expressions(tmp_path: Path) -> None:
    """RN-29 O .txt relido pelo load_expressions dá as mesmas expressões."""
    # Arrange
    uces = _uces_do_fixture()
    selecionados = (selecionar_candidatos(associar_candidatos(uces, 2), 30, 2)
                    + selecionar_candidatos(associar_candidatos(uces, 3), 30, 2))
    caminho = tmp_path / "expressoes_candidatas.txt"

    # Act
    caminho.write_text("\n".join(linhas_do_txt(selecionados)) + "\n",
                       encoding="utf-8")
    relidas = PreprocessConfig.load_expressions(caminho)

    # Assert
    assert list(relidas) == [c.ngrama for c in selecionados]
    assert list(relidas.values()) == ["_".join(c.ngrama) for c in selecionados]


def test_linhas_do_txt_writes_one_expression_per_line_in_nfc() -> None:
    # Arrange
    nfd = unicodedata.normalize("NFD", "água limpa")
    candidatos = [_candidato("vento forte", 2, 2), _candidato(nfd, 2, 2),
                  _candidato("caminho de ferro", 3, 3)]

    # Act / Assert
    assert linhas_do_txt(candidatos) == [
        "vento forte", "água limpa", "caminho de ferro"]


# ------------------------------------------------------- pares da UCE


def _processador(**config: object) -> Preprocessor:
    """Pré-processador com o dicionário sintético do fixture do lema."""
    return Preprocessor(Lexique.load(FIXTURE_LEMA, lang="pt"),
                        PreprocessConfig(**config))


def _uces_do_texto(texto: str, processor: Preprocessor) -> list[Uce]:
    """UCEs de um documento inventado, segmentadas como na preparação."""
    return segment_uces(Uci(uci_id="d1", variables={}, text=texto), processor)


def _tokens_sem_quebra(pares: list[tuple[str, bool]]) -> list[str]:
    """Tokens dos pares, sem as marcas de quebra."""
    return [token for token, _ in pares if token != MARCA_DE_QUEBRA]


def _candidatos_do_texto(textos: list[str], processor: Preprocessor) -> set[str]:
    """Expressões de todos os bigramas e trigramas dos textos, sem corte."""
    uces = [pares_da_uce(uce, processor)
            for texto in textos for uce in _uces_do_texto(texto, processor)]
    return {c.expressao for n in (2, 3) for c in associar_candidatos(uces, n)}


def test_pares_da_uce_breaks_at_the_full_stop_of_febre_dor() -> None:
    """RN-29 "febre. Dor" não vira o bigrama febre dor."""
    # Arrange
    processor = _processador()
    texto = ("tive febre. Dor forte depois. Tive febre. Dor muito forte, "
             "febre. Dor")

    # Act
    expressoes = _candidatos_do_texto([texto], processor)

    # Assert
    assert "febre dor" not in expressoes
    assert {"tive febre", "dor forte"} <= expressoes


@pytest.mark.parametrize(
    "separador", [".", "!", "?", ";", ":", ",", "...", " 123", " 2,5"])
def test_pares_da_uce_breaks_at_punctuation_and_numbers(separador: str) -> None:
    # Arrange
    processor = _processador()

    # Act
    expressoes = _candidatos_do_texto(
        [f"tive febre{separador} dor forte"], processor)

    # Assert
    assert expressoes.isdisjoint({"febre dor", "tive febre dor",
                                  "febre dor forte"})
    assert {"tive febre", "dor forte"} <= expressoes


def test_pares_da_uce_does_not_break_between_words() -> None:
    # Act
    expressoes = _candidatos_do_texto(["tive febre e dor forte"], _processador())

    # Assert
    assert {"febre e", "febre e dor", "e dor"} <= expressoes


def _conferir_tokens(ucis: list[Uci], processor: Preprocessor) -> int:
    """Confere, UCE a UCE, os tokens dos pares contra os ``Uce.tokens``."""
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    total = 0
    for uci in ucis:
        for uce in segment_uces(uci, processor):
            pares = pares_da_uce(uce, processor)
            assert _tokens_sem_quebra(pares) == uce.tokens, uce.uce_id
            assert [ativo for token, ativo in pares
                    if token in uce.tokens] == [
                processor.is_active(t) for t in uce.tokens]
            total += 1
    return total


@pytest.mark.parametrize(
    "expressoes",
    [(), (("isso", "acontece"), ("quando", "isso"), ("penso", "que"))])
def test_pares_da_uce_tokens_equal_uce_tokens_on_corpus_synth(
    expressoes: tuple[tuple[str, ...], ...],
) -> None:
    """RN-29 A sequência quebrada tem os mesmos tokens das UCEs do synth."""
    # Arrange
    processor = _processador(
        user_expressions={e: "_".join(e) for e in expressoes},
        anon_prefix="anon")

    # Act
    total = _conferir_tokens(import_directory(CORPUS_SYNTH), processor)

    # Assert
    assert total > 0


@pytest.mark.parametrize("nome", ["corpus_ordem_a.txt", "corpus_ordem_b.txt"])
def test_pares_da_uce_tokens_equal_uce_tokens_on_lema_fixture(nome: str) -> None:
    # Arrange
    texto = (FIXTURE_LEMA / nome).read_text(encoding="utf-8")
    ucis = [Uci(uci_id="d1", variables={}, text=texto)]

    # Act / Assert
    assert _conferir_tokens(ucis, _processador()) > 0


@pytest.mark.parametrize(
    "texto",
    ["dor forte... febre alta", "dor... forte e febre 12 alta",
     "dor 3,5 forte. febre... alta; dor forte"])
def test_pares_da_uce_keeps_study_expression_across_ellipsis(texto: str) -> None:
    """A expressão do estudo que atravessa reticências segue fundida."""
    # Arrange: o corte funde dor forte e forte febre por cima das reticências
    processor = _processador(user_expressions={
        ("dor", "forte"): "dor_forte", ("forte", "febre"): "forte_febre"})

    # Act / Assert
    assert _conferir_tokens([Uci(uci_id="d1", variables={}, text=texto)],
                            processor) > 0


def test_pares_da_uce_breaks_at_anonymization_marker() -> None:
    """RN-29 O marcador sem sublinhado quebra a sequência."""
    # Arrange
    processor = _processador(anon_prefix="anon")
    textos = ["criança anonmae chorou ontem", "criança anonmae chorou hoje"]

    # Act
    expressoes = _candidatos_do_texto(textos, processor)

    # Assert
    assert not any("anonmae" in e for e in expressoes)
    assert {"chorou ontem", "chorou hoje"} <= expressoes


def test_pares_da_uce_marks_the_marker_as_the_is_active_anon_rule() -> None:
    """O marcador conhecido do dicionário não é marcador, como no is_active."""
    # Arrange: faum está no dicionário do fixture e começa por "fa"
    processor = _processador(anon_prefix="fa")
    uce = _uces_do_texto("dor faum febre fazzz tosse", processor)[0]

    # Act
    pares = pares_da_uce(uce, processor)

    # Assert
    assert [token for token, _ in pares] == [
        "dor", "faum", "febre", MARCA_DE_QUEBRA, "tosse"]
    assert not processor.is_active("fazzz")


#: Tokens do contrato com o motivo anon do is_active: com e sem o prefixo, com
#: algarismo, sublinhado e maiúscula, forma do dicionário e stopword.
TOKENS_DO_CONTRATO = (
    "anonmae", "anon", "anon2", "anon_mae", "mae_anon", "ANONmae", "Anonmae",
    "xanonmae", "an", "faum", "fazzz", "fa", "dor", "anonpare", "", "_anon_",
)


@pytest.mark.parametrize("prefixo", ["anon", "fa", "an", "ANON", "", None])
@pytest.mark.parametrize("token", TOKENS_DO_CONTRATO)
def test_e_marcador_follows_the_anon_rule_of_is_active(
    prefixo: str | None, token: str,
) -> None:
    """RN-29 O marcador é o token que o prefixo tira do is_active.

    Se o preprocess.py mudar o motivo anon do is_active, este teste cai.
    """
    # Arrange: a mesma configuração, com e sem o prefixo
    stopwords = frozenset({"anonpare"})
    com = _processador(anon_prefix=prefixo, stopwords=stopwords)
    sem = _processador(anon_prefix=None, stopwords=stopwords)

    # Act
    marcador = _e_marcador(token, com)

    # Assert
    if sem.is_active(token):
        assert marcador == (not com.is_active(token))
    elif marcador:
        assert not com.is_active(token)
    if not prefixo:
        assert not marcador


def test_e_marcador_recognizes_the_documented_marker() -> None:
    # Arrange
    processor = _processador(anon_prefix="anon")

    # Act / Assert
    assert _e_marcador("anonmae", processor)
    assert not _e_marcador("mae", processor)


def test_pares_da_uce_error_does_not_show_the_document_id() -> None:
    """A mensagem do erro não traz o id do documento, que pode identificar."""
    # Arrange: tokens que o texto não reproduz
    uce = Uce(uci_id="paciente_joao", index=3, text="dor forte",
              tokens=["febre"])

    # Act
    with pytest.raises(NgramaError) as erro:
        pares_da_uce(uce, _processador())

    # Assert
    assert "paciente_joao" not in str(erro.value)
    assert "joao" not in str(erro.value)
