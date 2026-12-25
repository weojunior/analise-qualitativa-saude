"""Passos e hora do fim de uma tarefa que ficou sem quem a acompanhasse.

O registro da tarefa só é gravado no começo e no fim. Quando a interface cai no
meio, o que de fato terminou está na saída copiada (``registros/<id>.log``) e nos
manifestos das análises.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from . import catalogo, registros
from .analises import ler_manifestos
from .execucao import _seguir_passo
from .preparo import ler_data_do_arquivo, ler_iso
from .rodadas import PASTA_DA_SAIDA


def reconstruir_passos(pasta: Path, registro: dict[str, Any]) -> list[dict[str, Any]]:
    """Diz em que ponto cada passo da tarefa parou.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: registro que ficou aberto.

    Returns:
        Uma cópia dos passos: concluído, falhou, cancelado (o que estava em curso)
        ou não rodou.
    """
    passos = [dict(p) for p in registro.get("passos", [])]
    if registro.get("comando") == catalogo.ANALISE_COMPLETA:
        for linha in _ler_linhas(pasta / f"{registro['id']}.log"):
            _seguir_passo(passos, linha.strip())
    feitas = {p.get("analise") for p in passos
              if p["situacao"] == registros.PASSO_CONCLUIDO}
    for passo in passos:
        if passo["situacao"] == registros.PASSO_PENDENTE:
            passo["situacao"] = registros.PASSO_NAO_RODOU
        elif passo["situacao"] == registros.PASSO_RODANDO:
            # o processo pode ter terminado este passo depois que a interface caiu
            terminou = (passo.get("analise") not in feitas and _conferir_manifesto(
                pasta.parent / PASTA_DA_SAIDA, passo.get("analise"),
                registro.get("inicio")))
            passo["situacao"] = (registros.PASSO_CONCLUIDO if terminou
                                 else registros.PASSO_CANCELADO)
    return passos


def achar_fim(pasta: Path, registro: dict[str, Any]) -> str | None:
    """Acha a hora da última notícia da tarefa.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: registro que ficou aberto.

    Returns:
        A data em ISO: a da última linha copiada, ou a do começo, sem ela.
    """
    comeco = registro.get("inicio") or registro.get("criada_em")
    try:
        ultima = ler_data_do_arquivo(pasta / f"{registro['id']}.log")
    except OSError:
        return comeco
    antes, depois = ler_iso(comeco), ler_iso(ultima)
    return comeco if antes and depois and depois < antes else ultima


def _ler_linhas(caminho: Path) -> list[str]:
    try:
        return caminho.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def _conferir_manifesto(saida: Path, analise: str | None, inicio: Any) -> bool:
    """Se a análise gravou o manifesto, que sai por último, depois do começo."""
    comeco = ler_iso(inicio)
    comando = next((c for c in catalogo.listar_comandos()
                    if c["id"] == analise), None)
    if comeco is None or comando is None:
        return False
    return any(ler_iso(m["data"]) >= comeco for m in ler_manifestos(saida, comando))
