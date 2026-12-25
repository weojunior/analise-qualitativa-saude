"""Listas de uma rodada: o que está nelas e o que mudou desde a preparação."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from labiialex_pipeline.manifesto import sha256_arquivo

from . import listas
from .arquivos import copiar_para_seguranca, gravar_atomico, ler_json
from .erros import Conflito
from .preparo import MANIFESTO_DO_PREPARO, ler_caminho
from .rodadas import (
    CHAVE_DA_LISTA,
    MSG_TERMINAL,
    NOME_DA_LISTA,
    STOPWORDS_INICIAIS,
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
MSG_ILEGIVEL = "Não dá para ler {listas}. Recupere em Calibrar antes de preparar."
MSG_SEM_COPIA = "Não há cópia desta lista de uma preparação anterior."
MSG_LEGIVEL = "Esta lista já pode ser lida. Nada foi trocado."


@dataclass(frozen=True)
class Copia:
    """Cópia de uma lista, na pasta com o hash do conteúdo.

    Attributes:
        caminho: ``listas/.aplicadas/<hash>/<nome do original>``.
        conteudo: os bytes do original, ou o texto dele em UTF-8.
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
        "iniciais": _contar_iniciais(lista, lida.itens),
        "comentarios": lida.comentarios,
        "problemas": lida.problemas,
        "perdida": conferir_perdida(rodada, lista),
        "ilegivel": lida.ilegivel,
        "tem_copia": lida.ilegivel and _achar_copia(rodada, lista) is not None,
        "preparada": preparada,
        "pendentes": (listas.comparar(lista, aplicada.itens, lida.itens)
                      if preparada and not lida.ilegivel
                      else {"incluir": [], "retirar": []}),
    }


def _contar_iniciais(lista: str, itens: list[listas.Item]) -> int:
    """Quantos itens são da lista de palavras tiradas que toda rodada nova recebe."""
    if lista != listas.STOPWORDS:
        return 0
    iniciais = {listas.identificar_item(lista, i)
                for i in listas.ler_lista(STOPWORDS_INICIAIS, lista).itens}
    return sum(listas.identificar_item(lista, i) in iniciais for i in itens)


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


def descrever_ilegiveis(rodada: Rodada) -> str | None:
    """Diz que listas da rodada não podem ser lidas.

    Args:
        rodada: rodada.

    Returns:
        A frase que impede a preparação, ou None. Preparar sem elas daria o
        resultado de uma lista vazia.
    """
    ruins = [] if rodada.do_terminal else [
        NOME_DA_LISTA[lista] for lista in listas.ARQUIVOS
        if ler_lista(rodada, lista).ilegivel]
    return MSG_ILEGIVEL.format(listas=" e ".join(ruins)) if ruins else None


def recuperar(rodada: Rodada, lista: str) -> None:
    """Troca a lista ilegível pela última aplicada e guarda a ruim.

    Vale também na rodada com análise, porque a lista volta a ser a dos
    resultados.

    Args:
        rodada: rodada da interface.
        lista: nome da lista.

    Raises:
        Conflito: se a rodada é do terminal, se a lista pode ser lida ou se não
            há cópia.
    """
    caminho = achar_lista(rodada, lista)
    if rodada.do_terminal or caminho is None:
        raise Conflito(MSG_TERMINAL)
    with TRAVA:
        if not ler_lista(rodada, lista).ilegivel:
            raise Conflito(MSG_LEGIVEL)
        copia = _achar_copia(rodada, lista)
        if copia is None:
            raise Conflito(MSG_SEM_COPIA)
        copiar_para_seguranca(caminho, caminho.parent / listas.PASTA_DE_COPIAS)
        gravar_atomico(caminho, copia.read_bytes())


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
            conteudo = listas.ler_em_utf8(caminho)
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
    copia = _achar_aplicada(rodada, lista)
    if copia is None:
        return listas.Lista()
    usado = ler_caminho(ler_json(rodada.saida / MANIFESTO_DO_PREPARO),
                        f"configuracao.{CHAVE_DA_LISTA[lista]}.sha256")
    atual = achar_lista(rodada, lista)
    if usado and atual and atual.is_file() and sha256_arquivo(atual) == usado:
        return lida
    return listas.ler_lista(copia, lista)


def _achar_aplicada(rodada: Rodada, lista: str) -> Path | None:
    """Cópia da lista que a última preparação usou. Pode não existir mais."""
    citada = achar_citada(rodada, lista)
    # só o fim do caminho: o começo é outro se a pasta do estudo mudou de lugar
    return None if citada is None else (
        rodada.aplicadas / citada.parent.name / citada.name)


def _achar_copia(rodada: Rodada, lista: str) -> Path | None:
    """A mesma cópia, só quando ela existe e pode ser lida."""
    copia = None if rodada.do_terminal else _achar_aplicada(rodada, lista)
    if copia is None or not copia.is_file():
        return None
    return None if listas.ler_lista(copia, lista).ilegivel else copia
