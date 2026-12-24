# Requisitos: RN-11, RNF-08, RN-15, RN-30
"""Testes de caracterização do pré-processamento configurável.

O léxico é sintético e fica em memória, porque os dicionários do IRaMuTeQ não
entram no CI. Cada forma leva o lema e o tipo que tem no ``lexique_pt`` do
labiia_lex 1.0.9 (conferido em 15/10/2026), e as chaves seguem o ``key.cfg``.
Por isso "pós" vira o lema "pó", "estar" é suplementar e as letras soltas
"h" e "x" também.
"""

from __future__ import annotations

import csv
import hashlib
import inspect
import json
import os
from pathlib import Path

import pytest

from labiialex_pipeline import doctor, preprocess
from labiialex_pipeline.corpus import (
    Uci,
    build_lemma_states,
    import_directory,
    segment_uces,
)
from labiialex_pipeline.errors import ConfigError, PipelineError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import (
    MOTIVO_ADVERBIO,
    MOTIVO_ANON,
    MOTIVO_DESCONHECIDA,
    MOTIVO_STOPWORD,
    MOTIVO_SUPLEMENTAR,
    MOTIVO_TAMANHO_MINIMO,
    MOTIVOS_INATIVOS,
    PreprocessConfig,
    Preprocessor,
    build_preprocessor,
    lemma_state_from_form,
    load_preprocessor,
)
from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "a": ("a", "art_def"),
    "o": ("o", "art_def"),
    "e": ("e", "conj"),
    "de": ("de", "pre"),
    "com": ("com", "pre"),
    "no": ("em", "pre"),
    "comeu": ("comer", "ver"),
    "falou": ("falar", "ver"),
    "é": ("ser", "ver"),
    "estar": ("estar", "ver_sup"),
    "bem": ("bem", "adv"),
    "muito": ("muito", "adv"),
    "criança": ("criança", "nom"),
    "mãe": ("mãe", "nom"),
    "dor": ("dor", "nom"),
    "abdominal": ("abdominal", "adj"),
    "remédio": ("remédio", "nom"),
    "medicamento": ("medicamento", "nom"),
    "pós": ("pó", "nom"),
    "operatório": ("operatório", "adj"),
    "imediato": ("imediato", "adj"),
    "bem-estar": ("bem-estar", "nom"),
    "h": ("h", "nom_sup"),
    "x": ("x", "nom_sup"),
    "anonimato": ("anonimato", "nom"),
    "de_repente": ("de_repente", "adv"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {
    "art_def": 2,
    "con": 2,
    "pre": 2,
    "ver": 1,
    "ver_sup": 2,
    "adv": 1,
    "nom": 1,
    "nom_sup": 2,
    "adj": 1,
}
#: Expressão do léxico (expression_pt.txt).
LEX_EXPRESSIONS: dict[tuple[str, ...], str] = {("de", "repente"): "de_repente"}

USER_EXPRESSIONS: dict[tuple[str, ...], str] = {
    ("dor", "abdominal"): "dor_abdominal",
    ("dor", "abdominal", "aguda"): "dor_abdominal_aguda",
}



@pytest.fixture
def lexique() -> Lexique:
    """Léxico sintético com os tipos do lexique_pt."""
    return Lexique(dict(FORMS), dict(KEYS), dict(LEX_EXPRESSIONS))


def _active(lexique: Lexique, text: str, **config: object) -> list[str]:
    """Lemas ativos do texto com a configuração dada."""
    return Preprocessor(lexique, PreprocessConfig(**config)).active_lemmas(text)


def _write(path: Path, content: str) -> Path:
    """Grava o arquivo de configuração em UTF-8 e devolve o caminho."""
    path.write_text(content, encoding="utf-8")
    return path


# ------------------------------------------------------------ formas ativas


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A criança comeu muito bem.", ["criança", "comer", "muito", "bem"]),
        ("mãe e criança", ["mãe", "criança"]),
        ("covid", ["covid"]),
        ("pós-operatório e bem-estar", ["pó", "operatório", "bem"]),
        ("10h e 3x", []),
        ("de repente", ["de_repente"]),
    ],
    ids=["padrao", "conj-fora-do-key-cfg", "desconhecida-ativa", "hifen", "digito",
         "expressao-lexico"],
)
def test_active_lemmas_default_config(
    lexique: Lexique, text: str, expected: list[str]
) -> None:
    # Act
    lemmas = _active(lexique, text)

    # Assert
    assert lemmas == expected


def test_preprocessor_without_config_uses_defaults(lexique: Lexique) -> None:
    # Act
    processor = Preprocessor(lexique)

    # Assert
    assert processor.cfg == PreprocessConfig()


def test_active_lemmas_unknown_supplementary_when_disabled(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "covid e dor", unknown_active=False)

    # Assert
    assert lemmas == ["dor"]


def test_active_lemmas_adverbs_supplementary_when_disabled(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "comeu muito bem", adverbs_active=False)

    # Assert
    assert lemmas == ["comer"]


def test_active_lemmas_min_token_len_drops_short_forms(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "dor e criança é", min_token_len=4)

    # Assert
    assert lemmas == ["criança"]


@pytest.mark.parametrize("stopword", ["comeu", "comer"], ids=["forma", "lema"])
def test_active_lemmas_stopword_matches_form_or_lemma(
    lexique: Lexique, stopword: str
) -> None:
    # Act
    lemmas = _active(lexique, "criança comeu", stopwords=frozenset({stopword}))

    # Assert
    assert lemmas == ["criança"]


