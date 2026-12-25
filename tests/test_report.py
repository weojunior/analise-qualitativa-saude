# Requisitos: RNF-05, RNF-06, RN-05, RN-12, RN-10, RN-18, RN-19, RN-20,
# RN-21, RN-22, RN-23, RN-26, RN-30, RN-37
"""Testes do report.py: diagnóstico, seção KWIC sem ocorrências e AFC pulada."""

from __future__ import annotations

import html as html_lib
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import report
from labiialex_pipeline import manifesto, preflight
from labiialex_pipeline.kwic import kwic_variant
from labiialex_pipeline.preflight import ParityResult, ParityStatus


@pytest.fixture(autouse=True)
def _pasta_de_versao_sem_manifesto(tmp_path: Path) -> None:
    """Dá à pasta um ``prepared.json`` de antes do manifesto.

    Sem ele nem o manifesto, a preparação conta como interrompida, e o relatório
    deixa as etapas de fora.
    """
    (tmp_path / "prepared.json").write_text("{}", encoding="utf-8")

HEADER = "uci_id;tema;esquerda;palavra;direita\n"
NO_OCCURRENCE = "Nenhuma ocorrência"


def _write_kwic(
    out_dir: Path, term: str, content: str, mode: str = "lemma",
) -> None:
    kwic = out_dir / "kwic"
    kwic.mkdir(parents=True, exist_ok=True)
    (kwic / f"kwic_{term}_{mode}.csv").write_text(content, encoding="utf-8")


def _kwic_section(out_dir: Path, term: str) -> str:
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.split(f"<h3>{term}</h3>", 1)[1]


def test_build_report_diagnostics_shows_median_forms_per_uce(tmp_path: Path) -> None:
    # Arrange
    (tmp_path / "prepared_diagnostics.json").write_text(
        json.dumps({"n_uce": 71, "mediana_formas_retidas_por_uce": 7.0}),
        encoding="utf-8",
    )

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert ("<span class='muted'>(mediana_formas_retidas_por_uce)</span></th>"
            "<td>7.0</td></tr>") in html


