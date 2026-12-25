# Requisitos: RNF-02, RNF-06, RNF-08, RN-04, RN-05, RN-09, RN-12, RN-20, RN-26
"""Testes do report.py: rodada atual, cortes por grupo, escape e entradas."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

import report
from labiialex_pipeline import manifesto

PREPARACAO = "2026-12-24T10:00:00-03:00"
ANTES = "2026-12-24T09:00:00-03:00"
DEPOIS = "2026-12-24T10:05:00-03:00"
FORA = "Fora deste relatório"
#: PNG de um byte basta: o relatório só embute o conteúdo.
PNG = b"x"
#: Cabeçalho do uce_meta.csv, com o lugar das variáveis.
META = "uce_id;uci_id;{};n_tokens;n_active\n"


def _gravar(pasta: Path, relativo: str, conteudo: str | bytes = "") -> Path:
    caminho = pasta / relativo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(conteudo, bytes):
        caminho.write_bytes(conteudo)
    else:
        caminho.write_text(conteudo, encoding="utf-8")
    return caminho


def _manifesto(
    pasta: Path, etapa: str, data: str = DEPOIS, variante: str | None = None,
    avisos: tuple[str, ...] = (), **parametros: object,
) -> None:
    _gravar(pasta, manifesto.caminho_relativo_manifesto(etapa, variante), json.dumps(
        {"etapa": etapa, "data": data, "avisos": list(avisos),
         "parametros": parametros}))


@pytest.fixture
def pasta(tmp_path: Path) -> Path:
    """Pasta preparada, sem etapa nenhuma."""
    _gravar(tmp_path, "prepared.json", "{}")
    _manifesto(tmp_path, "prepare", PREPARACAO)
    return tmp_path


def _html(pasta: Path) -> str:
    return report.build_report(pasta).read_text(encoding="utf-8")


def _gravar_chd(pasta: Path, termos: str = "1;dor;9.1;+;5;6\n") -> None:
    _gravar(pasta, "chd/comparison.json",
            json.dumps({"python": {"n_classes": 4, "class_sizes": {"1": 3}}}))
    _gravar(pasta, "chd/characteristic_terms.csv",
            "classe;forma;qui2;sinal;n_classe;n_total\n" + termos)
    _gravar(pasta, "chd/dendrogram.png", PNG)


# ------------------------------------------------- F5-01: etapa de outra rodada


def _etapas_antigas(pasta: Path) -> None:
    """Grava uma etapa de cada seção do relatório, com a marca ANTIGO."""
    _gravar_chd(pasta, "1;ANTIGO;9.1;+;5;6\n")
    _gravar(pasta, "afc_spec/afc_inertia.csv", "eixo;v\nANTIGO;1\n")
    _gravar(pasta, "afc_spec/specificities_ANTIGO.csv", "form;part\nANTIGO;x\n")
    _gravar(pasta, "simi/simi_nodes.csv", "forma;frequencia;comunidade\nANTIGO;1;0\n")
    _gravar(pasta, "lda/lda_topics_py.csv", "topico;rank;forma;peso\n1;1;ANTIGO;2\n")
    _gravar(pasta, "labbe/labbe_heatmap.png", b"ANTIGO")
    _gravar(pasta, "emotions/emotions.json", "{}")
    _gravar(pasta, "extras/bigramas.csv", "ngrama;frequencia\nANTIGO;1\n")
    _gravar(pasta, "extras/yake_keyphrases.csv", "expressao;score\nANTIGO;1\n")
    _gravar(pasta, "kwic/kwic_dor_lemma.csv", "uci_id;palavra\nANTIGO;dor\n")
    for etapa in ("chd", "afc_spec", "simi", "lda", "labbe", "emotions"):
        _manifesto(pasta, etapa, ANTES)
    for variante in ("ngrams_n2", "yake_n3"):
        _manifesto(pasta, "extras", ANTES, variante)
    _manifesto(pasta, "kwic", ANTES, "dor_lemma")


def test_report_leaves_out_every_step_of_another_preparation(pasta: Path) -> None:
    # Arrange
    _etapas_antigas(pasta)

    # Act
    html = _html(pasta)

    # Assert: nada do estudo antigo, e uma frase no lugar de cada etapa
    assert "ANTIGO" not in html
    assert "<img" not in html
    assert html.count(FORA) == 9
    assert "Rode de novo o run_chd.py" in html
    assert "<h3>dor</h3>" in html


def test_report_shows_the_steps_of_the_current_preparation(pasta: Path) -> None:
    # Arrange
    _gravar_chd(pasta)
    _manifesto(pasta, "chd")

    # Act
    html = _html(pasta)

    # Assert
    assert FORA not in html
    assert "<td>dor</td>" in html


def test_report_kwic_is_checked_by_query(pasta: Path) -> None:
    # Arrange
    for termo, data in (("dor", ANTES), ("escola", DEPOIS)):
        _gravar(pasta, f"kwic/kwic_{termo}_lemma.csv",
                f"uci_id;palavra\nD1;fala_{termo}\n")
        _manifesto(pasta, "kwic", data, f"{termo}_lemma")

    # Act
    html = _html(pasta)

    # Assert
    assert "fala_escola" in html
    assert "fala_dor" not in html


def test_report_leaves_out_the_step_without_manifest(pasta: Path) -> None:
    _gravar_chd(pasta)
    html = _html(pasta)
    assert "<td>dor</td>" not in html
    assert "A etapa falhou ou foi interrompida" in html


@pytest.mark.parametrize("conteudo", [None, '{"data": "2026-'])
def test_report_without_preparation_manifest_says_there_was_no_check(
    tmp_path: Path, conteudo: str | None,
) -> None:
    """R2-03 O manifesto cortado existe, e a pasta não é de versão antiga."""
    # Arrange
    _gravar(tmp_path, "prepared.json", "{}")
    _gravar_chd(tmp_path)
    if conteudo is not None:
        _gravar(tmp_path, "manifesto_prepare.json", conteudo)

    # Act
    html = _html(tmp_path)

    # Assert
    assert html.count(report.SEM_CONFERENCIA_MSG) == 1
    assert "não tem um manifesto da preparação legível" in html
    assert "<td>dor</td>" in html
    assert FORA not in html


def test_report_leaves_out_the_leftover_file_of_a_current_step(pasta: Path) -> None:
    """As emoções rodaram agora, e o gráfico é de variável que saiu do estudo."""
    # Arrange
    _gravar(pasta, "emotions/emotions.json", "{}")
    _manifesto(pasta, "emotions")
    _gravar(pasta, "uce_meta.csv", META.format("turno"))
    antigo = _gravar(pasta, "emotions/emotions_by_tema.png", b"antigo")
    novo = _gravar(pasta, "emotions/emotions_by_turno.png", b"novo")

    # Act
    html = _html(pasta)

    # Assert
    assert html.count("<img") == 1
    assert "1 arquivo de antes da preparação atual ficou de fora" in html
    assert novo.exists() and antigo.exists()


def _gravar_afc_da_variavel(pasta: Path, nome: str, marca: str) -> None:
    _gravar(pasta, f"afc_spec/specificities_{nome}.csv",
            f"form;part\nesp_{marca};x\n")
    _gravar(pasta, f"afc_spec/specificities_{nome}_r.csv", "form;part\nDO_R;x\n")
    _gravar(pasta, f"afc_spec/afc_var_{nome}_inertia.csv", f"eixo;v\n1;afc_{marca}\n")


def test_report_in_a_copied_folder_leaves_out_the_variables_of_the_old_study(
    pasta: Path,
) -> None:
    """R1-02 A cópia deixa todos os arquivos com a mesma data."""
    # Arrange
    _gravar(pasta, "uce_meta.csv", META.format("turno"))
    for variavel in ("turno", "hospital"):
        _gravar_afc_da_variavel(pasta, variavel, variavel)
        _gravar(pasta, f"emotions/emotions_by_{variavel}.png", variavel.encode())
    _gravar(pasta, "afc_spec/afc_spec_comparison.json", json.dumps(
        {"afc_por_variavel": {"turno": {}, "hospital": {}}}))
    for etapa in ("chd", "afc_spec", "emotions"):
        _manifesto(pasta, etapa)

    # Act
    html = _html(pasta)

    # Assert
    assert "Especificidades: turno" in html and "afc_turno" in html
    assert "hospital" not in html and "DO_R" not in html
    assert html.count("<img") == 1
    assert "3 arquivos de antes da preparação atual ficaram de fora (afc_spec/)" in html
    assert "1 arquivo de antes da preparação atual ficou de fora (emotions/)" in html


def test_report_leaves_out_the_old_file_of_a_variable_still_in_the_study(
    pasta: Path,
) -> None:
    """R2-01 AFC e emoções refeitas só com --variables papel.

    O hospital A virou hospital Z no metadata.csv, e o arquivo antigo dele
    ainda está na pasta.
    """
    # Arrange
    _gravar(pasta, "uce_meta.csv", META.format("hospital;papel")
            + "u1;d1;hospital Z;mãe;1;1\n")
    _gravar_afc_da_variavel(pasta, "papel", "papel")
    antigos = [
        _gravar(pasta, "afc_spec/specificities_hospital.csv",
                "form;part;score\ndor;hospital A;2.5\n"),
        _gravar(pasta, "emotions/emotions_by_hospital.png", b"antigo")]
    _gravar(pasta, "emotions/emotions_by_papel.png", b"novo")
    for antigo in antigos:
        os.utime(antigo, (0, 0))
    for etapa in ("chd", "afc_spec", "emotions"):
        _manifesto(pasta, etapa)

    # Act
    html = _html(pasta)

    # Assert
    assert "Especificidades: papel" in html
    assert "hospital" not in html
    assert html.count("<img") == 1
    assert "1 arquivo de antes da preparação atual ficou de fora (afc_spec/)" in html
    assert "1 arquivo de antes da preparação atual ficou de fora (emotions/)" in html


def test_report_shows_the_analysis_that_compares_the_documents(pasta: Path) -> None:
    """R2-02 O uci_id não é variável do estudo, e a AFC aceita --variables uci_id."""
    # Arrange
    _gravar(pasta, "uce_meta.csv", META.format("tema"))
    _gravar_afc_da_variavel(pasta, "uci_id", "uci_id")
    _gravar(pasta, "emotions/emotions_by_uci_id.png", PNG)
    _gravar(pasta, "afc_spec/afc_spec_comparison.json", json.dumps(
        {"afc_por_variavel": {"uci_id": {}}}))
    for etapa in ("chd", "afc_spec", "emotions"):
        _manifesto(pasta, etapa)

    # Act
    html = _html(pasta)

    # Assert
    assert "Especificidades: uci_id" in html and "esp_uci_id" in html
    assert "AFC por variável: uci_id" in html
    assert html.count("<img") == 1
    assert "de antes da preparação" not in html


def test_report_leaves_out_the_dendrogram_of_the_previous_corpus(
    pasta: Path,
) -> None:
    """R2-01 Com --n-classes 1, a CHD não grava dendrograma."""
    # Arrange
    _gravar_chd(pasta)
    _manifesto(pasta, "chd")
    for nome in ("dendrogram.png", "rotulos_classes.csv"):
        os.utime(_gravar(pasta, f"chd/{nome}", "classe;rotulo\n1;antigo\n"), (0, 0))

    # Act
    html = _html(pasta)

    # Assert
    assert "Palavras características" in html
    assert "Dendrograma" not in html and "antigo" not in html
    assert "2 arquivos de antes da preparação atual ficaram de fora (chd/)" in html


@pytest.mark.parametrize(("antigas", "figuras"), [
    (("labbe_clusters.png",), 1),
    (("labbe_heatmap.png", "labbe_clusters.png"), 0),
])
def test_report_leaves_out_the_labbe_figures_older_than_the_preparation(
    pasta: Path, antigas: tuple[str, ...], figuras: int,
) -> None:
    """Os grupos podem ter o mesmo nome nos dois estudos."""
    # Arrange
    _gravar_labbe(pasta)
    _manifesto(pasta, "labbe", by="papel")
    for nome in antigas:
        os.utime(pasta / "labbe" / nome, (0, 0))

    # Act
    html = _html(pasta)

    # Assert
    assert html.count("<img") == figuras
    assert ("foi pulada" in html) is (figuras == 0)


def test_report_reads_the_file_names_that_the_afc_registered(pasta: Path) -> None:
    """G1 Cada variável com a sua tabela, e o título com o nome dela."""
    # Arrange
    nomes = {"tipo/local": "tipo_local", "tema": "tema_2"}
    variaveis = ("Tema", "tema", "tipo/local")
    _gravar(pasta, "uce_meta.csv", META.format(";".join(variaveis)))
    for variavel in variaveis:
        _gravar_afc_da_variavel(
            pasta, nomes.get(variavel, variavel), variavel.replace("/", "-"))
    _gravar(pasta, "afc_spec/afc_spec_comparison.json", json.dumps({
        "afc_por_variavel": {v: {} for v in variaveis}, "nomes_de_arquivo": nomes}))
    _manifesto(pasta, "chd")
    _manifesto(pasta, "afc_spec")

    # Act
    html = _html(pasta)

    # Assert
    for variavel in variaveis:
        marca = variavel.replace("/", "-")
        for titulo, prefixo in (
                ("Especificidades", "esp"), ("AFC por variável", "afc")):
            depois = html.split(f"<h3>{titulo}: {variavel}</h3>", 1)[1]
            assert f"<td>{prefixo}_{marca}</td>" in depois.split("<h3>", 1)[0]
    assert "ficaram de fora" not in html


def test_report_leaves_out_the_word_network_older_than_the_preparation(
    pasta: Path,
) -> None:
    """A rede da palavra não tem manifesto nem variável: vale a data."""
    # Arrange
    _gravar(pasta, "simi/simi_nodes.csv", "forma;frequencia;comunidade\ndor;1;0\n")
    _manifesto(pasta, "simi")
    antiga = _gravar(pasta, "simi/simi_palavra_dor.json", '{"forma": "dor"}')
    os.utime(antiga, (0, 0))

    # Act and assert
    assert "Rede da palavra" not in _html(pasta)


def test_report_with_skipped_class_afc_does_not_show_the_old_plane(
    pasta: Path,
) -> None:
    # Arrange
    _manifesto(pasta, "chd")
    _gravar(pasta, "afc_spec/afc_spec_comparison.json", json.dumps(
        {"afc": {"pulada": True, "motivo": "menos de 2 classes"}}))
    _gravar(pasta, "afc_spec/afc_inertia.csv", "eixo;v\n1;INERCIA\n")
    _gravar(pasta, "afc_spec/afc_plane.png", PNG)
    _gravar(pasta, "afc_spec/afc_coords_classes.csv", ";eixo1\nclasse1;0.1\n")
    _manifesto(pasta, "afc_spec")

    # Act
    html = _html(pasta)

    # Assert
    assert "AFC não calculada: menos de 2 classes." in html
    assert "INERCIA" not in html and "<img" not in html and "classe1" not in html


def test_main_warns_on_the_console_about_each_step_left_out(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    _etapas_antigas(pasta)
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(pasta)])

    # Act
    codigo = report.main()

    # Assert
    linhas = [linha for linha in capsys.readouterr().out.splitlines()
              if linha.startswith(">>> AVISO")]
    assert codigo == 0
    assert len(linhas) == 9
    assert "run_chd.py" in linhas[0]


# ------------------------------------------------------- F5-04: etapa que falhou


def _rodada(pasta: Path, data: str = DEPOIS, **resultados: bool) -> None:
    _gravar(pasta, "manifesto.json", json.dumps({
        "etapa": "run_all", "data": data,
        "etapas": [{"etapa": etapa, "ok": ok, "manifesto": None}
                   for etapa, ok in resultados.items()]}))


def test_report_lists_on_top_the_steps_that_failed(pasta: Path) -> None:
    # Arrange
    _rodada(pasta, preparacao=True, emocoes=False, lda=False, relatorio=False)

    # Act
    html = _html(pasta)

    # Assert
    topo = html.split("<h2>", 1)[0]
    assert "Etapas que não terminaram nesta rodada: emocoes, lda." in topo


def test_report_does_not_list_a_failed_step_that_was_run_again(pasta: Path) -> None:
    # Arrange: as emoções falharam no run_all e depois rodaram sozinhas
    _rodada(pasta, emocoes=False)
    _gravar(pasta, "emotions/emotions.json", "{}")
    _manifesto(pasta, "emotions")

    # Act and assert
    assert "não terminaram" not in _html(pasta)


@pytest.mark.parametrize("resultado", [True, False])
def test_report_ignores_the_round_manifest_of_another_preparation(
    pasta: Path, resultado: bool,
) -> None:
    _rodada(pasta, ANTES if not resultado else DEPOIS, emocoes=resultado)
    assert "não terminaram" not in _html(pasta)


def test_report_lists_the_steps_that_an_interrupted_round_did_not_run(
    pasta: Path,
) -> None:
    """R1-08 Ctrl+C na LDA: as seguintes nem começaram, e o Labbé rodou depois."""
    # Arrange
    _gravar(pasta, "manifesto.json", json.dumps({
        "data": DEPOIS, "parametros": {"kwic": "dor, febre"},
        "etapas": [{"etapa": e, "ok": e != "lda"} for e in (
            "preparacao", "chd", "afc_especificidades", "similitude", "lda")]}))
    _gravar(pasta, "labbe/labbe_distance.csv", ";a;b\n")
    _manifesto(pasta, "labbe")

    # Act
    topo = _html(pasta).split("<h2>", 1)[0]

    # Assert
    assert "Etapas que não terminaram nesta rodada: lda." in topo
    assert ("estas etapas não rodaram: emocoes, extras_wordcloud, extras_ngrams, "
            "extras_ngrams3, extras_heatmap, extras_yake, kwic_dor, kwic_febre."
            ) in topo


def test_report_of_a_finished_round_lists_no_missing_step(pasta: Path) -> None:
    """A rodada de versão anterior tinha menos passos, e chegou ao fim."""
    _rodada(pasta, preparacao=True, chd=True, relatorio=True)
    assert "não rodaram" not in _html(pasta)


@pytest.mark.parametrize("etapas", [3, ["a"], None, {"etapa": "lda"}])
def test_report_accepts_only_a_list_of_steps_in_the_round_manifest(
    pasta: Path, etapas: object,
) -> None:
    """R1-06 O manifesto mexido à mão não para o relatório."""
    _gravar(pasta, "manifesto.json", json.dumps({"data": DEPOIS, "etapas": etapas}))
    assert "não terminaram" not in _html(pasta)


@pytest.mark.parametrize("nome", ["manifesto_prepare.json", "manifesto.json"])
def test_report_with_an_unreadable_manifest_is_still_written(
    pasta: Path, nome: str,
) -> None:
    _gravar(pasta, nome, '{"data": 3')
    assert "Relatório de análise textual" in _html(pasta)


@pytest.mark.parametrize("etapa", ["emotions", "extras"])
def test_report_has_no_title_for_a_step_without_files(pasta: Path, etapa: str) -> None:
    """R1-10 Sem o R, a pasta das emoções fica vazia."""
    (pasta / etapa).mkdir()
    assert "<h2>" not in _html(pasta)


# ------------------------------------------------------- F5-02: cortes por grupo


def test_report_shows_every_class_when_it_cuts_the_terms(pasta: Path) -> None:
    # Arrange: 4 classes de 40 formas, as 30 primeiras de sinal +
    termos = "".join(
        f"{classe};c{classe}f{n:02d};9.1;{'+' if n < 30 else '-'};5;6\n"
        for classe in range(1, 5) for n in range(40))
    _gravar_chd(pasta, termos)
    _manifesto(pasta, "chd")

    # Act
    html = _html(pasta)

    # Assert
    formas = re.findall(r"<td>(c\df\d\d)</td>", html)
    assert formas == [f"c{c}f{n:02d}" for c in range(1, 5) for n in range(15)]
    assert ("Mostrando as 15 primeiras de cada classe, de 160 linhas. Tabela "
            "completa em <code>chd/characteristic_terms.csv</code>.") in html


def test_report_cuts_positive_terms_first_inside_each_class(pasta: Path) -> None:
    # Arrange: na classe 2 só há formas de sinal -
    termos = ("1;a;9;-;0;6\n1;b;8;+;5;6\n2;c;9;-;0;6\n")
    _gravar_chd(pasta, termos)
    _manifesto(pasta, "chd")

    # Act
    html = _html(pasta)

    # Assert
    assert re.findall(r"<td>([abc])</td>", html) == ["b", "a", "c"]
    assert "Mostrando" not in html


def test_report_shows_every_modality_and_class_in_the_other_tables(
    pasta: Path,
) -> None:
    # Arrange
    _gravar(pasta, "afc_spec/specificities_tema.csv", "form;part;score\n" + "".join(
        f"{g}{n:02d};{g};1.5\n" for g in ("x", "y", "z") for n in range(30)))
    _manifesto(pasta, "chd")
    _manifesto(pasta, "afc_spec")
    _gravar_chd(pasta)
    _gravar(pasta, "chd/typical_segments.csv", "classe;rank;texto\n" + "".join(
        f"{c};{n};seg{c}_{n}\n" for c in (1, 2) for n in range(12)))

    # Act
    html = _html(pasta)

    # Assert
    assert [len(re.findall(rf"<td>{g}\d\d</td>", html)) for g in "xyz"] == [10] * 3
    assert ("Mostrando as 10 primeiras de cada modalidade, de 90 linhas. Tabela "
            "completa em <code>afc_spec/specificities_tema.csv</code>.") in html
    assert [len(re.findall(rf"<td>seg{c}_", html)) for c in (1, 2)] == [10, 10]
    assert "Mostrando as 10 primeiras de cada classe, de 24 linhas." in html


def test_report_says_when_it_cuts_a_table_without_groups(pasta: Path) -> None:
    """RN-10 não muda: o corte dos n-gramas também aparece."""
    # Arrange
    for nome, variante in (("bigramas", "ngrams_n2"), ("trigramas", "ngrams_n3")):
        _gravar(pasta, f"extras/{nome}.csv", "ngrama;frequencia\n" + "".join(
            f"{nome}{n:04d};1\n" for n in range(1200)))
        _manifesto(pasta, "extras", DEPOIS, variante)

    # Act
    html = _html(pasta)

    # Assert
    for nome in ("bigramas", "trigramas"):
        assert f"<h3>{nome.capitalize()}</h3>" in html
        assert len(re.findall(rf"<td>{nome}\d+</td>", html)) == 15
        assert (f"Mostrando as 15 primeiras linhas, de 1.200. Tabela completa em "
                f"<code>extras/{nome}.csv</code>.") in html


# ------------------------------------------------------ F3-01: "nan" e "null"


def test_report_reads_the_forms_nan_and_null_as_text(pasta: Path) -> None:
    # Arrange
    formas = ("nan", "null", "NA")
    _gravar_chd(pasta, "".join(f"1;{f};9.1;+;5;6\n" for f in formas))
    _gravar(pasta, "afc_spec/specificities_null.csv", "form;part;score\n" + "".join(
        f"{f};{f};1.5\n" for f in formas))
    _gravar(pasta, "simi/simi_nodes.csv", "forma;frequencia;comunidade\n" + "".join(
        f"{f};3;{n + 9}\n" for n, f in enumerate(formas)))
    _gravar(pasta, "simi/simi_comparison.json", json.dumps({"n_communities": 3}))
    _gravar(pasta, "simi/simi_centralidades.csv",
            "forma;intermediacao\nnan;0.5\nnull;0.25\nNA;\n")
    _gravar(pasta, "simi/simi_sensibilidade.json", json.dumps(
        {"reinicios_iguais_a_escolhida": 1, "n_reinicios": 20}))
    _gravar(pasta, "simi/simi_sensibilidade_formas.csv",
            "forma;comunidade;fracao_mesma_comunidade\nnan;9;0.5\nnull;10;1.0\n")
    _gravar(pasta, "simi/simi_palavra_null.json", json.dumps(
        {"forma": "null", "aviso": "sem vizinhos"}))
    _gravar(pasta, "lda/lda_topics_py.csv", "topico;rank;forma;peso\n" + "".join(
        f"{t};1;{f};2.5\n" for t in (2, 10) for f in formas))
    for etapa in ("chd", "afc_spec", "simi", "lda"):
        _manifesto(pasta, etapa)

    # Act
    html = _html(pasta)

    # Assert
    assert "NaN" not in html
    assert html.count("<td>nan, null, NA</td>") == 2      # tópicos 2 e 10
    # as comunidades seguem a ordem dos números, 9 antes de 10
    simi = html.split("<h2>4. ", 1)[1].split("<h2>5. ", 1)[0]
    assert re.findall(r"<td>(\d+)</td>\s*<td>(nan|null|NA)</td>", simi) == [
        ("9", "nan"), ("10", "null"), ("11", "NA")]
    assert "Formas de maior intermediação: nan (0,5), null (0,25)." in html
    assert "algum reinício: nan (0,5)." in html
    assert "não está entre as formas da rede" not in html


def test_report_keeps_the_leading_zeros_of_an_identifier(pasta: Path) -> None:
    _gravar(pasta, "kwic/kwic_dor_lemma.csv", "uci_id;palavra\n007;dor\n")
    _manifesto(pasta, "kwic", DEPOIS, "dor_lemma")
    assert "<td>007</td>" in _html(pasta)


def test_report_keeps_apart_the_groups_written_with_and_without_zeros(
    pasta: Path,
) -> None:
    """Os códigos 01, 1 e 1.0 são três modalidades, e o número não muda."""
    # Arrange
    _gravar(pasta, "uce_meta.csv", META.format("escola"))
    _gravar(pasta, "afc_spec/specificities_escola.csv", "form;part;score\n" + "".join(
        f"{n:03d};{grupo};2.50\n" for grupo in ("01", "1", "1.0") for n in range(12)))
    _manifesto(pasta, "chd")
    _manifesto(pasta, "afc_spec")

    # Act
    html = _html(pasta)

    # Assert
    linhas = re.findall(
        r"<td>(\d{3})</td>\s*<td>([\d.]+)</td>\s*<td>2\.50</td>", html)
    assert linhas == [(f"{n:03d}", grupo) for grupo in ("01", "1", "1.0")
                      for n in range(10)]


@pytest.mark.parametrize("comunidade", ["0", ""])
def test_report_of_a_network_without_links_has_no_communities(
    pasta: Path, comunidade: str,
) -> None:
    # Arrange
    _gravar(pasta, "simi/simi_nodes.csv",
            f"forma;frequencia;comunidade\ndor;3;{comunidade}\n")
    _gravar(pasta, "simi/simi_comparison.json", json.dumps(
        {"n_communities": 0, "index": "cooccurrence"}))
    _manifesto(pasta, "simi")

    # Act
    html = _html(pasta)

    # Assert
    assert "Sem comunidades; índice 'cooccurrence'." in html
    assert "<table" not in html


# ------------------------------------------------ F5-08: avisos do manifesto


def _gravar_labbe(pasta: Path) -> None:
    """Figura do Labbé da variável papel, com o uce_meta.csv de três variáveis."""
    _gravar(pasta, "labbe/labbe_distance.csv", ";mae;pai\nmae;0;0.2\npai;0.2;0\n")
    _gravar(pasta, "labbe/labbe_heatmap.png", PNG)
    _gravar(pasta, "labbe/labbe_clusters.png", PNG)
    _gravar(pasta, "uce_meta.csv", META.format("servico;papel;n_sessao")
            + "u1;d1;A;mae;1;9;9\nu2;d2;A;pai;2;9;9\nu3;d3;A;;3;9;9\n")


@pytest.mark.parametrize("pedida", ["hopsital", "servico", None])
def test_report_leaves_out_the_labbe_figure_of_another_variable(
    pasta: Path, pedida: str | None,
) -> None:
    """R1-03 A última rodada foi pulada e deixou a figura de papel.

    Sem o --by, a etapa escolhe servico, que tem um grupo só.
    """
    # Arrange
    _gravar_labbe(pasta)
    _manifesto(pasta, "labbe", by=pedida)

    # Act
    html = _html(pasta)

    # Assert
    assert report.LABBE_SKIPPED_MSG in html
    assert "<img" not in html and "Grupos da variável" not in html


def test_report_shows_the_labbe_figure_of_the_variable_asked(pasta: Path) -> None:
    _gravar_labbe(pasta)
    _manifesto(pasta, "labbe", by="papel")
    html = _html(pasta)
    assert "Grupos da variável 'papel'." in html
    assert html.count("<img") == 2


def test_report_without_the_labbe_manifest_goes_by_the_groups(tmp_path: Path) -> None:
    """Pasta de versão antiga do programa, sem manifesto nenhum."""
    _gravar(tmp_path, "prepared.json", "{}")
    _gravar_labbe(tmp_path)
    assert "Grupos da variável 'papel'." in _html(tmp_path)


def test_report_shows_the_labbe_caution_and_the_variable(pasta: Path) -> None:
    # Arrange
    _gravar(pasta, "labbe/labbe_distance.csv", ";a;b\na;0;0.2\nb;0.2;0\n")
    _gravar(pasta, "uce_meta.csv", META.format("tema") + "u1;d1;a;1;1\nu2;d2;b;1;1\n")
    _gravar(pasta, "labbe/labbe_heatmap.png", PNG)
    _manifesto(pasta, "labbe", avisos=("o menor tem <786 palavras",), by="tema")

    # Act
    secao = _html(pasta).split("<h2>6. ", 1)[1]

    # Assert
    assert "Aviso: o menor tem &lt;786 palavras" in secao
    assert "Grupos da variável 'tema'." in secao


def test_report_finds_the_labbe_variable_chosen_by_the_program(pasta: Path) -> None:
    """Sem o --by, o manifesto traz by nulo, e vale a primeira variável."""
    # Arrange
    _gravar(pasta, "labbe/labbe_heatmap.png", PNG)
    _gravar(pasta, "labbe/labbe_distance.csv", ";dor;nan\ndor;0;0.2\nnan;0.2;0\n")
    _gravar(pasta, "uce_meta.csv", "uce_id;uci_id;tema;turno\nu1;d1;dor;a\n"
            "u2;d2;nan;b\nu3;d3;;c\n")
    _manifesto(pasta, "labbe", by=None)

    # Act and assert
    assert "Grupos da variável 'tema'." in _html(pasta)


def test_report_shows_the_manifest_warnings_of_the_other_steps_once(
    pasta: Path,
) -> None:
    # Arrange
    aviso = "O corpus mudou depois da preparação."
    for termo in ("dor", "febre"):
        _gravar(pasta, f"kwic/kwic_{termo}_lemma.csv", "uci_id;palavra\nD1;x\n")
        _manifesto(pasta, "kwic", DEPOIS, f"{termo}_lemma", (aviso,))
    _gravar(pasta, "lda/lda_topics_py.csv", "topico;rank;forma;peso\n1;1;dor;2\n")
    _manifesto(pasta, "lda", avisos=(aviso,))

    # Act
    html = _html(pasta)

    # Assert: uma vez na LDA e uma no KWIC inteiro
    assert html.count(aviso) == 2


# ------------------------------------------------------------- F5-11 e escape


def test_report_shows_the_emotions_by_number_of_participants(pasta: Path) -> None:
    _gravar(pasta, "emotions/emotions_by_n_participantes.png", PNG)
    _manifesto(pasta, "emotions")
    assert _html(pasta).count("<img") == 1


def test_report_escapes_the_text_of_the_study(pasta: Path) -> None:
    # Arrange: a marca aparece como nome de variável, forma, opção e aviso
    marca = "<b>x</b>"
    _gravar(pasta, "prepared.json", json.dumps({"lang": marca}))
    _gravar(pasta, "chd/comparison.json", json.dumps(
        {"python": {"n_classes": 2}, "warnings": [marca]}))
    _gravar(pasta, "afc_spec/afc_spec_comparison.json", json.dumps({
        "afc": {"motivo": marca},
        "afc_por_variavel": {marca: {"aviso": marca}}}))
    _gravar(pasta, "simi/simi_nodes.csv", "forma;frequencia;comunidade\ndor;1;0\n")
    _gravar(pasta, "simi/simi_comparison.json", json.dumps({
        "index": marca, "index_warning": marca, "seuil": 1,
        "seuil_warning": marca, "seuil_removed_forms": [marca]}))
    _gravar(pasta, "simi/simi_palavra_x.json", json.dumps(
        {"forma": marca, "index": marca, "vizinhos": [
            {"forma": marca, "peso": 1.0}]}))
    _gravar(pasta, "simi/simi_palavra_x.png", PNG)
    _gravar(pasta, "labbe/labbe_heatmap.png", PNG)
    for etapa in ("chd", "afc_spec", "simi", "labbe"):
        _manifesto(pasta, etapa, avisos=(marca,), by=marca)
    _rodada(pasta, **{f"kwic_{marca}": False})
    # no nome de arquivo a barra não cabe
    _gravar(pasta, "afc_spec/specificities_<b>y.csv", "form;part\ndor;<b>z\n")
    _gravar(pasta, "kwic/kwic_<b>w_lemma.csv", "uci_id;palavra\nD1;dor\n")
    _manifesto(pasta, "kwic")
    (pasta / "kwic" / "manifesto_kwic.json").rename(
        pasta / "kwic" / "manifesto_kwic_<b>w_lemma.json")

    # Act
    html = _html(pasta)

    # Assert
    assert "<b>" not in html
    assert "Especificidades: &lt;b&gt;y" in html
    assert "AFC por variável: &lt;b&gt;x&lt;/b&gt;" in html
    assert "<h3>&lt;b&gt;w</h3>" in html


# -------------------------------------------------------- F5-10: caminho errado


@pytest.mark.parametrize("caso", ["nao_existe", "vazia", "arquivo"])
def test_main_with_a_wrong_folder_stops_with_code_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], caso: str,
) -> None:
    """RNF-08 Caminho errado para com ERRO e código 2, sem gravar relatório."""
    # Arrange
    alvo = tmp_path / caso
    if caso == "vazia":
        alvo.mkdir()
    elif caso == "arquivo":
        alvo.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(alvo)])

    # Act
    codigo = report.main()

    # Assert
    assert codigo == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not (alvo / "report.html").exists()


@pytest.mark.parametrize(("arquivo", "script"), [
    ("prepared_diagnostics.json", "run_prepare.py"),
    ("auditoria_preparo.json", "run_prepare.py"),
    ("checagem_ambiente.json", "run_all.py"),
    ("chd/comparison.json", "run_chd.py"),
    ("afc_spec/afc_spec_comparison.json", "run_afc_spec.py"),
    ("simi/simi_comparison.json", "run_simi.py"),
    ("lda/lda_comparison.json", "run_lda.py"),
    ("emotions/emotions.json", "run_emotions.py"),
])
@pytest.mark.parametrize("conteudo", ['{"a": 3', "[1]"])
def test_main_with_an_unreadable_result_says_the_file_and_the_script(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], arquivo: str, script: str, conteudo: str,
) -> None:
    """R1-06 O JSON de resultado ilegível para com ERRO e código 2."""
    # Arrange
    _gravar(pasta, "prepared_diagnostics.json", '{"n_uce": 3}')
    _gravar(pasta, "simi/simi_nodes.csv", "forma;frequencia;comunidade\ndor;1;0\n")
    _gravar(pasta, "lda/lda_topics_py.csv", "topico;rank;forma;peso\n1;1;dor;2\n")
    _gravar(pasta, arquivo, conteudo)
    for etapa in ("chd", "afc_spec", "simi", "lda", "emotions"):
        _manifesto(pasta, etapa)
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(pasta)])

    # Act
    codigo = report.main()

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ") and arquivo in erro and script in erro


def test_main_with_a_report_that_cannot_be_written_stops_with_code_2(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (pasta / "report.html").mkdir()
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(pasta)])
    assert report.main() == 2
    assert capsys.readouterr().err.startswith("ERRO: ")


# ------------------------------------------ RF-06: figuras das análises de palavras


#: Variante, título da seção, figuras e uma tabela de cada análise de palavras.
SECOES_DE_PALAVRAS: list[tuple[str, dict[str, object], str, list[str], str]] = [
    ("ngrams_n2", {}, "Bigramas", ["bigramas"], "bigramas"),
    ("ngrams_n3", {}, "Trigramas", ["trigramas"], "trigramas"),
    ("yake_n3", {}, "YAKE (termos-chave)", ["yake_keyphrases"], "yake_keyphrases"),
    ("conceitos", {}, "Conceitos do pesquisador",
     ["conceitos_frequencia", "conceitos_rede"], "conceitos_arestas"),
    ("ppmi_pares", {}, "Pares que se atraem (PPMI)", ["ppmi_pares"], "ppmi_pares"),
    ("keyness_classe_2", {"classe": 2}, "Palavras típicas da classe 2",
     ["keyness_classe_2"], "keyness_classe_2"),
    ("keyness_t_a_b", {"classe": None, "variavel": "t", "valor": "a<b"},
     "Palavras típicas de t = a&lt;b", ["keyness_t_a_b"], "keyness_t_a_b"),
    ("associacoes_dor", {"query": "dor,febre"}, 'Palavras associadas a "dor"',
     ["associacoes_dor"], "associacoes_dor"),
]


def _gravar_secao(
    pasta: Path, variante: str, parametros: dict[str, object], figuras: list[str],
    tabela: str, data: str = DEPOIS,
) -> None:
    """Grava as figuras, uma tabela e o manifesto de uma variante do extras."""
    for figura in figuras:
        _gravar(pasta, f"extras/{figura}.png", b"PNG-" + figura.encode())
    _gravar(pasta, f"extras/{tabela}.csv", "a;b\nLINHA;1\n")
    _manifesto(pasta, "extras", data, variante)
    caminho = pasta / "extras" / f"manifesto_extras_{variante}.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados["parametros"] = parametros
    caminho.write_text(json.dumps(dados), encoding="utf-8")


def _imagem(figura: str) -> str:
    import base64

    return base64.b64encode(b"PNG-" + figura.encode()).decode("ascii")


@pytest.mark.parametrize(
    ("variante", "parametros", "titulo", "figuras", "tabela"), SECOES_DE_PALAVRAS)
def test_report_shows_the_figures_of_the_word_analyses(
    pasta: Path, variante: str, parametros: dict[str, object], titulo: str,
    figuras: list[str], tabela: str,
) -> None:
    """RF-06 Cada análise de palavras tem seção, com a figura antes da tabela."""
    if "classe" in variante:   # as palavras da classe partem da CHD
        _gravar_chd(pasta)
        _manifesto(pasta, "chd")
    _gravar_secao(pasta, variante, parametros, figuras, tabela)

    html = _html(pasta)

    lugares = [html.index(f"<h3>{titulo}</h3>"),
               *[html.index(_imagem(f)) for f in figuras]]
    assert lugares == sorted(lugares)
    assert html.index("LINHA") > lugares[1]


@pytest.mark.parametrize(
    ("variante", "parametros", "titulo", "figuras", "tabela"), SECOES_DE_PALAVRAS)
def test_report_leaves_out_the_word_analyses_of_another_preparation(
    pasta: Path, variante: str, parametros: dict[str, object], titulo: str,
    figuras: list[str], tabela: str,
) -> None:
    """RF-06 A figura de outra preparação dá lugar à frase, como a tabela."""
    _gravar_secao(pasta, variante, parametros, figuras, tabela, ANTES)

    html = _html(pasta)

    assert f"<h3>{titulo}</h3>" in html
    assert html.count(FORA) == 1
    assert "<img" not in html
    assert "LINHA" not in html
    assert len(report.etapas_fora(pasta)) == 1


@pytest.mark.parametrize(("lado", "acrescimo"), [
    ("both", ""), ("right", " (o que vem depois)"), ("left", " (o que vem antes)")])
def test_report_shows_the_tree_figure_and_not_its_text(
    pasta: Path, lado: str, acrescimo: str,
) -> None:
    """RN-39 A figura da árvore entra no relatório, e o TXT inteiro não."""
    variante = f"wordtree_dor_forte_{lado}"
    _gravar_secao(pasta, variante, {"query": "dor forte"}, [variante], variante)
    _gravar(pasta, f"extras/{variante}.txt",
            "[dor forte] (2)\n  x (2)\n    FUNDO (2)\n")

    html = _html(pasta)

    assert f'<h3>Árvore de palavras de "dor forte"{acrescimo}</h3>' in html
    assert _imagem(variante) in html
    assert "FUNDO" not in html
    assert "LINHA" not in html
    assert (f"A árvore com todos os ramos está em <code>extras/{variante}.txt</code>."
            in html)


def test_report_tree_without_figure_says_where_the_text_is(pasta: Path) -> None:
    """RN-39 Sem ramo no corte não há figura, e a seção diz o arquivo e o motivo."""
    _gravar(pasta, "extras/wordtree_dor_both.txt",
            "[dor] (1)\n  x (1)\n    FUNDO (1)\n")
    _manifesto(pasta, "extras", DEPOIS, "wordtree_dor_both")
    caminho = pasta / "extras" / "manifesto_extras_wordtree_dor_both.json"
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    dados["avisos"] = ["a árvore não tem figura: motivo."]
    caminho.write_text(json.dumps(dados), encoding="utf-8")

    html = _html(pasta)

    assert '<h3>Árvore de palavras de "dor"</h3>' in html
    assert "a árvore não tem figura: motivo." in html
    assert "extras/wordtree_dor_both.txt" in html
    assert "FUNDO" not in html
    assert "<img" not in html


def test_report_embeds_a_lighter_copy(pasta: Path) -> None:
    """RF-06 O relatório leva a figura em 300 dpi, e o arquivo não muda."""
    import base64
    import io

    from PIL import Image, ImageChops

    from labiialex_pipeline.figuras import Barra, figura_de_paineis

    figura = pasta / "uce_sizes.png"
    figura_de_paineis(figura, {f"Classe {k}": [Barra("fome", k, str(k))]
                               for k in range(1, 5)}, "valor")
    original = Image.open(figura).convert("RGB").reduce(2)
    antes = figura.read_bytes()

    embutida = report._img(figura).split("base64,")[1].split('"')[0]

    dados = base64.b64decode(embutida)
    copia = Image.open(io.BytesIO(dados))
    diferenca = ImageChops.difference(copia.convert("RGB"), original)
    assert figura.read_bytes() == antes
    assert len(dados) < len(antes)
    assert copia.size == original.size
    assert max(alto for _, alto in diferenca.getextrema()) <= 16   # borda da letra
