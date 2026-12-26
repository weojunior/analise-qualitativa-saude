# Requisitos: RNF-05, RN-41
"""Testes do diagnóstico somente leitura (labiialex_pipeline/doctor.py)."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import run_doctor

from labiialex_pipeline import doctor, preflight
from labiialex_pipeline.doctor import (
    ALL_STEPS,
    ORIGIN_FALLBACK,
    Check,
    CorpusFacts,
    Level,
    OutputFacts,
    ResolvedDir,
    RFacts,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
R_OK_VERSION = "Rscript (R) version 4.4.3 (2025-02-28)"
RSCRIPT = "/usr/local/bin/Rscript"
SUBPROCESS_TIMEOUT_S = 120
#: Scripts R que só regeneram fixture e nenhuma etapa do pipeline roda. O
#: pacote que o dos índices carrega (proxy) não é dependência do run_all.py. O
#: do edge betweenness carrega só o igraph, que a similitude já usa. O do
#: keyness carrega o quanteda e o quanteda.textstats, que o pipeline não chama
#: (o keyness é reescrito em Python e conferido contra o fixture). O do PPMI
#: carrega o quanteda só para a coocorrência por documento (``fcm``).
FIXTURE_ONLY_R_SCRIPTS = frozenset({"simi_indices_reference.R",
                                    "simi_edge_betweenness_reference.R",
                                    "keyness_reference.R",
                                    "ppmi_reference.R"})


def _all_r_packages(version: str | None = "1.0") -> dict[str, str | None]:
    return {dep.name: version for dep in doctor.R_PACKAGES}


def _non_ok(checks: list[Check]) -> list[Check]:
    return [c for c in checks if c.level is not Level.OK]


# ------------------------------------------------------------ leitura de texto


def test_parse_requirements_reads_minimum_and_skips_comments() -> None:
    # Arrange
    text = (
        "# Núcleo\nnumpy>=1.26\npandas\n\n"
        "# pdfplumber>=0.11   # opcional\nyake>=0.4  # nota\n"
    )

    # Act
    result = doctor.parse_requirements(text)

    # Assert
    assert result == [("numpy", "1.26"), ("pandas", None), ("yake", "0.4")]


@pytest.mark.parametrize(
    ("text", "expected"),
    [("1.26.4", (1, 26, 4)), ("2.0.0rc1", (2, 0, 0)), ("4.4", (4, 4)), ("abc", ())],
)
def test_version_tuple_keeps_leading_numbers(
    text: str, expected: tuple[int, ...]
) -> None:
    assert doctor.version_tuple(text) == expected


@pytest.mark.parametrize(
    ("output", "expected"),
    [
        (R_OK_VERSION, (4, 4, 3)),
        ("R scripting front-end version 3.6.3 (2020-02-29)", (3, 6, 3)),
        ("", ()),
    ],
)
def test_parse_r_version_reads_new_and_old_formats(
    output: str, expected: tuple[int, ...]
) -> None:
    assert doctor.parse_r_version(output) == expected


def test_parse_r_packages_maps_na_and_absent_to_none() -> None:
    # Arrange
    output = "ca\t0.71.1\nsyuzhet\tNA\n"

    # Act
    result = doctor.parse_r_packages(output, ["ca", "syuzhet", "slam"])

    # Assert
    assert result == {"ca": "0.71.1", "syuzhet": None, "slam": None}


@pytest.mark.parametrize(
    ("cli", "env", "expected_origin"),
    [
        ("/flag", "/env", "--dictionaries"),
        (None, "/env", "LABIIALEX_DICT"),
        (None, None, ORIGIN_FALLBACK),
    ],
)
def test_resolve_dir_follows_flag_env_fallback_order(
    cli: str | None, env: str | None, expected_origin: str
) -> None:
    # Act
    result = doctor.resolve_dir(
        cli, env, Path("/fallback"), "--dictionaries", "LABIIALEX_DICT",
    )

    # Assert
    assert result.origin == expected_origin


# --------------------------------------------------------------------- Python


def test_check_python_below_floor_fails_every_step() -> None:
    # Act
    checks = doctor.check_python((3, 11, 9), "/x/python", True)

    # Assert
    assert checks[0].level is Level.FAIL
    assert checks[0].steps == ALL_STEPS


def test_check_python_outside_venv_warns() -> None:
    # Act
    checks = doctor.check_python((3, 12, 4), "/usr/bin/python3", False)

    # Assert
    assert [c.level for c in checks] == [Level.OK, Level.WARN]


def test_check_requirements_missing_package_fails_its_steps() -> None:
    # Act
    checks = doctor.check_requirements(
        [("scikit-learn", "1.3")], {"scikit-learn": None},
    )

    # Assert
    assert checks[0].level is Level.FAIL
    assert checks[0].steps == ("chd", "lda")


def test_check_requirements_old_version_warns() -> None:
    # Act
    checks = doctor.check_requirements([("pandas", "2.0")], {"pandas": "1.5.3"})

    # Assert
    assert checks[0].level is Level.WARN


def test_check_requirements_satisfied_is_ok() -> None:
    # Act
    checks = doctor.check_requirements([("numpy", "1.26")], {"numpy": "2.1.0"})

    # Assert
    assert checks[0].level is Level.OK


def test_check_requirements_missing_wordcloud_fails_only_wordcloud_step() -> None:
    # Act
    checks = doctor.check_requirements([("wordcloud", "1.9")], {"wordcloud": None})

    # Assert
    assert [(c.level, c.steps) for c in checks] == [
        (Level.FAIL, ("extras_wordcloud",)),
    ]


def test_check_requirements_other_wordcloud_version_warns_wordcloud_step() -> None:
    # Act
    checks = doctor.check_requirements([("wordcloud", "1.9")], {"wordcloud": "1.9.7"})

    # Assert: aviso, não falha, citando a versão instalada e a testada
    assert [(c.level, c.steps) for c in checks] == [
        (Level.WARN, ("extras_wordcloud",)),
    ]
    assert "1.9.7" in checks[0].message
    assert doctor.TESTED_VERSIONS["wordcloud"].version in checks[0].message


def test_check_requirements_other_scikit_learn_version_warns_only_lda() -> None:
    # Act
    checks = doctor.check_requirements(
        [("scikit-learn", "1.3")], {"scikit-learn": "1.8.0"},
    )

    # Assert: a CHD só usa o Rand ajustado, que não muda com a versão
    assert [(c.level, c.steps) for c in checks] == [(Level.WARN, ("lda",))]


@pytest.mark.parametrize("name", ["scikit-learn", "wordcloud"])
def test_check_requirements_tested_version_is_ok(name: str) -> None:
    # Arrange
    tested = doctor.TESTED_VERSIONS[name].version

    # Act
    checks = doctor.check_requirements([(name, "1.0")], {name: tested})

    # Assert
    assert _non_ok(checks) == []


def test_check_extras_missing_igraph_warns_similitude() -> None:
    # Arrange
    installed = {"igraph": None, "python-igraph": None}

    # Act
    checks = doctor.check_extras(installed)

    # Assert
    assert [(c.level, c.steps) for c in checks] == [(Level.WARN, ("similitude",))]
    assert f"igraph=={doctor.IGRAPH_TESTED_VERSION}" in checks[0].message


def test_check_extras_accepts_legacy_python_igraph_name() -> None:
    # Arrange
    installed = {"igraph": None, "python-igraph": doctor.IGRAPH_TESTED_VERSION}

    # Act
    checks = doctor.check_extras(installed)

    # Assert
    assert _non_ok(checks) == []


def test_check_extras_tested_igraph_version_is_ok() -> None:
    # Arrange
    installed = {"igraph": doctor.IGRAPH_TESTED_VERSION, "python-igraph": None}

    # Act
    checks = doctor.check_extras(installed)

    # Assert
    assert _non_ok(checks) == []


def test_check_extras_other_igraph_version_warns_similitude() -> None:
    # Arrange
    installed = {"igraph": "0.11.8", "python-igraph": None}

    # Act
    checks = doctor.check_extras(installed)

    # Assert: aviso, não falha, citando a versão instalada e a testada
    assert [(c.level, c.steps) for c in checks] == [(Level.WARN, ("similitude",))]
    assert "0.11.8" in checks[0].message
    assert "1.0.0" in checks[0].message


def test_check_readers_pdf_without_pdfminer_fails_preparation() -> None:
    # Arrange
    installed = {pkg: None for pkg in doctor.READER_PACKAGES.values()}

    # Act
    checks = doctor.check_readers({".pdf": 2, ".txt": 3}, installed)

    # Assert
    assert [(c.level, c.steps) for c in checks] == [(Level.FAIL, ("preparacao",))]


def test_check_readers_without_corpus_is_not_verified_outside_steps() -> None:
    # Arrange
    installed = {pkg: None for pkg in doctor.READER_PACKAGES.values()}

    # Act
    checks = doctor.check_readers(None, installed)

    # Assert
    assert [(c.level, c.steps) for c in checks] == [(Level.NOT_VERIFIED, ())]


def test_check_readers_zip_with_missing_reader_is_not_verified() -> None:
    # Arrange
    installed = {pkg: None for pkg in doctor.READER_PACKAGES.values()}

    # Act
    checks = doctor.check_readers({".zip": 1}, installed)

    # Assert
    assert [c.level for c in checks] == [Level.NOT_VERIFIED]


# -------------------------------------------------------------------------- R


def test_check_r_without_rscript_fails_only_emotions() -> None:
    """Sem Rscript, só emoções falha: a distância de Labbé roda em Python."""
    # Act
    checks = doctor.check_r(RFacts(rscript=None, version_output=None, packages=None))

    # Assert
    failed = [c for c in checks if c.level is Level.FAIL]
    assert len(failed) == 1
    assert set(failed[0].steps) == {"emocoes"}
    assert "Labbé" not in failed[0].message


def test_check_r_without_rscript_does_not_touch_labbe() -> None:
    """Sem Rscript, nenhuma verificação do R cita a etapa labbe."""
    # Act
    checks = doctor.check_r(RFacts(rscript=None, version_output=None, packages=None))

    # Assert
    assert all("labbe" not in c.steps for c in checks)


@pytest.mark.parametrize(
    ("package", "level", "steps"),
    [
        ("syuzhet", Level.FAIL, ("emocoes",)),
        ("ca", Level.WARN, ("afc_especificidades",)),
    ],
)
def test_check_r_missing_package_uses_its_level(
    package: str, level: Level, steps: tuple[str, ...]
) -> None:
    # Arrange
    packages = _all_r_packages()
    packages[package] = None

    # Act
    checks = doctor.check_r(RFacts(RSCRIPT, R_OK_VERSION, packages))

    # Assert
    assert [(c.level, c.steps) for c in _non_ok(checks)] == [(level, steps)]


def test_check_r_old_version_warns() -> None:
    # Act
    checks = doctor.check_r(
        RFacts(RSCRIPT, "Rscript (R) version 4.3.1", _all_r_packages()),
    )

    # Assert
    assert [c.level for c in _non_ok(checks)] == [Level.WARN]


def test_check_r_failed_query_is_not_verified() -> None:
    # Act
    checks = doctor.check_r(RFacts(RSCRIPT, R_OK_VERSION, None, error="código 1"))

    # Assert
    assert [c.level for c in _non_ok(checks)] == [Level.NOT_VERIFIED]


# ----------------------------------------------------------- recursos externos


def _dict_hashes(**overrides: str | None) -> dict[str, str | None]:
    hashes: dict[str, str | None] = {
        dep.name: "abc123" for dep in doctor.DICT_RESOURCES
    }
    hashes.update(overrides)
    return hashes


def _rscript_hashes(**overrides: str | None) -> dict[str, str | None]:
    hashes: dict[str, str | None] = {
        dep.name: "def456" for dep in doctor.RSCRIPT_RESOURCES
    }
    hashes.update(overrides)
    return hashes


@pytest.mark.parametrize("name", ["lexique_pt.txt", "key.cfg"])
def test_check_resources_missing_required_dictionary_fails_every_step(
    name: str,
) -> None:
    # Arrange: o Lexique.load para sem qualquer um dos dois
    folder = ResolvedDir(Path("/d"), "LABIIALEX_DICT")
    hashes = _dict_hashes(**{name: None})

    # Act
    checks = doctor.check_resources(
        folder, hashes, ResolvedDir(Path("/r"), ORIGIN_FALLBACK),
        _rscript_hashes(),
    )

    # Assert
    failed = [c for c in checks if c.level is Level.FAIL]
    assert [(c.message.split()[0], c.steps) for c in failed] == [(name, ALL_STEPS)]


def test_check_resources_missing_folder_marks_every_file() -> None:
    # Act
    checks = doctor.check_resources(
        ResolvedDir(Path("/nada"), ORIGIN_FALLBACK), None,
        ResolvedDir(Path("/r"), ORIGIN_FALLBACK), _rscript_hashes(),
    )

    # Assert
    missing = [c for c in checks if "não encontrado" in c.message]
    assert len(missing) == len(doctor.DICT_RESOURCES)
    assert all("A pasta não existe" in c.evidence for c in missing)


def test_rscript_resources_do_not_require_distance_labbe() -> None:
    """O distance-labbe.R deixou de ser recurso: a etapa labbe roda em Python."""
    # Act
    names = [dep.name for dep in doctor.RSCRIPT_RESOURCES]
    steps = {s for dep in doctor.RSCRIPT_RESOURCES for s in dep.steps}

    # Assert
    assert "distance-labbe.R" not in names
    assert "labbe" not in steps


def test_check_resources_chd_scripts_from_env_var_do_not_warn() -> None:
    # Act
    checks = doctor.check_resources(
        ResolvedDir(Path("/d"), ORIGIN_FALLBACK), _dict_hashes(),
        ResolvedDir(Path("/r"), "LABIIALEX_RSCRIPTS"), _rscript_hashes(),
    )

    # Assert
    assert _non_ok(checks) == []


# -------------------------------------------------------------- configuração


@pytest.mark.parametrize(
    ("data", "level"),
    [
        (b"{\\rtf1\\ansi achar}", Level.FAIL),
        ("ação\n".encode("latin-1"), Level.FAIL),
        (b"\xef\xbb\xbfachar\n", Level.OK),
        ("ação\nachar\n".encode("utf-8"), Level.OK),
    ],
)
def test_check_config_detects_encoding_problems(data: bytes, level: Level) -> None:
    # Act
    checks = doctor.check_config({"stopwords.txt": data})

    # Assert
    assert [c.level for c in checks] == [level]


@pytest.mark.parametrize(
    ("synonyms", "expected"),
    [
        ({"a": "b", "b": "a"}, [("a", "b")]),
        ({"c": "a", "a": "b", "b": "a"}, [("a", "b")]),
        ({"x": "c", "c": "b", "b": "a", "a": "c"}, [("a", "c", "b")]),
        ({"a": "b", "b": "a", "d": "e", "e": "d"}, [("a", "b"), ("d", "e")]),
        ({"a": "b", "b": "c"}, []),
        ({"a": "a"}, []),
        ({}, []),
    ],
    ids=["dois", "entrada-no-ciclo", "tres", "dois-ciclos", "cadeia",
         "aponta-para-si", "vazio"],
)
def test_find_synonym_cycles_reports_each_cycle_once(
    synonyms: dict[str, str], expected: list[tuple[str, ...]],
) -> None:
    # Act
    cycles = doctor.find_synonym_cycles(synonyms)

    # Assert
    assert cycles == expected


def test_check_config_warns_synonym_cycle() -> None:
    # Arrange
    data = "variante,canonico\nmedicamento,remédio\nremédio,medicamento\n".encode()

    # Act
    checks = doctor.check_config({doctor.SYNONYMS_FILE: data})

    # Assert
    assert [c.level for c in checks] == [Level.OK, Level.WARN]
    warning = checks[1]
    assert "medicamento → remédio → medicamento" in warning.message
    assert warning.evidence == f"config_med/{doctor.SYNONYMS_FILE}"
    assert warning.steps == ("preparacao",)


def test_check_config_without_synonym_cycle_only_checks_encoding() -> None:
    # Arrange
    data = "variante,canonico\nmedicamento,remédio\nremédios,remédio\n".encode()

    # Act
    checks = doctor.check_config({doctor.SYNONYMS_FILE: data})

    # Assert
    assert [c.level for c in checks] == [Level.OK]


def test_check_config_looks_for_cycles_only_in_synonyms_file() -> None:
    # Arrange
    data = "medicamento,remédio\nremédio,medicamento\n".encode()

    # Act
    checks = doctor.check_config({"stopwords.txt": data})

    # Assert
    assert [c.level for c in checks] == [Level.OK]


@pytest.mark.parametrize(
    "content",
    [
        "variante,canonico\nMedicamento,Remédio\n",
        "variante,canônico\nmedicamento,remédio\n",
        "from,to\nmedicamento,remédio\n",
        "﻿variante,canonico\nmedicamento,remédio\n",
        "medicamento\tremédio\n",
        "medicamento,remédio,nota\n,vazio\nsó\n",
        "medicamento,remédio\n",
        "﻿medicamento,remédio\n",
        "variante;canonico\nmedicamento;remédio\n",
        "medicamento,remédio\r\nremédio,medicamento\r\n",
        "",
        "# nota, v2\n\nmedicamento;remédio\n",
    ],
    ids=["virgula", "canonico-acentuado", "from-to", "bom-com-cabecalho", "tab",
         "linhas-incompletas", "nfd", "bom-sem-cabecalho", "ponto-e-virgula",
         "crlf-com-ciclo", "vazio", "comentario"],
)
def test_parse_synonyms_matches_preprocess(tmp_path: Path, content: str) -> None:
    # Arrange
    from labiialex_pipeline.preprocess import PreprocessConfig

    path = tmp_path / "synonyms.csv"
    path.write_bytes(content.encode("utf-8"))

    # Act
    parsed = doctor.parse_synonyms(path.read_bytes())

    # Assert
    assert parsed == PreprocessConfig.load_synonyms(path)


def test_synonym_cycle_members_keep_own_lemma_in_preprocess() -> None:
    # Arrange
    from labiialex_pipeline.lexique import Lexique
    from labiialex_pipeline.preprocess import PreprocessConfig, Preprocessor

    synonyms = {"x": "c", "c": "b", "b": "a", "a": "c"}
    processor = Preprocessor(Lexique({}, {}, {}), PreprocessConfig(synonyms=synonyms))

    # Act
    cycle = doctor.find_synonym_cycles(synonyms)[0]

    # Assert
    assert [processor.lemma(form) for form in cycle] == list(cycle)


# ------------------------------------------------------------- corpus e saída


def test_collect_corpus_counts_by_format_without_reading(tmp_path: Path) -> None:
    # Arrange
    names = ("a.txt", "b.docx", "c.xyz", "metadata.csv", ".DS_Store", "._a.txt",
             "~$b.docx")
    for name in names:
        (tmp_path / name).write_bytes(b"")
    (tmp_path / "sub").mkdir()

    # Act
    facts = doctor._collect_corpus(tmp_path)

    # Assert: os arquivos do sistema não contam como documento
    assert facts.suffix_counts == {".txt": 1, ".docx": 1}
    assert (facts.unsupported, facts.system_accepted, facts.subdirs) == (1, 2, 1)
    assert facts.has_metadata


def test_check_corpus_system_files_will_be_ignored(tmp_path: Path) -> None:
    # Arrange
    facts = CorpusFacts(
        tmp_path, exists=True, is_dir=True, suffix_counts={".txt": 1},
        system_accepted=2,
    )

    # Act
    checks = doctor.check_corpus(facts)

    # Assert
    warned = [c.message for c in checks if c.level is Level.WARN]
    assert len(warned) == 1
    assert "2 arquivo(s) do sistema" in warned[0]
    assert "serão ignorados" in warned[0]


def test_check_corpus_old_excel_file_fails(tmp_path: Path) -> None:
    """RNF-08 A preparação para no .xls, então o diagnóstico dá FALHA."""
    # Arrange
    for name in ("a.txt", "r.XLS", "b.doc"):
        (tmp_path / name).write_text("x", encoding="utf-8")

    # Act
    checks = doctor.check_corpus(doctor._collect_corpus(tmp_path))

    # Assert
    (failed,) = [c.message for c in checks if c.level is Level.FAIL]
    assert "1 arquivo(s) .xls" in failed and ".xlsx" in failed
    (warned,) = [c.message for c in checks if c.level is Level.WARN]
    assert "1 arquivo(s) em formato não aceito" in warned


def test_check_corpus_without_accepted_files_fails(tmp_path: Path) -> None:
    # Arrange
    facts = CorpusFacts(tmp_path, exists=True, is_dir=True, unsupported=2)

    # Act
    checks = doctor.check_corpus(facts)

    # Assert
    assert [c.level for c in checks] == [Level.FAIL, Level.WARN]


def test_check_corpus_missing_folder_fails_every_step(tmp_path: Path) -> None:
    # Act
    checks = doctor.check_corpus(CorpusFacts(tmp_path / "x", False, False))

    # Assert
    assert [(c.level, c.steps) for c in checks] == [(Level.FAIL, ALL_STEPS)]


def test_check_output_inside_repo_without_ignore_fails(tmp_path: Path) -> None:
    # Arrange
    facts = OutputFacts(tmp_path, False, False, 0, True, False, "código 1")

    # Act
    checks = doctor.check_output(facts)

    # Assert
    assert [c.level for c in checks] == [Level.OK, Level.FAIL]


def test_check_output_inside_repo_without_ignore_cites_files_with_corpus_text(
    tmp_path: Path,
) -> None:
    # Arrange
    facts = OutputFacts(tmp_path, False, False, 0, True, False, "código 1")

    # Act
    falha = doctor.check_output(facts)[-1]

    # Assert
    assert "chd/typical_segments.csv" in falha.message
    assert "extras/corpus_colorido.html" in falha.message
    assert "extras/resumo_classes.csv" in falha.message
    assert "extras/mapa_topicos_frases.csv" in falha.message
    assert "extras/wordtree_*" in falha.message
    assert "kwic/kwic_*.csv" in falha.message
    assert "embeddings/vetores.npy" in falha.message
    assert "explorador/explorador.html" in falha.message


def test_check_output_existing_folder_with_content_warns(tmp_path: Path) -> None:
    # Arrange
    facts = OutputFacts(tmp_path, True, True, 3, True, True, "código 0")

    # Act
    checks = doctor.check_output(facts)

    # Assert
    assert [c.level for c in checks] == [Level.WARN, Level.OK]


@pytest.mark.skipif(shutil.which("git") is None, reason="git ausente")
def test_git_check_ignore_recognizes_ignored_folder(tmp_path: Path) -> None:
    # Arrange
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("output/\n", encoding="utf-8")

    # Act
    ignored = doctor._git_check_ignore(tmp_path, tmp_path / "output" / "estudo")
    visible = doctor._git_check_ignore(tmp_path, tmp_path / "resultados")

    # Assert
    assert (ignored[0], visible[0]) == (True, False)


# ------------------------------------------------------------- resumo e saída


def test_summarize_steps_lists_non_ok_levels_per_step() -> None:
    # Arrange
    checks = [
        Check("R", Level.WARN, "a", steps=("chd",)),
        Check("R", Level.NOT_VERIFIED, "b", steps=("chd",)),
        Check("R", Level.FAIL, "c", steps=("chd", "lda")),
        Check("R", Level.OK, "d", steps=("kwic",)),
    ]

    # Act
    summary = doctor.summarize_steps(checks)

    # Assert
    assert summary["chd"] == [Level.FAIL, Level.WARN, Level.NOT_VERIFIED]
    assert summary["lda"] == [Level.FAIL]
    assert summary["kwic"] == []


@pytest.mark.parametrize(
    ("levels", "expected"),
    [([Level.OK, Level.WARN, Level.NOT_VERIFIED], 0), ([Level.OK, Level.FAIL], 1)],
)
def test_exit_code_is_one_only_with_failure(levels: list[Level], expected: int) -> None:
    # Arrange
    checks = [Check("g", level, "m") for level in levels]

    # Act / Assert
    assert doctor.exit_code(checks) == expected


@pytest.mark.parametrize(
    ("check", "blocks"),
    [
        (Check(doctor.GROUP_PACKAGES, Level.FAIL, "scikit-learn ausente",
               steps=("chd", "lda")), True),
        (Check(doctor.GROUP_OUTPUT, Level.FAIL, "Fora do .gitignore."), True),
        (Check(doctor.GROUP_PACKAGES, Level.FAIL, "yake ausente",
               steps=("extras_yake",)), True),
        (Check(doctor.GROUP_R, Level.FAIL, "Rscript não encontrado",
               steps=("labbe", "emocoes")), False),
        (Check(doctor.GROUP_PACKAGES, Level.WARN, "outra versão",
               steps=("lda",)), False),
        (Check(doctor.GROUP_CORPUS, Level.NOT_VERIFIED, "zip não aberto"), False),
    ],
    ids=["falha_de_pacote", "falha_sem_etapa", "falha_de_uma_etapa",
         "falha_do_r", "aviso", "nao_verificado"],
)
def test_blocking_checks_keeps_failures_outside_r(check: Check, blocks: bool) -> None:
    """RNF-05 Falhas fora do R continuam bloqueando."""
    # Act
    blocking = doctor.blocking_checks([check])

    # Assert
    assert blocking == ([check] if blocks else [])


@pytest.mark.parametrize(
    "facts",
    [
        RFacts(rscript=None, version_output=None, packages=None),
        RFacts(RSCRIPT, R_OK_VERSION, {**_all_r_packages(), "syuzhet": None}),
    ],
    ids=["sem_rscript", "sem_syuzhet"],
)
def test_blocking_checks_r_failures_do_not_block(facts: RFacts) -> None:
    # Arrange
    checks = doctor.check_r(facts)

    # Act
    blocking = doctor.blocking_checks(checks)

    # Assert
    assert any(c.level is Level.FAIL for c in checks)
    assert blocking == []


def test_record_summary_counts_levels_and_lists_non_ok() -> None:
    # Arrange
    checks = [
        Check("Python", Level.OK, "Python 3.12.13", "/x/python"),
        Check("R", Level.FAIL, "Rscript não encontrado.", "PATH", ("labbe",)),
        Check("Saída", Level.WARN, "A pasta já tem 3 item(ns)."),
    ]

    # Act
    summary = doctor.record_summary(checks)

    # Assert
    assert summary["totais"] == {
        "FALHA": 1, "AVISO": 1, "NÃO VERIFICADO": 0, "OK": 1,
    }
    assert summary["itens"] == [
        {"nivel": "FALHA", "grupo": "R", "mensagem": "Rscript não encontrado.",
         "evidencia": "PATH", "etapas": ["labbe"]},
        {"nivel": "AVISO", "grupo": "Saída",
         "mensagem": "A pasta já tem 3 item(ns).", "evidencia": "", "etapas": []},
    ]


def test_format_report_groups_checks_and_ends_with_summary() -> None:
    # Arrange
    checks = [
        Check("Python", Level.OK, "Python 3.12.4", "/x/python"),
        Check("Saída", Level.FAIL, "Fora do .gitignore.", "código 1"),
        Check("R", Level.WARN, "Sem R.", "", ("chd",)),
    ]

    # Act
    report = doctor.format_report(checks)

    # Assert
    assert report.index("Python") < report.index("Saída") < report.index("Resumo")
    assert "evidência: código 1" in report
    assert "fora das etapas" in report
    assert report.endswith("Código de saída 1.")


# ------------------------------------------------- invariantes do repositório


def test_suffixes_match_readers() -> None:
    # Arrange
    from labiialex_pipeline import readers

    # Assert
    assert doctor.SINGLE_DOC_SUFFIXES == readers.SINGLE_DOC_SUFFIXES
    assert doctor.SPREADSHEET_SUFFIXES == readers.SPREADSHEET_SUFFIXES
    assert doctor.ARCHIVE_SUFFIXES == readers.ARCHIVE_SUFFIXES


def test_corpus_file_criteria_match_readers() -> None:
    # Arrange
    from labiialex_pipeline import readers

    # Assert
    assert doctor.SYSTEM_FILE_PREFIXES == readers.SYSTEM_FILE_PREFIXES
    assert doctor.METADATA_PREFIX == readers.METADATA_PREFIX


def test_config_med_synonyms_have_no_cycle() -> None:
    # Arrange
    data = (doctor.CONFIG_DIR / doctor.SYNONYMS_FILE).read_bytes()

    # Act
    cycles = doctor.find_synonym_cycles(doctor.parse_synonyms(data))

    # Assert
    assert cycles == []


def test_requirements_packages_match_package_steps() -> None:
    # Arrange
    text = doctor.REQUIREMENTS_FILE.read_text(encoding="utf-8")

    # Act
    names = {name for name, _ in doctor.parse_requirements(text)}

    # Assert
    assert names - doctor.CHECKED_APART == set(doctor.PYTHON_PACKAGE_STEPS)


def test_requirements_installs_igraph_and_pdf_and_xlsx_readers() -> None:
    """Quem instala pelo README tem as comunidades e lê .pdf e .xlsx."""
    # Arrange
    text = doctor.REQUIREMENTS_FILE.read_text(encoding="utf-8")

    # Act
    names = {name for name, _ in doctor.parse_requirements(text)}

    # Assert: o odfpy só existe como código-fonte no PyPI e fica à parte
    assert {"igraph", "pdfminer.six", "openpyxl"} <= names
    assert "odfpy" not in names


@pytest.mark.parametrize("name", ["igraph", "pdfminer.six", "openpyxl"])
def test_check_requirements_leaves_packages_checked_apart_out(name: str) -> None:
    """Ambiente antigo sem eles segue com o aviso de antes, sem FALHA."""
    # Act
    checks = doctor.check_requirements([(name, None)], {name: None})

    # Assert
    assert checks == []


def test_every_step_with_a_figure_needs_matplotlib_and_pillow() -> None:
    """RF-06 O KWIC desenha figura e para sem o matplotlib."""
    figuras = set(doctor.ALL_STEPS) - {"relatorio"}
    assert set(doctor.PYTHON_PACKAGE_STEPS["matplotlib"]) == figuras
    assert set(doctor.PYTHON_PACKAGE_STEPS["pillow"]) == figuras | {"relatorio"}


def test_requirements_pins_tested_igraph_version() -> None:
    # Arrange
    text = doctor.REQUIREMENTS_FILE.read_text(encoding="utf-8")

    # Act
    lines = [line.split("#", 1)[0].strip() for line in text.splitlines()]

    # Assert: exata, porque com outra as comunidades podem mudar
    assert f"igraph=={doctor.IGRAPH_TESTED_VERSION}" in lines


#: Workflow do pytest no CI, que repete o pino do igraph.
WORKFLOW_TESTES = REPO_ROOT / ".github" / "workflows" / "testes.yml"


def test_workflow_testes_installs_tested_igraph_version() -> None:
    """O CI instala o igraph na versão testada, a mesma do requirements.txt."""
    # Arrange
    text = WORKFLOW_TESTES.read_text(encoding="utf-8")

    # Act
    tokens = text.split()

    # Assert: sem isso, subir a versão no doctor deixaria o CI na antiga
    assert f"igraph=={doctor.IGRAPH_TESTED_VERSION}" in tokens


def test_requirements_notes_tested_versions_in_comment() -> None:
    # Arrange
    lines = doctor.REQUIREMENTS_FILE.read_text(encoding="utf-8").splitlines()

    # Act
    notes = {
        name: [line for line in lines if line.startswith(f"{name}>=")]
        for name in doctor.TESTED_VERSIONS
    }

    # Assert: o piso continua ativo e a versão testada fica no comentário
    for name, tested in doctor.TESTED_VERSIONS.items():
        assert len(notes[name]) == 1
        assert notes[name][0].endswith(f"# testada: {tested.version}")


def test_tested_versions_warn_only_steps_that_use_the_package() -> None:
    # Act
    pairs = {name: tested.steps for name, tested in doctor.TESTED_VERSIONS.items()}

    # Assert
    assert set(pairs) == {"scikit-learn", "wordcloud"}
    for name, steps in pairs.items():
        assert steps
        assert set(steps) <= set(doctor.PYTHON_PACKAGE_STEPS[name])


def test_fallback_dirs_match_scripts() -> None:
    # Arrange
    import run_chd
    import run_prepare

    # Assert
    assert doctor.FALLBACK_DICT_DIR == run_prepare._FALLBACK_DICT_DIR
    assert doctor.FALLBACK_RSCRIPTS_DIR == run_chd._FALLBACK_RSCRIPTS


def test_r_packages_match_driver_libraries() -> None:
    # Arrange
    library_call = re.compile(r"library\((\w+)\)")
    drivers = sorted(path for path in (REPO_ROOT / "r").glob("*.R")
                     if path.name not in FIXTURE_ONLY_R_SCRIPTS)

    # Act
    loaded = {
        name
        for path in drivers
        for name in library_call.findall(path.read_text(encoding="utf-8"))
    }

    # Assert
    assert loaded == {dep.name for dep in doctor.R_PACKAGES}


def test_chd_driver_uses_base_r_svd() -> None:
    # Arrange
    driver = (REPO_ROOT / "r" / "chd_reference.R").read_text(encoding="utf-8")

    # Assert
    # Se o driver trocar de método, conferir o pacote (irlba exige o pacote R).
    assert 'svd.method = "svdR"' in driver


def test_doctor_imports_only_standard_library() -> None:
    # Arrange
    tree = ast.parse(Path(doctor.__file__).read_text(encoding="utf-8"))
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])

    # Assert
    assert modules <= set(sys.stdlib_module_names) | {"__future__"}


@pytest.mark.parametrize("loader", ["load_doctor", "load_preflight"])
def test_run_doctor_loads_without_package_init(loader: str) -> None:
    # Arrange
    code = (
        f"import sys, run_doctor; run_doctor.{loader}(); "
        "print('labiialex_pipeline' in sys.modules)"
    )

    # Act
    proc = subprocess.run(
        [sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True,
        text=True, timeout=SUBPROCESS_TIMEOUT_S, check=False,
    )

    # Assert
    assert proc.stdout.strip() == "False", proc.stderr


def test_run_doctor_without_dictionaries_exits_one(tmp_path: Path) -> None:
    """RNF-05 Sem dicionários o diagnóstico termina com código 1."""
    # Arrange
    missing = str(tmp_path / "nada")

    # Act
    proc = subprocess.run(
        [sys.executable, "run_doctor.py", "--dictionaries", missing,
         "--rscripts", missing],
        cwd=REPO_ROOT, capture_output=True, text=True,
        timeout=SUBPROCESS_TIMEOUT_S, check=False,
    )

    # Assert
    assert proc.returncode == 1, proc.stderr
    assert "lexique_pt.txt não encontrado" in proc.stdout
    assert "Resumo por etapa" in proc.stdout


def _stub_doctor(code: int) -> SimpleNamespace:
    return SimpleNamespace(
        run_checks=lambda **kwargs: [],
        format_report=lambda checks: "relatório do doctor",
        exit_code=lambda checks: code,
    )


def _stub_preflight(status: preflight.ParityStatus) -> SimpleNamespace:
    result = preflight.ParityResult(
        status, {"R": "4.4.3", "ca": "0.71.1", "textometry": "0.1.7"},
        ("spec_uci_r.csv: coluna score: diferença máxima 1.00e+00",)
        if status is preflight.ParityStatus.DIVERGENT else (),
    )
    return SimpleNamespace(
        run_parity=lambda work_dir: result, format_parity=preflight.format_parity,
    )


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (preflight.ParityStatus.OK, 0),
        (preflight.ParityStatus.UNAVAILABLE, 0),
        (preflight.ParityStatus.DIVERGENT, 1),
        (preflight.ParityStatus.ERROR, 1),
    ],
)
def test_run_doctor_parity_sets_exit_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    status: preflight.ParityStatus, expected: int,
) -> None:
    # Arrange
    monkeypatch.setattr(run_doctor, "load_doctor", lambda: _stub_doctor(0))
    monkeypatch.setattr(run_doctor, "load_preflight", lambda: _stub_preflight(status))

    # Act
    code = run_doctor.main(["--paridade"])

    # Assert
    assert code == expected
    assert f"Paridade com o R local: {status.value}" in capsys.readouterr().out


def test_run_doctor_without_parity_option_does_not_run_r(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    def fail() -> None:
        raise AssertionError("a paridade só roda com --paridade")

    monkeypatch.setattr(run_doctor, "load_doctor", lambda: _stub_doctor(0))
    monkeypatch.setattr(run_doctor, "load_preflight", fail)

    # Act
    code = run_doctor.main([])

    # Assert
    assert code == 0
    assert "Paridade" not in capsys.readouterr().out


# ------------------------- D16: arquivos de configuração do estudo no diagnóstico

#: Texto de uma stopword no formato RTF do TextEdit, com a extensão ``.txt``.
RTF_BYTES = rb"{\rtf1\ansi\deff0 {\fonttbl{\f0 Helvetica;}} \f0 uma\par comida\par }"


def test_run_doctor_parser_accepts_the_config_file_options() -> None:
    """RNF-05 o diagnóstico aceita os arquivos de configuração do estudo."""
    # Act
    args = run_doctor.build_parser().parse_args([
        "--stopwords", "sw.txt", "--synonyms", "sin.csv",
        "--expressions", "expr.txt",
    ])

    # Assert
    assert (args.stopwords, args.synonyms, args.expressions) == (
        "sw.txt", "sin.csv", "expr.txt")


def test_run_doctor_passes_the_config_files_to_run_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-05 os arquivos do estudo chegam às verificações."""
    # Arrange
    received: list[object] = []

    def run_checks(*args: object, **kwargs: object) -> list[Check]:
        received.extend([*args, *kwargs.values()])
        return []

    stub = _stub_doctor(0)
    stub.run_checks = run_checks
    monkeypatch.setattr(run_doctor, "load_doctor", lambda: stub)

    # Act
    run_doctor.main([
        "--stopwords", "sw.txt", "--synonyms", "sin.csv",
        "--expressions", "expr.txt",
    ])

    # Assert: afirma pelos valores, não pelos nomes dos parâmetros
    assert {"sw.txt", "sin.csv", "expr.txt"} <= {str(v) for v in received}