def test_active_lemmas_stopword_matches_synonym_canonical(lexique: Lexique) -> None:
    # Act
    lemmas = _active(
        lexique,
        "medicamento remédio dor",
        synonyms={"medicamento": "remédio"},
        stopwords=frozenset({"remédio"}),
    )

    # Assert
    assert lemmas == ["dor"]


@pytest.mark.parametrize(
    ("synonyms", "expected"),
    [
        ({"comer": "alimentar"}, ["alimentar"]),
        ({"comeu": "engolir"}, ["engolir"]),
        ({"comer": "alimentar", "comeu": "engolir"}, ["alimentar"]),
    ],
    ids=["pelo-lema", "pela-forma", "lema-primeiro"],
)
def test_active_lemmas_synonym_lookup(
    lexique: Lexique, synonyms: dict[str, str], expected: list[str]
) -> None:
    # Act
    lemmas = _active(lexique, "comeu", synonyms=synonyms)

    # Assert
    assert lemmas == expected


def test_active_lemmas_synonym_chain_resolves_to_last(lexique: Lexique) -> None:
    # Arrange
    synonyms = {"medicamento": "remédio", "remédio": "fármaco"}

    # Act
    lemmas = _active(lexique, "medicamento remédio", synonyms=synonyms)

    # Assert
    assert lemmas == ["fármaco", "fármaco"]


def test_active_lemmas_synonym_cycle_is_noop(lexique: Lexique) -> None:
    # Arrange
    synonyms = {"medicamento": "remédio", "remédio": "medicamento"}

    # Act
    lemmas = _active(lexique, "medicamento remédio", synonyms=synonyms)

    # Assert
    assert lemmas == ["medicamento", "remédio"]


def test_active_lemmas_user_expression_longest_match_first(lexique: Lexique) -> None:
    # Act
    lemmas = _active(
        lexique,
        "Dor abdominal aguda e dor abdominal, dor",
        user_expressions=USER_EXPRESSIONS,
    )

    # Assert
    assert lemmas == ["dor_abdominal_aguda", "dor_abdominal", "dor"]


def test_apply_expressions_user_before_lexicon(lexique: Lexique) -> None:
    # Arrange
    config = PreprocessConfig(user_expressions=USER_EXPRESSIONS)
    processor = Preprocessor(lexique, config)

    # Act
    tokens = processor.apply_expressions(["dor", "abdominal", "de", "repente"])

    # Assert
    assert tokens == ["dor_abdominal", "de_repente"]


def test_apply_expressions_grouped_counts_tokens_per_group(lexique: Lexique) -> None:
    # Arrange
    processor = Preprocessor(
        lexique, PreprocessConfig(user_expressions=USER_EXPRESSIONS)
    )
    tokens = ["dor", "abdominal", "aguda", "e", "de", "repente", "dor"]

    # Act
    merged, sizes = processor.apply_expressions_grouped(tokens)

    # Assert
    assert merged == ["dor_abdominal_aguda", "e", "de_repente", "dor"]
    assert sizes == [3, 1, 2, 1]


@pytest.mark.parametrize(
    "tokens",
    [
        [],
        ["criança"],
        ["dor", "abdominal", "de", "repente"],
        ["de", "de", "repente", "dor", "abdominal", "aguda", "dor"],
    ],
    ids=["vazio", "sem-expressao", "usuario-e-lexico", "sobreposicao"],
)
def test_apply_expressions_grouped_matches_apply_expressions(
    lexique: Lexique, tokens: list[str]
) -> None:
    # Arrange
    processor = Preprocessor(
        lexique, PreprocessConfig(user_expressions=USER_EXPRESSIONS)
    )

    # Act
    merged, sizes = processor.apply_expressions_grouped(tokens)

    # Assert
    assert merged == processor.apply_expressions(tokens)
    assert sum(sizes) == len(tokens)


def test_active_lemmas_user_expression_beats_stopword_and_length(
    lexique: Lexique,
) -> None:
    # Act
    lemmas = _active(
        lexique,
        "dor abdominal",
        user_expressions=USER_EXPRESSIONS,
        stopwords=frozenset({"dor_abdominal"}),
        min_token_len=50,
    )

    # Assert
    assert lemmas == ["dor_abdominal"]


@pytest.mark.parametrize(
    ("anon_prefix", "expected"),
    [(None, ["anonmae", "falar", "criança"]), ("anon", ["falar", "criança"])],
    ids=["sem-prefixo", "com-prefixo"],
)
def test_active_lemmas_anon_prefix_drops_markers(
    lexique: Lexique, anon_prefix: str | None, expected: list[str]
) -> None:
    # Act
    lemmas = _active(lexique, "anonmae falou com a criança", anon_prefix=anon_prefix)

    # Assert
    assert lemmas == expected


def test_active_lemmas_anon_prefix_keeps_lexicon_words(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "o anonimato e a anonmae", anon_prefix="anon")

    # Assert
    assert lemmas == ["anonimato"]


def test_active_lemmas_anon_prefix_drops_underscore_marker(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "anon_mae falou", anon_prefix="anon")

    # Assert
    assert lemmas == ["falar"]


# ------------------------------------------------------------ carregadores


def test_load_stopwords_lowercases_and_skips_comments(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "stop.txt", "Dor\n  # comentário\n\nremédio \n#outro\n")

    # Act
    words = PreprocessConfig.load_stopwords(path)

    # Assert
    assert words == frozenset({"dor", "remédio"})


def test_load_stopwords_normalizes_like_text(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "stop.txt", "cafe\u0301\n\ufb01lho\n")

    # Act
    words = PreprocessConfig.load_stopwords(path)

    # Assert
    assert words == frozenset({"café", "filho"})


