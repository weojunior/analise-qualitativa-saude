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

import hashlib
import unicodedata
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from labiialex_pipeline import emotions
from labiialex_pipeline.emotions import (
    SENTIMENTOS,
    TABELA_VARIANTES,
    LinhaAuditoria,
    TabelaVariantes,
    aplicar_variantes,
    contar_documento,
    contar_documentos,
    ler_lexico,
    ler_variantes,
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


# ------------------------------------------ variantes do Acordo de 1990

#: Cabeçalho da tabela de variantes.
CABECALHO_VARIANTES = "entrada_original;variante;tratamento;regra;fonte"
#: Fonte de uma linha sintética da tabela.
FONTE_TESTE = "VOLP ABL, consulta em 15/12/2026"


def _tabela(tmp_path: Path, *linhas: str) -> TabelaVariantes:
    """Grava uma tabela de variantes sintética e a lê pelo caminho de produção.

    Args:
        tmp_path: pasta temporária do teste.
        linhas: linhas da tabela, sem o cabeçalho.

    Returns:
        A tabela lida por ``ler_variantes``.
    """
    caminho = tmp_path / "variantes.csv"
    caminho.write_text("\n".join([CABECALHO_VARIANTES, *linhas]) + "\n",
                       encoding="utf-8")
    return ler_variantes(caminho)


def test_ler_variantes_reads_the_versioned_table() -> None:
    """RN-12 A tabela versionada tem 24 linhas, com as regras do Acordo."""
    # Act
    tabela = ler_variantes()

    # Assert
    tratamentos = Counter(v.tratamento for v in tabela.variantes)
    regras = Counter(v.regra for v in tabela.variantes)
    assert len(tabela.variantes) == 24
    assert tratamentos == {"acrescentar": 19, "substituir": 5}
    assert regras == {
        "Base XIV": 7, "Base IX, 3º": 10, "Base IX, 8º": 1, "Base X, 4º": 1,
        "Base IV, 1º, b": 3, "Base XI, 3º": 2,
    }
    assert all(v.fonte.startswith("VOLP ABL") for v in tabela.variantes)
    assert {v.original for v in tabela.variantes
            if v.tratamento == "substituir"} == {
        "distracção", "desafectada", "projécteis", "incómodo", "vómitos"}


def test_ler_variantes_hashes_the_bytes_of_the_file() -> None:
    # Act
    tabela = ler_variantes()

    # Assert
    assert tabela.nome == TABELA_VARIANTES.name
    assert tabela.sha256 == hashlib.sha256(
        TABELA_VARIANTES.read_bytes()).hexdigest()


def test_aplicar_variantes_adds_the_variant_and_keeps_the_original(
    tmp_path: Path,
) -> None:
    """RN-12 A variante acrescentada conta e a original continua contando."""
    # Arrange
    lexico = montar_lexico([("freqüente", "negative"), ("medo", "fear")])
    tabela = _tabela(
        tmp_path, f"freqüente;frequente;acrescentar;Base XIV;{FONTE_TESTE}")

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, tabela)
    contagem, _ = contar_documento("d", "frequente e freqüente",
                                   com_variantes)

    # Assert
    assert contagem.contagens["negative"] == 2
    assert com_variantes.sentimentos_por_palavra["frequente"] == ("negative",)
    assert resumo.n_acrescentadas == 1
    assert resumo.n_lusitanas_fora == 0


def test_aplicar_variantes_replaces_the_lusitanian_spelling(
    tmp_path: Path,
) -> None:
    """RN-12 A lusitana substituída deixa de contar e a brasileira passa a contar."""
    # Arrange
    lexico = montar_lexico([("vómitos", "negative")])
    tabela = _tabela(
        tmp_path, f"vómitos;vômitos;substituir;Base XI, 3º;{FONTE_TESTE}")

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, tabela)
    lusitana, _ = contar_documento("a", "vómitos", com_variantes)
    brasileira, _ = contar_documento("b", "vômitos", com_variantes)

    # Assert
    assert lusitana.n_casados == 0
    assert brasileira.contagens["negative"] == 1
    assert "vómitos" not in com_variantes.sentimentos_por_palavra
    assert resumo.n_substituidas == 1
    assert resumo.n_lusitanas_fora == 1


