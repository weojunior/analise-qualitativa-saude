# Requisitos: RNF-08, RN-37
"""Testes do run_kwic.py: CSV de termo com e sem ocorrências."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path

import pytest

import run_kwic
from labiialex_pipeline.kwic import kwic_file_name
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor

HEADER = "uci_id;tema;esquerda;palavra;direita"


class _FakeLexique:
    """Substitui o léxico, que exige os dicionários externos do IRaMuTeQ.

    Devolve um léxico vazio, sem formas e sem expressões: o modo ``exact``
    não usa o lema, mas o texto passa pelas expressões do estudo (D13).
    """

    @classmethod
    def load(cls, path: Path, lang: str = "pt") -> Lexique:
        return Lexique({}, {}, {})


@pytest.fixture
def prepared(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Corpus de um documento com variável 'tema' e o prepared.json dele."""
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "ALI01.txt").write_text("a comida chegou fria", encoding="utf-8")
    (corpus / "metadata.csv").write_text(
        "file,tema\nALI01.txt,alimentacao\n", encoding="utf-8")
    out = tmp_path / "out"
    out.mkdir()
    (out / "prepared.json").write_text(json.dumps({
        "dictionaries": str(tmp_path / "dicionarios"),
        "corpus_dir": str(corpus),
    }), encoding="utf-8")
    monkeypatch.setattr(run_kwic, "Lexique", _FakeLexique)
    monkeypatch.setattr(run_kwic, "load_preprocessor",
                        lambda info, lexique: Preprocessor(lexique))
    return out


def _run(monkeypatch: pytest.MonkeyPatch, out: Path, query: str) -> list[str]:
    monkeypatch.setattr(sys, "argv", [
        "run_kwic.py", "--prepared", str(out), "--query", query,
        "--mode", "exact",
    ])
    assert run_kwic.main() == 0
    csv_path = out / "kwic" / f"kwic_{query}_exact.csv"
    return csv_path.read_text(encoding="utf-8").splitlines()


def test_main_without_occurrences_writes_header(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
) -> None:
    # Act
    lines = _run(monkeypatch, prepared, "sonda")

    # Assert
    assert lines == [HEADER]


def test_main_with_occurrence_writes_same_columns(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
) -> None:
    # Act
    lines = _run(monkeypatch, prepared, "comida")

    # Assert
    assert lines == [HEADER, "ALI01;alimentacao;a;comida;chegou fria"]


# ------------------------------------------------- caracterização do script

#: Léxico sintético: "comidas" tem o lema "comida", e "alimentação" é nome.
LEXIQUE_FORMS: dict[str, tuple[str, str]] = {
    "comida": ("comida", "nom"),
    "comidas": ("comida", "nom"),
    "alimentação": ("alimentação", "nom"),
}


class _LexiqueSintetico:
    """Troca a classe ``Lexique`` do script: ``load`` devolve o léxico dado."""

    def __init__(self, lexique: Lexique) -> None:
        self._lexique = lexique

    def load(self, path: Path, lang: str = "pt") -> Lexique:
        return self._lexique


def _make_study(
    monkeypatch: pytest.MonkeyPatch, root: Path, text: str,
    variables: dict[str, str] | None = None,
) -> Path:
    """Grava um corpus de um documento (ALI01) e o prepared.json dele.

    Args:
        monkeypatch: troca o léxico do script por um sintético.
        root: pasta de trabalho do teste.
        text: texto do documento.
        variables: variáveis do documento, ou None para um corpus sem
            ``metadata.csv``.

    Returns:
        A pasta preparada (``--prepared``).
    """
    corpus = root / "corpus"
    corpus.mkdir()
    (corpus / "ALI01.txt").write_text(text, encoding="utf-8")
    if variables:
        (corpus / "metadata.csv").write_text(
            "file," + ",".join(variables) + "\nALI01.txt,"
            + ",".join(variables.values()) + "\n", encoding="utf-8")
    out = root / "out"
    out.mkdir()
    (out / "prepared.json").write_text(json.dumps({
        "dictionaries": str(root / "dicionarios"), "corpus_dir": str(corpus),
    }), encoding="utf-8")
    lexique = Lexique(dict(LEXIQUE_FORMS), {"nom": 1}, {})
    monkeypatch.setattr(run_kwic, "Lexique", _LexiqueSintetico(lexique))
    monkeypatch.setattr(run_kwic, "load_preprocessor",
                        lambda info, lexique: Preprocessor(lexique))
    return out


