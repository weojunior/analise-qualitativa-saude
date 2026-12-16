# Requisitos: RN-30, RN-10, RN-11
"""Testes da auditoria da preparação (``labiialex_pipeline/auditoria_preparo.py``).

O corpus inventado ``CORPUS_A_MAO`` tem um token de cada motivo, sinônimos e
expressões das duas origens, e o resultado esperado está escrito à mão em
``ESPERADO_A_MAO``. Os demais testes usam o ``corpus_synth`` com o dicionário
sintético do fixture do lema.
"""

from __future__ import annotations

import json
import random
import unicodedata
from pathlib import Path

import pytest

from labiialex_pipeline import auditoria_preparo
from labiialex_pipeline.auditoria_preparo import (
    MOTIVOS_SO_CONTAGEM,
    N_ITENS_AUDITORIA,
    auditar_preparo,
    auditoria_em_json,
    contar_expressoes,
    contar_motivos,
    ordenar_contagens,
    par_do_sinonimo,
)
from labiialex_pipeline.corpus import (
    Uci,
    build_lemma_states,
    import_directory,
    segment_uces,
)
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import (
    MOTIVO_ANON,
    MOTIVO_DESCONHECIDA,
    MOTIVOS_INATIVOS,
    PreprocessConfig,
    Preprocessor,
)
from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS

REPO_ROOT = Path(__file__).resolve().parents[1]
CORPUS_SYNTH = REPO_ROOT / "corpus_synth"
FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"

#: Léxico do corpus inventado: forma, lema e tipo, como no lexique_pt.
FORMAS_A_MAO: dict[str, tuple[str, str]] = {
    "a": ("a", "art_def"),
    "de": ("de", "pre"),
    "comeu": ("comer", "ver"),
    "comer": ("comer", "ver"),
    "bem": ("bem", "adv"),
    "criança": ("criança", "nom"),
    "mãe": ("mãe", "nom"),
    "dor": ("dor", "nom"),
    "abdominal": ("abdominal", "adj"),
    "remédio": ("remédio", "nom"),
    "medicamento": ("medicamento", "nom"),
    "de_repente": ("de_repente", "adv"),
}
CHAVES_A_MAO: dict[str, int] = {
    "art_def": 2, "pre": 2, "ver": 1, "adv": 1, "nom": 1, "adj": 1,
}
#: Um documento por UCI, cada um curto o bastante para dar uma UCE só.
CORPUS_A_MAO: tuple[str, ...] = (
    "a criança comeu de repente o medicamento",
    "dor abdominal na criança anonmae x",
    "mãe comer remédio bem de",
    "criança dor abdominal medicamento a mãe",
    "de x",
    "abdominal",
)
#: Contado à mão sobre o CORPUS_A_MAO com a configuração de ``_processador_a_mao``.
ESPERADO_A_MAO: dict = {
    "itens_por_lista": 20,
    "tokens": {"total": 24, "ativos": 11},
    "motivos": {
        "anon": {"ocorrencias": 1, "formas": 1},
        "tamanho_minimo": {"ocorrencias": 5, "formas": 3,
                           "fora_do_dicionario": {"formas": 2, "ocorrencias": 3},
                           "mais_frequentes": [{"forma": "a", "ocorrencias": 2}]},
        "stopword": {"ocorrencias": 2, "formas": 1, "mais_frequentes": [
            {"forma": "mãe", "ocorrencias": 2}]},
        "adverbio": {"ocorrencias": 2, "formas": 2, "mais_frequentes": [
            {"forma": "bem", "ocorrencias": 1},
            {"forma": "de_repente", "ocorrencias": 1}]},
        "desconhecida": {"ocorrencias": 1, "formas": 1},
        "suplementar": {"ocorrencias": 2, "formas": 1, "mais_frequentes": [
            {"forma": "de", "ocorrencias": 2}]},
    },
    "abaixo_do_min_freq": {"min_freq": 3, "formas": 3, "ocorrencias": 5},
    "uces": {"total": 6, "sem_forma_retida": 2},
    "sinonimos": {"ocorrencias": 4, "pares": 2, "mais_frequentes": [
        {"variante": "comer", "canonico": "alimentar", "ocorrencias": 2},
        {"variante": "medicamento", "canonico": "remédio", "ocorrencias": 2}]},
    "expressoes": {
        "ocorrencias": 3,
        "usuario": {"ocorrencias": 2, "formas": 1, "mais_frequentes": [
            {"forma": "dor_abdominal", "ocorrencias": 2}]},
        "lexico": {"ocorrencias": 1, "formas": 1, "mais_frequentes": [
            {"forma": "de_repente", "ocorrencias": 1}]},
    },
}


