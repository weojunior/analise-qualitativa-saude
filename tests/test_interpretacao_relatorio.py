# Requisitos: RF-05, RNF-02, RNF-06, RNF-08, RN-04
"""Testes da interpretação breve no relatório e no caderno, e do --nomes-classes."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

import report
from labiialex_pipeline import interpretacao_relatorio, manifesto
from labiialex_pipeline.interpretacao import AVISO_DA_INTERPRETACAO

PREPARACAO = "2026-12-24T10:00:00-03:00"
ANTES = "2026-12-24T09:00:00-03:00"
DEPOIS = "2026-12-24T10:05:00-03:00"
#: PNG de um byte basta: o relatório só embute o conteúdo.
PNG = b"x"
CLASSES = "uce_id;uci_id;classe_py\n" + "".join(
    f"u{i};D{i % 4};{1 if i < 12 else 2}\n" for i in range(20))
TERMOS = ("classe;forma;qui2;sinal;n_classe;n_total\n"
          "1;dor;19.1;+;8;9\n1;febre;12.0;+;7;8\n1;tosse;11.0;+;6;7\n"
          "2;escola;18.1;+;7;8\n2;aula;13.0;+;6;7\n2;livro;12.0;+;5;6\n")
ROTULOS = "classe;termos\n1;dor, febre, tosse\n2;escola, aula, livro\n"
BLOCO = "<div class='interpretacao'>"
LEGENDA = "<p class='legenda'>"
NOME = "Rotina & <b>dor</b>"
NOME_NA_PAGINA = "Rotina &amp; &lt;b&gt;dor&lt;/b&gt;"


def _gravar(pasta: Path, relativo: str, conteudo: str | bytes) -> Path:
    caminho = pasta / relativo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(conteudo, bytes):
        caminho.write_bytes(conteudo)
    else:
        caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def _manifesto(pasta: Path, etapa: str, data: str = DEPOIS) -> None:
    _gravar(pasta, manifesto.caminho_relativo_manifesto(etapa, None), json.dumps(
        {"etapa": etapa, "data": data, "avisos": [], "parametros": {}}))


def _gravar_chd(pasta: Path, data: str = DEPOIS) -> None:
    _gravar(pasta, "chd/comparison.json", json.dumps(
        {"n_uce": 20, "python": {"n_classes": 2, "class_sizes": {"1": 12, "2": 8}}}))
    _gravar(pasta, "chd/chd_classes.csv", CLASSES)
    _gravar(pasta, "chd/characteristic_terms.csv", TERMOS)
    _gravar(pasta, "chd/rotulos_classes.csv", ROTULOS)
    _gravar(pasta, "chd/divisoes.csv",
            "ordem;qui2;lado_a;lado_b;n_a;n_b\n1;40.0;1;2;12;8\n")
    _gravar(pasta, "chd/dendrogram.png", PNG)
    _manifesto(pasta, "chd", data)


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    """Pasta preparada, com a CHD desta preparação."""
    _gravar(tmp_path, "prepared.json", "{}")
    _manifesto(tmp_path, "prepare", PREPARACAO)
    _gravar_chd(tmp_path)
    return tmp_path


def _html(pasta: Path) -> str:
    return report.build_report(pasta).read_text(encoding="utf-8")


def _rodar(monkeypatch: pytest.MonkeyPatch, pasta: Path, nomes: Path) -> int:
    monkeypatch.setattr(sys, "argv", [
        "report.py", "--prepared", str(pasta), "--nomes-classes", str(nomes)])
    return report.main()


def _gravar_nomes(pasta: Path, **troca: object) -> Path:
    dados = {"divisao": interpretacao_relatorio.identificar_divisao(pasta),
             "nomes": {"1": NOME, "2": " "}, **troca}
    return _gravar(pasta, "nomes.json", json.dumps(dados))


# ------------------------------------------------------------- bloco e legenda


def test_report_puts_the_reading_right_below_the_title_of_the_section(
    pasta: Path,
) -> None:
    html = _html(pasta)

    titulo = f"<h2>{report.TITULO_CHD}</h2>"
    assert html.split(titulo)[1].lstrip().startswith(BLOCO)
    assert "2 classes" in html.split(BLOCO)[1].split("</div>")[0]


def test_report_puts_the_sentence_right_below_the_figure(pasta: Path) -> None:
    html = _html(pasta)

    assert re.search(r"<img [^>]*árvore de divisões[^>]*>" + LEGENDA, html)


def test_report_gives_the_notice_once_before_the_first_section(pasta: Path) -> None:
    html = _html(pasta)

    assert html.count(AVISO_DA_INTERPRETACAO) == 1
    assert html.index(AVISO_DA_INTERPRETACAO) < html.index("<h2>")


def test_report_does_not_read_a_step_of_another_preparation(pasta: Path) -> None:
    _manifesto(pasta, "chd", ANTES)

    html = _html(pasta)

    assert BLOCO not in html
    assert LEGENDA not in html
    assert AVISO_DA_INTERPRETACAO not in html


def test_report_without_the_figure_has_no_sentence_for_it(pasta: Path) -> None:
    (pasta / "chd/dendrogram.png").unlink()

    html = _html(pasta)

    assert BLOCO in html
    assert LEGENDA not in html


def test_report_escapes_the_words_of_the_study_in_the_reading(pasta: Path) -> None:
    _gravar(pasta, "chd/rotulos_classes.csv", ROTULOS.replace("dor", "<b>w"))

    bloco = _html(pasta).split(BLOCO)[1].split("</div>")[0]

    assert "&lt;b&gt;w" in bloco
    assert "<b>w" not in bloco


# ------------------------------------------------------------- --nomes-classes


def test_main_with_names_writes_them_beside_the_class_and_in_the_reading(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo = _rodar(monkeypatch, pasta, _gravar_nomes(pasta))

    html = (pasta / "report.html").read_text(encoding="utf-8")
    assert codigo == 0
    assert re.search(rf"<td>1</td>\s*<td>{re.escape(NOME_NA_PAGINA)}</td>\s*"
                     r"<td>dor, febre, tosse</td>", html)
    assert re.search(r"<td>2</td>\s*<td></td>\s*<td>escola, aula, livro</td>", html)
    assert NOME_NA_PAGINA in html.split(BLOCO)[1].split("</div>")[0]
    assert NOME not in html


def test_report_without_names_has_no_column_for_them(pasta: Path) -> None:
    assert report.COLUNA_DO_NOME not in _html(pasta)


@pytest.mark.parametrize("divisao", ["0" * 12, None])
def test_main_with_names_of_another_division_warns_and_leaves_them_out(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    divisao: str | None,
) -> None:
    codigo = _rodar(monkeypatch, pasta, _gravar_nomes(pasta, divisao=divisao))

    saida = capsys.readouterr().out
    html = (pasta / "report.html").read_text(encoding="utf-8")
    assert codigo == 0
    assert ">>> AVISO: os nomes das classes são de outra divisão" in saida
    assert "Rotina" not in saida
    assert "Rotina" not in html
    assert report.COLUNA_DO_NOME not in html


@pytest.mark.parametrize("conteudo", [
    None, "{", "[1]", "{}", '{"divisao": "a"}', '{"divisao": 1, "nomes": {}}',
    '{"divisao": "a", "nomes": {"1": 2}}', b"\xff\xfe",
])
def test_main_with_a_wrong_names_file_stops_and_keeps_the_report(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    conteudo: str | bytes | None,
) -> None:
    # Arrange
    antigo = _gravar(pasta, "report.html", "ANTIGO")
    nomes = pasta / "nomes.json"
    if conteudo is not None:
        _gravar(pasta, "nomes.json", conteudo)

    # Act
    codigo = _rodar(monkeypatch, pasta, nomes)

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ") and "--nomes-classes" in erro
    assert "Traceback" not in erro
    assert antigo.read_text(encoding="utf-8") == "ANTIGO"


def test_identificar_divisao_is_the_start_of_the_hash_of_the_classes(
    pasta: Path,
) -> None:
    inteiro = manifesto.sha256_arquivo(pasta / "chd/chd_classes.csv")

    assert interpretacao_relatorio.identificar_divisao(pasta) == inteiro[:12]


def test_ler_nomes_without_division_on_both_sides_leaves_them_out(
    pasta: Path,
) -> None:
    """Sem a CHD na pasta, "divisao" nula no arquivo não vale como igual."""
    nomes = _gravar_nomes(pasta, divisao=None)
    (pasta / "chd/chd_classes.csv").unlink()

    lidos, aviso = interpretacao_relatorio.ler_nomes_das_classes(nomes, pasta)

    assert lidos == {}
    assert aviso


def test_identificar_divisao_without_classes_is_none(tmp_path: Path) -> None:
    assert interpretacao_relatorio.identificar_divisao(tmp_path) is None


# --------------------------------------------------------------------- caderno


def test_escrever_no_caderno_lists_the_sentences_and_the_figure(pasta: Path) -> None:
    texto = interpretacao_relatorio.escrever_no_caderno(pasta, "chd", set())

    linhas = texto.splitlines()
    assert linhas[0] == interpretacao_relatorio.TITULO_DO_BLOCO
    assert all(linha.startswith("- ") for linha in linhas[1:])
    assert any(linha.startswith("- Figura chd/dendrogram.png: ") for linha in linhas)
    # o caderno não tem o amarelo do relatório: a cautela leva a palavra
    cautela = interpretacao_relatorio.interpretar(pasta, "chd").cautela
    assert cautela and linhas[-1] == f"- Cuidado: {cautela}"


def test_escrever_no_caderno_does_not_repeat_the_same_result(pasta: Path) -> None:
    vistas: set[tuple[str, str | None, str | None]] = set()
    primeira = interpretacao_relatorio.escrever_no_caderno(pasta, "chd", vistas)
    repetida = interpretacao_relatorio.escrever_no_caderno(pasta, "chd", vistas)
    _manifesto(pasta, "chd", "2026-12-24T10:09:00-03:00")
    refeita = interpretacao_relatorio.escrever_no_caderno(pasta, "chd", vistas)

    assert repetida == ""
    assert refeita == primeira != ""


def test_escrever_no_caderno_is_silent_on_an_old_or_missing_step(pasta: Path) -> None:
    _manifesto(pasta, "chd", ANTES)

    assert interpretacao_relatorio.escrever_no_caderno(pasta, "chd", set()) == ""
    assert interpretacao_relatorio.escrever_no_caderno(pasta, "lda", set()) == ""


def test_escrever_no_caderno_reads_the_preparation(pasta: Path) -> None:
    _gravar(pasta, "prepared_diagnostics.json", '{"n_uci": 4, "n_uce": 20}')

    texto = interpretacao_relatorio.escrever_no_caderno(pasta, "prepare", set())

    assert "4 documentos" in texto