def _run_args(
    monkeypatch: pytest.MonkeyPatch, out: Path, *args: str,
) -> int:
    monkeypatch.setattr(sys, "argv", ["run_kwic.py", "--prepared", str(out), *args])
    return run_kwic.main()


def _read_rows(path: Path) -> list[list[str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle, delimiter=";"))


def _read_column(path: Path, column: str) -> list[str]:
    """Valores de uma coluna do CSV, sem o cabeçalho."""
    header, *rows = _read_rows(path)
    return [row[header.index(column)] for row in rows]


def _kwic_csv(out: Path) -> Path:
    """Localiza o único CSV do KWIC de "comida", sem fixar o nome (D14)."""
    found = list((out / "kwic").glob("kwic_comida*.csv"))
    assert len(found) == 1
    return found[0]


def test_main_without_metadata_adds_the_source_variable_as_column(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    rows = _read_rows(_kwic_csv(out))
    assert code == 0
    assert rows == [["uci_id", "source", "esquerda", "palavra", "direita"],
                    ["ALI01", "ALI01", "a", "comida", "chegou fria"]]


def test_main_prints_the_count_and_a_sample_of_the_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    text = capsys.readouterr().out
    assert "'comida' (modo exact): 1 ocorrências em 1 documentos." in text
    assert "[ALI01] ..." in text
    assert "a [ comida ] chegou fria" in text


def test_main_lemma_mode_groups_the_inflected_forms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida e as comidas")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "lemma")

    # Assert
    assert _read_column(_kwic_csv(out), "palavra") == ["comida", "comidas"]


def test_main_window_limits_the_context_of_the_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "um dois comida três quatro")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact",
              "--window", "1")

    # Assert
    path = _kwic_csv(out)
    assert _read_column(path, "esquerda") == ["dois"]
    assert _read_column(path, "direita") == ["três"]


# ------------------------------------------------ D14: nome do arquivo do CSV


def test_main_names_the_csv_after_the_query_in_nfc_and_the_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: a consulta chega em NFD, como vem de um teclado ou de um PDF
    out = _make_study(monkeypatch, tmp_path, "a alimentação chegou")
    query = unicodedata.normalize("NFD", "alimentação")

    # Act
    _run_args(monkeypatch, out, "--query", query, "--mode", "lemma")

    # Assert
    files = (out / "kwic").glob("*.csv")
    names = {unicodedata.normalize("NFC", p.name) for p in files}
    assert names == {"kwic_alimentação_lemma.csv"}


