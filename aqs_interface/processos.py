"""Processo filho em grupo próprio, para encerrar também os netos (o R)."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path

ESPERA_DO_TERMINO = 3.0
INTERVALO = 0.05


def abrir(
    argumentos: list[str], pasta: Path, variaveis: dict[str, str],
) -> subprocess.Popen[str]:
    """Abre um processo com a saída e o erro na mesma leitura.

    Args:
        argumentos: programa e argumentos, sem shell.
        pasta: pasta de trabalho.
        variaveis: variáveis de ambiente.

    Returns:
        O processo, líder de um grupo só dele.
    """
    return subprocess.Popen(
        argumentos, cwd=pasta, env=variaveis, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", start_new_session=True,
    )


def encerrar_grupo(processo: subprocess.Popen[str]) -> None:
    """Encerra o processo e tudo que ele abriu.

    Pede o término, espera e depois força. O grupo pode seguir vivo depois do
    líder, então a conferência é pelo grupo.

    Args:
        processo: processo aberto por ``abrir``.
    """
    _sinalizar(processo.pid, signal.SIGTERM)
    limite = time.monotonic() + ESPERA_DO_TERMINO
    while time.monotonic() < limite:
        processo.poll()
        if not _sinalizar(processo.pid, 0):
            return
        time.sleep(INTERVALO)
    _sinalizar(processo.pid, signal.SIGKILL)


def _sinalizar(grupo: int, sinal: int) -> bool:
    """Manda o sinal ao grupo e diz se ainda havia alguém nele."""
    try:
        os.killpg(grupo, sinal)
    except (ProcessLookupError, PermissionError):
        # no macOS, grupo só com processo já encerrado dá PermissionError
        return False
    return True
