"""Saídas de uma etapa: apagar as da rodada anterior e gravar JSON válido.

A pasta de saída de uma etapa só pode mostrar resultado da última rodada. O
relatório mostra todo arquivo que existe, então a figura ou a tabela que uma
rodada nova deixou de gravar apareceria como se fosse dela.

O JSON não tem NaN nem infinito, e o ``json`` do Python os grava assim mesmo. Um
navegador recusa o arquivo inteiro, então o número que falta sai como ``null``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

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


def texto_json(dados: Any) -> str:
    """Monta o texto JSON de uma saída, com ``null`` no lugar de NaN e infinito.

    Args:
        dados: conteúdo do arquivo (dicionários, listas, textos e números).

    Returns:
        O texto com recuo de 2 espaços e os acentos como estão.
    """
    return json.dumps(_sem_nan(dados), ensure_ascii=False, indent=2,
                      allow_nan=False)


def _sem_nan(valor: Any) -> Any:
    """Troca por None o NaN e o infinito, em qualquer profundidade."""
    if isinstance(valor, dict):
        return {chave: _sem_nan(v) for chave, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_sem_nan(v) for v in valor]
    if isinstance(valor, float) and not math.isfinite(valor):
        return None
    return valor