def test_main_writes_one_csv_per_mode_of_the_same_query(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida e as comidas")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "lemma")
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    kwic_dir = out / "kwic"
    assert sorted(p.name for p in kwic_dir.glob("*.csv")) == [
        "kwic_comida_exact.csv", "kwic_comida_lemma.csv",
    ]
    assert len(_read_column(kwic_dir / "kwic_comida_lemma.csv", "palavra")) == 2
    assert len(_read_column(kwic_dir / "kwic_comida_exact.csv", "palavra")) == 1


# ------------------------------------ D22: variável com nome de coluna do KWIC


@pytest.mark.parametrize(
    "name", ["uci_id", "esquerda", "palavra", "direita"],
)
def test_main_prefixes_a_variable_named_like_a_kwic_column(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, name: str,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria", {name: "v1"})

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    header, row = _read_rows(next((out / "kwic").glob("kwic_comida*.csv")))
    assert len(set(header)) == len(header)
    assert row[header.index(f"var_{name}")] == "v1"


# ----------------------------------------------- D18: argumento inválido na CLI


def test_main_with_negative_window_stops_at_argparse(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 janela negativa para no argparse."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    with pytest.raises(SystemExit) as stop:
        _run_args(monkeypatch, out, "--query", "comida", "--window", "-1")

    # Assert
    assert stop.value.code == 2
    assert "--window" in capsys.readouterr().err


# ------------------------------------------------------- modo regex (B5-7)

#: Texto com palavras de contexto que só aparecem nele, para achar vazamento.
TEXTO_REGEX = (
    "zzesquerda a comida chegou zzdireita. zzantes as comidas frias zzdepois. "
    "zzoutra comida zzfim"
)


def _regex_csv(out: Path) -> Path:
    """O único CSV do modo regex na pasta ``kwic``."""
    found = list((out / "kwic").glob("kwic_*_regex_*.csv"))
    assert len(found) == 1
    return found[0]


def test_main_regex_writes_the_csv_named_with_stem_and_hash(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-37 O CSV e o manifesto se chamam kwic_<stem>_regex_<hash>."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)
    digest = hashlib.sha256("comida.*".encode("utf-8")).hexdigest()[:8]

    # Act
    code = _run_args(monkeypatch, out, "--query", "comida.*", "--mode", "regex")

    # Assert
    assert code == 0
    assert sorted(p.name for p in (out / "kwic").iterdir()) == [
        f"kwic_comida__regex_{digest}.csv",
        f"kwic_comida__regex_{digest}.png",
        f"manifesto_kwic_comida__regex_{digest}.json",
    ]


def test_main_regex_csv_has_the_columns_and_rows_of_exact_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX, {"tema": "a"})

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "regex")
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    regex = _regex_csv(out).read_bytes()
    exact = (out / "kwic" / "kwic_comida_exact.csv").read_bytes()
    assert regex == exact
    assert _read_rows(_regex_csv(out))[0] == [
        "uci_id", "tema", "esquerda", "palavra", "direita"]


def test_main_regex_matches_the_inflected_forms_by_pattern(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "COMIDA.?", "--mode", "regex")

    # Assert
    assert _read_column(_regex_csv(out), "palavra") == [
        "comida", "comidas", "comida"]


def test_main_regex_without_occurrence_writes_the_header(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    code = _run_args(monkeypatch, out, "--query", "sonda.*", "--mode", "regex")

    # Assert
    assert code == 0
    assert _read_rows(_regex_csv(out)) == [
        ["uci_id", "source", "esquerda", "palavra", "direita"]]
    assert "0 ocorrências em 0 documentos, 0 formas distintas" in (
        capsys.readouterr().out)


def test_main_regex_console_has_counts_forms_and_path_but_no_context(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-37 O console mostra contagens e formas, sem linha de contexto."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex")

    # Assert
    captured = capsys.readouterr()
    console = captured.out + captured.err
    assert "3 ocorrências em 1 documentos, 2 formas distintas" in console
    assert "  comida: 2" in console
    assert "  comidas: 1" in console
    assert str(_regex_csv(out)) in console
    assert ">>> AVISO" in console and "texto do corpus" in console
    assert run_kwic.AVISO_FORMAS in console
    assert "nome próprio" in run_kwic.AVISO_FORMAS
    for palavra in ("zzesquerda", "zzdireita", "zzantes", "zzdepois", "zzoutra",
                    "zzfim", "chegou", "frias", "[ comida ]", "..."):
        assert palavra not in console


def test_main_regex_console_lists_at_most_max_forms(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex",
              "--max", "1")

    # Assert
    console = capsys.readouterr().out
    assert "  comida: 2" in console
    assert "comidas" not in console
    assert "mais 1 formas no CSV" in console


@pytest.mark.parametrize(
    ("pattern", "trecho"),
    [("(comida", "expressão regular inválida"),
     ("[a-", "expressão regular inválida"),
     ("", "cadeia vazia"),
     (".*", "cadeia vazia"),
     ("comida|", "cadeia vazia"),
     ("a{99999999999}", "expressão regular inválida"),
     ("(" * 2000 + "a" + ")" * 2000, "expressão regular inválida"),
     ("comida\udcff", "expressão regular inválida")],
    ids=["parentese", "classe", "vazia", "ponto-estrela", "alternativa-vazia",
         "repeticao-grande-demais", "parenteses-aninhados", "surrogate"],
)
def test_main_regex_invalid_stops_with_code_2_before_writing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], pattern: str, trecho: str,
) -> None:
    """RNF-08 RN-37 Regex inválida ou que casa com vazio para sem gravar."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    code = _run_args(monkeypatch, out, "--query", pattern, "--mode", "regex")

    # Assert
    captured = capsys.readouterr()
    assert code == 2
    assert captured.err.startswith("ERRO: ")
    assert trecho in captured.err
    assert "Traceback" not in captured.err
    assert not (out / "kwic").exists()
    assert "zzesquerda" not in captured.out + captured.err


def test_main_regex_invalid_is_checked_before_reading_the_prepared_folder(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: pasta sem prepared.json
    out = tmp_path / "vazia"
    out.mkdir()

    # Act
    code = _run_args(monkeypatch, out, "--query", "(x", "--mode", "regex")

    # Assert
    assert code == 2
    assert "expressão regular inválida" in capsys.readouterr().err
    assert list(out.iterdir()) == []


def test_main_regex_in_nfd_gives_the_name_of_nfc(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a alimentação chegou")
    pattern = "alimentaç.*"

    # Act
    _run_args(monkeypatch, out, "--query", unicodedata.normalize("NFD", pattern),
              "--mode", "regex")

    # Assert
    path = _regex_csv(out)
    assert unicodedata.normalize("NFC", path.name) == kwic_file_name(
        pattern, "regex")
    assert _read_column(path, "palavra") == ["alimentação"]


def test_main_regex_two_patterns_with_the_same_stem_write_two_files(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida.", "--mode", "regex")
    _run_args(monkeypatch, out, "--query", "comida-", "--mode", "regex")

    # Assert
    csvs = sorted((out / "kwic").glob("kwic_comida__regex_*.csv"))
    assert len(csvs) == 2


def test_main_regex_manifest_records_the_expression_and_the_mode(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex")

    # Assert
    stem = _regex_csv(out).stem.removeprefix("kwic_")
    manifest = json.loads(
        (out / "kwic" / f"manifesto_kwic_{stem}.json").read_text(encoding="utf-8"))
    assert manifest["parametros"]["query"] == "comida.?"
    assert manifest["parametros"]["mode"] == "regex"
    assert set(manifest["parametros"]) == {
        "query", "mode", "window", "max", "sem_trechos"}


def test_main_regex_runs_twice_with_the_same_bytes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex")
    first = _regex_csv(out).read_bytes()
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex")

    # Assert
    assert _regex_csv(out).read_bytes() == first


def test_main_exact_console_still_prints_the_context_lines(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", "exact")

    # Assert
    console = capsys.readouterr().out
    assert "zzesquerda a [ comida ] chegou zzdireita" in console
    assert "formas distintas" not in console


def test_main_regex_console_orders_forms_by_count_then_code_point(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-37 As formas saem por contagem decrescente e depois por ponto de código."""
    # Arrange: "comidas" vem depois de "comida" na ordem alfabética
    out = _make_study(monkeypatch, tmp_path,
                      "as comidas e comidas e a comida e o comidaz")

    # Act
    _run_args(monkeypatch, out, "--query", "comida.?", "--mode", "regex")

    # Assert
    console = capsys.readouterr().out
    linhas = [linha.strip() for linha in console.splitlines()
              if linha.startswith("  comida")]
    assert linhas == ["comidas: 2", "comida: 1", "comidaz: 1"]


# ----------------------------------------------- F4-09: pasta preparada errada


def test_main_with_missing_prepared_folder_returns_2_and_creates_nothing(
    tmp_path: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 A pasta inexistente dá ERRO, sem traceback e sem criar pasta."""
    # Act
    code = rodar(run_kwic, "--prepared", str(tmp_path / "nada"), "--query", "x")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_prepare.py" in erro
    assert not (tmp_path / "nada").exists()


# ---------------------------------- F4-10, F4-12 e F5-07: avisos e --sem-trechos


def _avisos(console: str) -> list[str]:
    """Linhas de aviso do console."""
    return [li for li in console.splitlines() if li.startswith(">>> AVISO")]


@pytest.mark.parametrize("mode", ["lemma", "exact"])
def test_main_with_empty_query_returns_2_and_writes_nothing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], mode: str,
) -> None:
    """RNF-08 Consulta vazia é erro, sem CSV."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", " ", "--mode", mode)

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (out / "kwic").exists()


@pytest.mark.parametrize("mode", ["lemma", "exact"])
def test_main_without_occurrence_warns_and_suggests_the_accent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], mode: str,
) -> None:
    """RN-10 O aviso sugere o acento sem mostrar a forma do corpus."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a alimentação chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", "alimentacao", "--mode", mode)

    # Assert
    avisos = [a for a in _avisos(capsys.readouterr().out) if "não foi achada" in a]
    assert code == 0
    assert len(avisos) == 1
    assert "acento" in avisos[0]
    assert "alimentação" not in avisos[0]


@pytest.mark.parametrize("args", [("--query", "sonda"),
                                  ("--query", "sonda", "--mode", "regex")])
def test_main_without_occurrence_nor_similar_form_warns_without_the_accent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], args: tuple[str, ...],
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, *args)

    # Assert
    avisos = [a for a in _avisos(capsys.readouterr().out) if "não foi achada" in a]
    assert code == 0
    assert len(avisos) == 1
    assert "só difere no acento" not in avisos[0]


def test_main_with_a_long_query_writes_the_csv_and_the_manifest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", "comida fria " * 27)

    # Assert
    assert code == 0
    assert len(list((out / "kwic").glob("kwic_comida_fria_*_lemma.csv"))) == 1
    assert len(list((out / "kwic").glob("manifesto_kwic_comida_*.json"))) == 1


@pytest.mark.parametrize("mode", ["lemma", "exact"])
def test_main_warns_that_the_csv_has_corpus_text(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], mode: str,
) -> None:
    """RN-10 Os modos lemma e exact avisam como o regex."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    _run_args(monkeypatch, out, "--query", "comida", "--mode", mode)

    # Assert
    aviso = run_kwic.AVISO_CONTEXTO.format(nome=f"kwic_comida_{mode}.csv")
    dados = json.loads((out / "kwic" / f"manifesto_kwic_comida_{mode}.json")
                       .read_text(encoding="utf-8"))
    assert f">>> AVISO: {aviso}" in _avisos(capsys.readouterr().out)
    assert aviso in dados["avisos"]


