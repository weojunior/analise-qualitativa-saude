"""Confere a tabela que um script R deveria gravar.

Usada pela similitude (``run_simi.py``) e pela LDA (``run_lda.py``), que seguem
só com o Python quando o R falha.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def r_gravou_dados(proc: subprocess.CompletedProcess[str], saida: Path) -> bool:
    """Indica se o R terminou com código 0 e gravou uma tabela com dados.

    Args:
        proc: processo do Rscript.
        saida: CSV que o script R deveria gravar, com cabeçalho.

    Returns:
        Verdadeiro só com código 0 e o arquivo com o cabeçalho e pelo menos
        uma linha de dados.
    """
    if proc.returncode != 0 or not saida.is_file():
        return False
    linhas = [ln for ln in saida.read_bytes().splitlines() if ln.strip()]
    return len(linhas) > 1
