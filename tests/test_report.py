"""Testes do report.py: seção KWIC sem ocorrências e seção da AFC pulada."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import report

HEADER = "uci_id;tema;esquerda;palavra;direita\n"
NO_OCCURRENCE = "Nenhuma ocorrência"


def _write_kwic(out_dir: Path, term: str, content: str) -> None:
    kwic = out_dir / "kwic"
    kwic.mkdir(parents=True)
    (kwic / f"kwic_{term}.csv").write_text(content, encoding="utf-8")


def _kwic_section(out_dir: Path, term: str) -> str:
    html = report.build_report(out_dir).read_text(encoding="utf-8")
    return html.split(f"<h3>{term}</h3>", 1)[1]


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
    nodes = "forma;frequencia;comunidade\ncomida;3;0\nsonda;2;1\n"
    comparison = {"index": "cooccurrence", "n_communities": 2,
                  "community_algorithm": "louvain", "community_warning": None}

    # Act
    section = _simi_section(tmp_path, nodes, comparison)

    # Assert
    assert "2 comunidades; índice 'cooccurrence'." in section
    assert "formas (top)" in section
    assert "class='warn'" not in section
