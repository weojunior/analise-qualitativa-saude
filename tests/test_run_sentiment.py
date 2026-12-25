# Requisitos: RNF-08, RN-14
"""Testes do run_sentiment.py: léxico do usuário (--lexicon) e gráficos."""

from __future__ import annotations

import hashlib
import json
import shutil
import unicodedata
from collections.abc import Callable
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import pytest
from PIL import Image

import run_sentiment
from conftest import CORPUS_SYNTH
from labiialex_pipeline import errors, figuras
from labiialex_pipeline.corpus import Uci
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
#: Colunas do CSV de apoio por variável, fixas, sem depender da variável.
COLUNAS_POR_VARIAVEL = ["variavel", "valor", "rotulo", "n", "proporcao"]
#: SHA-256 do sentiment_<nivel>.csv do corpus_synth gravado em 9941afc, antes
#: dos gráficos. Os gráficos não podem mudar um byte desse arquivo.
SHA256_BASE: dict[str, str] = {
    "uci": "906c3eddb6047556cb1c62a4b694f62d5ae270278898ca0edb7cbeced0b4b494",
    "uce": "57925698ceed9f2f90de9b796ba365aecd202dcf56add6c29a46b533b91f656d",
}
#: Documentos do corpus sintético, em ordem de nome.
DOCUMENTOS = sorted(p.name for p in CORPUS_SYNTH.glob("*.txt"))


def _metadata(colunas: dict[str, Callable[[int, str], str]]) -> str:
    """Monta um metadata.csv do corpus sintético.

    Args:
        colunas: nome de cada coluna e a função que dá o valor a partir da
            posição e do nome do documento.

    Returns:
        O conteúdo do arquivo, com a coluna ``file`` primeiro.
    """
    cabecalho = ",".join(["file", *colunas])
    linhas = [",".join([nome, *(f(i, nome) for f in colunas.values())])
              for i, nome in enumerate(DOCUMENTOS)]
    return "\n".join([cabecalho, *linhas]) + "\n"


