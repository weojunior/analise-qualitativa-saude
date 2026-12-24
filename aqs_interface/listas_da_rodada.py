"""Listas de uma rodada: o que está nelas e o que mudou desde a preparação."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from labiialex_pipeline.manifesto import sha256_arquivo

from . import listas
from .arquivos import gravar_atomico, ler_json
from .erros import Conflito
from .preparo import MANIFESTO_DO_PREPARO, ler_caminho
from .rodadas import (
    CHAVE_DA_LISTA,
    MSG_TERMINAL,
    TRAVA,
    Rodada,
    achar_citada,
    achar_lista,
    conferir_perdida,
    ler_lista,
    ler_motivo_congelada,
)

#: Letras do SHA-256 que dão nome à pasta de cada cópia.
LETRAS_DO_HASH = 12


@dataclass(frozen=True)
class Copia:
    """Cópia de uma lista, na pasta com o hash do conteúdo.

    Attributes:
        caminho: ``listas/.aplicadas/<hash>/<nome do original>``.
        conteudo: os bytes do original.
    """

    caminho: Path
    conteudo: bytes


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
        "perdida": conferir_perdida(rodada, lista),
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


def montar_copias(rodada: Rodada) -> dict[str, Copia]:
    """Diz que cópia das listas a próxima preparação vai ler. Não grava.

    A preparação guarda o caminho das listas, e a busca e outras análises as
    leem de novo. Por isso ela recebe uma cópia, que não muda quando o
    pesquisador edita a lista.

    Args:
        rodada: rodada da interface.

    Returns:
        A cópia de cada lista que tem algum item, pela opção do script.
    """
    copias = {}
    for lista, chave in CHAVE_DA_LISTA.items():
        caminho = achar_lista(rodada, lista)
        if caminho is not None and ler_lista(rodada, lista).itens:
            conteudo = caminho.read_bytes()
            pasta = hashlib.sha256(conteudo).hexdigest()[:LETRAS_DO_HASH]
            copias[chave] = Copia(
                rodada.aplicadas / pasta / caminho.name, conteudo)
    return copias


def montar_argumentos(copias: dict[str, Copia]) -> list[str]:
    """Monta as opções das listas para a preparação.

    Args:
        copias: cópia de cada lista, pela opção do script.

    Returns:
        ``--stopwords``, ``--synonyms`` e ``--expressions`` das que existem.
    """
    return [parte for chave, copia in copias.items()
            for parte in (f"--{chave}", str(copia.caminho))]


def guardar_copias(copias: dict[str, Copia]) -> None:
    """Grava as cópias que ainda não estão no lugar.

    Args:
        copias: cópia de cada lista, pela opção do script.
    """
    for copia in copias.values():
        if (not copia.caminho.is_file()
                or copia.caminho.read_bytes() != copia.conteudo):
            gravar_atomico(copia.caminho, copia.conteudo)


def _ler_aplicada(rodada: Rodada, lista: str, lida: listas.Lista) -> listas.Lista:
    """Lê a lista que a última preparação usou.

    O hash do manifesto decide primeiro: se ele é o do arquivo atual, nada
    mudou, mesmo que a cópia tenha se perdido.
    """
    if rodada.do_terminal:
        return lida
    citada = achar_citada(rodada, lista)
    if citada is None:
        return listas.Lista()
    usado = ler_caminho(ler_json(rodada.saida / MANIFESTO_DO_PREPARO),
                        f"configuracao.{CHAVE_DA_LISTA[lista]}.sha256")
    atual = achar_lista(rodada, lista)
    if usado and atual and atual.is_file() and sha256_arquivo(atual) == usado:
        return lida
    # só o fim do caminho: o começo é outro se a pasta do estudo mudou de lugar
    return listas.ler_lista(
        rodada.aplicadas / citada.parent.name / citada.name, lista)
