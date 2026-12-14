# Requisitos: RN-12, RNF-03, RN-10
"""Testes da contagem de emoções NRC (labiialex_pipeline/emotions.py).

A referência externa é ``tests/fixtures/emocoes/contagens_referencia.csv``,
calculada em R por ``r/emotions_count_reference.R`` com o léxico do syuzhet
1.0.7. Aqui a contagem roda sem R, sobre ``lexico_minimo.csv``, o recorte bruto
do léxico com as mesmas entradas (linhas repetidas e multipalavra incluídas).
O último teste exporta o léxico do syuzhet instalado por
``r/emotions_reference.R`` e é pulado sem o R ou sem o syuzhet (com
``AQS_EXIGIR_R=1`` a falta vira falha). Os textos são sintéticos (RN-10).
"""

from __future__ import annotations

import unicodedata
from pathlib import Path

import pandas as pd
import pytest

from labiialex_pipeline import emotions
from labiialex_pipeline.emotions import (
    SENTIMENTOS,
    LinhaAuditoria,
    contar_documento,
    contar_documentos,
    ler_lexico,
    montar_lexico,
)
from labiialex_pipeline.errors import EmotionsError, PipelineError
from labiialex_pipeline.rscript import run_rscript
from labiialex_pipeline.tokenize import tokenize

#: Fixture sintético das emoções (origem no README da pasta).
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "emocoes"
#: Script R que exporta o léxico NRC em português do syuzhet instalado.
R_EXPORTA_LEXICO = (
    Path(__file__).resolve().parents[1] / "r" / "emotions_reference.R")


@pytest.fixture(scope="module")
def lexico_minimo() -> emotions.LexicoNrc:
    """Léxico mínimo do fixture, lido pelo caminho de produção."""
    return ler_lexico(FIXTURE / "lexico_minimo.csv")


def _ler_fixture(nome: str) -> pd.DataFrame:
    """Lê um CSV do fixture das emoções como texto."""
    return pd.read_csv(FIXTURE / nome, sep=";", dtype=str, encoding="utf-8")


# ------------------------------------------------------------- léxico


def test_montar_lexico_puts_words_in_nfc_and_lowercase() -> None:
    """RN-12 A entrada do léxico fica em NFC e em minúsculas."""
    # Arrange: "Esperança" com o cedilha decomposto (c + U+0327)
    decomposta = unicodedata.normalize("NFD", "Esperança")

    # Act
    lexico = montar_lexico([(decomposta, "joy"), ("Carol", "positive")])

    # Assert
    assert lexico.sentimentos_por_palavra == {
        "esperança": ("joy",), "carol": ("positive",),
    }


def test_montar_lexico_drops_repeated_lines_and_counts_them() -> None:
    """RN-12 Linha repetida de (palavra, sentimento) sai e entra no total."""
    # Arrange: "alegria;joy" três vezes, uma com maiúscula
    linhas = [("alegria", "joy"), ("alegria", "joy"), ("Alegria", "joy"),
              ("alegria", "positive")]

    # Act
    lexico = montar_lexico(linhas)

    # Assert
    assert lexico.sentimentos_por_palavra == {"alegria": ("joy", "positive")}
    assert lexico.n_linhas == 4
    assert lexico.n_repetidas == 2


@pytest.mark.parametrize("entrada", ["café da manhã", "bem-aventurado"])
def test_montar_lexico_drops_multiword_entries_and_counts_them(
    entrada: str,
) -> None:
    """RN-12 Entrada com espaço ou hífen fica fora e entra no total."""
    # Act
    lexico = montar_lexico([(entrada, "joy"), (entrada, "positive"),
                            ("café", "positive")])

    # Assert
    assert lexico.sentimentos_por_palavra == {"café": ("positive",)}
    assert lexico.n_multipalavra == 1


def test_montar_lexico_orders_the_sentiments_of_a_word_like_the_columns() -> None:
    # Act
    lexico = montar_lexico([("medo", "negative"), ("medo", "fear")])

    # Assert
    assert lexico.sentimentos_por_palavra["medo"] == ("fear", "negative")


