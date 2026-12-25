"""Processo filho em grupo próprio, para encerrar também os netos (o R)."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ESPERA_DO_TERMINO = 3.0
INTERVALO = 0.05
TEMPO_DO_PS = 10
#: Hora de início e comando, sem cortar a linha.
CAMPOS_DO_PS = "lstart=,command="
#: ``lstart`` tem sempre este tamanho: "Thu Dec 24 10:00:00 2026".
TAMANHO_DO_INICIO = 24
#: Nome da codificação em cada sistema. Com um nome que ele não tem, o ``ps``
#: troca o acento do caminho por outro sinal.
CODIFICACAO = "UTF-8" if sys.platform == "darwin" else "C.UTF-8"
#: A hora sai igual em qualquer língua e fuso, e o acento do caminho, inteiro.
AMBIENTE_DO_PS = {"LC_ALL": "", "LC_TIME": "C", "LC_CTYPE": CODIFICACAO,
                  "TZ": "UTC"}
#: PIDs do sistema, e valores que mandariam o sinal a mais de um grupo.
MENOR_PID = 2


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


def identificar(pid: int, argumentos: list[str]) -> dict[str, Any]:
    """Descreve um processo para reconhecê-lo em outra sessão.

    Args:
        pid: número do processo, que é também o do grupo.
        argumentos: programa e argumentos com que foi aberto.

    Returns:
        ``pid``, ``inicio`` (hora do sistema, ou None se já terminou) e
        ``comando``.
    """
    lido = _consultar(pid)
    return {"pid": pid, "inicio": lido[0] if lido else None, "comando": argumentos}


def conferir_vivo(ficha: Any) -> bool:
    """Diz se o processo da ficha ainda roda, e se é mesmo ele.

    O sistema dá o número de um processo encerrado a outro programa. Por isso a
    hora de início e o comando também precisam bater. Se o líder morreu e o grupo
    dele não, um dos que sobraram precisa citar um caminho do comando.

    Args:
        ficha: resultado de ``identificar``, ou o que veio do arquivo.

    Returns:
        True só se o número, a hora e o comando são os da ficha, ou se um filho
        dele ainda roda.
    """
    if not isinstance(ficha, dict):
        return False
    pid, inicio, comando = (ficha.get(c) for c in ("pid", "inicio", "comando"))
    if type(pid) is not int or pid < MENOR_PID or not inicio:
        return False
    if not isinstance(comando, list) or len(comando) < 2:
        return False
    lido = _consultar(pid)
    if lido is None:
        return _conferir_filhos(pid, comando[1:])
    # o macOS troca o caminho do Python pelo do programa, então só os argumentos
    return (lido[0] == inicio
            and lido[1].endswith(" ".join(map(str, comando[1:]))))


def encerrar_orfao(ficha: Any) -> None:
    """Encerra o grupo de um processo que sobrou de outra sessão.

    Args:
        ficha: ficha gravada quando ele foi aberto. Se o processo de hoje não é
            o dela, nada acontece.
    """
    if conferir_vivo(ficha):
        _encerrar(ficha["pid"])


def encerrar_grupo(processo: subprocess.Popen[str]) -> None:
    """Encerra o processo e tudo que ele abriu.

    Pede o término, espera e depois força. O grupo pode seguir vivo depois do
    líder, então a conferência é pelo grupo.

    Args:
        processo: processo aberto por ``abrir``.
    """
    _encerrar(processo.pid, processo)


def _encerrar(grupo: int, processo: subprocess.Popen[str] | None = None) -> None:
    """Pede o término do grupo, espera e força. Recolhe o filho, se for um."""
    _sinalizar(grupo, signal.SIGTERM)
    limite = time.monotonic() + ESPERA_DO_TERMINO
    while time.monotonic() < limite:
        if processo is not None:
            processo.poll()
        if not _sinalizar(grupo, 0):
            return
        time.sleep(INTERVALO)
    _sinalizar(grupo, signal.SIGKILL)


def _conferir_filhos(grupo: int, argumentos: list[Any]) -> bool:
    """Se sobrou no grupo um processo que usa um caminho do comando do líder."""
    if not _sinalizar(grupo, 0):
        return False
    caminhos = [str(a) for a in argumentos if str(a).startswith("/")]
    linhas = (linha.split(maxsplit=1) for linha in _rodar_ps(
        "-A", "-o", "pgid=,command=").splitlines())
    return any(partes[0] == str(grupo) and any(c in partes[1] for c in caminhos)
               for partes in linhas if len(partes) == 2)


def _consultar(pid: int) -> tuple[str, str] | None:
    """Hora de início e comando de um processo, ou None se ele não existe."""
    linha = _rodar_ps("-o", CAMPOS_DO_PS, "-p", str(pid)).strip()
    if not linha:
        return None
    return linha[:TAMANHO_DO_INICIO], linha[TAMANHO_DO_INICIO:].strip()


def _rodar_ps(*opcoes: str) -> str:
    """Saída do ``ps`` sem cortar a linha, vazia se ele não respondeu."""
    try:
        return subprocess.run(
            ["ps", "-ww", *opcoes], capture_output=True, text=True,
            errors="replace", check=False, timeout=TEMPO_DO_PS,
            env={**os.environ, **AMBIENTE_DO_PS}).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _sinalizar(grupo: int, sinal: int) -> bool:
    """Manda o sinal ao grupo e diz se ainda havia alguém nele."""
    try:
        os.killpg(grupo, sinal)
    except (ProcessLookupError, PermissionError):
        # no macOS, grupo só com processo já encerrado dá PermissionError
        return False
    return True