def _processador_a_mao() -> Preprocessor:
    """Pré-processador do corpus inventado, com um filtro de cada motivo."""
    lexico = Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO),
                     {("de", "repente"): "de_repente"})
    return Preprocessor(lexico, PreprocessConfig(
        stopwords=frozenset({"mãe"}),
        synonyms={"medicamento": "remédio", "comer": "alimentar"},
        user_expressions={("dor", "abdominal"): "dor_abdominal"},
        adverbs_active=False, unknown_active=False, min_token_len=2,
        anon_prefix="anon",
    ))


def _segmentar(ucis: list[Uci], processor: Preprocessor) -> list[Uci]:
    """Monta o mapa do lema e segmenta, como o run_prepare."""
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    for uci in ucis:
        segment_uces(uci, processor)
    return ucis


def _ucis_a_mao() -> list[Uci]:
    """O corpus inventado, já segmentado."""
    ucis = [Uci(uci_id=f"d{i}", variables={}, text=texto)
            for i, texto in enumerate(CORPUS_A_MAO, start=1)]
    return _segmentar(ucis, _processador_a_mao())


#: Configurações do corpus_synth com o dicionário do fixture do lema.
CONFIGS_SYNTH: dict[str, dict] = {
    "padrao": {"anon_prefix": "anon"},
    "config_med": {"arquivos": True, "anon_prefix": "anon"},
    "filtros": {"arquivos": True, "adverbs_active": False, "unknown_active": False,
                "min_token_len": 5, "anon_prefix": "fo",
                "user_expressions": {("a", "gente"): "a_gente",
                                     ("no", "nosso", "caso"): "no_nosso_caso"}},
    "tamanho": {"min_token_len": 7, "anon_prefix": "anon"},
}


def _processador_synth(nome: str) -> Preprocessor:
    """Pré-processador do corpus_synth com a configuração dada."""
    config = dict(CONFIGS_SYNTH[nome])
    if config.pop("arquivos", False):
        config["stopwords"] = PreprocessConfig.load_stopwords(
            REPO_ROOT / "config_med" / "stopwords.txt")
        config["synonyms"] = PreprocessConfig.load_synonyms(
            REPO_ROOT / "config_med" / "synonyms.csv")
    return Preprocessor(Lexique.load(FIXTURE_LEMA), PreprocessConfig(**config))


def _ucis_synth(processor: Preprocessor) -> list[Uci]:
    """O corpus_synth segmentado, com o filtro de falantes do run_prepare."""
    ucis = import_directory(CORPUS_SYNTH, drop_speakers=list(DEFAULT_DROP_SPEAKERS))
    return _segmentar(ucis, processor)


# ------------------------------------------------------------- contagens


def test_auditar_preparo_matches_the_hand_counted_corpus() -> None:
    """RN-30 Cada motivo, sinônimo e expressão do corpus inventado bate com a mão."""
    # Arrange
    processor = _processador_a_mao()
    ucis = _ucis_a_mao()

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=3)

    # Assert
    assert [len(uci.uces) for uci in ucis] == [1] * len(CORPUS_A_MAO)
    assert auditoria == ESPERADO_A_MAO


@pytest.mark.parametrize("nome", sorted(CONFIGS_SYNTH))
def test_auditar_preparo_motives_plus_active_add_up_to_the_total(nome: str) -> None:
    """RN-30 A soma das ocorrências por motivo mais as ativas é o total de tokens."""
    # Arrange
    processor = _processador_synth(nome)
    ucis = _ucis_synth(processor)
    uces = [uce for uci in ucis for uce in uci.uces]

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=3)

    # Assert
    motivos = auditoria["motivos"]
    soma = sum(motivos[m]["ocorrencias"] for m in MOTIVOS_INATIVOS)
    assert list(motivos) == list(MOTIVOS_INATIVOS)
    assert soma + auditoria["tokens"]["ativos"] == auditoria["tokens"]["total"]
    assert auditoria["tokens"]["total"] == sum(len(u.tokens) for u in uces)
    assert auditoria["tokens"]["ativos"] == sum(len(u.active_lemmas) for u in uces)
    assert auditoria["uces"]["total"] == len(uces)