def _apontar_corpus(preparada: Path, tmp_path: Path,
                    metadata: str | None) -> None:
    """Aponta a pasta preparada para uma cópia do corpus sintético.

    Args:
        preparada: pasta preparada do fixture.
        tmp_path: pasta temporária do teste.
        metadata: conteúdo do metadata.csv da cópia, ou None para não gravar.
    """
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


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_draws_the_overall_and_per_variable_pngs_at_print_resolution(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    """RN-14 As duas figuras saem na largura da página, a 600 dpi."""
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    pasta = preparada / "sentiment"
    assert code == 0
    for nome in ("geral", "por_tema"):
        with Image.open(pasta / f"sentiment_{nivel}_{nome}.png") as imagem:
            assert imagem.width == round(figuras.LARGURA_DA_PAGINA * figuras.DPI)
            assert round(imagem.info["dpi"][0]) == figuras.DPI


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
                      dtype={"variavel": str, "valor": str})
    valores = sorted(base["tema"].unique())
    assert list(por.columns) == COLUNAS_POR_VARIAVEL
    assert set(por["variavel"]) == {"tema"}
    assert list(por["valor"]) == [v for v in valores for _ in ROTULOS]
    assert list(por["rotulo"]) == ROTULOS * len(valores)
    for valor, grupo in por.groupby("valor", sort=False):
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
    _apontar_corpus(preparada, tmp_path, metadata=None)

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
    _apontar_corpus(preparada, tmp_path,
                    metadata=_metadata({"tema": lambda i, nome: "unico"}))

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
    assert list(tabela.columns) == COLUNAS_POR_VARIAVEL
    assert set(tabela["variavel"]) == {"grupo"}
    assert list(tabela["valor"].drop_duplicates()) == [
        "a", "b", run_sentiment.SEM_VALOR]
    assert int(tabela["n"].sum()) == len(frame)
    b = tabela[tabela["valor"] == "b"]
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
    desenhos = [
        run_sentiment.figura_geral(run_sentiment.proporcao_geral(frame), "uci"),
        run_sentiment.figura_por_variavel(
            run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci"),
    ]

    # Assert
    for figura in desenhos:
        assert run_sentiment.RESSALVA in figura.get_supxlabel().replace("\n", " ")
        plt.close(figura)
    assert run_sentiment.RESSALVA == "contagem por léxico, não validada clinicamente"


# ------------------------------------------------- revisão 1: G1, M1, M2 e M3


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_keeps_the_sentiment_csv_byte_identical_to_the_base(
    preparada: Path, rodar: Callable[..., int], nivel: str,
) -> None:
    """RN-14 os gráficos não mudam um byte do sentiment_<nivel>.csv."""
    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    bruto = (preparada / "sentiment" / f"sentiment_{nivel}.csv").read_bytes()
    assert code == 0
    assert hashlib.sha256(bruto).hexdigest() == SHA256_BASE[nivel]


@pytest.mark.parametrize(
    ("variavel", "trecho"),
    [
        pytest.param("faixa/etaria", "faixa_etaria", id="barra"),
        pytest.param("faixa etaria", "faixa_etaria", id="espaco"),
        pytest.param("região", "regi_o", id="acento"),
        pytest.param("a:b*c?", "a_b_c_", id="windows"),
    ],
)
def test_main_variable_name_becomes_a_safe_file_name(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    variavel: str, trecho: str,
) -> None:
    """G1 o nome da variável vira trecho seguro e o CSV guarda o original."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata(
        {variavel: lambda i, nome: nome[:3]}))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    assert code == 0
    assert (pasta / f"sentiment_uci_por_{trecho}.png").is_file()
    por = pd.read_csv(pasta / f"sentiment_uci_por_{trecho}.csv", sep=";",
                      dtype=str)
    assert set(por["variavel"]) == {variavel}
    assert (pasta / "manifesto_sentiment.json").is_file()


def test_main_colliding_safe_names_get_a_deterministic_suffix(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """G1 duas variáveis que viram o mesmo trecho não se sobrescrevem."""
    # Arrange: "a/b" e "a b" viram "a_b"
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "a/b": lambda i, nome: nome[:3],
        "a b": lambda i, nome: "x" if i % 2 else "y",
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    primeiro = pd.read_csv(pasta / "sentiment_uci_por_a_b.csv", sep=";", dtype=str)
    segundo = pd.read_csv(pasta / "sentiment_uci_por_a_b_2.csv", sep=";",
                          dtype=str)
    assert code == 0
    assert set(primeiro["variavel"]) == {"a/b"}
    assert set(segundo["variavel"]) == {"a b"}


def test_nomes_de_arquivo_avoids_collision_with_an_existing_suffix() -> None:
    """G1 o sufixo não colide com outra variável que já tem o nome dele."""
    # Act
    nomes = run_sentiment.nomes_de_arquivo(["a_b_2", "a/b", "a b"])

    # Assert
    assert nomes == {"a_b_2": "a_b_2", "a/b": "a_b", "a b": "a_b_3"}


@pytest.mark.parametrize("variavel", ["n", "proporcao", "valor", "variavel"])
def test_main_variable_named_like_a_support_column_runs(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path, variavel: str,
) -> None:
    """M1 a variável com nome de coluna do CSV de apoio não derruba a etapa."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata(
        {variavel: lambda i, nome: nome[:3]}))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    por = pd.read_csv(preparada / "sentiment" / f"sentiment_uci_por_{variavel}.csv",
                      sep=";", dtype=str)
    assert code == 0
    assert list(por.columns) == COLUNAS_POR_VARIAVEL
    assert set(por["variavel"]) == {variavel}
    assert list(por["valor"].drop_duplicates()) == ["ALI", "FAM", "SIN"]
    assert por["n"].astype(int).sum() == len(DOCUMENTOS)
    assert por.groupby("valor")["n"].apply(
        lambda n: n.astype(int).sum()).tolist() == [4, 4, 4]


