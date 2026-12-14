# Requisitos: RN-11
"""Testes de caracterização do léxico do IRaMuTeQ (lexique.py).

Os arquivos do léxico são sintéticos e ficam em ``tmp_path``, porque os
dicionários do IRaMuTeQ não entram no CI. O formato imita o do labiia_lex 1.0.9
(conferido em 16 e 18/10/2026): o ``lexique_pt.txt`` tem três colunas separadas por
tab e linhas terminadas em ``\\r\\r\\n``, o ``key.cfg`` tem a seção ``[KEYS]`` e o
``expression_pt.txt`` tem uma linha separada por espaço. Os ``expression_*``
de outros idiomas têm tab e duas colunas (en, gl, it), três (de, ro) ou dez
(fr). O de alemão põe aspas nos campos, e o de galego começa com BOM.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from labiialex_pipeline.errors import LexiqueError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.tokenize import tokenize

#: key.cfg do labiia_lex 1.0.9, na íntegra.
KEY_CFG = """[KEYS]
art_def = 2
pre = 2
adj_dem = 2
ono = 2
pro_per = 2
ver_sup = 2
adv = 1
ver = 1
adj_ind = 2
adj_pos = 2
aux = 2
adj_int = 2
pro_ind = 2
adj = 1
pro_dem = 2
nom = 1
art_ind = 2
pro_pos = 2
nom_sup = 2
adv_sup = 2
adj_sup = 2
adj_num = 2
pro_rel = 2
con = 2
num = 2
nr = 1
sw = 2
pro = 2
"""

#: Linhas do léxico sintético, no formato do lexique_pt.
LEXIQUE_LINES = [
    "criança\tcriança\tnom",
    "comeu\tcomer\tver",
    "a\ta\tart_def",
    "e\te\tconj",
    "dois\tdois\tadj_num",
    "que\tque\tpro_int",
    "bonito\tbonito\tadj ",
    "Brasil\tBrasil\tnom",
    "sem_tipo\tsem_tipo\t",
    "sem_lema\t\tver",
    "linha\tquebrada",
]

def _write_dictionaries(
    folder: Path,
    lang: str = "pt",
    lexique: list[str] | None = None,
    key_cfg: str | None = KEY_CFG,
    expressions: str | None = "a contrario a_contrario\r\n",
) -> Path:
    """Grava os três arquivos do léxico e devolve a pasta."""
    folder.mkdir(parents=True, exist_ok=True)
    lines = LEXIQUE_LINES if lexique is None else lexique
    content = "".join(f"{line}\r\r\n" for line in lines)
    (folder / f"lexique_{lang}.txt").write_text(content, encoding="utf-8", newline="")
    if key_cfg is not None:
        (folder / "key.cfg").write_text(key_cfg, encoding="utf-8")
    if expressions is not None:
        (folder / f"expression_{lang}.txt").write_text(
            expressions, encoding="utf-8", newline=""
        )
    return folder


@pytest.fixture
def lexique(tmp_path: Path) -> Lexique:
    """Léxico sintético carregado do disco, com o key.cfg completo."""
    return Lexique.load(_write_dictionaries(tmp_path / "dic"))


# --------------------------------------------------------------------- load


def test_load_reads_forms_from_crlf_lines(lexique: Lexique) -> None:
    # Act
    entry = lexique.lookup("comeu")

    # Assert: as linhas vazias do \r\r\n e a de duas colunas ficam fora
    assert (entry.lemme, entry.typ, entry.key) == ("comer", "ver", 1)
    assert lexique.size == 10
    assert not lexique.is_known("linha")


def test_load_fills_empty_lemma_and_type(lexique: Lexique) -> None:
    # Act
    sem_lema = lexique.lookup("sem_lema")
    sem_tipo = lexique.lookup("sem_tipo")

    # Assert
    assert sem_lema.lemme == "sem_lema"
    assert (sem_tipo.typ, sem_tipo.key) == ("nom", 1)


def test_load_repeated_form_keeps_last_line(tmp_path: Path) -> None:
    # Arrange
    folder = _write_dictionaries(
        tmp_path / "dic", lexique=["a\ta\tart_def", "a\ta\tpre", "a\tter\tver"]
    )

    # Act
    entry = Lexique.load(folder).lookup("a")

    # Assert
    assert (entry.lemme, entry.typ) == ("ter", "ver")


def test_load_reads_space_separated_pt_expression(lexique: Lexique) -> None:
    # Act
    tokens = lexique.apply_expressions(["foi", "a", "contrario", "disso"])

    # Assert
    assert tokens == ["foi", "a_contrario", "disso"]


def test_load_without_expression_file_has_no_expressions(tmp_path: Path) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", expressions=None)

    # Act
    tokens = Lexique.load(folder).apply_expressions(["a", "contrario"])

    # Assert
    assert tokens == ["a", "contrario"]


def test_load_missing_lexique_raises_lexique_error(tmp_path: Path) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", lang="pt")

    # Act / Assert
    with pytest.raises(LexiqueError, match="lexique_es.txt"):
        Lexique.load(folder, lang="es")


def test_load_malformed_lexique_raises_lexique_error(tmp_path: Path) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", lexique=["só\tduas", "", "uma"])

    # Act / Assert
    with pytest.raises(LexiqueError, match="vazio ou mal formatado"):
        Lexique.load(folder)


def test_load_key_cfg_without_keys_section_uses_family_fallback(
    tmp_path: Path,
) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", key_cfg="[OUTRA]\nnom = 2\n")

    # Act
    lexique = Lexique.load(folder)

    # Assert
    assert lexique.lookup("criança").key == 1
    assert lexique.lookup("a").key == 2


def test_load_without_key_cfg_raises_lexique_error(tmp_path: Path) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", key_cfg=None)

    # Act / Assert
    with pytest.raises(LexiqueError, match="key.cfg"):
        Lexique.load(folder)


# ------------------------------------------------------------------ chaves


@pytest.mark.parametrize(
    ("form", "expected_key"),
    [
        ("criança", 1),
        ("comeu", 1),
        ("a", 2),
        ("e", 2),
        ("dois", 2),
        ("que", 2),
        ("bonito", 1),
        ("covid", 1),
    ],
    ids=["nom", "ver", "art_def", "conj-alias-con", "adj_num", "pro_int-familia",
         "adj-com-espaco", "desconhecida"],
)
def test_lookup_key_follows_key_cfg_and_fallback(
    lexique: Lexique, form: str, expected_key: int
) -> None:
    # Act
    entry = lexique.lookup(form)

    # Assert
    assert entry.key == expected_key
    assert entry.is_active is (expected_key == 1)


def test_lookup_unknown_form_is_active_noun(lexique: Lexique) -> None:
    # Act
    entry = lexique.lookup("covid")

    # Assert
    assert (entry.forme, entry.lemme, entry.typ) == ("covid", "covid", "nom")


def test_lookup_is_case_sensitive(lexique: Lexique) -> None:
    # Act / Assert: o tokenize baixa a caixa, e "brasil" não casa com "Brasil"
    assert lexique.is_known("Brasil")
    assert not lexique.is_known("brasil")


@pytest.mark.parametrize(
    ("typ", "expected_key"),
    [
        ("adj_num", 1),
        ("sw", 1),
        ("adj_dem", 1),
        ("num", 1),
        ("conj", 2),
        ("pro_int", 2),
        ("adv_sup", 2),
        ("ono", 2),
        ("xyz", 1),
    ],
)
def test_lookup_without_keys_classifies_by_family(typ: str, expected_key: int) -> None:
    # Arrange: dicionário de chaves vazio, como no construtor sem key.cfg
    lexique = Lexique({"forma": ("forma", typ)}, {}, {})

    # Act
    entry = lexique.lookup("forma")

    # Assert
    assert entry.key == expected_key


# --------------------------------------------------------------- expressões


def test_apply_expressions_prefers_longest_match() -> None:
    # Arrange
    lexique = Lexique(
        {},
        {},
        {("dor", "de"): "dor_de", ("dor", "de", "cabeça"): "dor_de_cabeça"},
    )

    # Act
    tokens = lexique.apply_expressions(["dor", "de", "cabeça", "e", "dor", "de"])

    # Assert
    assert tokens == ["dor_de_cabeça", "e", "dor_de"]


def test_apply_expressions_ignores_single_token_expression() -> None:
    # Arrange
    lexique = Lexique({}, {}, {("hoje",): "hoje_mesmo"})

    # Act
    tokens = lexique.apply_expressions(["hoje"])

    # Assert
    assert tokens == ["hoje"]


def test_apply_expressions_grouped_sums_input_sizes() -> None:
    # Arrange: "dor_de" já reúne dois tokens de uma fusão anterior
    lexique = Lexique({}, {}, {("dor_de", "cabeça"): "dor_de_cabeça"})

    # Act
    tokens, sizes = lexique.apply_expressions_grouped(
        ["dor_de", "cabeça", "e", "cabeça"], [2, 1, 1, 1]
    )

    # Assert
    assert tokens == ["dor_de_cabeça", "e", "cabeça"]
    assert sizes == [3, 1, 1]


def test_apply_expressions_grouped_without_expressions_keeps_sizes() -> None:
    # Arrange
    lexique = Lexique({}, {}, {})

    # Act
    tokens, sizes = lexique.apply_expressions_grouped(["a", "b"], [1, 3])

    # Assert
    assert (tokens, sizes) == (["a", "b"], [1, 3])


@pytest.mark.parametrize(
    ("lang", "line", "phrase", "replacement"),
    [
        pytest.param("it", "a causa\ta_causa\r\n",
                     ("a", "causa"), "a_causa", id="duas-colunas"),
        pytest.param("ro", "pune la cale\tpune_la_cale\tver\n",
                     ("pune", "la", "cale"), "pune_la_cale", id="tres-colunas"),
        pytest.param("fr",
                     "a cappella\ta_cappella\tADV\t\t\t0.04\t0.07\t0.04\t0.07\t\r\n",
                     ("a", "cappella"), "a_cappella", id="dez-colunas"),
    ],
)
def test_load_tab_expression_uses_second_column(
    tmp_path: Path, lang: str, line: str, phrase: tuple[str, ...], replacement: str
) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", lang=lang, expressions=line)

    # Act
    tokens = Lexique.load(folder, lang=lang).apply_expressions(list(phrase))

    # Assert
    assert tokens == [replacement]


def test_load_tab_expression_without_second_column_is_ignored(
    tmp_path: Path,
) -> None:
    # Arrange: a segunda coluna vazia não vira forma única, nem o tipo no lugar dela
    line = "a cappella\t\tADV\r\n"
    folder = _write_dictionaries(tmp_path / "dic", lang="fr", expressions=line)

    # Act
    tokens = Lexique.load(folder, lang="fr").apply_expressions(["a", "cappella"])

    # Assert
    assert tokens == ["a", "cappella"]


@pytest.mark.parametrize(
    ("lang", "line", "text", "expected"),
    [
        pytest.param("en", "aren't\tare_not\n", "they aren't here",
                     ["they", "are_not", "here"], id="apostrofo"),
        pytest.param("de", '"et al."\t"et_al"\t"sw"\r\n', "Müller et al.",
                     ["müller", "et_al"], id="aspas"),
        pytest.param("fr",
                     "after-shave\tafter_shave\tNOM\t\t\t0.07\t0.2\t0.07\t0.2\t\r\n",
                     "Un after-shave", ["un", "after_shave"], id="hifen"),
        pytest.param("gl", "\ufeffa balavento\ta_balavento\r\n", "a balavento",
                     ["a_balavento"], id="bom-na-primeira-linha"),
        pytest.param("ro", "de-a dreptul\tde-a_dreptul\tadv\r\n", "de-a dreptul",
                     ["de-a_dreptul"], id="hifen-na-forma-unica"),
        pytest.param("pt", "a contrario  a_contrario\r\n", "Foi a contrario.",
                     ["foi", "a_contrario"], id="pt-separado-por-espaco"),
    ],
)
def test_load_expression_phrase_matches_tokens(
    tmp_path: Path, lang: str, line: str, text: str, expected: list[str]
) -> None:
    # Arrange
    folder = _write_dictionaries(tmp_path / "dic", lang=lang, expressions=line)

    # Act
    tokens = Lexique.load(folder, lang=lang).apply_expressions(tokenize(text))

    # Assert
    assert tokens == expected


# ------------------------------------------ D23: tipo ausente do key.cfg


@pytest.mark.xfail(
    strict=True, raises=AssertionError,
    reason="D23: tipo fora do key.cfg recebe a chave da família, e não a chave 0",
)
@pytest.mark.parametrize(
    "typ", ["conj", "pro_int", "adj ", "tipox"],
    ids=["conj-alias", "pro_int-familia", "adj-com-espaco", "tipo-desconhecido"],
)
def test_lookup_type_missing_from_key_cfg_has_key_zero_and_is_not_active(
    typ: str,
) -> None:
    """RN-11 No IRaMuTeQ 0.8a7 o tipo fora do key.cfg não é ativo nem suplementar."""
    # Arrange: key.cfg só com "nom", "con", "pro" e "adj"
    keys = {"nom": 1, "con": 2, "pro": 2, "adj": 1}
    lexique = Lexique({"forma": ("forma", typ)}, keys, {})

    # Act
    entry = lexique.lookup("forma")

    # Assert
    assert entry.key == 0
    assert entry.is_active is False
