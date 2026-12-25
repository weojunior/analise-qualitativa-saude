# Requisitos: RNF-08
"""O texto das figuras é literal em todo script que desenha."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
QUEM_DESENHA = sorted(
    p.relative_to(RAIZ).as_posix()
    for p in (*RAIZ.glob("run_*.py"), *RAIZ.glob("labiialex_pipeline/*.py"))
    if re.search(r"^\s*import matplotlib$", p.read_text(encoding="utf-8"), re.M))

@pytest.mark.parametrize("script", QUEM_DESENHA)
def test_every_script_that_draws_keeps_the_dollar_sign(script: str) -> None:
    """Dois cifrões num nome sumiam da figura, lidos como fórmula.

    O teste lê o código porque a opção vale para o processo inteiro: num só
    pytest, um script que a liga esconderia o que não a liga.
    """
    codigo = (RAIZ / script).read_text(encoding="utf-8")
    ligado = 'matplotlib.rcParams["text.parse_math"] = False'
    assert ligado in codigo
    assert codigo.index(ligado) < codigo.index("import matplotlib.pyplot")
