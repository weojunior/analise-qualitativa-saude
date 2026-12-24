"""Saídas de uma etapa: apagar as da rodada anterior antes de calcular.

A pasta de saída de uma etapa só pode mostrar resultado da última rodada. O
relatório mostra todo arquivo que existe, então a figura ou a tabela que uma
rodada nova deixou de gravar apareceria como se fosse dela.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .errors import SaidaError

MSG_NAO_APAGOU = "não deu para apagar {caminho}, de uma rodada anterior: {erro}"
#: Aviso do console depois de apagar as saídas da rodada anterior.
AVISO_APAGADOS_UM = (">>> AVISO: 1 arquivo de uma rodada anterior foi apagado de "
                     "{pasta}/ antes desta rodada.")
AVISO_APAGADOS = (">>> AVISO: {n} arquivos de uma rodada anterior foram apagados de "
                  "{pasta}/ antes desta rodada.")


def apagar_saidas_anteriores(pasta: Path, nomes: Iterable[str]) -> list[str]:
    """Apaga da pasta os arquivos com os nomes dados, e só eles.

    Args:
        pasta: pasta de saída da etapa. Pode não existir ainda.
        nomes: nomes exatos dos arquivos que a etapa grava, na ordem em que
            devem ser apagados. Nome que não existe na pasta é ignorado.

    Returns:
        Os nomes apagados, na ordem em que saíram.

    Raises:
        SaidaError: quando um arquivo existe e não pôde ser apagado. Os que
            vêm depois dele na ordem ficam na pasta.
    """
    apagados: list[str] = []
    for nome in nomes:
        caminho = pasta / nome
        if not caminho.is_file():
            continue
        try:
            caminho.unlink()
        except OSError as erro:
            raise SaidaError(
                MSG_NAO_APAGOU.format(caminho=caminho, erro=erro)) from erro
        apagados.append(nome)
    return apagados


def aviso_de_apagados(pasta: Path, apagados: list[str]) -> str | None:
    """Monta a linha de aviso do console, ou None quando nada foi apagado.

    Args:
        pasta: pasta de saída da etapa. O aviso traz só o nome dela.
        apagados: resultado do ``apagar_saidas_anteriores``.

    Returns:
        A linha com ``>>> AVISO`` e a contagem, ou None.
    """
    if not apagados:
        return None
    modelo = AVISO_APAGADOS_UM if len(apagados) == 1 else AVISO_APAGADOS
    return modelo.format(n=len(apagados), pasta=pasta.name)