def test_auditar_preparo_counts_each_motive_on_the_synth_corpus() -> None:
    """RN-30 No corpus_synth com o config_med há stopword e nenhum outro motivo."""
    # Arrange
    processor = _processador_synth("config_med")
    ucis = _ucis_synth(processor)

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=3)

    # Assert
    motivos = auditoria["motivos"]
    assert motivos["stopword"]["ocorrencias"] > 0
    assert all(motivos[m]["ocorrencias"] == 0
               for m in MOTIVOS_INATIVOS if m != "stopword")
    assert auditoria["sinonimos"]["ocorrencias"] > 0
    assert auditoria["expressoes"]["ocorrencias"] == 0


def test_auditar_preparo_counts_the_study_expressions_on_the_synth_corpus() -> None:
    """RN-30 As expressões do estudo no synth contam como do usuário."""
    # Arrange
    processor = _processador_synth("filtros")
    ucis = _ucis_synth(processor)
    uces = [uce for uci in ucis for uce in uci.uces]
    esperado = sum(t in {"a_gente", "no_nosso_caso"} for u in uces for t in u.tokens)

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=3)

    # Assert
    usuario = auditoria["expressoes"]["usuario"]
    assert esperado > 0
    assert usuario["ocorrencias"] == esperado
    assert usuario["formas"] == 2
    assert auditoria["expressoes"]["lexico"]["ocorrencias"] == 0


def test_contar_expressoes_finds_the_user_group_after_a_lexicon_expression() -> None:
    """RN-30 Expressão do léxico antes da do usuário: cada uma na sua origem."""
    # Arrange: o léxico funde "de repente" antes de "dor_abdominal" na oração
    processor = _processador_a_mao()
    ucis = _segmentar([Uci(f"d{i}", {}, "de repente dor abdominal forte")
                       for i in range(3)], processor)

    # Act
    expressoes = auditar_preparo(ucis, processor, min_freq=1)["expressoes"]

    # Assert
    assert expressoes["ocorrencias"] == 6
    assert expressoes["usuario"]["mais_frequentes"] == [
        {"forma": "dor_abdominal", "ocorrencias": 3}]
    assert expressoes["lexico"]["mais_frequentes"] == [
        {"forma": "de_repente", "ocorrencias": 3}]


def test_contar_expressoes_counts_a_user_fusion_swallowed_by_the_lexicon_once() -> None:
    """RN-30 A fusão do usuário que o léxico engole conta só como do léxico."""
    # Arrange: o léxico funde o token do usuário com o vizinho (caso do revisor)
    lexico = Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO),
                     {("dor_abdominal", "aguda"): "dor_abdominal_aguda"})
    processor = Preprocessor(lexico, PreprocessConfig(
        user_expressions={("dor", "abdominal"): "dor_abdominal"}))
    ucis = _segmentar([Uci(f"d{i}", {}, "dor abdominal aguda falou")
                       for i in range(3)], processor)
    tokens = [t for uci in ucis for uce in uci.uces for t in uce.tokens]

    # Act
    expressoes = auditar_preparo(ucis, processor, min_freq=1)["expressoes"]

    # Assert
    assert tokens.count("dor_abdominal_aguda") == 3
    assert expressoes["ocorrencias"] == 3
    assert expressoes["usuario"] == {"ocorrencias": 0, "formas": 0,
                                     "mais_frequentes": []}
    assert expressoes["lexico"]["mais_frequentes"] == [
        {"forma": "dor_abdominal_aguda", "ocorrencias": 3}]


def test_contar_motivos_counts_surface_forms_not_lemmas() -> None:
    """RN-30 Formas distintas de um motivo são as de superfície, sem o lema."""
    # Arrange
    processor = Preprocessor(
        Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO), {}),
        PreprocessConfig(stopwords=frozenset({"comer"})))
    ucis = _segmentar([Uci("d1", {}, "comeu comer comeu criança")], processor)

    # Act
    _, por_motivo = contar_motivos(ucis[0].uces, processor)

    # Assert
    assert dict(por_motivo["stopword"]) == {"comeu": 2, "comer": 1}


