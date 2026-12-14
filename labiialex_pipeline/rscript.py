"""Chamada ao Rscript que trata o executável ausente como falha do R.

Sem o Rscript no PATH, ``subprocess.run`` levanta ``FileNotFoundError`` antes de
o script olhar o resultado. Aqui a ausência vira um processo com código 127, o
mesmo do shell para comando não encontrado, e cada script segue pelo caminho que
já trata a falha do R: CHD, AFC, similitude e LDA continuam só em Python, e
emoções termina com a própria mensagem de falha. A distância de Labbé não usa
o R.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

RSCRIPT = "Rscript"

#: Código de saída do shell para comando não encontrado.
RC_NOT_FOUND = 127

MSG_NOT_FOUND = "Rscript não encontrado no PATH."


def run_rscript(*args: str | Path) -> subprocess.CompletedProcess[str]:
    """Roda o Rscript com os argumentos e captura a saída como texto.

    Args:
        *args: caminho do script R seguido dos argumentos dele.

    Returns:
        O processo concluído. Sem Rscript no PATH, um processo com código
        ``RC_NOT_FOUND``, stdout vazio e ``MSG_NOT_FOUND`` no stderr.
    """
    command = [RSCRIPT, *map(str, args)]
    try:
        return subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8",
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(command, RC_NOT_FOUND, "", MSG_NOT_FOUND)
