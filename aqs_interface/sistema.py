"""Diálogos e janelas do macOS: escolher pasta e mostrar no Finder."""

from __future__ import annotations

import subprocess
import threading
from pathlib import Path

from .erros import Conflito, ErroInterface, RequisicaoInvalida

TIPOS = {"pasta": "choose folder", "arquivo": "choose file"}
TITULO_PADRAO = "Escolha a pasta"
#: Código do AppleScript para o diálogo cancelado pelo usuário.
CANCELADO = "-128"
TEMPO_DO_DIALOGO = 600
TEMPO_DO_FINDER = 15
MSG_SEM_DIALOGO = (
    "O diálogo do Finder não abriu. Escreva o caminho da pasta no campo."
)

_DIALOGO = threading.Lock()


def escolher(titulo: str | None = None, tipo: str = "pasta") -> str | None:
    """Abre o diálogo do Finder e espera a escolha.

    Args:
        titulo: frase mostrada no diálogo.
        tipo: ``pasta`` ou ``arquivo``.

    Returns:
        O caminho escolhido, ou None se o usuário cancelou.

    Raises:
        RequisicaoInvalida: se o tipo não existe.
        Conflito: se já há um diálogo aberto.
        ErroInterface: se o diálogo não abriu.
    """
    if tipo not in TIPOS:
        raise RequisicaoInvalida("O tipo precisa ser 'pasta' ou 'arquivo'.")
    if not _DIALOGO.acquire(blocking=False):
        raise Conflito("Já há uma janela de escolha aberta. Use essa janela.")
    try:
        # o título vai como argumento, nunca dentro do script
        resposta = subprocess.run(
            ["osascript", "-e", "on run argv", "-e", "activate", "-e",
             f"POSIX path of ({TIPOS[tipo]} with prompt (item 1 of argv))",
             "-e", "end run", titulo or TITULO_PADRAO],
            capture_output=True, text=True, timeout=TEMPO_DO_DIALOGO, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as erro:
        raise ErroInterface(MSG_SEM_DIALOGO) from erro
    finally:
        _DIALOGO.release()
    if resposta.returncode != 0:
        if CANCELADO in resposta.stderr:
            return None
        raise ErroInterface(MSG_SEM_DIALOGO)
    caminho = resposta.stdout.rstrip("\n")
    return caminho.rstrip("/") or caminho


def revelar(caminho: Path) -> None:
    """Mostra um arquivo ou uma pasta no Finder.

    Args:
        caminho: caminho real, já conferido.

    Raises:
        ErroInterface: se o Finder não respondeu.
    """
    try:
        subprocess.run(["open", "-R", str(caminho)], capture_output=True,
                       timeout=TEMPO_DO_FINDER, check=True)
    except (OSError, subprocess.SubprocessError) as erro:
        raise ErroInterface("O Finder não respondeu. Tente de novo.") from erro