def test_contar_sinonimos_counts_only_active_tokens() -> None:
    """RN-30 Sinônimo que leva a uma stopword conta só como stopword."""
    # Arrange
    processor = Preprocessor(
        Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO), {}),
        PreprocessConfig(stopwords=frozenset({"remédio"}),
                         synonyms={"medicamento": "remédio", "comer": "alimentar"}))
    ucis = _segmentar([Uci(f"d{i}", {}, "medicamento comeu criança")
                       for i in range(4)], processor)

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=1)

    # Assert
    assert auditoria["motivos"]["stopword"]["ocorrencias"] == 4
    assert auditoria["sinonimos"]["ocorrencias"] == 4
    assert auditoria["sinonimos"]["mais_frequentes"] == [
        {"variante": "comer", "canonico": "alimentar", "ocorrencias": 4}]


# ----------------------------------------------------------- ordem das listas


def test_ordenar_contagens_ignores_the_input_order() -> None:
    """RN-30 A ordem não depende da ordem em que as contagens chegam."""
    # Arrange
    pares = [("b", 2), ("a", 2), ("c", 3), ("d", 1), ("e", 2)]
    esperado = [("c", 3), ("a", 2), ("b", 2), ("e", 2), ("d", 1)]

    # Act / Assert
    for semente in range(5):
        embaralhados = list(pares)
        random.Random(semente).shuffle(embaralhados)
        assert ordenar_contagens(dict(embaralhados)) == esperado


def test_ordenar_contagens_breaks_ties_by_the_nfc_form() -> None:
    """RN-30 No empate, a forma em NFD fica onde fica a sua NFC (é depois de f)."""
    # Arrange
    nfd = unicodedata.normalize("NFD", "é")
    contagens = {nfd: 1, "f": 1}

    # Act
    ordem = [forma for forma, _ in ordenar_contagens(contagens)]

    # Assert
    assert nfd < "f"
    assert ordem == ["f", nfd]


def test_auditar_preparo_cuts_each_list_at_n_itens() -> None:
    """RN-30 Cada lista traz as N_ITENS_AUDITORIA formas de maior contagem."""
    # Arrange
    formas = [f"forma{chr(ord('a') + i)}" for i in range(N_ITENS_AUDITORIA + 5)]
    texto = " ".join(f for i, f in enumerate(formas) for _ in range(i + 1))
    processor = Preprocessor(Lexique({}, {}, {}),
                             PreprocessConfig(stopwords=frozenset(formas)))
    ucis = [Uci(f"d{i}", {}, texto) for i in range(4)]
    _segmentar(ucis, processor)

    # Act
    bloco = auditar_preparo(ucis, processor, min_freq=1)["motivos"]["stopword"]

    # Assert
    assert bloco["formas"] == len(formas)
    assert len(bloco["mais_frequentes"]) == N_ITENS_AUDITORIA
    assert bloco["mais_frequentes"][0]["forma"] == formas[-1]
    assert bloco["mais_frequentes"][-1]["forma"] == formas[5]


def test_auditar_preparo_cuts_the_synonym_list_at_n_itens() -> None:
    """RN-30 A lista de sinônimos traz os N_ITENS_AUDITORIA pares mais frequentes."""
    # Arrange
    variantes = [f"var{chr(ord('a') + i)}" for i in range(N_ITENS_AUDITORIA + 5)]
    texto = " ".join(v for i, v in enumerate(variantes) for _ in range(i + 1))
    processor = Preprocessor(Lexique({}, {"nom": 1}, {}), PreprocessConfig(
        synonyms={v: f"canon{v}" for v in variantes}))
    ucis = _segmentar([Uci(f"d{i}", {}, texto) for i in range(4)], processor)

    # Act
    sinonimos = auditar_preparo(ucis, processor, min_freq=1)["sinonimos"]

    # Assert
    lista = sinonimos["mais_frequentes"]
    assert sinonimos["pares"] == len(variantes)
    assert len(lista) == N_ITENS_AUDITORIA
    assert lista[0] == {"variante": variantes[-1], "canonico": f"canon{variantes[-1]}",
                        "ocorrencias": 4 * len(variantes)}
    assert lista[-1]["variante"] == variantes[5]


def test_auditar_preparo_breaks_synonym_ties_by_the_variant() -> None:
    """RN-30 Pares com a mesma contagem saem pela variante em NFC."""
    # Arrange
    processor = Preprocessor(Lexique({}, {"nom": 1}, {}), PreprocessConfig(
        synonyms={"zeta": "um", "alfa": "dois", "beta": "tres"}))
    ucis = _segmentar([Uci(f"d{i}", {}, "zeta alfa beta beta") for i in range(4)],
                      processor)

    # Act
    pares = auditar_preparo(ucis, processor, min_freq=1)["sinonimos"]

    # Assert
    assert [p["variante"] for p in pares["mais_frequentes"]] == ["beta", "alfa", "zeta"]
    assert pares["ocorrencias"] == 16