def test_diagnostics_table_speaks_plain_portuguese(tmp_path: Path) -> None:
    """Toda linha tem nome claro, com o técnico entre parênteses e o mesmo número."""
    # Arrange
    diag = {chave: 10 + n for n, chave in enumerate(report.ROTULO_DO_DIAGNOSTICO)}
    (tmp_path / "prepared_diagnostics.json").write_text(
        json.dumps({**diag, "hapax": 99}), encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    for chave, rotulo in report.ROTULO_DO_DIAGNOSTICO.items():
        assert (f"<tr><th>{rotulo} <span class='muted'>({chave})</span></th>"
                f"<td>{diag[chave]}</td></tr>") in html
    assert "<td>99</td>" not in html


@pytest.mark.parametrize(("ok", "recolhido"), [(True, True), (False, False)])
def test_environment_goes_to_technical_details_unless_it_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ok: bool, recolhido: bool,
) -> None:
    """O ambiente certo fica recolhido, e o que tem problema fica à vista."""
    # Arrange
    monkeypatch.setattr(report, "record_is_clean", lambda _: ok)
    monkeypatch.setattr(report, "describe_record", lambda _: "Frase do ambiente.")
    (tmp_path / report.RECORD_NAME).write_text('{"x": 1}', encoding="utf-8")
    (tmp_path / manifesto.NOME_MANIFESTO_PREPARACAO).write_text(
        json.dumps(_manifesto_da_preparacao(None)), encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    dentro = html.split("<details class='tecnicos'>", 1)[1].split("</details>", 1)[0]
    assert "Detalhes técnicos" in dentro and HASH_LEXIQUE in dentro
    assert ("Frase do ambiente." in dentro) is recolhido
    assert "Frase do ambiente." in html
    assert "beforeprint" in html and "@media print" in html


@pytest.mark.parametrize(
    "content", ["\n", HEADER], ids=["arquivo_de_1_byte", "so_cabecalho"],
)
def test_build_report_kwic_without_rows_shows_no_occurrence(
    tmp_path: Path, content: str,
) -> None:
    # Arrange
    _write_kwic(tmp_path, "sonda", content)

    # Act
    section = _kwic_section(tmp_path, "sonda")

    # Assert
    assert NO_OCCURRENCE in section
    assert "<table" not in section


def test_build_report_kwic_with_rows_shows_table(tmp_path: Path) -> None:
    # Arrange
    _write_kwic(tmp_path, "comida",
                HEADER + "ALI01;alimentacao;muitas vezes;comida;fome\n")

    # Act
    section = _kwic_section(tmp_path, "comida")

    # Assert
    assert "<td>comida</td>" in section
    assert NO_OCCURRENCE not in section


def test_build_report_kwic_title_drops_the_mode_of_the_file_name(
    tmp_path: Path,
) -> None:
    # Arrange: o CSV do KWIC se chama kwic_<consulta>_<modo>.csv
    _write_kwic(tmp_path, "comida",
                HEADER + "ALI01;alimentacao;muitas vezes;comida;fome\n")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "<h3>comida</h3>" in html
    assert "<h3>comida_lemma</h3>" not in html


def test_build_report_kwic_title_marks_the_exact_mode(tmp_path: Path) -> None:
    # Arrange: as duas concordâncias da mesma consulta
    row = HEADER + "ALI01;alimentacao;muitas vezes;comida;fome\n"
    _write_kwic(tmp_path, "comida", row)
    _write_kwic(tmp_path, "comida", row, mode="exact")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert html.count("<h3>comida</h3>") == 1
    assert html.count("<h3>comida (forma exata)</h3>") == 1


def test_build_report_kwic_title_of_an_old_file_name_is_the_query(
    tmp_path: Path,
) -> None:
    # Arrange: pasta de versão anterior, sem o modo no nome
    kwic = tmp_path / "kwic"
    kwic.mkdir()
    (kwic / "kwic_sonda.csv").write_text(HEADER, encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "<h3>sonda</h3>" in html


def _write_kwic_regex(out_dir: Path, query: str, *, with_manifest: bool) -> str:
    """Grava o CSV do modo regex (e o manifesto) como o run_kwic.py."""
    variant = kwic_variant(query, "regex")
    kwic = out_dir / "kwic"
    kwic.mkdir(parents=True, exist_ok=True)
    (kwic / f"kwic_{variant}.csv").write_text(
        HEADER + "ALI01;alimentacao;muitas vezes;comida;fome\n", encoding="utf-8")
    if with_manifest:
        (kwic / manifesto.nome_manifesto("kwic", variant)).write_text(
            json.dumps({"parametros": {"query": query, "mode": "regex"}}),
            encoding="utf-8")
    return variant


def test_build_report_kwic_regex_title_is_the_expression_of_the_manifest(
    tmp_path: Path,
) -> None:
    """RN-37 O título da concordância regex é a expressão, escapada."""
    # Arrange
    _write_kwic_regex(tmp_path, "<com.*>|a&b", with_manifest=True)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "<h3>&lt;com.*&gt;|a&amp;b (expressão regular)</h3>" in html
    assert "<td>comida</td>" in html


def test_build_report_kwic_regex_without_manifest_uses_the_file_name(
    tmp_path: Path,
) -> None:
    # Arrange
    variant = _write_kwic_regex(tmp_path, "com.*", with_manifest=False)
    stem, digest = variant.split("_regex_")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert f"<h3>{stem} (expressão regular {digest})</h3>" in html


@pytest.mark.parametrize(
    "content",
    ["{não é json", json.dumps({"parametros": {"query": "outra.*"}}),
     json.dumps({"parametros": []}),
     '{"parametros": {"query": "com\\udcff"}}'],
    ids=["ilegivel", "outra-expressao", "sem-parametros", "surrogate"],
)
def test_build_report_kwic_regex_ignores_a_manifest_that_does_not_fit(
    tmp_path: Path, content: str,
) -> None:
    # Arrange: manifesto ilegível ou de outra expressão cai no nome do arquivo
    variant = _write_kwic_regex(tmp_path, "com.*", with_manifest=False)
    (tmp_path / "kwic" / manifesto.nome_manifesto("kwic", variant)).write_text(
        content, encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "(expressão regular " in html
    assert "outra" not in html


SKIP_REASON = "a CHD tem 1 classe, e a AFC precisa de pelo menos 2"


def _write_skipped_afc(out_dir: Path) -> None:
    """Grava a pasta afc_spec de uma AFC pulada, só com especificidades."""
    afc = out_dir / "afc_spec"
    afc.mkdir(parents=True)
    (afc / "specificities_tema.csv").write_text(
        "form;part;score;sign;observed;expected\n"
        "sonda;alimentacao;3.2;+;9;4.1\n", encoding="utf-8")
    (afc / "afc_spec_comparison.json").write_text(
        json.dumps({"afc": {"pulada": True, "motivo": SKIP_REASON},
                    "specificities": {}}), encoding="utf-8")


def test_build_report_with_skipped_afc_shows_specificities(tmp_path: Path) -> None:
    # Arrange
    _write_skipped_afc(tmp_path)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "Especificidades: tema" in html
    assert "<td>sonda</td>" in html


def test_build_report_with_skipped_afc_shows_reason(tmp_path: Path) -> None:
    # Arrange
    _write_skipped_afc(tmp_path)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert f"<p class='warn'>AFC não calculada: {SKIP_REASON}.</p>" in html


FULL_PLANE_WARNING = "o plano explica 100% por construção (3 modalidades)"
VAR_SKIP_REASON = ("a variável tem 2 modalidades, e a AFC por variável "
                   "precisa de pelo menos 3")


def _write_afc_by_variable(out_dir: Path, var_cmp: dict) -> None:
    """Grava a pasta afc_spec com a AFC das classes pulada e a AFC de tema."""
    afc = out_dir / "afc_spec"
    afc.mkdir(parents=True)
    (afc / "afc_var_tema_inertia.csv").write_text(
        "eixo;autovalor_py;inercia_pct_py\n1;0.2;60.0\n2;0.1333;40.0\n",
        encoding="utf-8")
    (afc / "afc_var_tema_coords_modalidades.csv").write_text(
        ";eixo1;eixo2\nalimentacao;0.5;0.1\nsintomas;-0.4;0.3\nfamilia;-0.1;-0.4\n",
        encoding="utf-8")
    (afc / "afc_spec_comparison.json").write_text(
        json.dumps({"afc": {"pulada": True, "motivo": SKIP_REASON},
                    "specificities": {}, "afc_por_variavel": var_cmp}),
        encoding="utf-8")


def test_build_report_with_afc_by_variable_shows_subsection(tmp_path: Path) -> None:
    # Arrange
    _write_afc_by_variable(tmp_path, {"tema": {"n_modalidades": 3}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "<h3>AFC por variável: tema</h3>" in html


def test_build_report_with_afc_by_variable_shows_modalities(tmp_path: Path) -> None:
    # Arrange
    _write_afc_by_variable(tmp_path, {"tema": {"n_modalidades": 3}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    section = html.split("<h3>AFC por variável: tema</h3>", 1)[1]
    assert "<td>alimentacao</td>" in section


def test_build_report_with_three_modalities_shows_full_plane_warning(
    tmp_path: Path,
) -> None:
    # Arrange
    _write_afc_by_variable(
        tmp_path, {"tema": {"n_modalidades": 3, "aviso": FULL_PLANE_WARNING}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert f"<p class='warn'>Aviso: {FULL_PLANE_WARNING}.</p>" in html


def test_build_report_without_warning_omits_full_plane_warning(
    tmp_path: Path,
) -> None:
    # Arrange
    _write_afc_by_variable(tmp_path, {"tema": {"n_modalidades": 4}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "100% por construção" not in html


def test_build_report_with_skipped_variable_omits_subsection(tmp_path: Path) -> None:
    # Arrange
    _write_afc_by_variable(
        tmp_path, {"lote": {"pulada": True, "motivo": VAR_SKIP_REASON}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "AFC por variável: lote" not in html


def test_build_report_with_afc_by_variable_names_modality_column(
    tmp_path: Path,
) -> None:
    # Arrange
    _write_afc_by_variable(tmp_path, {"tema": {"n_modalidades": 3}})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    section = html.split("<h3>AFC por variável: tema</h3>", 1)[1]
    assert "<th>modalidade</th>" in section
    assert "Unnamed" not in section


SEM_VALOR = "sem valor em"


def _write_missing_counts(out_dir: Path, contagem: dict | None) -> None:
    """Grava a pasta afc_spec com especificidades e, se houver, ``uces_sem_valor``.

    Args:
        out_dir: pasta de saída da rodada.
        contagem: contagem por variável, ou ``None`` para o JSON sem a chave.
    """
    _write_skipped_afc(out_dir)
    path = out_dir / "afc_spec" / "afc_spec_comparison.json"
    cmp = json.loads(path.read_text(encoding="utf-8"))
    if contagem is not None:
        cmp["uces_sem_valor"] = contagem
    path.write_text(json.dumps(cmp), encoding="utf-8")


def test_build_report_with_missing_values_shows_count_per_variable(
    tmp_path: Path,
) -> None:
    """RN-05 A AFC mostra a contagem de UCEs sem valor da variável acima de zero."""
    # Arrange
    _write_missing_counts(tmp_path, {"tema": 3})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    section = html.split("<h2>3. Análise Fatorial", 1)[1].split("<h2>", 1)[0]
    assert ("<p class='warn'>Aviso: 3 UCEs sem valor em tema ficaram fora das "
            "especificidades e da AFC dessa variável.</p>") in section


def test_build_report_with_one_missing_value_uses_singular(tmp_path: Path) -> None:
    """RN-05 Uma UCE sem valor sai no singular."""
    # Arrange
    _write_missing_counts(tmp_path, {"tema": 1})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert ("<p class='warn'>Aviso: 1 UCE sem valor em tema ficou fora das "
            "especificidades e da AFC dessa variável.</p>") in html


def test_build_report_with_missing_values_omits_variables_with_zero(
    tmp_path: Path,
) -> None:
    """RN-05 Só a variável com contagem acima de zero ganha linha."""
    # Arrange
    _write_missing_counts(tmp_path, {"lote": 0, "tema": 2})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert html.count(SEM_VALOR) == 1
    assert "sem valor em lote" not in html


def test_build_report_escapes_variable_name_of_missing_values(
    tmp_path: Path,
) -> None:
    """RN-05 O nome da variável entra escapado no HTML."""
    # Arrange
    _write_missing_counts(tmp_path, {"a<b": 2})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "sem valor em a&lt;b ficaram" in html


@pytest.mark.parametrize("valor", [True, False, 3.0, "3", None, -1])
def test_build_report_with_unexpected_count_type_shows_no_missing_line(
    tmp_path: Path, valor: object,
) -> None:
    """RN-05 Contagem que não é inteiro positivo, bool incluído, não gera linha."""
    # Arrange
    _write_missing_counts(tmp_path, {"tema": valor})

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert SEM_VALOR not in html


def test_build_report_shows_missing_values_before_specificities(
    tmp_path: Path,
) -> None:
    """RN-05 O aviso vem depois da AFC das classes e antes das especificidades."""
    # Arrange
    _write_class_afc(tmp_path)
    afc = tmp_path / "afc_spec"
    (afc / "specificities_tema.csv").write_text(
        "form;part;score;sign;observed;expected\n"
        "sonda;alimentacao;3.2;+;9;4.1\n", encoding="utf-8")
    (afc / "afc_spec_comparison.json").write_text(
        json.dumps({"uces_sem_valor": {"tema": 2}}), encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    aviso = html.index(SEM_VALOR)
    assert html.index(CLASSES_HEADING) < aviso
    assert aviso < html.index("<h3>Especificidades: tema</h3>")


@pytest.mark.parametrize("contagem", [{"tema": 0}, {}])
def test_build_report_without_missing_values_keeps_report_unchanged(
    tmp_path: Path, contagem: dict,
) -> None:
    """RN-05 Contagem zero ou vazia deixa o relatório igual ao do JSON sem a chave."""
    # Arrange
    sem_chave = tmp_path / "sem_chave"
    com_chave = tmp_path / "com_chave"
    _write_missing_counts(sem_chave, None)
    _write_missing_counts(com_chave, contagem)

    # Act
    html_sem = report.build_report(sem_chave).read_text(encoding="utf-8")
    html_com = report.build_report(com_chave).read_text(encoding="utf-8")

    # Assert
    assert html_com == html_sem
    assert SEM_VALOR not in html_com


def test_build_report_with_old_json_without_key_shows_no_missing_line(
    tmp_path: Path,
) -> None:
    """RN-05 O JSON antigo, sem ``uces_sem_valor``, não dá erro nem linha nova."""
    # Arrange
    _write_missing_counts(tmp_path, None)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "Especificidades: tema" in html
    assert SEM_VALOR not in html


CLASSES_HEADING = "<h3>Classes no plano"


def _write_class_afc(out_dir: Path) -> None:
    """Grava a pasta afc_spec de uma AFC das classes com três classes."""
    afc = out_dir / "afc_spec"
    afc.mkdir(parents=True)
    (afc / "afc_inertia.csv").write_text(
        "eixo;autovalor_py;inercia_pct_py\n1;0.2;60.0\n2;0.1333;40.0\n",
        encoding="utf-8")
    (afc / "afc_coords_classes.csv").write_text(
        ";eixo1;eixo2\nclasse1;0.5;0.1\nclasse2;-0.4;0.3\nclasse3;-0.1;-0.4\n",
        encoding="utf-8")


def test_build_report_with_class_afc_names_class_column(tmp_path: Path) -> None:
    # Arrange
    _write_class_afc(tmp_path)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    section = html.split(CLASSES_HEADING, 1)[1]
    assert "<th>classe</th>" in section
    assert "Unnamed" not in section


REPO_ROOT = Path(report.__file__).resolve().parent


def _footer(out_dir: Path) -> str:
    """Devolve o último parágrafo do relatório, que é o rodapé."""
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.rsplit("<p", 1)[1]


def test_build_report_footer_points_to_existing_guide(tmp_path: Path) -> None:
    # Act
    guides = re.findall(r"[\w-]+\.md", _footer(tmp_path))

    # Assert
    assert guides
    assert all((REPO_ROOT / g).exists() for g in guides), guides


def test_build_report_footer_names_pipeline(tmp_path: Path) -> None:
    # Act
    footer = _footer(tmp_path)

    # Assert
    assert "pipeline análise-qualitativa-saúde" in footer


MISSING_WARNING = ("python-igraph não instalado; comunidades de Louvain não "
                   "calculadas")


def _simi_section(out_dir: Path, nodes: str, comparison: dict) -> str:
    """Grava a pasta simi e devolve a seção 4 do relatório."""
    simi = out_dir / "simi"
    simi.mkdir(parents=True)
    (simi / "simi_nodes.csv").write_text(nodes, encoding="utf-8")
    (simi / "simi_comparison.json").write_text(json.dumps(comparison),
                                               encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    section = html.split("<h2>4. Análise de similitude</h2>", 1)[1]
    return section.split("<p class='muted'>Gerado", 1)[0]


SIMI_NODES = "forma;frequencia;comunidade\ncomida;3;0\nsonda;2;1\n"


def _louvain_comparison(modularity: float, stability: float,
                        restarts_best: int) -> dict:
    """Monta o simi_comparison.json de uma detecção com 20 reinícios."""
    return {"index": "cooccurrence", "n_communities": 2,
            "community_algorithm": "louvain", "community_restarts": 20,
            "community_restarts_best": restarts_best,
            "community_modularity": modularity,
            "community_stability": stability, "community_warning": None}


def test_build_report_without_igraph_shows_missing_communities(
    tmp_path: Path,
) -> None:
    # Arrange
    nodes = "forma;frequencia;comunidade\ncomida;3;\nsonda;2;\n"
    comparison = {"index": "cooccurrence", "n_communities": None,
                  "community_algorithm": "ausente",
                  "community_warning": MISSING_WARNING}

    # Act
    section = _simi_section(tmp_path, nodes, comparison)

    # Assert: o aviso ocupa o lugar da contagem e da tabela de comunidades
    assert f"<p class='warn'>Aviso: {MISSING_WARNING}.</p>" in section
    assert "comunidades;" not in section
    assert "formas (top)" not in section


def test_build_report_with_communities_shows_count_and_table(
    tmp_path: Path,
) -> None:
    # Arrange
    comparison = _louvain_comparison(0.6773, 0.65, 13)

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert "2 comunidades; índice 'cooccurrence'." in section
    assert "formas (top)" in section
    assert "class='warn'" not in section


INDEX_WARNING = ("1 de 15 pares com coocorrência positiva têm binomial igual "
                 "a 1,0 e empatam no valor máximo do índice; o binomial_log "
                 "ordena esses pares sem saturar")


def test_build_report_shows_binomial_index_warning(tmp_path: Path) -> None:
    """RN-18 O aviso do binomial chega ao relatório, com o nome do índice."""
    # Arrange
    comparison = {**_louvain_comparison(0.6773, 0.65, 13), "index": "binomial",
                  "index_warning": INDEX_WARNING, "binomial_saturated_pairs": 1}

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert "índice 'binomial'" in section
    assert f"<p class='warn'>Aviso do índice: {INDEX_WARNING}.</p>" in section


@pytest.mark.parametrize("extra", [{}, {"index_warning": None,
                                        "binomial_z_low_expected_pairs": 0}])
def test_build_report_without_index_warning_shows_no_warning(
    tmp_path: Path, extra: dict,
) -> None:
    # Arrange
    comparison = {**_louvain_comparison(0.6773, 0.65, 13), **extra}

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert "Aviso do índice" not in section


@pytest.mark.parametrize(
    ("modularity", "stability", "restarts_best", "expected"),
    [(0.6773, 0.65, 13, "modularidade 0,6773, estabilidade 0,65 (13 de 20)"),
     (0.5, 1.0, 20, "modularidade 0,5, estabilidade 1 (20 de 20)")],
    ids=["corpus_synth", "todos_os_reinicios"],
)
def test_build_report_with_communities_shows_modularity_and_stability(
    tmp_path: Path, modularity: float, stability: float, restarts_best: int,
    expected: str,
) -> None:
    # Arrange
    comparison = _louvain_comparison(modularity, stability, restarts_best)

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert (f"<p class='muted'>Louvain, melhor de 20 reinícios: {expected}.</p>"
            in section)


def test_build_report_without_igraph_omits_modularity_and_stability(
    tmp_path: Path,
) -> None:
    # Arrange
    nodes = "forma;frequencia;comunidade\ncomida;3;\nsonda;2;\n"
    comparison = {"index": "cooccurrence", "n_communities": None,
                  "community_algorithm": "ausente", "community_restarts": 0,
                  "community_restarts_best": 0, "community_modularity": None,
                  "community_stability": None,
                  "community_warning": MISSING_WARNING}

    # Act
    section = _simi_section(tmp_path, nodes, comparison)

    # Assert
    assert "modularidade" not in section
    assert "estabilidade" not in section


def test_build_report_without_edges_omits_modularity_and_stability(
    tmp_path: Path,
) -> None:
    # Arrange
    nodes = "forma;frequencia;comunidade\ncomida;3;0\n"
    comparison = {"index": "cooccurrence", "n_communities": 1,
                  "community_algorithm": "nenhum", "community_restarts": 0,
                  "community_restarts_best": 0, "community_modularity": None,
                  "community_stability": None, "community_warning": None}

    # Act
    section = _simi_section(tmp_path, nodes, comparison)

    # Assert
    assert "1 comunidades; índice 'cooccurrence'." in section
    assert "modularidade" not in section
    assert "estabilidade" not in section


def test_build_report_with_default_options_shows_no_option_line(
    tmp_path: Path,
) -> None:
    """RN-19 Com os padrões, o relatório não ganha a linha das opções."""
    # Act
    section = _simi_section(tmp_path, SIMI_NODES, _louvain_comparison(0.5, 1.0, 20))

    # Assert
    assert "Opções da similitude" not in section


def test_build_report_shows_selection_options(tmp_path: Path) -> None:
    """RN-19 Grafo, comunidades e limiar fora do padrão aparecem no relatório."""
    # Arrange
    comparison = {"index": "cooccurrence", "n_communities": 2,
                  "community_algorithm": "edge_betweenness",
                  "community_restarts": 0, "community_restarts_best": 0,
                  "community_modularity": 0.4279, "community_stability": None,
                  "community_warning": None, "grafo": "completo",
                  "comunidades": "edge_betweenness", "seuil": 0.25,
                  "seuil_warning": None,
                  "seuil_removed_forms": ["dieta", "febre"]}

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert ("<p class='muted'>Opções da similitude: grafo completo, "
            "comunidades edge_betweenness, limiar 0,25 com 2 formas fora do "
            "grafo (dieta, febre).</p>") in section
    assert ("<p class='muted'>Edge betweenness: modularidade 0,4279.</p>"
            in section)
    assert "Louvain" not in section


def test_build_report_shows_ignored_threshold_warning(tmp_path: Path) -> None:
    """RN-19 O aviso do limiar ignorado chega ao relatório."""
    # Arrange
    warning = ("limiar 5.0 maior ou igual ao maior valor do índice (2.0); "
               "nenhuma aresta tirada, só as formas sem aresta, como no IRaMuTeQ")
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "seuil": 5.0,
                  "seuil_warning": warning, "seuil_removed_forms": []}

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert "Opções da similitude: limiar 5.</p>" in section
    assert f"<p class='warn'>Aviso do limiar: {warning}.</p>" in section


def _sensitivity_section(out_dir: Path, sensitivity: dict,
                         forms: str | None = None) -> str:
    """Grava a sensibilidade junto da pasta simi e devolve a seção 4."""
    simi = out_dir / "simi"
    simi.mkdir(parents=True)
    (simi / "simi_sensibilidade.json").write_text(json.dumps(sensitivity),
                                                  encoding="utf-8")
    if forms is not None:
        (simi / "simi_sensibilidade_formas.csv").write_text(forms,
                                                            encoding="utf-8")
    (simi / "simi_nodes.csv").write_text(SIMI_NODES, encoding="utf-8")
    (simi / "simi_comparison.json").write_text(
        json.dumps(_louvain_comparison(0.5, 0.65, 13)), encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    section = html.split("<h2>4. Análise de similitude</h2>", 1)[1]
    return section.split("<p class='muted'>Gerado", 1)[0]


def _louvain_sensitivity(ari_medio: float | None) -> dict:
    """Monta o simi_sensibilidade.json de um Louvain com 20 reinícios."""
    return {"algoritmo": "louvain", "deterministico": False,
            "modularidade_escolhida": 0.5, "n_reinicios": 20,
            "reinicios_iguais_a_escolhida": 13, "nmi_medio": 0.91,
            "nmi_minimo": 0.75, "ari_medio": ari_medio,
            "ari_minimo": None if ari_medio is None else 0.6,
            "formas_instaveis": 1, "reinicios": []}


def test_build_report_shows_louvain_sensitivity_table(tmp_path: Path) -> None:
    """RN-21 A sensibilidade do Louvain vira uma tabela curta e as formas instáveis."""
    # Arrange
    forms = ("forma;comunidade;fracao_mesma_comunidade\n"
             "comida;0;1.0\nsonda;1;0.65\n")

    # Act
    section = _sensitivity_section(tmp_path, _louvain_sensitivity(0.8), forms)

    # Assert
    assert "<h3>Sensibilidade das comunidades</h3>" in section
    assert "<td>13 de 20</td>" in section
    assert "<td>0,91</td>" in section and "<td>0,6</td>" in section
    assert ("Formas que mudam de comunidade em algum reinício: sonda (0,65)."
            in section)


def test_build_report_says_when_unstable_forms_are_cut(tmp_path: Path) -> None:
    """RN-21 Com mais de dez formas instáveis, a lista diz quantas ficaram fora."""
    # Arrange: doze formas instáveis
    rows = "".join(f"f{k:02d};0;0.{50 + k}\n" for k in range(12))
    forms = "forma;comunidade;fracao_mesma_comunidade\n" + rows

    # Act
    section = _sensitivity_section(tmp_path, _louvain_sensitivity(0.8), forms)

    # Assert: as dez menores frações e o aviso das duas restantes
    assert "f09 (0,59), e mais 2 formas." in section
    assert "f10" not in section


def test_build_report_shows_undefined_ari_in_sensitivity(tmp_path: Path) -> None:
    """RN-21 O ARI null (partições triviais) aparece como indefinido."""
    # Arrange
    forms = "forma;comunidade;fracao_mesma_comunidade\ncomida;0;1.0\n"

    # Act
    section = _sensitivity_section(tmp_path, _louvain_sensitivity(None), forms)

    # Assert
    assert "<td>indefinido</td>" in section
    assert "Nenhuma forma muda de comunidade entre os reinícios." in section


def test_build_report_shows_edge_betweenness_is_deterministic(
    tmp_path: Path,
) -> None:
    """RN-21 No edge betweenness, o relatório diz que não há reinícios."""
    # Arrange
    sensitivity = {"algoritmo": "edge_betweenness", "deterministico": True,
                   "n_reinicios": 0, "reinicios": []}

    # Act
    section = _sensitivity_section(tmp_path, sensitivity)

    # Assert
    assert ("<p class='muted'>Edge betweenness é determinístico: a partição "
            "não depende de sorteio, e não há reinícios.</p>") in section


def test_build_report_without_sensitivity_has_no_heading(tmp_path: Path) -> None:
    """RN-21 Sem comunidades, o relatório não ganha a sensibilidade."""
    # Act
    section = _simi_section(tmp_path, SIMI_NODES, _louvain_comparison(0.5, 1.0, 20))

    # Assert
    assert "Sensibilidade" not in section
    assert "Rede da palavra" not in section


#: Opções da rede da palavra iguais às da rede padrão de _louvain_comparison.
WORD_OPTIONS = {"index": "cooccurrence", "grafo": "arvore",
                "comunidades": "louvain", "seuil": None, "n_forms": 2}
#: Rede padrão com a forma da palavra (ação) e sonda.
WORD_NODES = "forma;frequencia;comunidade\nação;3;0\nsonda;2;1\n"


def _word_section(out_dir: Path, summary: dict,
                  comparison: dict | None = None) -> str:
    """Grava a rede da palavra junto da pasta simi e devolve a seção 4."""
    simi = out_dir / "simi"
    simi.mkdir(parents=True)
    (simi / "simi_palavra_acao.json").write_text(
        json.dumps({**WORD_OPTIONS, **summary}), encoding="utf-8")
    (simi / "simi_nodes.csv").write_text(WORD_NODES, encoding="utf-8")
    (simi / "simi_comparison.json").write_text(
        json.dumps(comparison or {**_louvain_comparison(0.5, 1.0, 20),
                                  "n_forms": 2}),
        encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    section = html.split("<h2>4. Análise de similitude</h2>", 1)[1]
    return section.split("<p class='muted'>Gerado", 1)[0]


def test_build_report_shows_word_network(tmp_path: Path) -> None:
    """RN-20 A rede da palavra pedida aparece com vizinhos, força e tabela."""
    # Arrange
    summary = {"forma": "ação", "n_vizinhos": 2, "grau": 2, "forca": 3.5,
               "vizinhos": [{"forma": "sonda", "peso": 2.5},
                            {"forma": "febre", "peso": 1.0}],
               "aviso": None}

    # Act
    section = _word_section(tmp_path, summary)

    # Assert
    assert "<h3>Rede da palavra 'ação'</h3>" in section
    assert ("<p class='muted'>Opções da rede da palavra: índice cooccurrence, "
            "grafo arvore, comunidades louvain, sem limiar, 2 formas "
            "selecionadas.</p>") in section
    assert "<p class='muted'>2 vizinhos, força 3,5.</p>" in section
    assert "<td>sonda</td>" in section and "<td>2,5</td>" in section
    assert "outra rodada" not in section


def test_build_report_warns_about_word_network_of_another_run(
    tmp_path: Path,
) -> None:
    """RN-20 Rede da palavra com outro índice que a rede padrão ganha aviso.

    Caso do revisor: --palavra com coocorrência e, depois, a rede padrão em
    Jaccard sem --palavra. O json da palavra fica na pasta.
    """
    # Arrange
    summary = {"forma": "ação", "n_vizinhos": 1, "grau": 1, "forca": 252.0,
               "vizinhos": [{"forma": "sonda", "peso": 252.0}], "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "index": "jaccard",
                  "seuil": 0.2, "seuil_warning": None, "seuil_removed_forms": [],
                  "n_forms": 2}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert ("<p class='muted'>Opções da rede da palavra: índice cooccurrence, "
            "grafo arvore, comunidades louvain, sem limiar, 2 formas "
            "selecionadas.</p>") in section
    assert ("<p class='warn'>Aviso: a rede da palavra é de outra rodada, com "
            "opções diferentes das da rede padrão (índice, limiar).</p>"
            in section)


@pytest.mark.parametrize(("option", "value", "label"), [
    ("grafo", "completo", "grafo"),
    ("comunidades", "edge_betweenness", "comunidades"),
])
def test_build_report_warns_about_word_network_with_other_graph_or_communities(
    tmp_path: Path, option: str, value: str, label: str,
) -> None:
    """RN-20 Grafo ou comunidades diferentes dos da rede padrão também avisam."""
    # Arrange: a rede padrão mudou a opção, a da palavra ficou no padrão
    summary = {"forma": "ação", "n_vizinhos": 1, "grau": 1, "forca": 2.0,
               "vizinhos": [{"forma": "sonda", "peso": 2.0}], "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "n_forms": 2,
                  option: value}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert ("<p class='warn'>Aviso: a rede da palavra é de outra rodada, com "
            f"opções diferentes das da rede padrão ({label}).</p>" in section)


def test_build_report_warns_about_word_network_of_another_top(
    tmp_path: Path,
) -> None:
    """RN-20 Rede da palavra de outro --top ganha aviso, e a forma fora também.

    Caso do revisor: --top 80 --palavra e, depois, --top 15 sem --palavra. A
    forma da palavra nem está na rede padrão.
    """
    # Arrange
    summary = {"forma": "comida", "n_forms": 50, "n_vizinhos": 1, "grau": 1,
               "forca": 230.0, "vizinhos": [{"forma": "sonda", "peso": 230.0}],
               "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "n_forms": 15}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert ("<p class='warn'>Aviso: a rede da palavra é de outra rodada, com "
            "opções diferentes das da rede padrão (formas selecionadas pelo "
            "--top).</p>" in section)
    assert ("<p class='warn'>Aviso: a forma 'comida' não está entre as formas "
            "da rede padrão (simi_nodes.csv).</p>" in section)


@pytest.mark.parametrize(("removed", "warns"), [([], True), (["comida"], False)],
                         ids=["fora_da_rede", "tirada_pelo_limiar"])
def test_build_report_warns_when_word_form_left_the_default_network(
    tmp_path: Path, removed: list[str], warns: bool,
) -> None:
    """RN-20 A forma fora do simi_nodes.csv avisa, menos se o limiar a tirou."""
    # Arrange: mesmas opções, forma fora do simi_nodes.csv
    summary = {"forma": "comida", "seuil": 1.0, "n_vizinhos": 1, "grau": 1,
               "forca": 2.0, "vizinhos": [{"forma": "sonda", "peso": 2.0}],
               "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "n_forms": 2,
                  "seuil": 1.0, "seuil_warning": None,
                  "seuil_removed_forms": removed}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert "outra rodada" not in section
    assert ("não está entre as formas da rede padrão" in section) is warns


def test_build_report_shows_empty_word_network_warning(tmp_path: Path) -> None:
    """RN-20 A forma sem associação aparece com o aviso, sem tabela."""
    # Arrange
    warning = "a forma 'ação' não tem associação positiva com nenhuma outra"
    summary = {"forma": "ação", "n_vizinhos": 0, "grau": 0, "forca": 0.0,
               "vizinhos": [], "aviso": warning}

    # Act
    section = _word_section(tmp_path, summary)

    # Assert
    assert f"<p class='warn'>Aviso: {warning}.</p>" in section
    assert "vizinho</th>" not in section


# ------------------------------------------------------- checagem do ambiente

CHECK_TIME = datetime(2026, 10, 15, 21, 30, tzinfo=timezone(timedelta(hours=-3)))
CLEAN_DIAGNOSIS = {"totais": {"FALHA": 0, "AVISO": 2, "NÃO VERIFICADO": 0, "OK": 29}}


@pytest.mark.parametrize(
    ("record", "css_class"),
    [
        (preflight.build_record(
            CHECK_TIME, "3.12.13", CLEAN_DIAGNOSIS,
            ParityResult(ParityStatus.OK, {"R": "4.4.3", "ca": "0.71.1",
                                           "textometry": "0.1.7"}),
        ), "muted"),
        (preflight.build_skipped_record(CHECK_TIME, "3.12.13"), "warn"),
    ],
    ids=["conferido", "pulada"],
)
def test_build_report_cites_check_record(
    tmp_path: Path, record: dict[str, object], css_class: str,
) -> None:
    # Arrange
    preflight.write_record(tmp_path, record)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    line = f"<p class='{css_class}'>{preflight.describe_record(record)}</p>"
    assert line in html
    assert html.index(line) < html.index("</body>")


def test_build_report_without_check_record_omits_line(tmp_path: Path) -> None:
    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert preflight.RECORD_NAME not in html


# ------------------------------------------------------- manifesto da rodada
HASH_LEXIQUE = "0ac982b1b66fbbf678a91dccf06f877bcee21c5d77fd1108dae2d9bb51baa596"


def _manifesto_da_preparacao(origem: str | None) -> dict[str, object]:
    return {"etapa": "prepare", "dicionario": {"lexique": {
        "nome": "lexique_pt.txt", "sha256": "bruto", "origem": origem,
        "sha256_normalizado": HASH_LEXIQUE,
    }}}


def test_build_report_cites_manifest_and_dictionary_hash(tmp_path: Path) -> None:
    """RNF-06: o relatório aponta o manifesto e o hash do dicionário."""
    # Arrange
    (tmp_path / manifesto.NOME_MANIFESTO_PREPARACAO).write_text(
        json.dumps(_manifesto_da_preparacao("IRaMuTeQ 0.8 alpha 7")),
        encoding="utf-8",
    )

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    linha = manifesto.descrever_manifesto(_manifesto_da_preparacao(
        "IRaMuTeQ 0.8 alpha 7"))
    assert f"<p class='muted'>{html_lib.escape(linha, quote=False)}</p>" in html
    assert "manifesto.json" in linha
    assert HASH_LEXIQUE in linha
    assert "IRaMuTeQ 0.8 alpha 7" in linha
    assert "\u2014" not in linha


def test_build_report_puts_manifest_line_right_after_the_check_line(
    tmp_path: Path,
) -> None:
    # Arrange
    preflight.write_record(tmp_path, preflight.build_skipped_record(CHECK_TIME, "3.12"))
    (tmp_path / manifesto.NOME_MANIFESTO_PREPARACAO).write_text(
        json.dumps(_manifesto_da_preparacao(None)), encoding="utf-8",
    )

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    depois_da_checagem = html.index(
        preflight.describe_record(preflight.build_skipped_record(CHECK_TIME, "3.12"))
    )
    assert depois_da_checagem < html.index("Manifesto da rodada") < html.index(
        "</body>"
    )


def test_describe_manifest_with_unknown_origin_says_so() -> None:
    linha = manifesto.descrever_manifesto(_manifesto_da_preparacao(None))

    assert manifesto.ORIGEM_DESCONHECIDA in linha


def test_describe_manifest_with_missing_lexique_says_so() -> None:
    linha = manifesto.descrever_manifesto({"dicionario": {"lexique": {
        "nome": "lexique_pt.txt", "ausente": True}}})

    assert "lexique_pt.txt" in linha
    assert "ausente" in linha


def test_build_report_without_manifest_omits_the_line(tmp_path: Path) -> None:
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    assert "Manifesto da rodada" not in html


# ------------------------------------------------------- CHD: UCEs classificadas
#: Bloco selecao do modo K, com os números do estudo7.
SELECTION_K = {"modo": "k", "n_classes_pedido": 3, "n_uce_total": 381,
               "classificadas": 378, "percentual": 99.2, "fora_mincl": 0,
               "fora_falta_de_forma": 3}
#: Bloco selecao do modo iramuteq, com os números do meu_corpus fiel sem o
#: config_med.
SELECTION_IRAMUTEQ = {"modo": "iramuteq", "nbcl_p1": 10, "mincl": 56,
                      "mincl_automatico": True, "n_uce_total": 555,
                      "classificadas": 491, "percentual": 88.5, "fora_mincl": 64,
                      "fora_falta_de_forma": 0}


def _chd_section(out_dir: Path, comparison: dict) -> str:
    chd = out_dir / "chd"
    chd.mkdir(parents=True)
    (chd / "comparison.json").write_text(json.dumps(comparison), encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.split("<h2>2. ", 1)[1].split("<h2>", 1)[0]


def test_build_report_in_k_mode_shows_classified_line(tmp_path: Path) -> None:
    # Arrange
    comparison = {"python": {"n_classes": 3, "class_sizes": {"1": 189}},
                  "selecao": SELECTION_K}

    # Act
    section = _chd_section(tmp_path, comparison)

    # Assert
    assert ("<p>3 classes pedidas. 378 de 381 UCEs classificadas (99,2%).</p>"
            in section)


def test_build_report_in_iramuteq_mode_shows_selection_line(tmp_path: Path) -> None:
    # Arrange
    comparison = {"python": {"n_classes": 5, "class_sizes": {"1": 132}},
                  "selecao": SELECTION_IRAMUTEQ}

    # Act
    section = _chd_section(tmp_path, comparison)

    # Assert
    assert ("<p>5 classes pela seleção do IRaMuTeQ (10 classes terminais na fase 1, "
            "mínimo de 56 UCEs por classe). 491 de 555 UCEs classificadas "
            "(88,5%).</p>") in section


def test_build_report_without_selection_block_omits_classified_line(
    tmp_path: Path,
) -> None:
    # Arrange
    comparison = {"python": {"n_classes": 3, "class_sizes": {"1": 20}}}

    # Act
    section = _chd_section(tmp_path, comparison)

    # Assert
    assert "classificadas" not in section


def test_build_report_with_classes_by_run_lists_them(tmp_path: Path) -> None:
    # Arrange
    stability = {"stability": 0.7011, "within_class_coassoc": 0.7137,
                 "between_class_coassoc": 0.0126,
                 "n_classes_by_run": [7, 6, 7, 6]}
    comparison = {"python": {"n_classes": 6, "class_sizes": {"1": 10}},
                  "selecao": SELECTION_IRAMUTEQ, "stability": stability}

    # Act
    section = _chd_section(tmp_path, comparison)

    # Assert
    assert ("Classes da seleção nas subamostras: 7, 6, 7, 6.</p>"
            in section)


#: Cabeçalho da tabela de rótulos na seção da CHD.
ROTULOS_TITULO = "<h3>Rótulos sugeridos das classes</h3>"


def _chd_section_with_files(out_dir: Path, files: dict[str, str]) -> str:
    """Seção da CHD com o comparison.json mínimo e os CSVs dados."""
    chd = out_dir / "chd"
    chd.mkdir(parents=True)
    for name, text in files.items():
        (chd / name).write_text(text, encoding="utf-8")
    comparison = {"python": {"n_classes": 2, "class_sizes": {"1": 6, "2": 6}}}
    (chd / "comparison.json").write_text(json.dumps(comparison), encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.split("<h2>2. ", 1)[1].split("<h2>", 1)[0]


def test_build_report_shows_class_labels_before_characteristic_terms(
    tmp_path: Path,
) -> None:
    # Arrange
    files = {
        "rotulos_classes.csv": "classe;n_uce;rotulo;termos\n"
                               "1;6;dose / enjoo;dose, enjoo\n",
        "characteristic_terms.csv": "classe;forma;qui2;sinal;n_classe;n_total\n"
                                    "1;dose;12.0;+;6;6\n",
    }

    # Act
    section = _chd_section_with_files(tmp_path, files)

    # Assert
    assert ROTULOS_TITULO in section
    assert "<td>dose / enjoo</td>" in section
    assert report.CLASS_LABELS_NOTE in section
    assert section.index(ROTULOS_TITULO) < section.index(
        "<h3>Palavras características</h3>")


#: Cabeçalho do CSV das formas características.
TERMS_HEADER = "classe;forma;qui2;sinal;n_classe;n_total\n"
#: Cabeçalho da tabela das formas características na seção da CHD.
TERMS_TITULO = "<h3>Palavras características</h3>"


def _terms_table_rows(section: str) -> list[tuple[str, str, str]]:
    """Classe, forma e sinal de cada linha da tabela de palavras características."""
    table = section.split(TERMS_TITULO, 1)[1].split("<h3>", 1)[0]
    rows = re.findall(r"<tr>\s*(.*?)</tr>", table, flags=re.S)
    cells = [re.findall(r"<td>(.*?)</td>", row) for row in rows]
    return [(c[0], c[1], c[3]) for c in cells if c]


def test_build_report_lists_positive_terms_before_negative_in_csv_order(
    tmp_path: Path,
) -> None:
    # Arrange: + e - alternados entre as classes, como no CSV do run_chd
    terms = (TERMS_HEADER
             + "1;dose;12.0;+;6;6\n1;sono;9.0;-;0;5\n1;enjoo;7.0;+;5;6\n"
             + "2;mãe;11.0;+;6;6\n2;dose;8.0;-;0;6\n2;amor;5.0;+;4;5\n")

    # Act
    section = _chd_section_with_files(tmp_path, {"characteristic_terms.csv": terms})

    # Assert
    assert _terms_table_rows(section) == [
        ("1", "dose", "+"), ("1", "enjoo", "+"), ("2", "mãe", "+"),
        ("2", "amor", "+"), ("1", "sono", "-"), ("2", "dose", "-"),
    ]


def test_build_report_caps_the_terms_of_each_class_after_positive_first(
    tmp_path: Path,
) -> None:
    # Arrange: uma linha - no topo do CSV e 60 linhas + depois dela
    positives = "".join(f"1;f{i:02d};{100 - i}.0;+;5;5\n" for i in range(60))
    terms = TERMS_HEADER + "1;sono;101.0;-;0;9\n" + positives

    # Act
    section = _chd_section_with_files(tmp_path, {"characteristic_terms.csv": terms})

    # Assert: o teto da classe corta a linha -
    rows = _terms_table_rows(section)
    assert len(rows) == report.TERMOS_POR_CLASSE
    assert {sign for _, _, sign in rows} == {"+"}


def test_build_report_without_class_labels_file_omits_table(tmp_path: Path) -> None:
    # Act
    section = _chd_section_with_files(tmp_path, {})

    # Assert
    assert ROTULOS_TITULO not in section


def test_build_report_keeps_empty_label_and_form_na_as_text(tmp_path: Path) -> None:
    # Arrange: classe sem rótulo e a forma "na", que o pandas leria como ausente
    files = {
        "rotulos_classes.csv": "classe;n_uce;rotulo;termos\n"
                               "1;6;;\n"
                               "2;5;na;na\n",
    }

    # Act
    section = _chd_section_with_files(tmp_path, files)

    # Assert
    assert "NaN" not in section
    assert "<td>1</td>\n      <td>6</td>\n      <td></td>\n      <td></td>" in section
    assert "<td>na</td>" in section


def test_build_report_with_header_only_class_labels_shows_empty_message(
    tmp_path: Path,
) -> None:
    # Arrange: CHD sem divisão
    files = {"rotulos_classes.csv": "classe;n_uce;rotulo;termos\n"}

    # Act
    section = _chd_section_with_files(tmp_path, files)

    # Assert
    assert ROTULOS_TITULO in section
    assert f"<p class='muted'>{report.EMPTY_TABLE_MSG}</p>" in section
    assert "<table" not in section.split(ROTULOS_TITULO, 1)[1].split("<h3>", 1)[0]


# ---------------------------------------------------------------- emoções


def _write_emotions(out_dir: Path) -> None:
    """Grava o emotions.json de uma rodada das emoções."""
    emo = out_dir / "emotions"
    emo.mkdir()
    (emo / "emotions.json").write_text(json.dumps({
        "lexico": {"versao_syuzhet": "1.0.7", "n_multipalavra": 258},
        "contagem": {"n_tokens": 2395, "n_casados": 841},
    }), encoding="utf-8")


def test_build_report_emotions_describe_the_count_method(tmp_path: Path) -> None:
    """RN-12 O relatório diz o léxico, a contagem e os tokens casados."""
    # Arrange
    _write_emotions(tmp_path)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    secao = html.split("<h2>7. Emoções")[1].split("<h2>")[0]
    assert "syuzhet 1.0.7" in secao
    assert "por ocorrência" in secao
    assert "com acento" in secao
    assert "258 entradas multipalavra" in secao
    assert "841 de 2.395 tokens" in secao
    assert "emotions_auditoria_tokens.csv" in secao



def test_build_report_emotions_warn_that_the_audit_has_the_corpus_text(
    tmp_path: Path,
) -> None:
    """RN-10 O relatório avisa que a auditoria traz o texto do corpus."""
    # Arrange
    _write_emotions(tmp_path)

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    secao = html.split("<h2>7. Emoções")[1].split("<h2>")[0]
    assert "traz o texto do corpus" in secao
    assert "repositório" in secao
    assert "anexo público" in secao


def test_build_report_emotions_without_json_shows_only_the_figures(
    tmp_path: Path,
) -> None:
    # Arrange
    (tmp_path / "emotions").mkdir()
    (tmp_path / "emotions" / "emotions_overall.png").write_bytes(b"x")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    secao = html.split("<h2>7. Emoções")[1].split("<h2>")[0]
    assert "por ocorrência" not in secao


# ------------------------------------------------------- janela e centralidades
@pytest.mark.parametrize(("window", "text"), [
    (3, "janela de 3 posições"), (1, "janela de 1 posição"),
])
def test_build_report_shows_window_option(
    tmp_path: Path, window: int, text: str,
) -> None:
    """RN-22 A janela aparece nas opções da similitude, no singular com 1."""
    # Arrange
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "janela": window}

    # Act
    section = _simi_section(tmp_path, SIMI_NODES, comparison)

    # Assert
    assert f"<p class='muted'>Opções da similitude: {text}.</p>" in section


def test_build_report_warns_about_word_network_with_other_window(
    tmp_path: Path,
) -> None:
    """RN-20 RN-22 Rede da palavra sem a janela da rede padrão ganha aviso."""
    # Arrange: a rede padrão usou --janela 3, a da palavra não
    summary = {"forma": "ação", "n_vizinhos": 1, "grau": 1, "forca": 2.0,
               "vizinhos": [{"forma": "sonda", "peso": 2.0}], "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "n_forms": 2,
                  "janela": 3}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert ("<p class='warn'>Aviso: a rede da palavra é de outra rodada, com "
            "opções diferentes das da rede padrão (janela).</p>" in section)


def test_build_report_shows_window_of_word_network(tmp_path: Path) -> None:
    """RN-20 RN-22 A janela da rede da palavra entra nas opções dela."""
    # Arrange
    summary = {"forma": "ação", "janela": 3, "n_vizinhos": 1, "grau": 1,
               "forca": 2.0, "vizinhos": [{"forma": "sonda", "peso": 2.0}],
               "aviso": None}
    comparison = {**_louvain_comparison(0.5, 1.0, 20), "n_forms": 2,
                  "janela": 3}

    # Act
    section = _word_section(tmp_path, summary, comparison)

    # Assert
    assert ("sem limiar, 2 formas selecionadas, janela de 3 posições.</p>"
            in section)
    assert "outra rodada" not in section


#: Oito formas: cinco com intermediação positiva, uma abaixo do corte, uma com
#: zero e uma vazia (isolada).
CENTRALITIES = (
    "forma;grau;forca;intermediacao;proximidade;autovetor\n"
    "comida;3;5.0;0.25;0.6;1.0\n"
    "sonda;2;3.0;0.5;0.75;0.8\n"
    "febre;1;1.0;0.0;0.5;0.2\n"
    "dieta;2;2.0;0.125;0.6;0.4\n"
    "ação;2;2.0;0.5;0.6;0.4\n"
    "agua;2;2.0;0.0625;0.6;0.4\n"
    "leite;2;2.0;0.03125;0.6;0.4\n"
    "solo;0;0.0;;;0.0\n"
)


def _centralities_section(out_dir: Path, centralities: str | None) -> str:
    """Grava a pasta simi com as centralidades e devolve a seção 4."""
    simi = out_dir / "simi"
    simi.mkdir(parents=True)
    if centralities is not None:
        (simi / "simi_centralidades.csv").write_text(centralities,
                                                     encoding="utf-8")
    (simi / "simi_nodes.csv").write_text(SIMI_NODES, encoding="utf-8")
    (simi / "simi_comparison.json").write_text(
        json.dumps(_louvain_comparison(0.5, 1.0, 20)), encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    section = html.split("<h2>4. Análise de similitude</h2>", 1)[1]
    return section.split("<p class='muted'>Gerado", 1)[0]


def test_build_report_shows_five_forms_of_highest_betweenness(
    tmp_path: Path,
) -> None:
    """RN-23 As cinco formas de maior intermediação, com o empate na ordem."""
    # Act
    section = _centralities_section(tmp_path, CENTRALITIES)

    # Assert: sonda e ação empatam e ficam na ordem do arquivo
    assert ("<p class='muted'>Formas de maior intermediação: sonda (0,5), "
            "ação (0,5), comida (0,25), dieta (0,125), agua (0,0625).</p>"
            in section)
    assert "leite" not in section


@pytest.mark.parametrize("centralities", [
    None,
    "forma;grau;forca;intermediacao;proximidade;autovetor\n"
    "comida;1;2.0;;1.0;1.0\nsonda;1;2.0;;1.0;1.0\n",
    "forma;grau;forca;intermediacao;proximidade;autovetor\n"
    "comida;0;0.0;0.0;;1.0\nsonda;0;0.0;0.0;;1.0\nfebre;0;0.0;0.0;;1.0\n",
], ids=["sem_arquivo", "duas_formas", "sem_arestas"])
def test_build_report_without_positive_betweenness_has_no_line(
    tmp_path: Path, centralities: str | None,
) -> None:
    """RN-23 Sem o arquivo ou sem intermediação positiva, a linha não sai."""
    # Act
    section = _centralities_section(tmp_path, centralities)

    # Assert
    assert "intermediação" not in section


# ------------------------------------------------- auditoria da preparação

#: Forma que só aparece nas listas do auditoria_preparo.json.
FORMA_DA_LISTA = "zqxformadalista"


def _auditoria(ocorrencias: dict[str, int]) -> dict:
    """Auditoria mínima com as ocorrências dadas por motivo e uma forma listada."""
    motivos = {
        m: {"ocorrencias": n, "formas": 1 if n else 0} for m, n in ocorrencias.items()
    }
    motivos["stopword"]["mais_frequentes"] = [
        {"forma": FORMA_DA_LISTA, "ocorrencias": ocorrencias["stopword"]}]
    lista = [{"forma": FORMA_DA_LISTA, "ocorrencias": 1}]
    return {
        "itens_por_lista": 20,
        "tokens": {"total": 2395 + sum(ocorrencias.values()), "ativos": 2395},
        "motivos": motivos,
        "abaixo_do_min_freq": {"min_freq": 3, "formas": 0, "ocorrencias": 0},
        "uces": {"total": 71, "sem_forma_retida": 0},
        "sinonimos": {"ocorrencias": 149, "pares": 4, "mais_frequentes": [
            {"variante": FORMA_DA_LISTA, "canonico": "comer", "ocorrencias": 149}]},
        "expressoes": {
            "ocorrencias": 7,
            "usuario": {"ocorrencias": 5, "formas": 2, "mais_frequentes": lista},
            "lexico": {"ocorrencias": 2, "formas": 1, "mais_frequentes": lista},
        },
    }


def _secao_da_auditoria(out_dir: Path, auditoria: dict) -> str:
    """Seção 1 do relatório com o diagnóstico e a auditoria dados."""
    (out_dir / "prepared_diagnostics.json").write_text(
        json.dumps({"n_uce": 71}), encoding="utf-8")
    (out_dir / "auditoria_preparo.json").write_text(
        json.dumps(auditoria, ensure_ascii=False), encoding="utf-8")
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.split("<h2>1. Diagnóstico da preparação</h2>", 1)[1]


def test_build_report_shows_the_preparation_audit_table(tmp_path: Path) -> None:
    """RN-30 A tabela traz o total, os ativos, cada motivo, sinônimos e expressões."""
    # Arrange
    ocorrencias = {"anon": 3, "tamanho_minimo": 0, "stopword": 1442,
                   "adverbio": 0, "desconhecida": 2, "suplementar": 516}

    # Act
    secao = _secao_da_auditoria(tmp_path, _auditoria(ocorrencias))

    # Assert
    assert "<h3>Auditoria da preparação</h3>" in secao
    linhas = re.findall(r"<tr><td>([^<]*)</td><td>([^<]*)</td><td>([^<]*)</td></tr>",
                        secao)
    assert linhas == [
        ("tokens no total", "4.358", ""),
        ("tokens ativos", "2.395", ""),
        ("marcador de anonimização", "3", "1"),
        ("tamanho mínimo", "0", "0"),
        ("stopword", "1.442", "1"),
        ("advérbio", "0", "0"),
        ("forma desconhecida", "2", "1"),
        ("estado do lema não ativo", "516", "1"),
        ("sinônimos aplicados", "149", "4"),
        ("expressões fundidas", "7", "3"),
    ]


def test_build_report_audit_table_has_no_listed_form(tmp_path: Path) -> None:
    """RN-30 As listas de formas do arquivo não vão ao relatório."""
    # Arrange
    ocorrencias = dict.fromkeys(
        ("anon", "tamanho_minimo", "stopword", "adverbio", "desconhecida",
         "suplementar"), 1)

    # Act
    secao = _secao_da_auditoria(tmp_path, _auditoria(ocorrencias))

    # Assert
    assert FORMA_DA_LISTA not in secao
    assert "auditoria_preparo.json" in secao


def test_build_report_audit_note_says_which_lists_hold_only_counts(
    tmp_path: Path,
) -> None:
    """RN-30 A nota diz que a forma curta fora do dicionário só tem contagem."""
    # Arrange
    ocorrencias = dict.fromkeys(
        ("anon", "tamanho_minimo", "stopword", "adverbio", "desconhecida",
         "suplementar"), 1)

    # Act
    secao = _secao_da_auditoria(tmp_path, _auditoria(ocorrencias))

    # Assert
    assert "marcador de anonimização" in report.AUDIT_NOTE
    assert "formas curtas fora do dicionário" in report.AUDIT_NOTE
    assert report.AUDIT_NOTE in secao


def test_build_report_without_audit_file_omits_the_table(tmp_path: Path) -> None:
    """RN-30 Preparação de versão anterior, sem o arquivo, não ganha a tabela."""
    # Arrange
    (tmp_path / "prepared_diagnostics.json").write_text(
        json.dumps({"n_uce": 71}), encoding="utf-8")

    # Act
    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    # Assert
    assert "Auditoria da preparação" not in html


# ------------------------------------------------------- figuras novas (RF-06)

PONTO = b"\x89PNG\r\n\x1a\n"


def _por(pasta: Path, relativo: str, conteudo: str | bytes = PONTO) -> None:
    caminho = pasta / relativo
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_bytes(conteudo if isinstance(conteudo, bytes)
                        else conteudo.encode("utf-8"))


def _figuras(html: str) -> list[str]:
    """Texto alternativo de cada figura do relatório, na ordem da página."""
    return re.findall(r"<img[^>]*alt=[\"']([^\"']*)", html)


def test_build_report_shows_the_new_figures_in_their_sections(tmp_path: Path) -> None:
    """RF-06 Cada figura nova fica na seção dela, antes da tabela."""
    _por(tmp_path, "uce_meta.csv", "uce_id;uci_id;tema\na;A;x\n")
    _por(tmp_path, "chd/comparison.json", json.dumps({
        "n_uce": 4, "python": {"n_classes": 2, "class_sizes": {"1": 2, "2": 2}},
        "stability": {"stability": 0.5, "n_runs": 8, "within_class_coassoc": 0.9,
                      "between_class_coassoc": 0.1}}))
    _por(tmp_path, "chd/characteristic_terms.csv",
         "classe;forma;qui2;sinal;n_classe;n_total\n1;dor;9;+;2;2\n")
    _write_skipped_afc(tmp_path)
    _por(tmp_path, "lda/lda_topics_py.csv", "topico;rank;forma;peso\n1;1;casa;3\n")
    _write_kwic(tmp_path, "comida", HEADER + "A1;x;a;comida;b\n")
    _por(tmp_path, "embeddings/topicos_embeddings_rotulos.csv",
         "topico;n_uce;rotulo;termos\n1;4;dor / casa;x\n")
    for nome in ("chd/palavras_das_classes.png", "chd/estabilidade_pares.png",
                 "afc_spec/specificities_tema.png", "lda/lda_palavras.png",
                 "lda/lda_topicos_por_tema.png", "kwic/kwic_comida_lemma.png",
                 "embeddings/topicos_embeddings_similaridade.png"):
        _por(tmp_path, nome)

    html = report.build_report(tmp_path).read_text(encoding="utf-8")

    assert _figuras(html) == [
        "estabilidade por par de classes", "palavras características de cada classe",
        "especificidades de tema", "palavras de cada tópico",
        "peso médio dos tópicos por tema", "ocorrências em cada documento",
        "semelhança entre os tópicos"]
    assert report.TITULO_EMBEDDINGS in html


def test_build_report_leaves_out_the_pairs_without_stability(tmp_path: Path) -> None:
    """RF-06 Sem a medida na rodada, a figura que sobrou na pasta não entra."""
    _por(tmp_path, "chd/comparison.json", json.dumps({
        "n_uce": 4, "python": {"n_classes": 2, "class_sizes": {"1": 2, "2": 2}}}))
    _por(tmp_path, "chd/estabilidade_pares.png")
    html = report.build_report(tmp_path).read_text(encoding="utf-8")
    assert _figuras(html) == []


def test_build_report_without_embeddings_has_no_section(tmp_path: Path) -> None:
    """A etapa fora da análise completa não deixa título vazio."""
    html = report.build_report(tmp_path).read_text(encoding="utf-8")
    assert report.TITULO_EMBEDDINGS not in html
