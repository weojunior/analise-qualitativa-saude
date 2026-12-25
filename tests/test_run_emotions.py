# Requisitos: RNF-06, RN-10, RN-12
"""Testes do run_emotions.py: emoções NRC por documento e por variável.

O R só exporta o léxico NRC do syuzhet, e a contagem é do Python (RN-12). Na
maior parte dos testes o R é trocado por uma função que grava um léxico
sintético de duas linhas e a versão do syuzhet. Os testes do D1 rodam o R de
verdade e são pulados sem o ``Rscript`` ou sem o pacote syuzhet (com
``AQS_EXIGIR_R=1`` a falta vira falha). Os corpora são sintéticos (RN-10).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import unicodedata
from collections.abc import Callable, Iterator
from pathlib import Path

import pandas as pd
import pytest
from matplotlib.figure import Figure

import run_emotions
from labiialex_pipeline import figuras
from labiialex_pipeline.tokenize import tokenize

#: Corpus sintético do repositório, o mesmo da pasta preparada dos testes.
CORPUS_SYNTH = Path(__file__).resolve().parents[1] / "corpus_synth"
#: Nome em português das 8 emoções, na ordem das colunas.
EMOCOES_PT = ["raiva", "antecipação", "nojo", "medo", "alegria", "tristeza",
              "surpresa", "confiança"]
#: As 8 emoções e a valência, em português, na ordem das colunas.
SENTIMENTOS_PT = [*EMOCOES_PT, "negativo", "positivo"]
#: Léxico sintético: uma palavra acentuada que só os documentos SIN têm, com
#: uma linha repetida e uma entrada multipalavra.
LEXICO_FALSO = (
    "palavra;sentimento\n"
    "náusea;disgust\n"
    "náusea;negative\n"
    "náusea;disgust\n"
    "dor de cabeça;sadness\n"
)
#: Versão do syuzhet gravada pelo R falso.
VERSAO_FALSA = "1.0.7"
#: Processo do R que falhou: código 127 do shell e nenhuma saída gravada.
R_AUSENTE = subprocess.CompletedProcess(
    ["Rscript"], 127, "", "Rscript não encontrado no PATH.")


def _r_falso(
    monkeypatch: pytest.MonkeyPatch, lexico: str = LEXICO_FALSO,
    codigo: int = 0,
) -> None:
    """Troca o R por um que grava o léxico e a versão do syuzhet.

    Args:
        monkeypatch: faz a troca e a desfaz no fim do teste.
        lexico: conteúdo do CSV do léxico exportado.
        codigo: código de saída do processo do R.
    """

    def falso(_script: Path, saida_lexico: Path, saida_versao: Path) -> object:
        Path(saida_lexico).write_text(lexico, encoding="utf-8")
        Path(saida_versao).write_text(VERSAO_FALSA + "\n", encoding="utf-8")
        return subprocess.CompletedProcess(["Rscript"], codigo, "ok", "")

    monkeypatch.setattr(run_emotions, "run_rscript", falso)


def _nauseas(doc_id: str) -> int:
    """Conta "náusea" no documento do corpus sintético pelo tokenizador."""
    texto = (CORPUS_SYNTH / f"{doc_id}.txt").read_text(encoding="utf-8")
    return tokenize(texto).count("náusea")


def _por_doc(preparada: Path) -> pd.DataFrame:
    """Lê o ``emotions_per_doc.csv`` da pasta preparada."""
    return pd.read_csv(preparada / "emotions" / "emotions_per_doc.csv", sep=";")


# ------------------------------------------------------ saídas por documento


def test_main_writes_the_emotions_in_portuguese_with_the_variables(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    frame = _por_doc(preparada)
    assert code == 0
    assert list(frame.columns) == [
        "doc_id", *SENTIMENTOS_PT, "n_tokens", "n_casados", "tema"]
    assert len(frame) == 12


def test_main_counts_each_occurrence_of_an_accented_word(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-12 "náusea" casa com acento e conta uma vez por ocorrência."""
    # Arrange
    _r_falso(monkeypatch)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    frame = _por_doc(preparada).set_index("doc_id")
    esperado = {doc_id: _nauseas(doc_id) for doc_id in frame.index}
    assert frame["nojo"].to_dict() == esperado
    assert frame["negativo"].to_dict() == esperado
    assert frame["n_casados"].to_dict() == esperado
    assert frame.loc["SIN01", "nojo"] > 0
    assert frame["tristeza"].sum() == 0