# ---------------------------------------------------------------- contrato


@pytest.mark.parametrize("nome", sorted(CONFIGS_SYNTH))
def test_par_do_sinonimo_agrees_with_preprocessor_lemma(nome: str) -> None:
    """RN-30 A regra copiada do ``lemma`` dá o mesmo canônico em todo token."""
    # Arrange
    processor = _processador_synth(nome)
    ucis = _ucis_synth(processor)
    tokens = {t for uci in ucis for uce in uci.uces for t in uce.tokens}
    tokens |= set(FORMAS_A_MAO) | {"medicamento", "alimentar", "zeta"}

    # Act / Assert
    for token in sorted(tokens):
        par = par_do_sinonimo(token, processor)
        lema = processor.lex.lookup(token).lemme
        if par is None:
            assert processor.lemma(token) == lema
        else:
            variante, canonico = par
            assert canonico == processor.lemma(token) != lema
            assert variante in processor.cfg.synonyms
            assert variante in {token, lema}


@pytest.mark.parametrize(
    ("synonyms", "token", "esperado"),
    [
        pytest.param({"comer": "alimentar"}, "comeu", ("comer", "alimentar"),
                     id="pelo-lema"),
        pytest.param({"comeu": "alimentar"}, "comeu", ("comeu", "alimentar"),
                     id="pelo-token"),
        pytest.param({"comer": "x", "comeu": "y"}, "comeu", ("comer", "x"),
                     id="lema-antes-do-token"),
        pytest.param({"comer": "beber", "beber": "comer"}, "comeu", None,
                     id="ciclo-volta-ao-lema"),
        pytest.param({"a": "b", "b": "c"}, "a", ("a", "c"), id="cadeia"),
        pytest.param({}, "comeu", None, id="sem-sinonimo"),
    ],
)
def test_par_do_sinonimo_follows_the_lemma_order(
    synonyms: dict[str, str], token: str, esperado: tuple[str, str] | None,
) -> None:
    """RN-30 Primeiro o lema do dicionário, depois o token, como no ``lemma``."""
    # Arrange
    processor = Preprocessor(Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO), {}),
                             PreprocessConfig(synonyms=synonyms))

    # Act / Assert
    assert par_do_sinonimo(token, processor) == esperado


def test_contar_expressoes_raises_without_the_document_name() -> None:
    """RN-30 Tokens que não batem param a auditoria, sem o nome do documento."""
    # Arrange
    processor = _processador_a_mao()
    ucis = _segmentar([Uci("paciente_joao", {}, "criança comeu"),
                       Uci("d2", {}, "criança")], processor)
    ucis[0].uces[0].tokens.append("joao")

    # Act / Assert
    with pytest.raises(PipelineError, match="documento 1") as erro:
        contar_expressoes(ucis, processor)
    assert "joao" not in str(erro.value)


def _ucis_com_expressao_do_usuario() -> tuple[list[Uci], Preprocessor]:
    """Um documento de nome identificável com uma expressão do usuário."""
    processor = _processador_a_mao()
    ucis = _segmentar([Uci("paciente_joao", {}, "dor abdominal na criança")],
                      processor)
    return ucis, processor


def test_contar_expressoes_raises_when_the_facade_diverges(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-30 Fusão da fachada diferente da do Preprocessor para a auditoria."""
    # Arrange: a fachada deixa de fundir a expressão do usuário
    ucis, processor = _ucis_com_expressao_do_usuario()
    monkeypatch.setattr(auditoria_preparo, "merge_expressions",
                        lambda tokens, tamanhos, expressoes, maior: (tokens, tamanhos))

    # Act / Assert
    with pytest.raises(PipelineError, match="recontagem") as erro:
        contar_expressoes(ucis, processor)
    assert "joao" not in str(erro.value)


def test_contar_expressoes_raises_when_the_cut_calls_another_method(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-30 Método que a fachada não tem vira PipelineError, não AttributeError."""
    # Arrange: o corte passa a chamar outro método do pré-processador
    ucis, processor = _ucis_com_expressao_do_usuario()

    def _corte_novo(texto: str, pre: Preprocessor) -> tuple[list[str], list[int]]:
        return [pre.query_form(texto)], [0]

    monkeypatch.setattr(auditoria_preparo, "text_tokens_by_clause", _corte_novo)

    # Act / Assert
    with pytest.raises(PipelineError, match="query_form") as erro:
        contar_expressoes(ucis, processor)
    assert "joao" not in str(erro.value)


def test_contar_motivos_raises_without_the_uce_id_for_another_processor() -> None:
    """RN-30 Outro pré-processador para a auditoria, com a posição da UCE."""
    # Arrange
    ucis = _segmentar([Uci("paciente_joao", {}, "criança comeu")],
                      _processador_a_mao())
    outro = Preprocessor(Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO), {}),
                         PreprocessConfig(stopwords=frozenset({"criança"})))

    # Act / Assert
    with pytest.raises(PipelineError, match="UCE 1") as erro:
        contar_motivos(ucis[0].uces, outro)
    assert "joao" not in str(erro.value)


