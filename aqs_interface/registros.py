"""Registro em arquivo de cada tarefa: ``registros/<id>.json`` e ``.log``."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Any

from .arquivos import gravar_json, ler_json

NA_FILA = "na_fila"
RODANDO = "rodando"
CONCLUIDA = "concluida"
FALHOU = "falhou"
CANCELADA = "cancelada"
VIVAS = (NA_FILA, RODANDO)

PASSO_PENDENTE = "pendente"
PASSO_RODANDO = "rodando"
PASSO_CONCLUIDO = "concluido"
PASSO_FALHOU = "falhou"
PASSO_CANCELADO = "cancelado"
PASSO_NAO_RODOU = "nao_rodou"

MSG_INTERROMPIDA = (
    "A interface foi fechada antes do fim desta tarefa. Rode de novo."
)


def gravar(pasta: Path, registro: dict[str, Any]) -> None:
    """Grava o registro de uma tarefa.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: dados da tarefa, com ``id``.
    """
    gravar_json(pasta / f"{registro['id']}.json", registro)


def listar(pasta: Path, vivas: Collection[str] = ()) -> list[dict[str, Any]]:
    """Lê os registros de uma rodada, do mais novo ao mais antigo.

    Args:
        pasta: pasta ``registros/`` da rodada.
        vivas: ids das tarefas que estão na fila ou rodando agora. Registro
            aberto que não está entre elas é de uma sessão interrompida.

    Returns:
        Os registros legíveis.
    """
    if not pasta.is_dir():
        return []
    registros = []
    for caminho in pasta.glob("*.json"):
        dados = ler_json(caminho)
        if not isinstance(dados, dict) or "id" not in dados:
            continue
        if dados.get("situacao") in VIVAS and dados["id"] not in vivas:
            dados = _fechar_interrompida(dados)
        registros.append(dados)
    # a ordem vale mais que a data, porque o relógio pode andar para trás
    return sorted(registros, reverse=True,
                  key=lambda r: (r.get("ordem") or 0, r["id"]))


def numerar(pasta: Path) -> int:
    """Número da próxima tarefa da rodada.

    Args:
        pasta: pasta ``registros/`` da rodada.

    Returns:
        Um a mais que o maior número gravado.
    """
    return 1 + max((r.get("ordem") or 0 for r in listar(pasta)), default=0)


def _fechar_interrompida(registro: dict[str, Any]) -> dict[str, Any]:
    """Marca como falha o registro que ficou aberto."""
    passos = [
        {**p, "situacao": PASSO_FALHOU} if p.get("situacao") == PASSO_RODANDO else p
        for p in registro.get("passos", [])
    ]
    fim = registro.get("fim") or registro.get("inicio") or registro.get("criada_em")
    return {**registro, "situacao": FALHOU, "mensagem": MSG_INTERROMPIDA,
            "passos": passos, "fim": fim}