def test_aplicar_variantes_keeps_the_brazilian_form_already_present(
    tmp_path: Path,
) -> None:
    """RN-12 A lusitana sai e a forma brasileira já presente não muda."""
    # Arrange
    lexico = montar_lexico([("distracção", "anger"), ("distracção", "negative"),
                            ("distração", "negative")])
    tabela = _tabela(
        tmp_path, f"distracção;distração;substituir;Base IV, 1º, b;{FONTE_TESTE}")

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, tabela)
    lusitana, _ = contar_documento("a", "distracção", com_variantes)
    brasileira, auditoria = contar_documento("b", "distração", com_variantes)

    # Assert
    assert lusitana.n_casados == 0
    assert brasileira.contagens["negative"] == 1
    assert brasileira.contagens["anger"] == 0
    assert auditoria[0].variante_de == ""
    assert resumo.n_ja_presentes == 1
    assert resumo.n_substituidas == 0
    assert resumo.n_lusitanas_fora == 1


def test_aplicar_variantes_does_not_merge_a_variant_already_present(
    tmp_path: Path,
) -> None:
    """RN-12 Em acrescentar, a variante que já existe fica como está."""
    # Arrange
    lexico = montar_lexico([("jóia", "joy"), ("joia", "trust")])
    tabela = _tabela(tmp_path, f"jóia;joia;acrescentar;Base IX, 3º;{FONTE_TESTE}")

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, tabela)

    # Assert
    assert com_variantes.sentimentos_por_palavra == {
        "jóia": ("joy",), "joia": ("trust",)}
    assert resumo.n_ja_presentes == 1
    assert resumo.n_acrescentadas == 0


def test_aplicar_variantes_counts_the_original_out_of_the_lexicon(
    tmp_path: Path,
) -> None:
    # Arrange
    lexico = montar_lexico([("medo", "fear")])
    tabela = _tabela(
        tmp_path, f"vôo;voo;acrescentar;Base IX, 8º;{FONTE_TESTE}",
        f"incómodo;incômodo;substituir;Base XI, 3º;{FONTE_TESTE}")

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, tabela)

    # Assert
    assert com_variantes.sentimentos_por_palavra == {"medo": ("fear",)}
    assert resumo.n_ausentes == 2
    assert resumo.n_linhas == 2


def test_aplicar_variantes_keeps_the_hash_and_totals_of_the_source(
    tmp_path: Path,
) -> None:
    """RN-12 O hash do léxico identifica a fonte, sem as variantes."""
    # Arrange
    lexico = montar_lexico([("vôo", "fear"), ("vôo", "fear"),
                            ("café da manhã", "joy")])
    tabela = _tabela(tmp_path, f"vôo;voo;acrescentar;Base IX, 8º;{FONTE_TESTE}")

    # Act
    com_variantes, _ = aplicar_variantes(lexico, tabela)

    # Assert
    assert com_variantes.sha256_normalizado == lexico.sha256_normalizado
    assert com_variantes.n_linhas == 3
    assert com_variantes.n_repetidas == 1
    assert com_variantes.n_multipalavra == 1


def test_contar_documento_marks_the_token_matched_by_a_variant(
    tmp_path: Path,
) -> None:
    """RN-12 A auditoria traz a entrada original do token casado por variante."""
    # Arrange
    lexico = montar_lexico([("feiúra", "disgust"), ("incómodo", "anger")])
    tabela = _tabela(
        tmp_path, f"feiúra;feiura;acrescentar;Base X, 4º;{FONTE_TESTE}",
        f"incómodo;incômodo;substituir;Base XI, 3º;{FONTE_TESTE}")
    com_variantes, _ = aplicar_variantes(lexico, tabela)

    # Act
    _, auditoria = contar_documento("d", "feiura feiúra incômodo medo",
                                    com_variantes)

    # Assert
    assert [linha.variante_de for linha in auditoria] == [
        "feiúra", "", "incómodo", ""]
    assert auditoria[0].sentimentos == ("disgust",)


