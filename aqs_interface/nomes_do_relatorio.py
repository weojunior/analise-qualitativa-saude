"""Nomes das classes que entram no relatório.

O ``report.py`` lê os nomes de um arquivo, que só vale para a divisão em classes
gravada nele. A interface guarda os nomes do último relatório, para dizer se a
pessoa mudou algum depois. A comparação é pelos nomes, e não pela data, porque o
relógio do computador pode andar para trás.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import rodadas
from .arquivos import gravar_json, ler_json
from .leitura import ler_nomes_dados
from .rodadas import Rodada

OPCAO = "--nomes-classes"
RELATORIO = "report.html"
#: O que o ``report.py`` lê, e o que entrou no último relatório.
ARQUIVO = "nomes_das_classes.json"
USADOS = "nomes_no_relatorio.json"


def montar_argumentos(rodada: Rodada, script: Path) -> list[str]:
    """Monta a opção dos nomes, se há nome e o relatório a conhece.

    Args:
        rodada: rodada da interface.
        script: caminho do ``report.py``.

    Returns:
        A opção e o arquivo, ou vazio.
    """
    if not ler_nomes_dados(rodada) or OPCAO not in script.read_text(encoding="utf-8"):
        return []
    return [OPCAO, str(rodada.pasta / ARQUIVO)]


def gravar(rodada: Rodada, argumentos: list[str]) -> dict[str, Any] | None:
    """Grava os nomes de agora, se o comando vai ler o arquivo.

    Args:
        rodada: rodada da interface.
        argumentos: linha de comando do relatório.

    Returns:
        ``divisao`` e ``nomes`` como foram gravados, ou None.
    """
    if OPCAO not in argumentos:
        return None
    nomes = {"divisao": rodadas.identificar_divisao(rodada),
             "nomes": ler_nomes_dados(rodada)}
    gravar_json(rodada.pasta / ARQUIVO, nomes)
    return nomes


def ler_marca(rodada: Rodada) -> int | None:
    """Data exata do relatório, para notar a troca.

    Args:
        rodada: rodada.

    Returns:
        A data em nanossegundos, ou None sem relatório.
    """
    caminho = rodada.saida / RELATORIO
    return caminho.stat().st_mtime_ns if caminho.is_file() else None


def registrar(rodada: Rodada, usados: dict[str, Any] | None) -> None:
    """Guarda com que nomes o relatório novo saiu.

    Args:
        rodada: rodada da interface.
        usados: resultado de ``gravar``, ou None se saiu sem nomes.
    """
    gravar_json(rodada.pasta / USADOS, usados or {"divisao": None, "nomes": {}})


def conferir_faltando(rodada: Rodada) -> bool:
    """Diz se o relatório da pasta é de antes do último nome.

    Args:
        rodada: rodada.

    Returns:
        True se há relatório e os nomes de agora não são os que entraram nele.
    """
    if rodada.do_terminal or ler_marca(rodada) is None:
        return False
    usados = ler_json(rodada.pasta / USADOS)
    antes = usados.get("nomes") if isinstance(usados, dict) else None
    return ler_nomes_dados(rodada) != (antes or {})
