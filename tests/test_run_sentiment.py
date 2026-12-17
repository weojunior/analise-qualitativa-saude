# Requisitos: RNF-08, RN-14
"""Testes do run_sentiment.py: léxico do usuário (--lexicon)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

import run_sentiment
from labiialex_pipeline import errors
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.lexique import Lexique
from labiialex_pipeline.preprocess import Preprocessor
from labiialex_pipeline.sentiment import SEED_NEGATIVE, SEED_POSITIVE, score_text

#: Forma, lema e tipo gramatical, como no lexique_pt.
FORMS: dict[str, tuple[str, str]] = {
    "remédio": ("remédio", "nom"),
    "filho": ("filho", "nom"),
    "dor": ("dor", "nom"),
    "forte": ("forte", "adj"),
    "sonda": ("sonda", "nom"),
}
#: Chave de cada tipo (1 ativo, 2 suplementar), como no key.cfg.
KEYS: dict[str, int] = {"nom": 1, "adj": 1}


@pytest.fixture
def processor() -> Preprocessor:
    """Pré-processador com o léxico sintético e a configuração padrão."""
    return Preprocessor(Lexique(dict(FORMS), dict(KEYS), {}))


def test_load_extra_lexicon_normalizes_forms_like_text(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = tmp_path / "lexico.csv"
    path.write_text(
        "forma,polaridade\nremédio,pos\nﬁlho,neg\n", encoding="utf-8",
    )

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "remédio" in positive
    assert "filho" in negative


# ------------------------------------------- caracterização do léxico do usuário


def _write_lexicon(tmp_path: Path, content: str) -> Path:
    path = tmp_path / "lexico.csv"
    path.write_text(content, encoding="utf-8")
    return path


def test_load_extra_lexicon_adds_terms_to_the_seed_lexicon(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,pos\nfilho,neg\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert positive == SEED_POSITIVE | {"sonda"}
    assert negative == SEED_NEGATIVE | {"filho"}
    assert isinstance(positive, frozenset) and isinstance(negative, frozenset)


def test_load_extra_lexicon_with_empty_file_keeps_the_seed(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (positive, negative) == (SEED_POSITIVE, SEED_NEGATIVE)


# ------------------------------------------------------- D10: troca de polaridade


def test_load_extra_lexicon_replaces_the_polarity_of_a_seed_term(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 neg do usuário tira o termo da semente positiva."""
    # Arrange: "forte" é semente positiva e o usuário a marca como negativa
    path = _write_lexicon(tmp_path, "forma,polaridade\nforte,neg\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "forte" in negative
    assert "forte" not in positive
    assert score_text("A dor forte.", processor, positive, negative) == (-2, 0, 2)


def test_load_extra_lexicon_moves_a_negative_seed_term_to_positive(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 pos do usuário tira o termo da semente negativa."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\ndor,pos\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "dor" in positive
    assert "dor" not in negative


def test_load_extra_lexicon_neutral_removes_the_term_from_both_sets(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RN-14 neu tira o termo dos dois conjuntos."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nforte,neu\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "forte" not in positive
    assert "forte" not in negative


@pytest.mark.parametrize(
    ("content", "esperado_pos", "esperado_neg"),
    [
        pytest.param("forte,neg\nforte,pos\n", True, False, id="neg-depois-pos"),
        pytest.param("sonda,pos\nsonda,neg\n", False, True, id="pos-depois-neg"),
        pytest.param("dor,pos\ndor,neu\n", False, False, id="pos-depois-neu"),
    ],
)
def test_load_extra_lexicon_repeated_term_keeps_the_last_line(
    tmp_path: Path, processor: Preprocessor, content: str,
    esperado_pos: bool, esperado_neg: bool,
) -> None:
    """RN-14 Com o termo repetido, vale a última linha."""
    # Arrange: o mesmo termo aparece duas vezes, com polaridades diferentes
    path = _write_lexicon(tmp_path, "forma,polaridade\n" + content)
    termo = content.split(",", 1)[0]

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (termo in positive, termo in negative) == (esperado_pos, esperado_neg)


# -------------------------------------- D11: separador e polaridade desconhecida


@pytest.mark.parametrize("separator", [";", "\t"], ids=["ponto-e-virgula", "tab"])
def test_load_extra_lexicon_detects_the_separator(
    tmp_path: Path, processor: Preprocessor, separator: str,
) -> None:
    # Arrange
    path = _write_lexicon(
        tmp_path, f"forma{separator}polaridade\nsonda{separator}pos\n"
                  f"filho{separator}neg\n",
    )

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert "sonda" in positive
    assert "filho" in negative


@pytest.mark.parametrize("polarity", ["+", "-", "talvez"])
def test_load_extra_lexicon_unknown_polarity_raises_with_the_line_number(
    tmp_path: Path, processor: Preprocessor, polarity: str,
) -> None:
    """RNF-08 polaridade desconhecida para com o número da linha."""
    # Arrange: a linha 1 é o cabeçalho e a linha 2 traz a polaridade inválida
    path = _write_lexicon(tmp_path, f"forma,polaridade\nsonda,{polarity}\n")

    # Act
    with pytest.raises(PipelineError, match=r"linha 2") as caught:
        run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert isinstance(caught.value, errors.ConfigError)


def test_load_extra_lexicon_neutral_term_enters_neither_set(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    # Arrange: "sonda" não é semente
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,NEU\n")

    # Act
    positive, negative = run_sentiment.load_extra_lexicon(path, processor)

    # Assert
    assert (positive, negative) == (SEED_POSITIVE, SEED_NEGATIVE)


def test_load_extra_lexicon_without_the_polarity_column_raises_config_error(
    tmp_path: Path, processor: Preprocessor,
) -> None:
    """RNF-08 léxico sem a coluna polaridade para com ConfigError."""
    # Arrange
    path = _write_lexicon(tmp_path, "forma;valor\nsonda;pos\n")

    # Act / Assert
    with pytest.raises(errors.ConfigError, match="polaridade"):
        run_sentiment.load_extra_lexicon(path, processor)


# --------------------------------------------------------------- main(): níveis


def test_main_uci_level_writes_one_row_per_document_with_the_variable(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", "uci")

    # Assert
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uci.csv", sep=";")
    meta = pd.read_csv(preparada / "uce_meta.csv", sep=";")
    assert code == 0
    assert list(frame.columns) == [
        "doc_id", "tema", "score", "n_pos", "n_neg", "rotulo",
    ]
    assert set(frame["doc_id"]) == set(meta["uci_id"])
    assert set(frame["rotulo"]) <= {"positivo", "negativo", "neutro"}
    assert "Score médio por 'tema':" in capsys.readouterr().out


def test_main_uce_level_uses_the_uce_ids_of_the_preparation(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", "uce")

    # Assert
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uce.csv", sep=";")
    meta = pd.read_csv(preparada / "uce_meta.csv", sep=";")
    assert code == 0
    assert list(frame.columns)[:3] == ["doc_id", "uci_id", "tema"]
    assert dict(zip(frame["doc_id"], frame["uci_id"])) == dict(
        zip(meta["uce_id"], meta["uci_id"]))


def test_main_lexicon_option_adds_the_terms_of_the_file(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    path = _write_lexicon(tmp_path, "forma,polaridade\nsonda,pos\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada),
                 "--lexicon", str(path))

    # Assert
    assert code == 0
    assert (f"Léxico: {len(SEED_POSITIVE) + 1} positivos, "
            f"{len(SEED_NEGATIVE)} negativos.") in capsys.readouterr().out


# ------------------------------------------ gráficos da proporção do sentimento


#: Classes do sentimento, na ordem das figuras e dos CSV de apoio.
ROTULOS = ["positivo", "neutro", "negativo"]
#: Colunas do CSV de apoio do gráfico geral.
COLUNAS_GERAL = ["rotulo", "n", "proporcao"]


def _corpus_sem_metadata(preparada: Path, tmp_path: Path,
                         metadata: str | None) -> None:
    """Aponta a pasta preparada para uma cópia do corpus sintético.

    Args:
        preparada: pasta preparada do fixture.
        tmp_path: pasta temporária do teste.
        metadata: conteúdo do metadata.csv da cópia, ou None para não gravar.
    """
    import json
    import shutil

    from conftest import CORPUS_SYNTH

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for arquivo in CORPUS_SYNTH.glob("*.txt"):
        shutil.copy(arquivo, corpus / arquivo.name)
    if metadata is not None:
        (corpus / "metadata.csv").write_text(metadata, encoding="utf-8")
    info_path = preparada / "prepared.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["corpus_dir"] = str(corpus)
    info_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")


def _dimensao_png(path: Path) -> tuple[int, int]:
    """Abre o PNG e devolve a largura e a altura em pixels."""
    import matplotlib.pyplot as plt

    altura, largura = plt.imread(path).shape[:2]
    return largura, altura


def _pixels(figsize: tuple[float, float]) -> tuple[int, int]:
    return (round(figsize[0] * run_sentiment.DPI_FIGURA),
            round(figsize[1] * run_sentiment.DPI_FIGURA))


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_draws_the_overall_and_per_variable_pngs_with_the_expected_size(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    pasta = preparada / "sentiment"
    assert code == 0
    assert _dimensao_png(pasta / f"sentiment_{nivel}_geral.png") == _pixels(
        run_sentiment.TAMANHO_GERAL)
    assert _dimensao_png(pasta / f"sentiment_{nivel}_por_tema.png") == _pixels(
        run_sentiment.TAMANHO_POR_VARIAVEL)


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_overall_csv_matches_the_counts_of_the_sentiment_csv(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    # Act
    rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    pasta = preparada / "sentiment"
    base = pd.read_csv(pasta / f"sentiment_{nivel}.csv", sep=";")
    geral = pd.read_csv(pasta / f"sentiment_{nivel}_geral.csv", sep=";")
    contagem = base["rotulo"].value_counts()
    assert list(geral.columns) == COLUNAS_GERAL
    assert list(geral["rotulo"]) == ROTULOS
    assert list(geral["n"]) == [int(contagem.get(r, 0)) for r in ROTULOS]
    assert list(geral["proporcao"]) == pytest.approx(
        [contagem.get(r, 0) / len(base) for r in ROTULOS])
    assert geral["proporcao"].sum() == pytest.approx(1.0)


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_per_variable_csv_matches_the_counts_and_sums_one_per_value(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    # Act
    rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    pasta = preparada / "sentiment"
    base = pd.read_csv(pasta / f"sentiment_{nivel}.csv", sep=";", dtype=str)
    por = pd.read_csv(pasta / f"sentiment_{nivel}_por_tema.csv", sep=";",
                      dtype={"tema": str})
    valores = sorted(base["tema"].unique())
    assert list(por.columns) == ["tema", *COLUNAS_GERAL]
    assert list(por["tema"]) == [v for v in valores for _ in ROTULOS]
    assert list(por["rotulo"]) == ROTULOS * len(valores)
    for valor, grupo in por.groupby("tema", sort=False):
        linhas = base[base["tema"] == valor]["rotulo"]
        assert list(grupo["n"]) == [int((linhas == r).sum()) for r in ROTULOS]
        assert grupo["proporcao"].sum() == pytest.approx(1.0)
        assert list(grupo["proporcao"]) == pytest.approx(
            [(linhas == r).sum() / len(linhas) for r in ROTULOS])


def test_main_support_csvs_use_semicolon_utf8_and_lf(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    # Act
    rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    for nome in ("sentiment_uci_geral.csv", "sentiment_uci_por_tema.csv"):
        bruto = (pasta / nome).read_bytes()
        assert b"\r\n" not in bruto
        assert bruto.endswith(b"\n")
        assert bruto.decode("utf-8").splitlines()[0].count(";") >= 2


def test_main_without_metadata_draws_only_the_overall_chart_with_a_warning(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: sem metadata.csv, o import cria a variável source = nome do arquivo
    _corpus_sem_metadata(preparada, tmp_path, metadata=None)

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    assert code == 0
    assert (pasta / "sentiment_uci_geral.png").is_file()
    assert (pasta / "sentiment_uci_geral.csv").is_file()
    assert sorted(p.name for p in pasta.glob("*_por_*")) == []
    assert run_sentiment.AVISO_SEM_VARIAVEL in capsys.readouterr().out


def test_main_variable_with_a_single_value_gets_no_chart_and_a_warning(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: todos os documentos com o mesmo tema
    linhas = "".join(f"{p.name},unico\n" for p in
                     sorted((Path(__file__).resolve().parents[1]
                             / "corpus_synth").glob("*.txt")))
    _corpus_sem_metadata(preparada, tmp_path, metadata="file,tema\n" + linhas)

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    saida = capsys.readouterr().out
    assert code == 0
    assert (pasta / "sentiment_uci_geral.png").is_file()
    assert not (pasta / "sentiment_uci_por_tema.png").exists()
    assert not (pasta / "sentiment_uci_por_tema.csv").exists()
    assert run_sentiment.AVISO_VALOR_UNICO.format(variavel="tema") in saida


def test_proporcao_por_variavel_puts_missing_values_last_in_sorted_order() -> None:
    # Arrange: valores fora de ordem e um documento sem a variável
    frame = pd.DataFrame({
        "doc_id": ["a", "b", "c", "d"],
        "grupo": ["b", "a", None, "b"],
        "rotulo": ["positivo", "negativo", "neutro", "neutro"],
    })

    # Act
    tabela = run_sentiment.proporcao_por_variavel(frame, "grupo")

    # Assert
    assert list(tabela.columns) == ["grupo", *COLUNAS_GERAL]
    assert list(tabela["grupo"].drop_duplicates()) == [
        "a", "b", run_sentiment.SEM_VALOR]
    assert int(tabela["n"].sum()) == len(frame)
    b = tabela[tabela["grupo"] == "b"]
    assert list(b["n"]) == [1, 1, 0]
    assert list(b["proporcao"]) == pytest.approx([0.5, 0.5, 0.0])


def test_proporcao_geral_keeps_absent_classes_with_zero() -> None:
    # Arrange
    frame = pd.DataFrame({"doc_id": ["a", "b"],
                          "rotulo": ["positivo", "positivo"]})

    # Act
    tabela = run_sentiment.proporcao_geral(frame)

    # Assert
    assert list(tabela["rotulo"]) == ROTULOS
    assert list(tabela["n"]) == [2, 0, 0]
    assert list(tabela["proporcao"]) == pytest.approx([1.0, 0.0, 0.0])


def test_figures_carry_the_lexical_baseline_caveat() -> None:
    # Arrange
    frame = pd.DataFrame({"doc_id": ["a", "b"], "grupo": ["x", "y"],
                          "rotulo": ["positivo", "negativo"]})

    # Act
    figuras = [
        run_sentiment.figura_geral(run_sentiment.proporcao_geral(frame), "uci"),
        run_sentiment.figura_por_variavel(
            run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci"),
    ]

    # Assert
    import matplotlib.pyplot as plt

    for figura in figuras:
        textos = " ".join(ax.get_title() for ax in figura.axes)
        assert run_sentiment.RESSALVA in textos
        plt.close(figura)
    assert run_sentiment.RESSALVA == "baseline lexical, não validado clinicamente"