def test_main_writes_one_audit_line_per_token(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-12 A auditoria traz cada token, a posição e os sentimentos casados."""
    # Arrange
    _r_falso(monkeypatch)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    auditoria = pd.read_csv(
        preparada / "emotions" / "emotions_auditoria_tokens.csv", sep=";",
        dtype=str, keep_default_na=False)
    frame = _por_doc(preparada)
    assert list(auditoria.columns) == ["doc_id", "posicao", "token",
                                       "sentimentos", "variante_de"]
    assert set(auditoria["variante_de"]) == {""}
    assert len(auditoria) == frame["n_tokens"].sum()
    casados = auditoria[auditoria["sentimentos"] != ""]
    assert set(casados["token"]) == {"náusea"}
    assert set(casados["sentimentos"]) == {"nojo|negativo"}
    assert len(casados) == frame["n_casados"].sum()


def test_main_writes_the_json_with_the_lexicon_totals(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-12 O emotions.json traz a versão, o hash e os descartes do léxico."""
    # Arrange
    _r_falso(monkeypatch)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    dados = json.loads((preparada / "emotions" / "emotions.json").read_text(
        encoding="utf-8"))
    frame = _por_doc(preparada)
    lexico = dados["lexico"]
    assert lexico["versao_syuzhet"] == VERSAO_FALSA
    assert lexico["n_linhas"] == 4
    assert lexico["n_repetidas"] == 1
    assert lexico["n_multipalavra"] == 1
    assert lexico["n_palavras"] == 1
    assert len(lexico["sha256_normalizado"]) == 64
    assert dados["contagem"]["n_documentos"] == 12
    assert dados["contagem"]["n_tokens"] == frame["n_tokens"].sum()
    assert dados["contagem"]["n_casados"] == frame["n_casados"].sum()
    saida = capsys.readouterr().out
    assert "1 repetidas" in saida
    assert "1 multipalavra" in saida


def test_main_removes_the_legacy_docs_csv_with_the_corpus_text(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-10 O _docs.csv de versões anteriores, com o texto, sai da pasta."""
    # Arrange
    _r_falso(monkeypatch)
    pasta = preparada / "emotions"
    pasta.mkdir(exist_ok=True)
    (pasta / "_docs.csv").write_text("doc_id;texto\nX;texto antigo\n",
                                     encoding="utf-8")

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    assert code == 0
    assert not (pasta / "_docs.csv").exists()


# ----------------------------------------------------------------- médias


def test_main_writes_the_overall_mean_of_each_emotion(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    overall = pd.read_csv(preparada / "emotions" / "emotions_overall.csv",
                          sep=";", index_col=0)
    frame = _por_doc(preparada)
    assert list(overall.columns) == ["media_corpus"]
    assert set(overall.index) == set(EMOCOES_PT)
    assert overall.loc["nojo", "media_corpus"] == pytest.approx(
        frame["nojo"].mean())
    assert overall.loc["raiva", "media_corpus"] == 0.0
    assert (preparada / "emotions" / "emotions_overall.png").is_file()


def test_main_writes_the_mean_of_each_emotion_per_variable_value(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: "náusea" só aparece nos 4 documentos de sintomas
    _r_falso(monkeypatch)
    sintomas = [_nauseas(f"SIN0{i}") for i in range(1, 5)]

    # Act
    rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    by_tema = pd.read_csv(preparada / "emotions" / "emotions_by_tema.csv",
                          sep=";", index_col=0)
    assert list(by_tema.columns) == EMOCOES_PT
    assert by_tema.loc["sintomas", "nojo"] == pytest.approx(
        sum(sintomas) / len(sintomas))
    assert by_tema.loc["familia", "nojo"] == 0.0
    assert (preparada / "emotions" / "emotions_by_tema.png").is_file()


def test_main_with_unknown_variable_returns_2_and_lists_the_existing_ones(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 O nome errado no --variables para antes do R e de gravar."""
    # Arrange
    _r_falso(monkeypatch)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada),
                 "--variables", "tema,gruppo")

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "'gruppo'" in erro
    assert "'tema'" in erro
    assert not (preparada / "emotions").exists()