def test_load_stopwords_ignores_bom(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "stop.txt", "\ufeffdor\nremédio\n")

    # Act
    words = PreprocessConfig.load_stopwords(path)

    # Assert
    assert words == frozenset({"dor", "remédio"})


@pytest.mark.parametrize(
    "content",
    [
        "variante,canonico\nMedicamento,Remédio\n",
        "variante,canônico\nmedicamento,remédio\n",
        "from,to\nmedicamento,remédio\n",
        "\ufeffvariante,canonico\nmedicamento,remédio\n",
        "medicamento\tremédio\n",
        "medicamento,remédio,nota\n,vazio\nsó\n",
        "medicamento,reme\u0301dio\n",
        "\ufeffmedicamento,remédio\n",
        "variante;canonico\nmedicamento;remédio\n",
    ],
    ids=["virgula", "canonico-acentuado", "from-to", "bom-com-cabecalho", "tab",
         "linhas-incompletas", "nfd", "bom-sem-cabecalho", "ponto-e-virgula"],
)
def test_load_synonyms_current_behavior(tmp_path: Path, content: str) -> None:
    # Arrange
    path = _write(tmp_path / "syn.csv", content)

    # Act
    synonyms = PreprocessConfig.load_synonyms(path)

    # Assert
    assert synonyms == {"medicamento": "remédio"}


def test_ler_pares_de_config_skips_the_header_only_when_it_names_a_column(
    tmp_path: Path,
) -> None:
    # Arrange: a mesma primeira linha, com e sem o nome no cabeçalho
    path = _write(tmp_path / "pares.csv", "Tema;Semente\nA;b;c\n;x\n")

    # Act
    com_cabecalho = preprocess.ler_pares_de_config(path, {"semente"})
    sem_cabecalho = preprocess.ler_pares_de_config(path, {"variante"})

    # Assert
    assert com_cabecalho == [("a", "b")]
    assert sem_cabecalho == [("tema", "semente"), ("a", "b")]


def test_load_synonyms_skips_comments_and_blank_lines(tmp_path: Path) -> None:
    # Arrange: o separador sai da primeira linha que não é comentário
    path = _write(
        tmp_path / "syn.csv", "# meus sinônimos, v2\n\nmedicamento;remédio\n#a;b\n")

    # Act / Assert
    assert PreprocessConfig.load_synonyms(path) == {"medicamento": "remédio"}


@pytest.mark.parametrize(
    ("loader", "content"),
    [
        ("synonyms", 'variante,canonico\nmedicamento,"remédio;droga"\n'),
        ("expressions", "dor de barriga\tcólica;dor\n"),
    ],
)
def test_config_loaders_refuse_a_form_with_semicolon(
    tmp_path: Path, loader: str, content: str,
) -> None:
    """RNF-08 O ponto e vírgula na forma quebraria o cabeçalho do dtm.csv."""
    # Arrange
    path = _write(tmp_path / "lista.csv", content)

    # Act / Assert
    with pytest.raises(ConfigError, match="ponto e vírgula") as caught:
        _LOADERS[loader](path)
    assert "droga" not in str(caught.value)


@pytest.mark.parametrize(
    ("option", "content", "line", "n_warnings"),
    [
        ("synonyms", "variante,canonico\na,b\nc,d\nso\n",
         "sinônimos: 2 lidos, 1 linha de fora.", 0),
        ("synonyms", "variante,canonico\na;b\n",
         "sinônimos: 0 lidos, 1 linha de fora.", 1),
        ("synonyms", "variante;canonico\nzqa zqb;cólica\na;b\n",
         "sinônimos: 1 lidos, 1 linha de fora.", 1),
        ("stopwords", "# nota\numa\nduas\n",
         "stopwords: 2 lidos, 0 linhas de fora.", 0),
        ("stopwords", "uma\nremédio, medicamento\n",
         "stopwords: 1 lidos, 1 linha de fora.", 1),
        ("stopwords", "uma\npor exemplo\nb12\nbem-estar\ndor_abdominal\n",
         "stopwords: 2 lidos, 3 linhas de fora.", 1),
        ("synonyms", "variante;canonico\nb12;vitamina\na;b\n",
         "sinônimos: 1 lidos, 1 linha de fora.", 1),
        ("expressions", "dor abdominal\numa\n",
         "expressões: 1 lidos, 1 linha de fora.", 0),
        ("expressions", "uma\n", "expressões: 0 lidos, 1 linha de fora.", 1),
    ],
    ids=["linha-sem-par", "separador-trocado", "variante-com-espaco", "stopwords",
         "stopwords-com-virgula", "stopwords-sem-efeito", "variante-com-numero",
         "expressao-de-uma-palavra", "sem-expressao"],
)
def test_resumir_lista_counts_items_and_warns(
    tmp_path: Path, option: str, content: str, line: str, n_warnings: int,
) -> None:
    """RN-30 A lista sem efeito é avisada, sem a forma no aviso."""
    # Arrange
    path = _write(tmp_path / "lista.csv", content)

    # Act
    resumo = preprocess.resumir_lista(option, path)

    # Assert
    assert resumo.linha == line
    assert len(resumo.avisos) == n_warnings
    assert not any("zqa" in a or "remédio" in a for a in resumo.avisos)


def test_build_preprocessor_lowercases_the_anon_prefix(lexique: Lexique) -> None:
    # Act
    processor = build_preprocessor(lexique, anon_prefix="ANON")

    # Assert
    assert processor.motivo_inativo("anonmae") == preprocess.MOTIVO_ANON


