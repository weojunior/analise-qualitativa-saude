"""Testes de caracterização do pré-processamento configurável.

O léxico é sintético e fica em memória, porque os dicionários do IRaMuTeQ não
entram no CI. Cada forma leva o lema e o tipo que tem no ``lexique_pt`` do
labiia_lex 1.0.9 (conferido em 15/10/2026), e as chaves seguem o ``key.cfg``.
Por isso "pós" vira o lema "pó", "estar" é suplementar e as letras soltas
"h" e "x" também.

Os casos marcados com ``xfail`` estrito descrevem o comportamento desejado para
os defeitos achados em 15/10/2026. A correção remove a marca.
"""

from __future__ import annotations

import inspect
from pathlib import Path

import pytest

from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import (
    PreprocessConfig,
    Preprocessor,
    build_preprocessor,
    load_preprocessor,
)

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

NFKC_REASON = (
    "Defeito: a configuração não passa pela mesma normalização NFKC do texto."
)
BOM_REASON = (
    "Defeito: o BOM gruda na primeira linha da configuração, mas os leitores "
    "do corpus já usam utf-8-sig."
)
EMPTY_REASON = "Defeito: arquivo de sinônimos vazio quebra com IndexError."
SEMICOLON_REASON = (
    "Defeito: o separador ';' do CSV do Excel em português devolve vazio."
)
EXPRESSION_REASON = (
    "Defeito: a frase da expressão não passa pelo tokenize, e a que tem hífen "
    "nunca casa com os tokens."
)
ANON_REASON = (
    "Defeito: o prefixo de anonimização torna suplementares palavras do "
    "léxico, como 'anonimato'."
)


def _defect(case_id: str, *values: object, reason: str, **xfail: object) -> object:
    """Caso de defeito: o comportamento desejado, marcado como xfail estrito."""
    return pytest.param(
        *values,
        id=case_id,
        marks=pytest.mark.xfail(strict=True, reason=reason, **xfail),
    )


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
    ids=["padrao", "conj-suplementar", "desconhecida-ativa", "hifen", "digito",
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


@pytest.mark.xfail(strict=True, reason=ANON_REASON)
def test_active_lemmas_anon_prefix_keeps_lexicon_words(lexique: Lexique) -> None:
    # Act
    lemmas = _active(lexique, "o anonimato e a anonmae", anon_prefix="anon")

    # Assert
    assert lemmas == ["anonimato"]


# ------------------------------------------------------------ carregadores


def test_load_stopwords_lowercases_and_skips_comments(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "stop.txt", "Dor\n  # comentário\n\nremédio \n#outro\n")

    # Act
    words = PreprocessConfig.load_stopwords(path)

    # Assert
    assert words == frozenset({"dor", "remédio"})


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        _defect("bom", "\ufeffdor\nremédio\n", {"dor", "remédio"}, reason=BOM_REASON),
        _defect("nfd", "cafe\u0301\n", {"café"}, reason=NFKC_REASON),
    ],
)
def test_load_stopwords_defects_desired_behavior(
    tmp_path: Path, content: str, expected: set[str]
) -> None:
    # Arrange
    path = _write(tmp_path / "stop.txt", content)

    # Act
    words = PreprocessConfig.load_stopwords(path)

    # Assert
    assert words == frozenset(expected)


@pytest.mark.parametrize(
    "content",
    [
        "variante,canonico\nMedicamento,Remédio\n",
        "variante,canônico\nmedicamento,remédio\n",
        "from,to\nmedicamento,remédio\n",
        "\ufeffvariante,canonico\nmedicamento,remédio\n",
        "medicamento\tremédio\n",
        "medicamento,remédio,nota\n,vazio\nsó\n",
    ],
    ids=["virgula", "canonico-acentuado", "from-to", "bom-com-cabecalho", "tab",
         "linhas-incompletas"],
)
def test_load_synonyms_current_behavior(tmp_path: Path, content: str) -> None:
    # Arrange
    path = _write(tmp_path / "syn.csv", content)

    # Act
    synonyms = PreprocessConfig.load_synonyms(path)

    # Assert
    assert synonyms == {"medicamento": "remédio"}


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        _defect("vazio", "", {}, reason=EMPTY_REASON, raises=IndexError),
        _defect(
            "ponto-e-virgula",
            "variante;canonico\nmedicamento;remédio\n",
            {"medicamento": "remédio"},
            reason=SEMICOLON_REASON,
        ),
        _defect(
            "bom-sem-cabecalho",
            "\ufeffmedicamento,remédio\n",
            {"medicamento": "remédio"},
            reason=BOM_REASON,
        ),
        _defect(
            "nfd",
            "medicamento,reme\u0301dio\n",
            {"medicamento": "remédio"},
            reason=NFKC_REASON,
        ),
    ],
)
def test_load_synonyms_defects_desired_behavior(
    tmp_path: Path, content: str, expected: dict[str, str]
) -> None:
    # Arrange
    path = _write(tmp_path / "syn.csv", content)

    # Act
    synonyms = PreprocessConfig.load_synonyms(path)

    # Assert
    assert synonyms == expected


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


@pytest.mark.xfail(strict=True, reason=EXPRESSION_REASON)
def test_load_expressions_tokenizes_phrase_like_text(tmp_path: Path) -> None:
    # Arrange
    path = _write(tmp_path / "expr.txt", "pós-operatório imediato\n")

    # Act
    expressions = PreprocessConfig.load_expressions(path)

    # Assert
    assert expressions == {
        ("pós", "operatório", "imediato"): "pós_operatório_imediato"
    }


@pytest.mark.xfail(strict=True, reason=EXPRESSION_REASON)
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
