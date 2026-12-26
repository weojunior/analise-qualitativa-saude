# Requisitos: RN-54
"""Confere que os arquivos de fábrica não trazem dado de pessoa ou de lugar."""

from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
LISTA = RAIZ / "config_med" / "stopwords.txt"


@pytest.mark.parametrize("nome", ["barretos", "paulo"])
def test_stopword_list_has_no_name_from_a_single_study(nome: str) -> None:
    """RN-54 A lista de fábrica serve a qualquer estudo, sem nome próprio."""
    palavras = LISTA.read_text(encoding="utf-8").split()
    assert "achar" in palavras
    assert nome not in palavras


def test_citation_file_has_no_email() -> None:
    """RN-54 O campo é opcional no CFF, e o ORCID já identifica o autor."""
    citacao = (RAIZ / "CITATION.cff").read_text(encoding="utf-8")
    assert "orcid:" in citacao
    assert "@" not in citacao