def _arquivos(pasta: Path) -> dict[str, str]:
    """Dá o SHA-256 de cada arquivo da pasta, pelo caminho relativo."""
    return {str(p.relative_to(pasta)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(pasta.rglob("*")) if p.is_file()}


#: Variável e nível em que a variável colide com uma coluna do quadro. No
#: nível ``uci`` o quadro não tem ``uci_id``, e a variável não colide.
COLISOES: list[tuple[str, str]] = [
    (variavel, nivel)
    for nivel in ("uci", "uce")
    for variavel in ("score", "rotulo", "doc_id", "uci_id", "n_pos", "n_neg")
    if (variavel, nivel) != ("uci_id", "uci")
]


@pytest.mark.parametrize(("variavel", "nivel"), COLISOES)
def test_main_variable_named_like_a_column_of_the_level_stops_before_writing(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], variavel: str, nivel: str,
) -> None:
    """N2 variável com nome de coluna do quadro do nível para com código 2.

    Antes, o valor calculado sobrescrevia a variável em silêncio no
    ``sentiment_<nivel>.csv`` (e o ``doc_id``, ou o ``uci_id`` no nível
    ``uce``, trocava o identificador). Agora a etapa para antes de calcular,
    sem gravar nada, e a mensagem cita só o nome da coluna, nunca um valor.
    """
    # Arrange: a variável do usuário e uma variável comum
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        variavel: lambda i, nome: f"valor{i % 2}",
        "tema": lambda i, nome: nome[:3],
    }))
    antes = _arquivos(preparada)

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    captura = capsys.readouterr()
    assert code == errors.EXIT_PIPELINE_ERROR
    assert captura.err.startswith("ERRO: ")
    assert f"'{variavel}'" in captura.err
    assert "metadata.csv" in captura.err
    assert "valor0" not in captura.err + captura.out
    assert "valor1" not in captura.err + captura.out
    assert "Traceback" not in captura.err
    assert not (preparada / "sentiment").exists()
    assert _arquivos(preparada) == antes