def test_load_synonyms_empty_file_returns_empty(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "syn.csv", "")

    # Act
    synonyms = PreprocessConfig.load_synonyms(path)

    # Assert
    assert synonyms == {}


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (
            "Dor abdominal\n# comentário\n\numa\n",
            {("dor", "abdominal"): "dor_abdominal"},
        ),
        ("dor   abdominal\n", {("dor", "abdominal"): "dor_abdominal"}),
        ("dor abdominal aguda\tdaa\n", {("dor", "abdominal", "aguda"): "daa"}),
    ],
    ids=["espaco", "espacos-repetidos", "tab-com-substituto"],
)
def test_load_expressions_current_behavior(
    tmp_path: Path, content: str, expected: dict[tuple[str, ...], str]
) -> None:
    # Arrange
    path = _write(tmp_path / "expr.txt", content)

    # Act
    expressions = PreprocessConfig.load_expressions(path)

    # Assert
    assert expressions == expected


def test_load_expressions_tokenizes_phrase_like_text(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "expr.txt", "pós-operatório imediato\n")

    # Act
    expressions = PreprocessConfig.load_expressions(path)

    # Assert
    assert expressions == {
        ("pós", "operatório", "imediato"): "pós_operatório_imediato"
    }


def test_build_preprocessor_hyphenated_expression_matches_text(
    lexique: Lexique, tmp_path: Path
) -> None:
    # Arrange
    path = _write(tmp_path / "expr.txt", "pós-operatório imediato\n")
    processor = build_preprocessor(lexique, expressions_path=path)

    # Act
    lemmas = processor.active_lemmas("No pós-operatório imediato")

    # Assert
    assert lemmas == ["pós_operatório_imediato"]


# ------------------------------------------------------------ montagem


def _config_files(tmp_path: Path) -> tuple[Path, Path, Path]:
    """Grava stopwords, sinônimos e expressões de exemplo."""
    return (
        _write(tmp_path / "stop.txt", "muito\n"),
        _write(tmp_path / "syn.csv", "variante,canonico\nmedicamento,remédio\n"),
        _write(tmp_path / "expr.txt", "dor abdominal\n"),
    )


def test_build_preprocessor_reads_config_files(
    lexique: Lexique, tmp_path: Path
) -> None:
    # Arrange
    stop, syn, expr = _config_files(tmp_path)

    # Act
    processor = build_preprocessor(
        lexique, stop, syn, expr, adverbs_active=False, unknown_active=False,
        min_token_len=2, anon_prefix="anon",
    )

    # Assert
    assert processor.cfg == PreprocessConfig(
        stopwords=frozenset({"muito"}),
        synonyms={"medicamento": "remédio"},
        user_expressions={("dor", "abdominal"): "dor_abdominal"},
        adverbs_active=False,
        unknown_active=False,
        min_token_len=2,
        anon_prefix="anon",
    )


def test_load_preprocessor_rebuilds_prepared_json_block(
    lexique: Lexique, tmp_path: Path
) -> None:
    # Arrange
    stop, syn, expr = _config_files(tmp_path)
    info = {
        "preprocess": {
            "stopwords": str(stop),
            "synonyms": str(syn),
            "expressions": str(expr),
            "adverbs_active": False,
            "unknown_active": False,
            "min_token_len": 2,
            "anon_prefix": "anon",
        }
    }

    # Act
    processor = load_preprocessor(info, lexique)

    # Assert
    expected = build_preprocessor(lexique, stop, syn, expr, False, False, 2, "anon")
    assert processor.cfg == expected.cfg


@pytest.mark.parametrize(
    "info", [{}, {"preprocess": None}, {"preprocess": {}}],
    ids=["sem-bloco", "bloco-nulo", "bloco-vazio"],
)
def test_load_preprocessor_missing_block_uses_defaults(
    lexique: Lexique, info: dict
) -> None:
    # Act
    processor = load_preprocessor(info, lexique)

    # Assert
    assert processor.cfg == PreprocessConfig()


@pytest.mark.parametrize(
    "name", ["adverbs_active", "unknown_active", "min_token_len", "anon_prefix"]
)
def test_build_preprocessor_defaults_match_config(name: str) -> None:
    # Act
    default = inspect.signature(build_preprocessor).parameters[name].default

    # Assert
    assert default == getattr(PreprocessConfig(), name)


# ------------------------------------------------------------ estado do lema

#: Léxico sintético com um lema misto, um lema ``_x_`` e um lema homogêneo.
LEMMA_FORMS: dict[str, tuple[str, str]] = {
    "faum": ("lemaum", "nom"),
    "fadois": ("lemaum", "pre"),
    "faoito": ("_lemax_", "nom"),
    "fadez": ("lemahom", "adj"),
    "fadezum": ("lemahom", "ver"),
    "fanove": ("lemaadv", "adv"),
}

#: Variável com a pasta dos dicionários reais, fora do CI.
DICT_ENV: str = "LABIIALEX_DICT"


@pytest.fixture
def lemma_lexique() -> Lexique:
    """Léxico sintético do estado do lema, com as chaves do key.cfg."""
    return Lexique(dict(LEMMA_FORMS), dict(KEYS), {})


def _with_states(
    lexique: Lexique, states: dict[str, bool] | None, **config: object
) -> Preprocessor:
    """Pré-processador com a configuração e o mapa de estado dados."""
    processor = Preprocessor(lexique, PreprocessConfig(**config))
    processor.set_lemma_states(states)
    return processor