def test_aplicar_variantes_to_the_r_reference_keeps_the_fixture_counts(
    lexico_minimo: emotions.LexicoNrc,
) -> None:
    """RN-12 RNF-03 O fixture do R não tem grafia da tabela: as contagens ficam."""
    # Arrange
    docs = _ler_fixture("docs.csv")
    sem, _ = contar_documentos(zip(docs["doc_id"], docs["texto"]), lexico_minimo)
    com_variantes, resumo = aplicar_variantes(lexico_minimo, ler_variantes())

    # Act
    com, _ = contar_documentos(zip(docs["doc_id"], docs["texto"]),
                               com_variantes)

    # Assert
    assert resumo.n_ausentes == 24
    assert [c.contagens for c in com] == [c.contagens for c in sem]


@pytest.mark.parametrize(
    ("conteudo", "trecho"),
    [
        ("original;variante;tratamento;regra;fonte\n", "linha 1"),
        (f"{CABECALHO_VARIANTES}\nvôo;voo;acrescentar;Base IX, 8º\n", "linha 2"),
        (f"{CABECALHO_VARIANTES}\nVôo;voo;acrescentar;Base IX, 8º;f\n",
         "linha 2"),
        (f"{CABECALHO_VARIANTES}\n"
         f"{unicodedata.normalize('NFD', 'vôo')};voo;acrescentar;Base;f\n",
         "linha 2"),
        (f"{CABECALHO_VARIANTES}\nvoo;voo;acrescentar;Base IX, 8º;f\n",
         "linha 2"),
        (f"{CABECALHO_VARIANTES}\nvôo;voo;trocar;Base IX, 8º;f\n", "linha 2"),
        (f"{CABECALHO_VARIANTES}\nvôo;voo;acrescentar;;f\n", "linha 2"),
        (f"{CABECALHO_VARIANTES}\nvôo;;acrescentar;Base IX, 8º;f\n",
         "linha 2"),
        (f"{CABECALHO_VARIANTES}\nvôo;voo;acrescentar;Base IX, 8º;f\n"
         "vôo;vou;acrescentar;Base IX, 8º;f\n", "linha 3"),
        (f"{CABECALHO_VARIANTES}\njóia;joia;acrescentar;Base IX, 3º;f\n"
         "jõia;joia;acrescentar;Base IX, 3º;f\n", "linha 3"),
    ],
    ids=["cabecalho", "quatro_campos", "maiuscula", "nfd", "variante_igual",
         "tratamento", "regra_vazia", "variante_vazia", "original_repetida",
         "variante_repetida"],
)
def test_ler_variantes_with_invalid_table_raises_emotions_error(
    tmp_path: Path, conteudo: str, trecho: str,
) -> None:
    """RN-12 A tabela inválida para com o número da linha."""
    # Arrange
    caminho = tmp_path / "variantes.csv"
    caminho.write_text(conteudo, encoding="utf-8")

    # Act / Assert
    with pytest.raises(EmotionsError, match=trecho):
        ler_variantes(caminho)


def test_ler_variantes_without_file_raises_emotions_error(tmp_path: Path) -> None:
    # Act / Assert
    with pytest.raises(EmotionsError, match="não encontrada"):
        ler_variantes(tmp_path / "nao_existe.csv")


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


def test_aplicar_variantes_on_the_real_lexicon_gives_the_documented_counts(
    r_com_syuzhet: None, tmp_path: Path,
) -> None:
    """RN-12 A tabela versionada aplicada ao léxico do syuzhet dá os números
    do README: 19 acrescentadas, 4 substituídas, 1 já presente, 0 ausentes,
    5 lusitanas fora e 5.246 palavras no casamento."""
    # Arrange
    lexico_csv = tmp_path / "lexico.csv"
    versao_txt = tmp_path / "versao.txt"
    processo = run_rscript(R_EXPORTA_LEXICO, lexico_csv, versao_txt)
    assert processo.returncode == 0, processo.stderr
    lexico = ler_lexico(lexico_csv)

    # Act
    com_variantes, resumo = aplicar_variantes(lexico, ler_variantes())

    # Assert
    assert (resumo.n_linhas, resumo.n_acrescentadas, resumo.n_substituidas,
            resumo.n_ja_presentes, resumo.n_ausentes,
            resumo.n_lusitanas_fora) == (24, 19, 4, 1, 0, 5)
    assert len(lexico.sentimentos_por_palavra) == 5228
    assert len(com_variantes.sentimentos_por_palavra) == 5246
    assert com_variantes.sha256_normalizado == lexico.sha256_normalizado
