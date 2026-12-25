"""Registro em arquivo de cada tarefa: ``registros/<id>.json`` e ``.log``."""

from __future__ import annotations

from collections.abc import Collection
from pathlib import Path
from typing import Any

from labiialex_pipeline.manifesto import agora_iso

from . import processos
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
#: A única frase sobre o que vale de uma tarefa com vários passos que parou.
MSG_O_QUE_VALE = "Vale o que já terminou. O resto precisa rodar de novo."
MSG_COMPLETA_INTERROMPIDA = (
    f"A interface foi fechada antes do fim desta tarefa. {MSG_O_QUE_VALE}"
)
MSG_ORFA_ENCERRADA = f"Tarefa de antes encerrada. {MSG_O_QUE_VALE}"

#: Registros finais que o disco cheio não deixou gravar, pelo arquivo.
_POR_GRAVAR: dict[Path, dict[str, Any]] = {}


def gravar(pasta: Path, registro: dict[str, Any]) -> None:
    """Grava o registro de uma tarefa.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: dados da tarefa, com ``id``.
    """
    gravar_json(pasta / f"{registro['id']}.json", registro)


def fechar(pasta: Path, registro: dict[str, Any]) -> None:
    """Grava o registro final, ou o guarda na memória para gravar depois.

    Sem isso, a tarefa que parou com o disco cheio apareceria como se a
    interface tivesse sido fechada.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: dados da tarefa já terminada.
    """
    try:
        gravar(pasta, registro)
    except OSError:
        if pasta.is_dir():
            _POR_GRAVAR[pasta / f"{registro['id']}.json"] = registro


def _ler(caminho: Path) -> Any:
    """Lê um registro, e antes tenta gravar o que ficou na memória."""
    pendente = _POR_GRAVAR.get(caminho)
    if pendente is None:
        return ler_json(caminho)
    try:
        gravar(caminho.parent, pendente)
        _POR_GRAVAR.pop(caminho, None)
    except OSError:
        pass  # o disco segue cheio, e a memória tem o que mostrar
    return pendente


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
        dados = _ler(caminho)
        # o id vira nome de arquivo, então precisa ser o deste
        if not _conferir_forma(dados) or dados["id"] != caminho.stem:
            continue
        if dados.get("situacao") in VIVAS and dados["id"] not in vivas:
            dados = _fechar_interrompida(pasta, dados)
        registros.append(dados)
    # a ordem vale mais que a data, porque o relógio pode andar para trás
    return sorted(registros, reverse=True,
                  key=lambda r: (r.get("ordem") or 0, r["id"]))


def achar_orfa(pasta: Path, vivas: Collection[str]) -> dict[str, Any] | None:
    """Acha a tarefa de outra sessão cujo processo ainda roda.

    Args:
        pasta: pasta ``registros/`` da rodada.
        vivas: ids das tarefas desta sessão.

    Returns:
        O registro como está no arquivo, ou None.
    """
    if not pasta.is_dir():
        return None
    for caminho in sorted(pasta.glob("*.json")):
        dados = ler_json(caminho)
        if (isinstance(dados, dict) and dados.get("situacao") == RODANDO
                and dados.get("id") == caminho.stem and caminho.stem not in vivas
                and processos.conferir_vivo(dados.get("processo"))):
            return dados
    return None


def encerrar_orfa(pasta: Path, registro: dict[str, Any]) -> None:
    """Encerra o processo de uma tarefa de outra sessão e fecha o registro.

    Args:
        pasta: pasta ``registros/`` da rodada.
        registro: resultado de ``achar_orfa``.
    """
    processos.encerrar_orfao(registro.get("processo"))
    # aqui dentro porque o módulo importa este
    from .interrompidas import reconstruir_passos
    gravar(pasta, {**registro, "situacao": CANCELADA,
                   "passos": reconstruir_passos(pasta, registro),
                   "mensagem": MSG_ORFA_ENCERRADA, "fim": agora_iso(),
                   "processo": None})


def marcar_devolvida(pasta: Path, identificador: str) -> None:
    """Fecha o registro de uma tarefa morta cujo resultado de antes voltou.

    Args:
        pasta: pasta ``registros/`` da rodada.
        identificador: id da tarefa.
    """
    registro = ler_json(pasta / f"{identificador}.json")
    if _conferir_forma(registro) and registro["id"] == identificador:
        if registro["situacao"] in VIVAS:
            registro = _fechar_interrompida(pasta, registro)
        gravar(pasta, {**registro, "devolvida": True})


def numerar(pasta: Path) -> int:
    """Número da próxima tarefa da rodada.

    Args:
        pasta: pasta ``registros/`` da rodada.

    Returns:
        Um a mais que o maior número gravado.
    """
    return 1 + max((r.get("ordem") or 0 for r in listar(pasta)), default=0)


def _conferir_forma(dados: Any) -> bool:
    """Se o arquivo tem o que a tela precisa. O resto pode ser de outra versão."""
    if not isinstance(dados, dict) or not isinstance(dados.get("ordem", 0), int):
        return False
    passos = dados.get("passos", [])
    return (all(isinstance(dados.get(c), str) for c in ("id", "comando", "situacao"))
            and isinstance(passos, list)
            and all(isinstance(p, dict) and "situacao" in p for p in passos))


def _fechar_interrompida(pasta: Path, registro: dict[str, Any]) -> dict[str, Any]:
    """Marca como falha o registro que ficou aberto, com o que terminou de fato."""
    # aqui dentro porque o módulo importa este
    from .interrompidas import achar_fim, reconstruir_passos
    passos = reconstruir_passos(pasta, registro)
    return {**registro, "situacao": FALHOU, "passos": passos,
            "mensagem": (MSG_COMPLETA_INTERROMPIDA if len(passos) > 1
                         else MSG_INTERROMPIDA),
            "fim": registro.get("fim") or achar_fim(pasta, registro)}