def test_run_doctor_fails_on_a_stopwords_file_in_rtf(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-05 stopwords do estudo em RTF dão FALHA."""
    # Arrange
    rtf = tmp_path / "stopwords_do_estudo.txt"
    rtf.write_bytes(RTF_BYTES)

    # Act
    code = run_doctor.main(["--stopwords", str(rtf)])

    # Assert
    assert code == 1
    assert f"{rtf.name} está em RTF" in capsys.readouterr().out


def test_run_doctor_warns_about_a_synonym_cycle_in_the_study_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-05 ciclo no arquivo de sinônimos do estudo dá AVISO."""
    # Arrange
    synonyms = tmp_path / "sinonimos_do_estudo.csv"
    synonyms.write_text(
        "variante,canonico\nmedicamento,remédio\nremédio,medicamento\n",
        encoding="utf-8")

    # Act
    run_doctor.main(["--synonyms", str(synonyms)])

    # Assert
    assert "medicamento → remédio → medicamento" in capsys.readouterr().out


def test_check_study_config_fails_on_a_missing_file(tmp_path: Path) -> None:
    """RNF-05 arquivo do estudo ausente dá FALHA."""
    # Arrange
    missing = tmp_path / "expressoes_do_estudo.txt"

    # Act
    checks = doctor.check_study_config({"expressions": missing})

    # Assert
    assert [(c.group, c.level) for c in checks] == [
        (doctor.GROUP_STUDY_CONFIG, Level.FAIL),
    ]
    assert "expressoes_do_estudo.txt não encontrado" in checks[0].message


def test_check_study_config_looks_for_cycles_only_in_the_synonyms_option(
    tmp_path: Path,
) -> None:
    """RNF-05 o ciclo só é procurado no arquivo de sinônimos."""
    # Arrange: o mesmo ciclo no arquivo de stopwords não é sinônimo
    path = tmp_path / "lista.csv"
    path.write_text("a,b\nb,a\n", encoding="utf-8")

    # Act
    as_stopwords = doctor.check_study_config({"stopwords": path})
    as_synonyms = doctor.check_study_config({"synonyms": path})

    # Assert
    assert not any("ciclo" in c.message for c in as_stopwords)
    assert [c.level for c in as_synonyms] == [Level.OK, Level.WARN]


# --------------------------------------- mapa, evidência e o que fazer (F5-12)


@pytest.mark.parametrize(("pacote", "etapas"), [
    ("networkx", ("similitude", "extras_wordcloud", "extras_ngrams",
                  "extras_ngrams3", "extras_heatmap", "extras_yake")),
    ("scipy", ALL_STEPS),
])
def test_check_requirements_names_every_step_that_stops(
    pacote: str, etapas: tuple[str, ...],
) -> None:
    checks = doctor.check_requirements([(pacote, "1.0")], {pacote: None})
    assert checks[0].steps == etapas


@pytest.mark.parametrize(("pacote", "contagem", "prepara_sem"), [
    ("pandas", {".txt": 3}, True),
    ("pandas", {".txt": 3, ".csv": 1}, False),
    ("pandas", {".zip": 1}, False),
    ("pandas", None, False),
    ("python-docx", {".txt": 3, ".xlsx": 1}, True),
    ("python-docx", {".docx": 1}, False),
])
def test_check_requirements_preparation_depends_on_the_corpus_format(
    pacote: str, contagem: dict[str, int] | None, prepara_sem: bool,
) -> None:
    """Num corpus só de .txt, a preparação roda sem o pandas e o python-docx."""
    checks = doctor.check_requirements([(pacote, "1.0")], {pacote: None}, contagem)
    assert checks[0].level is Level.FAIL
    assert ("preparacao" not in checks[0].steps) is prepara_sem


def test_doctor_cites_no_line_number_of_code() -> None:
    """A linha citada vence na edição seguinte. O nome da função, não."""
    fonte = Path(doctor.__file__).read_text(encoding="utf-8")
    assert re.findall(r"\w+\.(?:py|R):\d+", fonte) == []


@pytest.mark.parametrize(("checks", "o_que_fazer"), [
    (doctor.check_python((3, 9, 0), "python3", True), "Instale o Python 3.12"),
    (doctor.check_requirements([("yake", "0.4")], {"yake": None}),
     "./.venv/bin/pip install -r requirements.txt"),
    (doctor.check_readers({".xlsx": 1}, {}), "./.venv/bin/pip install openpyxl"),
    (doctor.check_corpus(CorpusFacts(Path("x"), True, True, {".txt": 1}, old_excel=1)),
     "Salve como .xlsx"),
    (doctor.check_r(RFacts(None, None, None)), "Instale o R 4.4"),
    (doctor.check_r(RFacts(RSCRIPT, R_OK_VERSION, {})),
     "install.packages(\"syuzhet\")"),
    (doctor.check_config({"a.txt": b"\xff"}), "Salve em UTF-8"),
    (doctor.check_config({"a.txt": b"{\\rtf1"}), "texto puro"),
    (doctor.check_study_config({"stopwords": Path("nao_existe.txt")}),
     "Confira o caminho"),
    (doctor.check_corpus(CorpusFacts(Path("x"), False, False)), "Confira o caminho"),
    (doctor.check_corpus(CorpusFacts(Path("x"), True, False)), "Informe a pasta"),
    (doctor.check_corpus(CorpusFacts(Path("x"), True, True)), ".docx"),
    (doctor.check_output(OutputFacts(Path("x"), True, False, 0, False, None)),
     "Escolha outra pasta"),
    (doctor.check_output(OutputFacts(Path("x"), False, False, 0, True, False)),
     "Escolha uma pasta fora do repositório"),
])
def test_every_failure_says_what_to_do(
    checks: list[Check], o_que_fazer: str,
) -> None:
    falhas = [c.message for c in checks if c.level is Level.FAIL]
    assert falhas
    assert all(o_que_fazer in mensagem for mensagem in falhas)


def test_every_missing_dictionary_failure_points_to_the_setup_guide() -> None:
    falhas = [d for d in doctor.DICT_RESOURCES if d.level_if_missing is Level.FAIL]
    assert falhas
    assert all("SETUP_DICIONARIOS.md" in d.consequence for d in falhas)


# ------------------------------------------ metadata fora do padrão (F5-06)


@pytest.mark.parametrize(("nome", "vale"), [
    ("metadata.csv", True), ("Metadata.csv", True), ("metadata.xlsx", False),
    ("metadata (1).csv", False),
])
def test_check_corpus_says_yes_only_for_metadata_csv(
    tmp_path: Path, nome: str, vale: bool,
) -> None:
    # Arrange
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    (tmp_path / nome).write_bytes(b"")

    # Act
    checks = doctor.check_corpus(doctor._collect_corpus(tmp_path))

    # Assert
    assert f"metadata: {'sim' if vale else 'não'}." in checks[0].message
    avisos = [c.message for c in checks if c.level is Level.WARN]
    assert len(avisos) == (0 if vale else 1)
    assert all("metadata.csv" in aviso for aviso in avisos)


# --------------------------------------------- saída e corpus juntos (F5-03)


def test_comparar_saida_com_corpus_compares_the_real_folders(tmp_path: Path) -> None:
    # Arrange
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (tmp_path / "atalho").symlink_to(corpus)

    # Act and assert
    comparar = doctor.comparar_saida_com_corpus
    assert comparar(corpus, corpus) == doctor.SAIDA_E_O_CORPUS
    assert comparar(corpus, corpus / "x" / "..") == doctor.SAIDA_E_O_CORPUS
    assert comparar(corpus, tmp_path / "atalho") == doctor.SAIDA_E_O_CORPUS
    assert comparar(corpus, corpus / "out" / "a") == doctor.SAIDA_NO_CORPUS
    assert comparar(corpus, tmp_path / "atalho" / "out") == doctor.SAIDA_NO_CORPUS
    assert comparar(corpus, tmp_path / "out") is None
    assert comparar(corpus, tmp_path) is None
    assert comparar(tmp_path / "nao_existe", tmp_path / "out") is None


@pytest.mark.parametrize(("saida", "nivel"), [
    ("corpus", Level.FAIL), ("corpus/out", Level.WARN), ("out", None),
])
def test_run_checks_reports_the_output_inside_the_corpus(
    tmp_path: Path, saida: str, nivel: Level | None,
) -> None:
    # Arrange
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "a.txt").write_text("x", encoding="utf-8")

    # Act
    checks = doctor.check_output(doctor._collect_output(tmp_path / saida, corpus))

    # Assert
    achados = [c.level for c in checks if "pasta do corpus" in c.message]
    assert achados == ([] if nivel is None else [nivel])