@pytest.mark.parametrize(
    ("states", "token", "expected"),
    [
        pytest.param({"lemaum": False}, "faum", False, id="forma-ativa-lema-sup"),
        pytest.param({"lemaum": True}, "fadois", True, id="forma-sup-lema-ativo"),
        pytest.param({"lemaum": True}, "faum", True, id="forma-ativa-lema-ativo"),
    ],
)
def test_is_active_follows_lemma_state_over_form_class(
    lemma_lexique: Lexique, states: dict[str, bool], token: str, expected: bool
) -> None:
    """RN-11 Com o mapa, o token recebe o estado do lema e não o da forma."""
    # Arrange
    processor = _with_states(lemma_lexique, states)

    # Act
    result = processor.is_active(token)

    # Assert
    assert result is expected


@pytest.mark.parametrize(
    ("token", "expected"),
    [("faum", True), ("fadois", False), ("fadez", True), ("desconhecida", True)],
)
def test_is_active_without_lemma_states_uses_form_class(
    lemma_lexique: Lexique, token: str, expected: bool
) -> None:
    """RN-11 Sem mapa, o estado sai da classe da própria forma, como antes."""
    # Arrange
    processor = _with_states(lemma_lexique, None)

    # Act
    result = processor.is_active(token)

    # Assert
    assert result is expected


def test_is_active_lemma_absent_from_states_uses_form_class(
    lemma_lexique: Lexique,
) -> None:
    """RN-11 Lema fora do mapa (forma só vista sem fusão) usa a classe da forma."""
    # Arrange
    processor = _with_states(lemma_lexique, {"lemahom": False})

    # Act
    states = [processor.is_active("faum"), processor.is_active("fadois")]

    # Assert
    assert states == [True, False]


@pytest.mark.parametrize("states", [None, {"_lemax_": False}], ids=["sem", "com"])
def test_is_active_lemma_between_underscores_is_supplementary(
    lemma_lexique: Lexique, states: dict[str, bool] | None
) -> None:
    """RN-11 Lema que começa e termina com sublinhado é suplementar."""
    # Arrange
    processor = _with_states(lemma_lexique, states)

    # Act
    result = processor.is_active("faoito")

    # Assert
    assert result is False


@pytest.mark.parametrize(
    ("config", "token", "expected"),
    [
        pytest.param({"stopwords": frozenset({"faum"})}, "faum", False, id="stopword"),
        pytest.param({"min_token_len": 5}, "faum", False, id="tamanho-minimo"),
        pytest.param({"adverbs_active": False}, "fanove", False, id="adverbio"),
        pytest.param({"unknown_active": False}, "lemaum", False, id="desconhecida"),
        pytest.param(
            {"user_expressions": {("fa", "oito"): "faoito"}}, "faoito", True,
            id="expressao-do-usuario",
        ),
    ],
)
def test_is_active_user_filters_keep_priority_over_lemma_state(
    lemma_lexique: Lexique, config: dict, token: str, expected: bool
) -> None:
    """RN-11 Os filtros do usuário valem por forma, antes do estado do lema."""
    # Arrange
    states = {"lemaum": True, "lemaadv": True}
    processor = _with_states(lemma_lexique, states, **config)

    # Act
    result = processor.is_active(token)

    # Assert
    assert result is expected


@pytest.mark.parametrize(
    ("form", "expected"),
    [("faum", True), ("fadois", False), ("faoito", False), ("desconhecida", True)],
)
def test_lemma_state_from_form_uses_class_and_underscore_mark(
    lemma_lexique: Lexique, form: str, expected: bool
) -> None:
    """RN-11 O estado que a primeira forma dá ao lema segue o parse_active."""
    # Act
    result = lemma_state_from_form(lemma_lexique.lookup(form))

    # Assert
    assert result is expected


def test_active_lemmas_without_mixed_lemma_ignore_lemma_states(
    lexique: Lexique,
) -> None:
    """RN-11 Sem lema misto, o mapa do lema não muda nenhuma forma ativa."""
    # Arrange
    text = "A criança comeu muito bem, e a mãe falou de repente com o remédio."
    states = {
        entry.lemme: entry.is_active
        for entry in (lexique.lookup(form) for form in FORMS)
    }
    plain = Preprocessor(lexique)

    # Act
    with_map = _with_states(lexique, states).active_lemmas(text)

    # Assert
    assert with_map == plain.active_lemmas(text)


def _dictionary_forms(folder: Path) -> list[str]:
    """Formas da primeira coluna do lexique_pt.txt."""
    path = folder / "lexique_pt.txt"
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [line.split("\t")[0] for line in lines if line.count("\t") >= 2]


@pytest.mark.skipif(
    not os.environ.get(DICT_ENV), reason="dicionário real fora do CI"
)
def test_current_dictionary_has_no_mixed_lemma() -> None:
    """RN-11 Com o dicionário padrão nenhum lema é misto, e o resultado não muda.

    Toda forma do dicionário dá ao seu lema o mesmo estado que a classe dela
    já dava. Assim, para formas do dicionário, a ordem do corpus não decide
    nada. A exceção são as formas desconhecidas com a grafia de um lema que não
    é forma, registradas no README.
    """
    # Arrange
    folder = Path(os.environ[DICT_ENV]).expanduser()
    lexique = Lexique.load(folder)
    entries = [lexique.lookup(form) for form in _dictionary_forms(folder)]
    states: dict[str, set[bool]] = {}

    # Act
    for entry in entries:
        states.setdefault(entry.lemme, set()).add(lemma_state_from_form(entry))
    changed = [e.forme for e in entries if lemma_state_from_form(e) != e.is_active]

    # Assert
    assert len(entries) > 0
    assert changed == []
    assert [lemma for lemma, found in states.items() if len(found) > 1] == []