def test_main_with_variables_option_restricts_the_variables_of_the_means(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)
    prepared = _preparada_minima(tmp_path, "frase. ", {
        "sexo": ["f", "m", "f", "m"], "turno": ["d", "d", "n", "n"]})

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared),
                 "--variables", "sexo")

    # Assert
    assert code == 0
    assert _figuras_por_variavel(prepared) == ["emotions_by_sexo.png"]


# ------------------------------------------------------------ falha do R


def test_main_without_r_and_without_previous_output_returns_3(
    preparada: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Sem o R a etapa falha com código 3 e sem manifesto."""
    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    erro = capsys.readouterr().err
    assert code == 3
    assert erro.startswith("ERRO: Falha ao calcular emoções")
    assert "Traceback" not in erro
    assert not (preparada / "emotions" / "manifesto_emotions.json").exists()


def test_main_with_r_exit_code_not_zero_returns_3_even_with_the_lexicon(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: o R grava o léxico e sai com código 1
    _r_falso(monkeypatch, codigo=1)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    assert code == 3
    assert "código 1" in capsys.readouterr().err
    assert not (preparada / "emotions" / "emotions_per_doc.csv").exists()


def test_main_with_invalid_lexicon_returns_3_without_traceback(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    _r_falso(monkeypatch, lexico="word;sentiment\nnáusea;disgust\n")

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    erro = capsys.readouterr().err
    assert code == 3
    assert erro.startswith("ERRO: ")
    assert "cabeçalho" in erro


# ---------------------------------------- D3: saída do R de uma rodada anterior


def test_main_second_run_without_r_returns_3_and_does_not_reuse_the_old_csv(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: a 1ª rodada grava o léxico, e na 2ª o R falha sem gravar nada
    _r_falso(monkeypatch)
    assert rodar(run_emotions, "--prepared", str(preparada)) == 0
    capsys.readouterr()
    monkeypatch.setattr(run_emotions, "run_rscript", lambda *args: R_AUSENTE)

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    assert code == 3
    assert "Falha ao calcular emoções" in capsys.readouterr().err


def test_main_second_run_with_r_code_0_and_no_lexicon_returns_3(
    preparada: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-12 O léxico de uma rodada anterior é apagado antes de chamar o R."""
    # Arrange: a 1ª rodada grava o léxico, e na 2ª o R sai com 0 sem gravar
    _r_falso(monkeypatch)
    assert rodar(run_emotions, "--prepared", str(preparada)) == 0
    capsys.readouterr()
    monkeypatch.setattr(
        run_emotions, "run_rscript",
        lambda *args: subprocess.CompletedProcess(["Rscript"], 0, "", ""))

    # Act
    code = rodar(run_emotions, "--prepared", str(preparada))

    # Assert
    erro = capsys.readouterr().err
    assert code == 3
    assert erro.startswith("ERRO: Falha ao calcular emoções")
    assert "código 0" in erro


# ------------------------------------------ variantes do Acordo de 1990

#: Léxico sintético com uma grafia anterior ao Acordo e uma lusitana da tabela.
LEXICO_COM_VARIANTES = (
    "palavra;sentimento\n"
    "freqüente;negative\n"
    "vómitos;disgust\n"
    "vómitos;negative\n"
)


def test_main_counts_the_words_of_the_variants_table(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-12 A variante conta, a original continua e a lusitana sai."""
    # Arrange
    _r_falso(monkeypatch, lexico=LEXICO_COM_VARIANTES)
    prepared = _preparada_minima(
        tmp_path, "frequente e freqüente. vômitos e vómitos. ")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = _por_doc(prepared)
    auditoria = pd.read_csv(
        prepared / "emotions" / "emotions_auditoria_tokens.csv", sep=";",
        dtype=str, keep_default_na=False)
    casados = auditoria[auditoria["sentimentos"] != ""]
    assert code == 0
    assert (frame["negativo"] == 6 * 3).all()
    assert (frame["nojo"] == 6).all()
    assert set(zip(casados["token"], casados["variante_de"])) == {
        ("frequente", "freqüente"), ("freqüente", ""), ("vômitos", "vómitos")}


def test_main_writes_the_variants_block_in_the_json(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-12 O emotions.json traz a tabela de variantes, o hash e as contagens."""
    # Arrange
    _r_falso(monkeypatch, lexico=LEXICO_COM_VARIANTES)
    prepared = _preparada_minima(tmp_path, "frequente. ")

    # Act
    rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    dados = json.loads((prepared / "emotions" / "emotions.json").read_text(
        encoding="utf-8"))
    variantes = dados["variantes"]
    assert variantes["fonte"] == "labiialex_pipeline/variantes_acordo1990.csv"
    assert variantes["sha256"] == hashlib.sha256(
        run_emotions.TABELA_VARIANTES.read_bytes()).hexdigest()
    assert variantes["n_linhas"] == 24
    assert variantes["n_acrescentadas"] == 1
    assert variantes["n_substituidas"] == 1
    assert variantes["n_ja_presentes"] == 0
    assert variantes["n_ausentes"] == 22
    assert variantes["n_lusitanas_fora"] == 1
    assert variantes["n_palavras_casamento"] == 3
    assert dados["lexico"]["n_palavras"] == 2
    saida = capsys.readouterr().out
    assert "2 variantes aplicadas" in saida
    assert "1 grafias lusitanas fora" in saida


# ---------------------------------------------------- D1: palavras acentuadas


def _figuras_por_variavel(preparada: Path) -> list[str]:
    """Nomes das figuras por variável na pasta das emoções."""
    return sorted(p.name for p in (preparada / "emotions").glob(
        "emotions_by_*.png"))


def _preparada_minima(
    tmp_path: Path, frase: str, variaveis: dict[str, list[str]] | None = None,
    n_documentos: int = 4,
) -> Path:
    """Pasta preparada mínima: documentos com a frase repetida.

    Args:
        tmp_path: pasta do teste.
        frase: texto repetido em cada documento.
        variaveis: valor de cada variável por documento, ou None para um
            corpus sem ``metadata.csv``.
        n_documentos: quantos documentos o corpus tem.

    Returns:
        A pasta preparada.
    """
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for i in range(1, n_documentos + 1):
        (corpus / f"A{i}.txt").write_text(frase * 6, encoding="utf-8")
    if variaveis:
        linhas = [",".join(["file", *variaveis])]
        linhas += [",".join([f"A{i}.txt", *valores]) for i, valores
                   in enumerate(zip(*variaveis.values()), start=1)]
        (corpus / "metadata.csv").write_text("\n".join(linhas) + "\n",
                                             encoding="utf-8")
    prepared = tmp_path / "saida"
    prepared.mkdir()
    (prepared / "prepared.json").write_text(
        json.dumps({"corpus_dir": str(corpus)}), encoding="utf-8")
    return prepared


def test_main_counts_the_nrc_words_without_accents(
    r_com_syuzhet: None, tmp_path: Path, rodar: Callable[..., int],
) -> None:
    """Controle do D1: o R roda e conta palavra do NRC sem acento."""
    # Arrange
    prepared = _preparada_minima(tmp_path, "alegria e medo chegam. ")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = pd.read_csv(prepared / "emotions" / "emotions_per_doc.csv", sep=";")
    assert code == 0
    assert (frame["alegria"] > 0).all()
    assert (frame["medo"] > 0).all()


def test_main_counts_the_nrc_words_with_accents(
    r_com_syuzhet: None, tmp_path: Path, rodar: Callable[..., int],
) -> None:
    """RN-12 D1: com o R de verdade, esperança e confiança contam."""
    # Arrange: "esperança" e "confiança" estão no NRC pt (alegria e confiança)
    prepared = _preparada_minima(
        tmp_path, "esperança e confiança chegam. esperança de novo. ")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = pd.read_csv(prepared / "emotions" / "emotions_per_doc.csv", sep=";")
    assert code == 0
    assert (frame["alegria"] > 0).all()
    assert (frame["confiança"] > 0).all()


# ----------------------------------------------- F4-09: pasta preparada errada


def test_main_with_missing_prepared_folder_returns_2_and_creates_nothing(
    tmp_path: Path, rodar: Callable[..., int],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 A pasta inexistente dá ERRO, sem traceback e sem criar pasta."""
    # Act
    code = rodar(run_emotions, "--prepared", str(tmp_path / "nada"))

    # Assert
    erro = capsys.readouterr().err
    assert code == 2
    assert erro.startswith("ERRO: ")
    assert "run_prepare.py" in erro
    assert not (tmp_path / "nada").exists()


# --------------------------- F4-01 e F4-03: variável com nome de chave da etapa


def test_main_with_a_variable_named_texto_counts_the_document_text(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-12 A contagem é do texto do documento, não da variável ``texto``."""
    # Arrange
    _r_falso(monkeypatch)
    prepared = _preparada_minima(
        tmp_path, "náusea forte. ", {"texto": ["n1", "n2", "n1", "n2"]})

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    frame = _por_doc(prepared)
    assert code == 0
    assert (frame["n_tokens"] == 12).all()
    assert (frame["nojo"] == 6).all()
    assert list(frame["texto"]) == ["n1", "n2", "n1", "n2"]
    assert _figuras_por_variavel(prepared) == ["emotions_by_texto.png"]


@pytest.mark.parametrize(
    "nome", ["doc_id", *SENTIMENTOS_PT, "n_tokens", "n_casados"])
def test_main_with_a_variable_named_like_a_column_returns_2_before_writing(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], nome: str,
) -> None:
    """RNF-08 A colisão para com ERRO, sem gravar e sem citar valor."""
    # Arrange
    _r_falso(monkeypatch)
    prepared = _preparada_minima(
        tmp_path, "frase. ", {nome: ["valor1", "valor2", "valor1", "valor2"]})

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    captura = capsys.readouterr()
    assert code == 2
    assert captura.err.startswith("ERRO: ")
    assert f"'{nome}'" in captura.err
    assert "valor1" not in captura.err + captura.out
    assert not (prepared / "emotions").exists()


def test_main_variable_name_becomes_a_safe_file_name(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Só barra e dois-pontos viram sublinhado, e o nome repetido ganha sufixo."""
    # Arrange
    _r_falso(monkeypatch)
    valores = ["a", "b", "a", "b"]
    prepared = _preparada_minima(
        tmp_path, "frase. ", {"sexo/idade": valores, "sexo_idade": valores,
                              "Sexo:idade": valores, "faixa etária": valores,
                              "a\\b": valores,
                              unicodedata.normalize("NFD", "região"): valores})

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    assert code == 0
    assert _figuras_por_variavel(prepared) == sorted([
        "emotions_by_a_b.png", "emotions_by_faixa etária.png",
        "emotions_by_região.png", "emotions_by_sexo_idade.png",
        "emotions_by_sexo_idade_2.png", "emotions_by_Sexo_idade_3.png"])


# ----------------------- R1 (revisão B8-1d): figura que esta rodada não gravou


def test_main_removes_the_files_of_a_variable_that_left_the_study(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 Sai a sobra da rodada anterior, com aviso, e só esse nome."""
    # Arrange: duas variáveis, e depois só a primeira no metadata.csv
    _r_falso(monkeypatch)
    prepared = _preparada_minima(
        tmp_path, "frase. ", {"região": ["n", "s", "n", "s"],
                              "função": ["a", "b", "a", "b"]})
    assert rodar(run_emotions, "--prepared", str(prepared)) == 0
    pasta = prepared / "emotions"
    (pasta / "emotions_by_regi_o.png").write_bytes(b"x")
    (pasta / "notas_emotions_by_x.csv").write_text("x", encoding="utf-8")
    corpus = Path(json.loads((prepared / "prepared.json").read_text(
        encoding="utf-8"))["corpus_dir"])
    (corpus / "metadata.csv").write_text(
        "file,região\n" + "".join(
            f"A{i}.txt,{v}\n" for i, v in enumerate("nssn", start=1)),
        encoding="utf-8")
    capsys.readouterr()

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    avisos = [linha.removeprefix(">>> AVISO: ")
              for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO") and "emotions_by_" in linha]
    manifesto_ = json.loads((pasta / "manifesto_emotions.json").read_text(
        encoding="utf-8"))
    assert code == 0
    assert _figuras_por_variavel(prepared) == ["emotions_by_região.png"]
    assert sorted(p.name for p in pasta.glob("emotions_by_*.csv")) == [
        "emotions_by_região.csv"]
    assert (pasta / "notas_emotions_by_x.csv").exists()
    assert len(avisos) == 1 and avisos[0].endswith("apagados: 3.")
    assert avisos[0] in manifesto_["avisos"]


def test_main_that_fails_keeps_the_files_of_the_previous_run(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _r_falso(monkeypatch)
    prepared = _preparada_minima(
        tmp_path, "frase. ", {"sexo": ["f", "m", "f", "m"]})
    rodar(run_emotions, "--prepared", str(prepared))

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared),
                 "--variables", "inexistente")

    # Assert
    assert code == 2
    assert _figuras_por_variavel(prepared) == ["emotions_by_sexo.png"]


# --------------------------------------------- F4-04: figura com muitos valores


@pytest.fixture
def fechar_figuras() -> Iterator[None]:
    """Fecha no fim as figuras que o teste deixou abertas."""
    fechar = figuras.plt.close
    yield
    fechar("all")


def _figuras_da_etapa(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch, n: int,
) -> list[Figure]:
    """Roda a etapa com ``n`` documentos e devolve as figuras, ainda abertas."""
    _r_falso(monkeypatch)
    prepared = _preparada_minima(tmp_path, "frase. ", n_documentos=n)
    guardadas: list[Figure] = []
    monkeypatch.setattr(figuras.plt, "close", guardadas.append)
    assert rodar(run_emotions, "--prepared", str(prepared)) == 0
    return guardadas


@pytest.mark.parametrize("n", [2, 12, 30])
def test_main_draws_one_row_per_value_with_the_documents_of_each(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    fechar_figuras: None, n: int,
) -> None:
    """RN-12 Cada valor tem a sua linha, com o n, e a figura cabe na página."""
    # Act
    figura = _figuras_da_etapa(tmp_path, rodar, monkeypatch, n)[-1]

    # Assert
    linhas = [t.get_text() for t in figura.axes[0].get_yticklabels()]
    assert len(linhas) == n
    assert all(linha.endswith("(n = 1)") for linha in linhas)
    assert figura.get_size_inches()[1] <= figuras.ALTURA_MAXIMA


def test_main_with_40_values_draws_30_and_says_so(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    fechar_figuras: None,
) -> None:
    """RN-12 Acima de 30 valores a figura corta e diz o corte, e o CSV não."""
    # Act
    figura = _figuras_da_etapa(tmp_path, rodar, monkeypatch, 40)[-1]

    # Assert
    tabela = pd.read_csv(next(tmp_path.rglob("emotions_by_source.csv")), sep=";")
    assert len(figura.axes[0].get_yticklabels()) == 30
    assert "30 de 40 grupos, os maiores" in figura.get_supxlabel().replace("\n", " ")
    assert len(tabela) == 40


def test_main_overall_figure_goes_from_the_highest_to_the_lowest_mean(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
    fechar_figuras: None,
) -> None:
    """RN-12 A figura geral ordena as médias e diz o número de documentos."""
    # Act
    figura = _figuras_da_etapa(tmp_path, rodar, monkeypatch, 3)[0]

    # Assert
    larguras = [barra.get_width() for barra in figura.axes[0].patches]
    assert larguras == sorted(larguras, reverse=True)
    assert "n = 3 documentos" in figura.get_supxlabel().replace("\n", " ")


def test_main_keeps_the_new_figure_over_an_old_name_in_another_case(
    tmp_path: Path, rodar: Callable[..., int], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-12 No disco que não separa caixa, o nome antigo é o arquivo novo."""
    # Arrange
    _r_falso(monkeypatch)
    prepared = _preparada_minima(
        tmp_path, "frase. ", {"Região": ["n", "s", "n", "s"]})
    pasta = prepared / "emotions"
    pasta.mkdir()
    for extensao in ("csv", "png"):
        (pasta / f"emotions_by_REGIÃO.{extensao}").write_bytes(b"velha")

    # Act
    code = rodar(run_emotions, "--prepared", str(prepared))

    # Assert
    assert code == 0
    for extensao in ("csv", "png"):
        nova = pasta / f"emotions_by_Região.{extensao}"
        assert nova.exists() and nova.read_bytes() != b"velha"
    assert len(list(pasta.glob("emotions_by_*"))) == 2
