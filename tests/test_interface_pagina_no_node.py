# Requisitos: RF-04, RF-05
"""Comportamento dos módulos da página, no Node e sem navegador."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

PASTA = Path(__file__).resolve().parent / "interface_pagina"
ROTEIROS = sorted(PASTA.glob("*.test.mjs"))
NODE = shutil.which("node")
#: Primeira versão que lê módulo ES em arquivo .js sem package.json.
NODE_MINIMO = 22
LIMITE_EM_SEGUNDOS = 60


def _versao_do_node() -> int:
    """Número principal da versão do Node, ou 0 quando ele não existe."""
    if NODE is None:
        return 0
    saida = subprocess.run([NODE, "--version"], capture_output=True, text=True,
                           check=False, timeout=LIMITE_EM_SEGUNDOS).stdout
    achado = re.match(r"v(\d+)", saida)
    return int(achado.group(1)) if achado else 0


@pytest.mark.skipif(_versao_do_node() < NODE_MINIMO, reason="precisa do Node 22")
@pytest.mark.parametrize("roteiro", ROTEIROS, ids=lambda p: p.stem)
def test_modulos_da_pagina(roteiro: Path) -> None:
    feito = subprocess.run(
        [str(NODE), "--test", "--test-force-exit", "--test-reporter=spec", str(roteiro)],
        capture_output=True, text=True, check=False, timeout=LIMITE_EM_SEGUNDOS)
    assert feito.returncode == 0, feito.stdout + feito.stderr