def test_main_lists_every_colliding_variable_in_corpus_order(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Com duas variáveis em conflito, a mensagem cita as duas, na ordem."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "rotulo": lambda i, nome: f"r{i % 2}",
        "tema": lambda i, nome: nome[:3],
        "score": lambda i, nome: f"s{i % 3}",
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    erro = capsys.readouterr().err
    assert code == errors.EXIT_PIPELINE_ERROR
    assert "'rotulo', 'score'" in erro
    assert "'tema'" not in erro


def test_main_colliding_name_is_compared_after_the_import_strip(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """O import tira os espaços das pontas do cabeçalho, e o conflito também."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        " score ": lambda i, nome: f"g{i % 2}",
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    assert code == errors.EXIT_PIPELINE_ERROR
    assert "'score'" in capsys.readouterr().err
    assert not (preparada / "sentiment").exists()


def test_main_uci_id_variable_at_the_uci_level_keeps_the_warning(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """No nível ``uci`` o quadro não tem ``uci_id``: a etapa segue, como na main.

    A variável fica como coluna do ``sentiment_uci.csv``, com o valor do
    usuário, e sem gráfico, com o aviso de coluna calculada.
    """
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "uci_id": lambda i, nome: f"g{i % 2}",
        "tema": lambda i, nome: nome[:3],
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", "uci")

    # Assert
    pasta = preparada / "sentiment"
    saida = capsys.readouterr().out
    frame = pd.read_csv(pasta / "sentiment_uci.csv", sep=";", dtype=str)
    assert code == 0
    assert list(frame.columns) == [
        "doc_id", "uci_id", "tema", "score", "n_pos", "n_neg", "rotulo"]
    assert set(frame["uci_id"]) == {"g0", "g1"}
    assert not list(pasta.glob("sentiment_uci_por_uci_id*"))
    assert (pasta / "sentiment_uci_por_tema.csv").is_file()
    assert run_sentiment.AVISO_COLUNA_CALCULADA.format(variavel="uci_id") in saida


@pytest.mark.parametrize("nivel", ["uci", "uce"])
@pytest.mark.parametrize("variavel", ["score", "rotulo"])
def test_main_spreadsheet_corpus_with_a_colliding_column_stops(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], variavel: str, nivel: str,
) -> None:
    """A coluna da planilha do corpus vira variável e colide do mesmo jeito."""
    # Arrange: planilha sintética com id, texto e a coluna em conflito
    corpus = tmp_path / "corpus_planilha"
    corpus.mkdir()
    linhas = ["id;texto;" + variavel] + [
        f"p{i};O filho tomou o remédio e a dor ficou forte {i}.;valor{i % 2}"
        for i in range(4)]
    (corpus / "planilha.csv").write_text("\n".join(linhas) + "\n",
                                         encoding="utf-8")
    info_path = preparada / "prepared.json"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    info["corpus_dir"] = str(corpus)
    info["text_column"] = "texto"
    info_path.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    captura = capsys.readouterr()
    assert code == errors.EXIT_PIPELINE_ERROR
    assert f"'{variavel}'" in captura.err
    assert "valor0" not in captura.err + captura.out
    assert not (preparada / "sentiment").exists()


def test_main_name_differing_only_in_case_is_not_a_collision(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """``Score`` não sobrescreve ``score`` no quadro e a etapa segue."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "Score": lambda i, nome: f"g{i % 2}",
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uci.csv", sep=";",
                        dtype=str)
    assert code == 0
    assert list(frame.columns) == [
        "doc_id", "Score", "score", "n_pos", "n_neg", "rotulo"]
    assert set(frame["Score"]) == {"g0", "g1"}


def test_nomes_de_arquivo_treats_names_differing_only_in_case_as_a_collision(
) -> None:
    """N1 o sistema de arquivos do macOS não diferencia caixa."""
    # Act
    nomes = run_sentiment.nomes_de_arquivo(["Sexo", "sexo", "SEXO_2"])

    # Assert
    assert nomes == {"Sexo": "Sexo", "sexo": "sexo_3", "SEXO_2": "SEXO_2"}


def test_main_variables_differing_only_in_case_write_two_files(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """N1 Sexo e sexo gravam dois CSV, cada um com o seu nome original."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "Sexo": lambda i, nome: nome[:3],
        "sexo": lambda i, nome: "x" if i % 2 else "y",
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    primeiro = pd.read_csv(pasta / "sentiment_uci_por_Sexo.csv", sep=";", dtype=str)
    segundo = pd.read_csv(pasta / "sentiment_uci_por_sexo_2.csv", sep=";",
                          dtype=str)
    assert code == 0
    assert set(primeiro["variavel"]) == {"Sexo"}
    assert set(segundo["variavel"]) == {"sexo"}


def test_main_identifier_variable_gets_no_chart_nor_csv_and_a_warning(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """M2 a variável com um documento por valor fica sem gráfico e sem CSV."""
    # Arrange: participante identifica cada documento, tema agrupa
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "participante": lambda i, nome: f"P{i:02d}",
        "tema": lambda i, nome: nome[:3],
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    saida = capsys.readouterr().out
    assert code == 0
    assert not list(pasta.glob("*participante*"))
    assert (pasta / "sentiment_uci_por_tema.csv").is_file()
    assert run_sentiment.AVISO_IDENTIFICADOR.format(
        variavel="participante") in saida
    avisos = [linha for linha in saida.splitlines() if ">>> AVISO" in linha]
    assert avisos
    assert not any(f"P{i:02d}" in linha for linha in avisos for i in range(12))


def test_main_partial_metadata_puts_missing_documents_last_as_sem_valor(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
) -> None:
    """M3 metadata parcial: a source do import fica fora e o resto é sem valor."""
    # Arrange: só metade dos documentos no metadata.csv
    linhas = [f"{nome},{nome[:3]}" for nome in DOCUMENTOS[::2]]
    _apontar_corpus(preparada, tmp_path,
                    metadata="file,tema\n" + "\n".join(linhas) + "\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    pasta = preparada / "sentiment"
    por = pd.read_csv(pasta / "sentiment_uci_por_tema.csv", sep=";", dtype=str)
    valores = list(por["valor"].drop_duplicates())
    assert code == 0
    assert valores[-1] == run_sentiment.SEM_VALOR
    assert valores[:-1] == sorted(valores[:-1])
    assert por["n"].astype(int).sum() == len(DOCUMENTOS)
    assert not list(pasta.glob("*_por_source*"))


def test_proporcao_por_variavel_merges_nfc_and_nfd_values() -> None:
    """m5 o mesmo valor em NFC e em NFD é um grupo só."""
    # Arrange
    import unicodedata

    nfc = unicodedata.normalize("NFC", "água")
    nfd = unicodedata.normalize("NFD", "água")
    frame = pd.DataFrame({"doc_id": ["a", "b"], "grupo": [nfc, nfd],
                          "rotulo": ["positivo", "negativo"]})

    # Act
    tabela = run_sentiment.proporcao_por_variavel(frame, "grupo")

    # Assert
    assert list(tabela["valor"].drop_duplicates()) == [nfc]
    assert int(tabela["n"].sum()) == 2


def test_figura_por_variavel_shows_the_n_of_each_value() -> None:
    """m3 o rótulo de cada valor traz o número de documentos."""
    # Arrange
    frame = pd.DataFrame({"doc_id": ["a", "b", "c"], "grupo": ["x", "x", "y"],
                          "rotulo": ["positivo", "negativo", "neutro"]})

    # Act
    figura = run_sentiment.figura_por_variavel(
        run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci")

    # Assert
    rotulos = [t.get_text() for t in figura.axes[0].get_yticklabels()]
    plt.close(figura)
    assert rotulos == ["x (n = 2)", "y (n = 1)"]


def test_figura_por_variavel_writes_the_share_and_the_n_that_fit() -> None:
    """RN-14 Cada barra soma 100%, e a fatia estreita perde o texto, com aviso."""
    # Arrange: 1 negativo em 100 no grupo x, metade e metade no y
    rotulos = ["positivo"] * 99 + ["negativo"] + ["neutro", "positivo"]
    frame = pd.DataFrame({"doc_id": [str(i) for i in range(102)],
                          "grupo": ["x"] * 100 + ["y"] * 2, "rotulo": rotulos})

    # Act
    figura = run_sentiment.figura_por_variavel(
        run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci")

    # Assert
    ax = figura.axes[0]
    textos = {t.get_text() for t in ax.texts if t.get_text()}
    fim = max(barra.get_x() + barra.get_width() for barra in ax.patches)
    nota = figura.get_supxlabel().replace("\n", " ")
    plt.close(figura)
    assert textos == {"99% (99)", "50% (1)"}
    assert fim == pytest.approx(1.0)
    assert "está na tabela" in nota


def test_figura_por_variavel_cuts_above_30_values() -> None:
    """RN-14 Com 31 grupos ficam os 30 maiores, e a nota diz o corte."""
    # Arrange: o grupo g00 é o único com um documento só
    grupos = ["g00"] + [f"g{i:02d}" for i in range(1, 31) for _ in range(2)]
    frame = pd.DataFrame({"doc_id": [str(i) for i in range(len(grupos))],
                          "grupo": grupos, "rotulo": "neutro"})

    # Act
    figura = run_sentiment.figura_por_variavel(
        run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci")

    # Assert
    nomes = [t.get_text() for t in figura.axes[0].get_yticklabels()]
    nota = figura.get_supxlabel().replace("\n", " ")
    plt.close(figura)
    assert len(nomes) == 30
    assert nomes[0] == "g01 (n = 2)"
    assert "30 de 31 grupos" in nota


# ---------------------------------------- console: score médio por variável


#: Prefixo do código sintético de participante, raro o bastante para não
#: aparecer por acaso em outra linha do terminal.
CODIGO_PARTICIPANTE = "PQX"
#: Bloco de score médio por ``tema`` que o console da ``main`` 5fe24a4
#: imprime no corpus sintético do fixture, copiado da saída dela.
BLOCO_TEMA_MAIN: dict[str, str] = {
    "uci": ("Score médio por 'tema':\n"
            "tema\n"
            "alimentacao     0.0\n"
            "familia        55.5\n"
            "sintomas      -43.5\n"),
    "uce": ("Score médio por 'tema':\n"
            "tema\n"
            "alimentacao    0.00\n"
            "familia        9.25\n"
            "sintomas      -7.57\n"),
}


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_grouping_variable_keeps_the_mean_score_block_of_the_base(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str], nivel: str,
) -> None:
    """O bloco de uma variável que agrupa documentos sai igual ao da main."""
    # Act: corpus sintético com o metadata.csv dele, só a variável tema
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert BLOCO_TEMA_MAIN[nivel] in saida


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_identifier_variable_gets_no_mean_score_in_the_console(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], nivel: str,
) -> None:
    """A variável com um documento por valor não sai com valores no console."""
    # Arrange: participante identifica cada documento, tema agrupa
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "participante": lambda i, nome: f"{CODIGO_PARTICIPANTE}{i:02d}",
        "tema": lambda i, nome: nome[:3],
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "Score médio por 'participante'" not in saida
    assert CODIGO_PARTICIPANTE not in saida
    assert run_sentiment.AVISO_MEDIA_IDENTIFICADOR.format(
        variavel="participante") in saida
    assert saida.count("Score médio por ") == 1


@pytest.mark.parametrize("presentes", [6, 1])
def test_main_identifier_with_missing_documents_gets_no_mean_score(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], presentes: int,
) -> None:
    """O identificador com documento sem valor também fica sem médias.

    Com um valor presente só, a main não imprimia nada (``nunique`` 1) e
    agora sai o aviso, pela regra única de ``classificar_variaveis``.
    """
    # Arrange: código só nos primeiros documentos, campo vazio nos demais
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "participante": lambda i, nome: (
            f"{CODIGO_PARTICIPANTE}{i:02d}" if i < presentes else ""),
        "tema": lambda i, nome: nome[:3],
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "Score médio por 'participante'" not in saida
    assert CODIGO_PARTICIPANTE not in saida
    assert run_sentiment.AVISO_MEDIA_IDENTIFICADOR.format(
        variavel="participante") in saida


@pytest.mark.parametrize("nivel", ["uci", "uce"])
def test_main_import_source_variable_gets_no_mean_score_in_the_console(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str], nivel: str,
) -> None:
    """A source do import (nome do documento) não sai no bloco de médias."""
    # Arrange: só metade dos documentos no metadata.csv
    linhas = [f"{nome},{nome[:3]}" for nome in DOCUMENTOS[::2]]
    _apontar_corpus(preparada, tmp_path,
                    metadata="file,tema\n" + "\n".join(linhas) + "\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada), "--level", nivel)

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "Score médio por 'source'" not in saida
    assert "Score médio por 'tema':" in saida


def test_main_value_differing_only_in_nfc_and_nfd_counts_as_a_single_value(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mudança da regra única: o mesmo valor em NFC e NFD é um valor só.

    A main imprimia duas linhas de médias (``nunique`` sobre o valor cru) e
    não desenhava gráfico. Agora o console segue os gráficos e fica sem o
    bloco, com o aviso de valor único.
    """
    # Arrange
    nfc = unicodedata.normalize("NFC", "ação")
    nfd = unicodedata.normalize("NFD", "ação")
    _apontar_corpus(preparada, tmp_path, metadata=_metadata({
        "grupo": lambda i, nome: nfc if i % 2 else nfd,
    }))

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    saida = capsys.readouterr().out
    assert code == 0
    assert "Score médio por 'grupo'" not in saida
    assert run_sentiment.AVISO_VALOR_UNICO.format(variavel="grupo") in saida


def test_main_single_value_with_documents_outside_metadata_gets_the_block(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Mudança da regra única: um valor e documentos fora do metadata.csv.

    A regra dos gráficos conta "(sem valor)" como valor, e a variável ganha
    gráfico. A main não imprimia médias (``nunique`` 1, sem os ausentes), e
    agora sai o bloco com o único valor presente.
    """
    # Arrange: metade dos documentos no metadata.csv, todos com o mesmo tema
    linhas = [f"{nome},geral" for nome in DOCUMENTOS[::2]]
    _apontar_corpus(preparada, tmp_path,
                    metadata="file,tema\n" + "\n".join(linhas) + "\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    saida = capsys.readouterr().out
    frame = pd.read_csv(preparada / "sentiment" / "sentiment_uci.csv", sep=";")
    media = frame.groupby("tema")["score"].mean().round(2).to_string()
    assert code == 0
    assert f"Score médio por 'tema':\n{media}\n" in saida
    assert (preparada / "sentiment" / "sentiment_uci_por_tema.csv").is_file()


def _uci(nome: str, **variaveis: str) -> Uci:
    """Monta um documento sintético só com as variáveis."""
    return Uci(uci_id=nome, variables=dict(variaveis), text="")


def test_classificar_variaveis_gives_one_reason_per_variable_in_corpus_order(
) -> None:
    """Cada variável recebe o motivo da regra única, na ordem do corpus."""
    # Arrange
    ucis = [
        _uci("d1", source="d1", tema="x", unico="u", codigo="c1", score="9"),
        _uci("d2", source="d2", tema="x", unico="u", codigo="c2", score="9"),
        _uci("d3", source="d3", tema="y", unico="u ", codigo="", score="9"),
    ]

    # Act
    motivos = run_sentiment.classificar_variaveis(ucis)

    # Assert
    assert motivos == {
        "source": run_sentiment.MOTIVO_IMPORT,
        "tema": run_sentiment.MOTIVO_GRAFICO,
        "unico": run_sentiment.MOTIVO_VALOR_UNICO,
        "codigo": run_sentiment.MOTIVO_IDENTIFICADOR,
        "score": run_sentiment.MOTIVO_COLUNA_CALCULADA,
    }


def test_classificar_variaveis_without_variables_is_empty() -> None:
    """Sem variável no corpus, a classificação fica vazia."""
    # Act
    motivos = run_sentiment.classificar_variaveis([_uci("d1"), _uci("d2")])

    # Assert
    assert motivos == {}


# ----------------------------------------------- F4-09: pasta preparada errada


def test_main_with_missing_prepared_folder_returns_2_and_creates_nothing(
    tmp_path: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 A pasta inexistente dá ERRO, sem traceback e sem criar pasta."""
    # Act
    code = rodar(run_sentiment, "--prepared", str(tmp_path / "nada"))

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_prepare.py" in erro
    assert not (tmp_path / "nada").exists()


# ------------------------------------- F4-05: expressão no léxico do usuário


def _apontar_expressao(preparada: Path, tmp_path: Path, expressao: str) -> None:
    """Põe um arquivo de expressões na configuração da pasta preparada."""
    arquivo = tmp_path / "expressoes.txt"
    arquivo.write_text(expressao + "\n", encoding="utf-8")
    caminho = preparada / "prepared.json"
    info = json.loads(caminho.read_text(encoding="utf-8"))
    info.setdefault("preprocess", {})["expressions"] = str(arquivo)
    caminho.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")


def test_main_lexicon_expression_with_spaces_counts_like_with_underscore(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-14 "mal estar" no --lexicon vale a expressão ``mal_estar``."""
    # Arrange
    _apontar_corpus(preparada, tmp_path, None)
    corpus = tmp_path / "corpus"
    for arquivo in corpus.glob("*.txt"):
        arquivo.write_text("O mal estar voltou. O mal estar passou.",
                           encoding="utf-8")
    _apontar_expressao(preparada, tmp_path, "mal estar")
    csv_path = preparada / "sentiment" / "sentiment_uci.csv"

    # Act
    quadros = []
    for forma in ("mal_estar", "mal estar", "Mal Estar"):
        lexico = _write_lexicon(tmp_path, f"forma;polaridade\n{forma};neg\n")
        assert rodar(run_sentiment, "--prepared", str(preparada),
                     "--lexicon", str(lexico)) == 0
        quadros.append(csv_path.read_bytes())

    # Assert
    assert (pd.read_csv(csv_path, sep=";")["n_neg"] == 2).all()
    assert quadros[0] == quadros[1] == quadros[2]
    assert "não ocorre" not in capsys.readouterr().out


def test_main_lexicon_warns_how_many_entries_are_not_in_the_corpus(
    preparada: Path, rodar: Callable[..., int], tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-10 O aviso traz a contagem, sem a palavra do léxico."""
    # Arrange
    lexico = _write_lexicon(
        tmp_path, "forma;polaridade\ncomida;pos\nzzausente;neg\nnausea;neu\n")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada),
                 "--lexicon", str(lexico))

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO") and "--lexicon" in linha]
    assert code == 0
    assert len(avisos) == 1
    assert "2 de 3" in avisos[0]
    assert "zzausente" not in avisos[0]
    dados = json.loads((preparada / "sentiment" / "manifesto_sentiment.json")
                       .read_text(encoding="utf-8"))
    assert avisos[0].removeprefix(">>> AVISO: ") in dados["avisos"]


# ----------------------- R1 (revisão B8-1d): figura que esta rodada não gravou


def test_main_removes_the_charts_of_a_variable_that_left_the_study(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-14 A sobra do mesmo nível sai com aviso, e a do outro nível fica."""
    # Arrange
    pasta = preparada / "sentiment"
    pasta.mkdir()
    for nome in ("sentiment_uci_por_antiga.csv", "sentiment_uci_por_antiga.png",
                 "sentiment_uce_por_antiga.png", "minhas_notas.csv"):
        (pasta / nome).write_text("x", encoding="utf-8")

    # Act
    code = rodar(run_sentiment, "--prepared", str(preparada))

    # Assert
    avisos = [linha.removeprefix(">>> AVISO: ")
              for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO") and "sentiment_uci_por_" in linha]
    dados = json.loads((pasta / "manifesto_sentiment.json").read_text(
        encoding="utf-8"))
    assert code == 0
    assert sorted(p.name for p in pasta.glob("sentiment_*_por_*")) == [
        "sentiment_uce_por_antiga.png", "sentiment_uci_por_tema.csv",
        "sentiment_uci_por_tema.png"]
    assert (pasta / "minhas_notas.csv").exists()
    assert len(avisos) == 1 and avisos[0].endswith("apagados: 2.")
    assert avisos[0] in dados["avisos"]


def test_figura_por_variavel_uses_two_lines_before_cutting_the_name() -> None:
    """RF-06 O nome do grupo que cabe em duas linhas sai inteiro."""
    # Arrange
    grupo = "Assistentes sociais do ambulatório central"
    frame = pd.DataFrame({"doc_id": ["a", "b"], "grupo": [grupo, "y"],
                          "rotulo": ["positivo", "negativo"]})

    # Act
    figura = run_sentiment.figura_por_variavel(
        run_sentiment.proporcao_por_variavel(frame, "grupo"), "grupo", "uci")

    # Assert
    nomes = [" ".join(t.get_text().split()) for t in figura.axes[0].get_yticklabels()]
    plt.close(figura)
    assert f"{grupo} (n = 1)" in nomes