@pytest.mark.parametrize("mode", ["lemma", "exact", "regex"])
def test_main_sem_trechos_shows_only_the_counts_and_the_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], mode: str,
) -> None:
    """RN-10 Com --sem-trechos, o console não traz fala, e o CSV não muda."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, TEXTO_REGEX)
    args = ("--query", "comida", "--mode", mode)
    _run_args(monkeypatch, out, *args)
    csv_path = _kwic_csv(out)
    com_trechos = csv_path.read_bytes()
    capsys.readouterr()

    # Act
    code = _run_args(monkeypatch, out, *args, "--sem-trechos")

    # Assert
    console = capsys.readouterr().out
    assert code == 0
    assert "ocorrências em 1 documentos" in console
    assert str(csv_path) in console
    for palavra in ("zz", "chegou", "frias", "[ ", "ALI01", "  comida"):
        assert palavra not in console
    assert csv_path.read_bytes() == com_trechos


def test_main_regex_with_a_phrase_says_that_it_reads_one_form_at_a_time(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-15 O regex não acha frase, e o aviso não diz que ela não ocorre."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")

    # Act
    code = _run_args(monkeypatch, out, "--query", "comida chegou",
                     "--mode", "regex")

    # Assert
    avisos = _avisos(capsys.readouterr().out)
    assert code == 0
    assert sum("uma palavra ou expressão por vez" in a for a in avisos) == 1
    assert not any("não ocorre" in a for a in avisos)


@pytest.mark.parametrize("mode", ["lemma", "exact"])
@pytest.mark.parametrize("outra", ["comida_chegou_fria", "comida, chegou fria",
                                   "comida. chegou fria"])
def test_main_does_not_replace_the_csv_of_the_phrase_with_an_empty_one(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mode: str, outra: str,
) -> None:
    """RN-15 Só a mesma consulta troca o CSV da frase."""
    # Arrange
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria")
    _run_args(monkeypatch, out, "--query", "comida chegou fria", "--mode", mode)
    csv_da_frase = out / "kwic" / f"kwic_comida_chegou_fria_{mode}.csv"
    antes = csv_da_frase.read_bytes()

    # Act
    code = _run_args(monkeypatch, out, "--query", outra, "--mode", mode)

    # Assert
    assert code == 0
    assert b"comida chegou fria" in antes
    assert csv_da_frase.read_bytes() == antes


# ------------------------------------------------------- figura das ocorrências


@pytest.mark.parametrize(("args", "nome"), [
    (("--query", "comida"), "kwic_comida_lemma"),
    (("--query", "comida", "--mode", "exact"), "kwic_comida_exact"),
])
def test_main_draws_the_occurrences_next_to_the_csv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, args: tuple[str, ...], nome: str,
) -> None:
    """RF-06 A figura tem o nome do CSV e sai igual em duas rodadas."""
    out = _make_study(monkeypatch, tmp_path, "a comida chegou fria e a comida voltou")
    assert _run_args(monkeypatch, out, *args) == 0
    figura = out / "kwic" / f"{nome}.png"
    primeira = figura.read_bytes()
    assert figura.with_suffix(".csv").is_file()

    assert _run_args(monkeypatch, out, *args) == 0

    assert figura.read_bytes() == primeira


def test_main_without_occurrence_removes_the_old_figure(
    monkeypatch: pytest.MonkeyPatch, prepared: Path,
) -> None:
    """RF-06 Busca sem ocorrência não deixa a figura da rodada anterior."""
    figura = prepared / "kwic" / "kwic_sonda_exact.png"
    figura.parent.mkdir(exist_ok=True)
    figura.write_bytes(b"antiga")

    _run(monkeypatch, prepared, "sonda")

    assert not figura.exists()