# ---------------------------------- D16: arquivo de configuração em formato errado

#: Texto de uma stopword no formato RTF do TextEdit, com a extensão ``.txt``.
RTF_BYTES = rb"{\rtf1\ansi\deff0 {\fonttbl{\f0 Helvetica;}} \f0 uma\par comida\par }"
#: Texto com acento gravado em latin-1, que não é UTF-8 válido.
LATIN1_BYTES = "ação\nachar\n".encode("latin-1")

_LOADERS = {
    "stopwords": PreprocessConfig.load_stopwords,
    "synonyms": PreprocessConfig.load_synonyms,
    "expressions": PreprocessConfig.load_expressions,
}


@pytest.mark.parametrize("loader", sorted(_LOADERS))
@pytest.mark.parametrize(
    "data",
    [
        pytest.param(RTF_BYTES, id="rtf"),
        pytest.param(LATIN1_BYTES, id="latin1"),
    ],
)
def test_config_loaders_reject_rtf_and_non_utf8_with_a_pipeline_error(
    tmp_path: Path, loader: str, data: bytes,
) -> None:
    """RNF-08 configuração em RTF ou fora do UTF-8 para com erro do pipeline."""
    # Arrange
    path = tmp_path / "config.txt"
    path.write_bytes(data)

    # Act
    with pytest.raises(PipelineError):
        _LOADERS[loader](path)


@pytest.mark.parametrize("data", [RTF_BYTES, LATIN1_BYTES], ids=["rtf", "latin1"])
def test_config_loaders_raise_config_error_naming_the_file(
    tmp_path: Path, data: bytes,
) -> None:
    """RNF-08 a ConfigError cita o arquivo."""
    # Arrange
    path = tmp_path / "stopwords_do_estudo.txt"
    path.write_bytes(data)

    # Act / Assert
    with pytest.raises(ConfigError, match="stopwords_do_estudo.txt"):
        PreprocessConfig.load_stopwords(path)


def test_config_loader_with_missing_file_raises_config_error(tmp_path: Path) -> None:
    """RNF-08 arquivo de configuração ausente para com ConfigError."""
    # Act / Assert
    with pytest.raises(ConfigError, match="nao_existe.txt"):
        PreprocessConfig.load_expressions(tmp_path / "nao_existe.txt")


def test_rtf_magic_matches_doctor() -> None:
    """A cópia do doctor.py, que não importa o preprocess, não diverge."""
    # Act / Assert
    assert preprocess.RTF_MAGIC == doctor.RTF_MAGIC


# ------------------------------------------- D13: forma de busca da consulta


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        pytest.param("dor abdominal", "dor_abdominal", id="expressao-do-usuario"),
        pytest.param("  De Repente ", "de_repente", id="expressao-do-lexique"),
        pytest.param("dor-abdominal", "dor_abdominal", id="com-hifen"),
        pytest.param("dor_abdominal", "dor_abdominal", id="com-sublinhado"),
        pytest.param("Dor", "dor", id="uma-palavra"),
        pytest.param("dor muito", "dor muito", id="multipalavra-sem-expressao"),
    ],
)
def test_query_form_fuses_only_a_query_that_forms_an_expression(
    lexique: Lexique, query: str, expected: str,
) -> None:
    """RN-15 Só a consulta que forma expressão vira a expressão fundida."""
    # Arrange
    processor = Preprocessor(
        lexique, PreprocessConfig(user_expressions=dict(USER_EXPRESSIONS)),
    )

    # Act
    result = processor.query_form(query)

    # Assert
    assert result == expected


# ------------------------------------------- equivalência do is_active com a base

#: Raiz do repositório, de onde saem o corpus_synth e o config_med.
REPO_ROOT: Path = Path(__file__).resolve().parents[1]
#: Fixture com o is_active congelado pelo código da base (ver o README da pasta).
FIXTURE_AUDITORIA: Path = REPO_ROOT / "tests" / "fixtures" / "auditoria_preparo"
#: Dicionário sintético do estado do lema.
FIXTURE_LEMA_DIR: Path = REPO_ROOT / "tests" / "fixtures" / "lema"
#: Léxico que é o dicionário real, fora do CI.
LEXICO_REAL: str = "dicionario_real"


def _casos_da_base() -> dict:
    """Léxicos, tokens e casos do ``casos_is_active.json``."""
    caminho = FIXTURE_AUDITORIA / "casos_is_active.json"
    return json.loads(caminho.read_text(encoding="utf-8"))


def _is_active_da_base() -> dict[str, list[tuple[str, bool]]]:
    """Tokens e estado de cada caso, na ordem do ``is_active_base.csv``."""
    caminho = FIXTURE_AUDITORIA / "is_active_base.csv"
    with caminho.open(encoding="utf-8", newline="") as handle:
        linhas = list(csv.DictReader(handle, delimiter=";"))
    esperado: dict[str, list[tuple[str, bool]]] = {}
    for linha in linhas:
        esperado.setdefault(linha["caso"], []).append(
            (linha["token"], linha["ativo"] == "1"))
    return esperado


def _lexico_do_caso(nome: str, lexicos: dict) -> Lexique:
    """Léxico do caso: em memória, o do fixture do lema ou o real."""
    if nome == "fixture_lema":
        return Lexique.load(FIXTURE_LEMA_DIR)
    if nome == LEXICO_REAL:
        return Lexique.load(Path(os.environ[DICT_ENV]).expanduser())
    dados = lexicos[nome]
    formas = {forma: tuple(valor) for forma, valor in dados["formas"].items()}
    expressoes = {tuple(partes): valor for partes, valor in dados["expressoes"]}
    return Lexique(formas, dict(dados["chaves"]), expressoes)