# ------------------------------------------------------------------- LGPD


def test_auditar_preparo_lists_no_form_for_anon_and_unknown() -> None:
    """RN-30 Marcador e forma desconhecida entram só em contagens."""
    # Arrange
    processor = _processador_a_mao()
    marca = "zqxmarcaunica"
    ucis = _segmentar(
        [Uci(f"d{i}", {}, f"criança anon{marca} {marca} comeu") for i in range(4)],
        processor)

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=1)

    # Assert
    motivos = auditoria["motivos"]
    assert MOTIVOS_SO_CONTAGEM == {MOTIVO_ANON, MOTIVO_DESCONHECIDA}
    for motivo in MOTIVOS_SO_CONTAGEM:
        assert set(motivos[motivo]) == {"ocorrencias", "formas"}
        assert motivos[motivo]["ocorrencias"] == 4
    assert marca not in auditoria_em_json(auditoria)


def test_auditar_preparo_lists_only_dictionary_forms_under_minimum_length() -> None:
    """RN-30 Forma curta fora do dicionário entra só na contagem do tamanho."""
    # Arrange
    processor = Preprocessor(
        Lexique(dict(FORMAS_A_MAO), dict(CHAVES_A_MAO), {}),
        PreprocessConfig(min_token_len=4, unknown_active=False))
    ucis = _segmentar([Uci(f"d{i}", {}, "zé falou com a mãe") for i in range(3)],
                      processor)

    # Act
    auditoria = auditar_preparo(ucis, processor, min_freq=1)

    # Assert
    assert auditoria["motivos"]["tamanho_minimo"] == {
        "ocorrencias": 12, "formas": 4,
        "fora_do_dicionario": {"formas": 2, "ocorrencias": 6},
        "mais_frequentes": [{"forma": "a", "ocorrencias": 3},
                            {"forma": "mãe", "ocorrencias": 3}],
    }
    assert auditoria["motivos"]["desconhecida"]["ocorrencias"] == 3
    assert "zé" not in auditoria_em_json(auditoria)
    assert '"com"' not in auditoria_em_json(auditoria)


def _numeros(valor: object) -> list[object]:
    """Todos os números de um JSON carregado, em qualquer profundidade."""
    if isinstance(valor, dict):
        return [n for v in valor.values() for n in _numeros(v)]
    if isinstance(valor, list):
        return [n for v in valor for n in _numeros(v)]
    return [valor] if isinstance(valor, (int, float)) else []


def test_auditoria_em_json_is_deterministic_and_has_only_integers() -> None:
    """RN-30 Duas chamadas dão o mesmo texto, sem número com casa decimal."""
    # Arrange
    processor = _processador_a_mao()
    ucis = _ucis_a_mao()

    # Act
    primeiro = auditoria_em_json(auditar_preparo(ucis, processor, min_freq=3))
    segundo = auditoria_em_json(auditar_preparo(_ucis_a_mao(), _processador_a_mao(),
                                                min_freq=3))

    # Assert
    assert primeiro == segundo
    assert primeiro.endswith("}\n")
    assert json.loads(primeiro) == ESPERADO_A_MAO
    assert _numeros(json.loads(primeiro)) and all(
        isinstance(n, int) for n in _numeros(json.loads(primeiro)))


def test_nome_do_arquivo_da_auditoria() -> None:
    """RN-30 O arquivo tem nome fixo na raiz da preparação."""
    # Assert
    assert auditoria_preparo.NOME_ARQUIVO_AUDITORIA == "auditoria_preparo.json"
    assert N_ITENS_AUDITORIA == 20