# ------------------------------------------------- lista sem efeito


@pytest.mark.parametrize(
    ("option", "content", "level"),
    [
        ("synonyms", "variante,canonico\nmedicamento;remédio\n", Level.WARN),
        ("synonyms", "variante;canonico\nzqa zqb;cólica\n", Level.WARN),
        ("synonyms", 'variante,canonico\nmedicamento,"remédio;droga"\n', Level.FAIL),
        ("stopwords", "remédio, medicamento\n", Level.WARN),
        ("stopwords", "por exemplo\ncasa\n", Level.WARN),
        ("synonyms", "variante;canonico\nb12;vitamina\n", Level.WARN),
        ("expressions", "uma\n", Level.WARN),
        ("synonyms", "# nota, v2\nmedicamento;remédio\n", None),
        ("expressions", "dor abdominal\n", None),
    ],
    ids=["separador-trocado", "variante-com-espaco", "canonico-com-separador",
         "stopword-com-virgula", "stopword-com-espaco", "variante-com-numero",
         "sem-expressao", "comentario", "expressao"],
)
def test_check_study_config_reports_a_list_without_effect(
    tmp_path: Path, option: str, content: str, level: Level | None,
) -> None:
    """RN-30 O diagnóstico concorda com o que a preparação avisa ou recusa."""
    # Arrange
    from labiialex_pipeline.errors import ConfigError
    from labiialex_pipeline.preprocess import resumir_lista

    path = tmp_path / "lista.csv"
    path.write_text(content, encoding="utf-8")

    # Act
    found = [c for c in doctor.check_study_config({option: path})
             if c.level is not Level.OK]

    # Assert
    assert {c.level for c in found} == ({level} if level else set())
    assert not any("zqa" in c.message for c in found)
    if level is Level.FAIL:
        with pytest.raises(ConfigError):
            resumir_lista(option, path)
    else:
        assert bool(resumir_lista(option, path).avisos) is (level is not None)