def _configuracao_do_caso(caso: dict) -> PreprocessConfig:
    """Configuração do caso, com os arquivos do repositório e o que vem inline."""
    cfg = dict(caso["config"])
    arquivos = caso.get("arquivos", {})
    stopwords = set(cfg.pop("stopwords", []))
    sinonimos = dict(cfg.pop("synonyms", {}))
    if "stopwords" in arquivos:
        stopwords |= PreprocessConfig.load_stopwords(
            REPO_ROOT / arquivos["stopwords"])
    if "synonyms" in arquivos:
        sinonimos = {
            **PreprocessConfig.load_synonyms(REPO_ROOT / arquivos["synonyms"]),
            **sinonimos,
        }
    expressoes = {
        tuple(partes): valor for partes, valor in cfg.pop("user_expressions", [])
    }
    return PreprocessConfig(stopwords=frozenset(stopwords), synonyms=sinonimos,
                            user_expressions=expressoes, **cfg)


def _ucis_do_caso(nome: str) -> list[Uci]:
    """UCIs do corpus do caso: o corpus_synth ou um texto do fixture do lema."""
    if nome == "corpus_synth":
        return import_directory(REPO_ROOT / "corpus_synth",
                                drop_speakers=list(DEFAULT_DROP_SPEAKERS))
    caminho = FIXTURE_LEMA_DIR / f"corpus_ordem_{nome[-1]}.txt"
    return [Uci(uci_id="d1", variables={}, text=caminho.read_text(encoding="utf-8"))]


def _tokens_do_caso(caso: dict, dados: dict) -> tuple[Preprocessor, list[str]]:
    """Pré-processador do caso e os tokens distintos, na ordem do texto.

    No caso de corpus, o mapa de estado do lema sai do próprio corpus, como na
    preparação, e os tokens são os ``Uce.tokens``.
    """
    processor = Preprocessor(_lexico_do_caso(caso["lexico"], dados["lexicos"]),
                             _configuracao_do_caso(caso))
    if "corpus" not in caso:
        processor.set_lemma_states(caso.get("estados"))
        return processor, list(dados["tokens"][caso["tokens"]])
    ucis = _ucis_do_caso(caso["corpus"])
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    vistos: dict[str, None] = {}
    for uci in ucis:
        for uce in segment_uces(uci, processor):
            for token in uce.tokens:
                vistos.setdefault(token, None)
    return processor, list(vistos)


def _pular_sem_o_dicionario_da_base(caso: dict, dados: dict) -> None:
    """Pula o caso do dicionário real fora dele ou com outro dicionário."""
    if caso["lexico"] != LEXICO_REAL:
        return
    if not os.environ.get(DICT_ENV):
        pytest.skip("dicionário real fora do CI")
    lexique = Path(os.environ[DICT_ENV]).expanduser() / "lexique_pt.txt"
    sha256 = hashlib.sha256(lexique.read_bytes()).hexdigest()
    if sha256 != dados["sha256_lexique_real"]:
        pytest.skip("dicionário real diferente do que gerou a lista congelada")


@pytest.mark.parametrize("nome", [c["nome"] for c in _casos_da_base()["casos"]])
def test_is_active_matches_the_frozen_base_on_every_token(nome: str) -> None:
    """RN-30 O is_active dá o mesmo estado que o código da base em cada token."""
    # Arrange
    dados = _casos_da_base()
    caso = next(c for c in dados["casos"] if c["nome"] == nome)
    _pular_sem_o_dicionario_da_base(caso, dados)
    esperado = _is_active_da_base()[nome]

    # Act
    processor, tokens = _tokens_do_caso(caso, dados)
    obtido = [(token, processor.is_active(token)) for token in tokens]

    # Assert
    assert len(esperado) > 0
    assert obtido == esperado



# ------------------------------------------------- motivo de o token ficar fora


def test_motivos_inativos_follow_the_cascade_order() -> None:
    """RN-30 Os motivos vêm na ordem da cascata do is_active, com nomes fixos."""
    # Assert
    assert MOTIVOS_INATIVOS == (
        MOTIVO_ANON, MOTIVO_TAMANHO_MINIMO, MOTIVO_STOPWORD, MOTIVO_ADVERBIO,
        MOTIVO_DESCONHECIDA, MOTIVO_SUPLEMENTAR,
    )
    assert MOTIVOS_INATIVOS == (
        "anon", "tamanho_minimo", "stopword", "adverbio", "desconhecida",
        "suplementar",
    )


