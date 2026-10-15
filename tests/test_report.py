"""Testes do report.py: seção KWIC de termo com e sem ocorrências."""

from __future__ import annotations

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
