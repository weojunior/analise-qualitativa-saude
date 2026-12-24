"""Listas de uma rodada: o que está nelas e o que mudou desde a preparação."""

from __future__ import annotations

from typing import Any

from labiialex_pipeline.manifesto import sha256_arquivo

from . import listas
from .arquivos import ler_json
from .erros import Conflito
from .preparo import MANIFESTO_DO_PREPARO, ler_caminho
from .rodadas import (
    CHAVE_DA_LISTA,
    MSG_TERMINAL,
    PASTA_DAS_LISTAS,
    TRAVA,
    Rodada,
    achar_lista,
    ler_lista,
    ler_motivo_congelada,
)


def descrever(rodada: Rodada, lista: str) -> dict[str, Any]:
    """Descreve uma lista, com o que mudou desde a última preparação.

    Args:
        rodada: rodada.
        lista: ``stopwords``, ``sinonimos`` ou ``expressoes``.

    Returns:
        A resposta da rota de listas.
    """
    lida = ler_lista(rodada, lista)
    preparada = rodada.preparada
    aplicada = _ler_aplicada(rodada, lista, lida) if preparada else listas.Lista()
    usados = {listas.identificar_item(lista, i) for i in aplicada.itens}
    return {
        "lista": lista,
        "itens": [{**i, "aplicada": listas.identificar_item(lista, i) in usados}
                  for i in lida.itens],
        "total": len(lida.itens),
        "editavel": ler_motivo_congelada(rodada) is None,
        "comentarios": lida.comentarios,
        "problemas": lida.problemas,
        "preparada": preparada,
        "pendentes": (listas.comparar(lista, aplicada.itens, lida.itens)
                      if preparada else {"incluir": [], "retirar": []}),
    }


def gravar(
    rodada: Rodada, lista: str, itens: list[dict[str, Any]],
    comentarios: list[str] | None = None,
) -> None:
    """Grava uma lista da rodada.

    Args:
        rodada: rodada da interface, sem análise.
        lista: nome da lista.
        itens: a lista inteira.
        comentarios: linhas de comentário, ou None para manter as atuais.

    Raises:
        Conflito: se a rodada é do terminal ou já tem análise.
        DadosInvalidos: se há item inválido.
    """
    caminho = achar_lista(rodada, lista)
    motivo = ler_motivo_congelada(rodada)
    if motivo or caminho is None:
        raise Conflito(motivo or MSG_TERMINAL)
    with TRAVA:
        listas.gravar_lista(caminho, lista, itens, comentarios)


def conferir_mudanca(rodada: Rodada) -> bool:
    """Diz se alguma lista mudou desde a última preparação.

    Args:
        rodada: rodada.

    Returns:
        True se o que está nas listas não é o que a preparação usou.
    """
    if rodada.do_terminal or not rodada.preparada:
        return False
    return any(any(descrever(rodada, lista)["pendentes"].values())
               for lista in listas.ARQUIVOS)


def montar_argumentos(rodada: Rodada) -> list[str]:
    """Monta as opções das listas para a preparação.

    Args:
        rodada: rodada da interface.

    Returns:
        ``--stopwords``, ``--synonyms`` e ``--expressions`` das listas que têm
        algum item.
    """
    argumentos: list[str] = []
    for lista, chave in CHAVE_DA_LISTA.items():
        if ler_lista(rodada, lista).itens:
            argumentos += [f"--{chave}", str(achar_lista(rodada, lista))]
    return argumentos


def ler_conteudos(rodada: Rodada) -> dict[str, bytes]:
    """Lê os arquivos de lista da rodada como estão.

    Args:
        rodada: rodada da interface.

    Returns:
        Os bytes de cada arquivo que existe, pelo nome.
    """
    pasta = rodada.pasta / PASTA_DAS_LISTAS
    return {a: (pasta / a).read_bytes() for a in listas.ARQUIVOS.values()
            if (pasta / a).is_file()}


def guardar_aplicadas(rodada: Rodada, conteudos: dict[str, bytes]) -> None:
    """Guarda a cópia das listas usadas numa preparação.

    Args:
        rodada: rodada da interface.
        conteudos: bytes de cada arquivo de lista, pelo nome.
    """
    rodada.aplicadas.mkdir(parents=True, exist_ok=True)
    for arquivo, conteudo in conteudos.items():
        (rodada.aplicadas / arquivo).write_bytes(conteudo)


def _ler_aplicada(rodada: Rodada, lista: str, lida: listas.Lista) -> listas.Lista:
    """Lê a lista que a última preparação usou.

    O hash do manifesto decide primeiro: se ele é o do arquivo atual, nada
    mudou, mesmo que a cópia tenha se perdido.
    """
    if rodada.do_terminal:
        return lida
    manifesto = ler_json(rodada.saida / MANIFESTO_DO_PREPARO)
    if ler_caminho(manifesto, "configuracao") is not None:
        usado = ler_caminho(
            manifesto, f"configuracao.{CHAVE_DA_LISTA[lista]}.sha256")
        if usado is None:
            return listas.Lista()
        caminho = achar_lista(rodada, lista)
        if caminho and caminho.is_file() and sha256_arquivo(caminho) == usado:
            return lida
    return listas.ler_lista(rodada.aplicadas / listas.ARQUIVOS[lista], lista)