@pytest.mark.parametrize(
    ("config", "token", "expected"),
    [
        pytest.param({"anon_prefix": "anon"}, "anonmae", MOTIVO_ANON, id="anon"),
        pytest.param({"min_token_len": 5}, "mãe", MOTIVO_TAMANHO_MINIMO,
                     id="tamanho-minimo"),
        pytest.param({"stopwords": frozenset({"mãe"})}, "mãe", MOTIVO_STOPWORD,
                     id="stopword-forma"),
        pytest.param({"stopwords": frozenset({"comer"})}, "comeu", MOTIVO_STOPWORD,
                     id="stopword-lema"),
        pytest.param({"stopwords": frozenset({"remédio"}),
                      "synonyms": {"medicamento": "remédio"}},
                     "medicamento", MOTIVO_STOPWORD, id="stopword-sinonimo"),
        pytest.param({"adverbs_active": False}, "bem", MOTIVO_ADVERBIO,
                     id="adverbio"),
        pytest.param({"unknown_active": False}, "covid", MOTIVO_DESCONHECIDA,
                     id="desconhecida"),
        pytest.param({}, "estar", MOTIVO_SUPLEMENTAR, id="suplementar-ver-sup"),
        pytest.param({}, "de", MOTIVO_SUPLEMENTAR, id="suplementar-pre"),
        pytest.param({}, "e", MOTIVO_SUPLEMENTAR, id="chave-fora-do-key-cfg"),
        pytest.param({}, "criança", None, id="ativa"),
        pytest.param({}, "covid", None, id="desconhecida-ativa"),
        pytest.param({"user_expressions": dict(USER_EXPRESSIONS),
                      "stopwords": frozenset({"dor_abdominal"}),
                      "min_token_len": 50},
                     "dor_abdominal", None, id="expressao-do-usuario"),
    ],
)
def test_motivo_inativo_names_the_filter_that_drops_the_token(
    lexique: Lexique, config: dict, token: str, expected: str | None,
) -> None:
    """RN-30 Cada filtro da cascata tem o seu motivo, e o token ativo não tem."""
    # Arrange
    processor = Preprocessor(lexique, PreprocessConfig(**config))

    # Act
    motivo = processor.motivo_inativo(token)

    # Assert
    assert motivo == expected
    assert processor.is_active(token) is (expected is None)


@pytest.mark.parametrize(
    ("config", "token", "expected"),
    [
        pytest.param({"anon_prefix": "dor",
                      "user_expressions": dict(USER_EXPRESSIONS)},
                     "dor_abdominal", MOTIVO_ANON, id="anon-antes-da-expressao"),
        pytest.param({"anon_prefix": "an", "min_token_len": 10}, "anonmae",
                     MOTIVO_ANON, id="anon-antes-do-tamanho"),
        pytest.param({"min_token_len": 10, "stopwords": frozenset({"mãe"})},
                     "mãe", MOTIVO_TAMANHO_MINIMO, id="tamanho-antes-da-stopword"),
        pytest.param({"stopwords": frozenset({"bem"}), "adverbs_active": False},
                     "bem", MOTIVO_STOPWORD, id="stopword-antes-do-adverbio"),
        pytest.param({"stopwords": frozenset({"covid"}), "unknown_active": False},
                     "covid", MOTIVO_STOPWORD, id="stopword-antes-da-desconhecida"),
        pytest.param({"stopwords": frozenset({"de"})}, "de", MOTIVO_STOPWORD,
                     id="stopword-antes-do-suplementar"),
        pytest.param({"min_token_len": 2}, "h", MOTIVO_TAMANHO_MINIMO,
                     id="tamanho-antes-do-suplementar"),
    ],
)
def test_motivo_inativo_returns_the_first_filter_of_the_cascade(
    lexique: Lexique, config: dict, token: str, expected: str,
) -> None:
    """RN-30 Token que cai em mais de um filtro leva o motivo do primeiro."""
    # Arrange
    processor = Preprocessor(lexique, PreprocessConfig(**config))

    # Act
    motivo = processor.motivo_inativo(token)

    # Assert
    assert motivo == expected


@pytest.mark.parametrize(
    ("states", "config", "token", "expected"),
    [
        pytest.param({"lemaadv": False}, {"adverbs_active": False}, "fanove",
                     MOTIVO_ADVERBIO, id="adverbio-antes-do-estado-do-lema"),
        pytest.param({"lemaadv": False}, {}, "fanove", MOTIVO_SUPLEMENTAR,
                     id="adverbio-ativo-com-lema-suplementar"),
        pytest.param({"lemaum": False}, {"unknown_active": False}, "lemaum",
                     MOTIVO_DESCONHECIDA, id="desconhecida-antes-do-estado"),
        pytest.param({"lemaum": False}, {}, "lemaum", MOTIVO_SUPLEMENTAR,
                     id="desconhecida-com-lema-suplementar"),
        pytest.param({"lemaum": False}, {}, "faum", MOTIVO_SUPLEMENTAR,
                     id="forma-ativa-lema-suplementar"),
        pytest.param(None, {}, "faoito", MOTIVO_SUPLEMENTAR,
                     id="lema-entre-sublinhados"),
        pytest.param({"lemaum": True}, {}, "fadois", None, id="forma-sup-lema-ativo"),
    ],
)
def test_motivo_inativo_marks_the_lemma_state_as_supplementary(
    lemma_lexique: Lexique, states: dict[str, bool] | None, config: dict,
    token: str, expected: str | None,
) -> None:
    """RN-11 RN-30 O estado do lema não ativo vem por último, como suplementar."""
    # Arrange
    processor = _with_states(lemma_lexique, states, **config)

    # Act
    motivo = processor.motivo_inativo(token)

    # Assert
    assert motivo == expected


@pytest.mark.parametrize("nome", [c["nome"] for c in _casos_da_base()["casos"]])
def test_motivo_inativo_agrees_with_is_active_on_every_frozen_token(
    nome: str,
) -> None:
    """RN-30 Sem motivo é ativo, com motivo é inativo, em todo token da lista."""
    # Arrange
    dados = _casos_da_base()
    caso = next(c for c in dados["casos"] if c["nome"] == nome)
    _pular_sem_o_dicionario_da_base(caso, dados)
    processor, tokens = _tokens_do_caso(caso, dados)

    # Act
    motivos = [processor.motivo_inativo(token) for token in tokens]

    # Assert
    assert [m is None for m in motivos] == [processor.is_active(t) for t in tokens]
    assert {m for m in motivos if m is not None} <= set(MOTIVOS_INATIVOS)