def test_montar_lexico_hash_ignores_order_repetition_and_case() -> None:
    # Arrange
    a = montar_lexico([("medo", "fear"), ("alegria", "joy")])
    b = montar_lexico([("alegria", "joy"), ("Medo", "fear"), ("medo", "fear")])
    c = montar_lexico([("medo", "fear"), ("alegria", "trust")])

    # Assert
    assert a.sha256_normalizado == b.sha256_normalizado
    assert a.sha256_normalizado != c.sha256_normalizado
    assert len(a.sha256_normalizado) == 64


@pytest.mark.parametrize(
    "linhas",
    [
        [],
        [("alegria", "felicidade")],
        [("", "joy")],
    ],
    ids=["vazio", "sentimento_desconhecido", "palavra_vazia"],
)
def test_montar_lexico_with_invalid_lines_raises_emotions_error(
    linhas: list[tuple[str, str]],
) -> None:
    # Act / Assert
    with pytest.raises(EmotionsError):
        montar_lexico(linhas)


def test_emotions_error_inherits_from_pipeline_error() -> None:
    # Assert
    assert issubclass(EmotionsError, PipelineError)


def test_ler_lexico_reads_the_minimal_lexicon_with_its_totals(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 O léxico mínimo do fixture perde as repetidas e as multipalavra."""
    # Assert
    assert lexico_minimo.n_linhas == 75
    assert lexico_minimo.n_multipalavra == 4
    assert "esperança" in lexico_minimo.sentimentos_por_palavra
    assert "café da manhã" not in lexico_minimo.sentimentos_por_palavra
    assert lexico_minimo.sentimentos_por_palavra["forca"] == (
        "anger", "fear", "sadness", "negative")
    assert lexico_minimo.sentimentos_por_palavra["força"] == (
        "trust", "positive")


def test_ler_lexico_without_file_raises_emotions_error(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(EmotionsError, match="não encontrado"):
        ler_lexico(tmp_path / "nao_existe.csv")


def test_ler_lexico_with_wrong_header_raises_emotions_error(
    tmp_path: Path,
) -> None:
    # Arrange
    caminho = tmp_path / "lexico.csv"
    caminho.write_text("word;sentiment\nmedo;fear\n", encoding="utf-8")

    # Act / Assert
    with pytest.raises(EmotionsError, match="cabeçalho"):
        ler_lexico(caminho)


def test_ler_lexico_with_line_without_two_fields_raises_emotions_error(
    tmp_path: Path,
) -> None:
    # Arrange
    caminho = tmp_path / "lexico.csv"
    caminho.write_text("palavra;sentimento\nmedo\n", encoding="utf-8")

    # Act / Assert
    with pytest.raises(EmotionsError, match="linha 2"):
        ler_lexico(caminho)


# ------------------------------------------------------------- contagem


def test_contar_documento_counts_each_occurrence(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 A contagem é por ocorrência: a palavra repetida conta de novo."""
    # Act
    contagem, _ = contar_documento("d", "Esperança, esperança e medo.",
                                   lexico_minimo)

    # Assert: esperança (anticipation, joy, surprise, trust, positive) x2
    assert contagem.contagens["joy"] == 2
    assert contagem.contagens["fear"] == 1
    assert contagem.n_tokens == 4
    assert contagem.n_casados == 3


def test_contar_documento_matches_accented_words_exactly(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 O casamento é exato, com acento: força e forca não se misturam."""
    # Act
    com_acento, _ = contar_documento("a", "força", lexico_minimo)
    sem_acento, _ = contar_documento("b", "forca", lexico_minimo)
    sem_cedilha, _ = contar_documento("c", "esperanca", lexico_minimo)

    # Assert
    assert com_acento.contagens["trust"] == 1
    assert com_acento.contagens["anger"] == 0
    assert sem_acento.contagens["anger"] == 1
    assert sem_acento.contagens["trust"] == 0
    assert sem_cedilha.n_casados == 0


def test_contar_documento_matches_decomposed_text_after_normalization(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    # Arrange
    texto = unicodedata.normalize("NFD", "confiança")

    # Act
    contagem, _ = contar_documento("d", texto, lexico_minimo)

    # Assert
    assert contagem.contagens["trust"] == 1


def test_contar_documento_writes_one_audit_line_per_token(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 A auditoria traz cada token com a posição e os sentimentos."""
    # Act
    _, auditoria = contar_documento("d01", "A esperança voltou.", lexico_minimo)

    # Assert
    assert auditoria == [
        LinhaAuditoria("d01", 1, "a", ()),
        LinhaAuditoria("d01", 2, "esperança",
                       ("anticipation", "joy", "surprise", "trust", "positive")),
        LinhaAuditoria("d01", 3, "voltou", ()),
    ]


def test_contar_documento_counts_the_parts_of_a_multiword_entry_alone(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    # Act: "café da manhã" fica fora do léxico, mas café e manhã casam
    contagem, auditoria = contar_documento("d", "café da manhã", lexico_minimo)

    # Assert
    assert [linha.token for linha in auditoria if linha.sentimentos] == [
        "café", "manhã"]
    assert contagem.n_casados == 2


def test_contar_documento_uses_the_pipeline_tokenizer() -> None:
    # Arrange
    lexico = montar_lexico([("bem", "positive"), ("aventurado", "joy")])

    # Act
    contagem, auditoria = contar_documento("d", "bem-aventurado", lexico)

    # Assert
    assert [linha.token for linha in auditoria] == tokenize("bem-aventurado")
    assert contagem.n_casados == 2


def test_contar_documentos_matches_the_r_reference_counts(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 RNF-03 A contagem bate com a referência do R no fixture."""
    # Arrange
    docs = _ler_fixture("docs.csv")
    referencia = _ler_fixture("contagens_referencia.csv").set_index("doc_id")

    # Act
    contagens, _ = contar_documentos(
        zip(docs["doc_id"], docs["texto"]), lexico_minimo)

    # Assert
    obtido = pd.DataFrame(
        [{"doc_id": c.doc_id, **c.contagens, "n_tokens": c.n_tokens,
          "n_casados": c.n_casados} for c in contagens]
    ).set_index("doc_id").astype(str)
    pd.testing.assert_frame_equal(obtido, referencia[obtido.columns])
    assert list(obtido.columns) == [*SENTIMENTOS, "n_tokens", "n_casados"]


def test_fixture_tokens_are_the_pipeline_tokens() -> None:
    # Arrange
    docs = _ler_fixture("docs.csv")
    tokens = _ler_fixture("tokens.csv")

    # Assert
    assert [" ".join(tokenize(t)) for t in docs["texto"]] == tokens[
        "texto"].tolist()


def test_contar_documentos_returns_the_audit_lines_of_every_document(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    # Act
    contagens, auditoria = contar_documentos(
        [("a", "medo"), ("b", "alegria hoje")], lexico_minimo)

    # Assert
    assert [c.doc_id for c in contagens] == ["a", "b"]
    assert [(linha.doc_id, linha.posicao) for linha in auditoria] == [
        ("a", 1), ("b", 1), ("b", 2)]


# ------------------------------------------------- léxico do syuzhet de verdade


def test_r_exported_lexicon_matches_the_r_reference_counts(
    r_com_syuzhet: None, tmp_path: Path,
) -> None:
    """RN-12 RNF-03 O léxico do syuzhet instalado refaz a referência do R."""
    # Arrange
    lexico_csv = tmp_path / "lexico.csv"
    versao_txt = tmp_path / "versao.txt"
    docs = _ler_fixture("docs.csv")
    referencia = _ler_fixture("contagens_referencia.csv").set_index("doc_id")

    # Act
    processo = run_rscript(R_EXPORTA_LEXICO, lexico_csv, versao_txt)
    lexico = ler_lexico(lexico_csv)
    contagens, _ = contar_documentos(zip(docs["doc_id"], docs["texto"]), lexico)

    # Assert
    assert processo.returncode == 0, processo.stderr
    assert versao_txt.read_text(encoding="utf-8").strip()
    obtido = pd.DataFrame(
        [{"doc_id": c.doc_id, **c.contagens, "n_tokens": c.n_tokens,
          "n_casados": c.n_casados} for c in contagens]
    ).set_index("doc_id").astype(str)
    pd.testing.assert_frame_equal(obtido, referencia[obtido.columns])
    assert lexico.n_multipalavra > 0
    assert lexico.n_repetidas > 0
