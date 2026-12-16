"""Conferência da pasta preparada antes de uma etapa (``--prepared``).

Os scripts de etapa leem a pasta gravada pelo ``run_prepare.py``. A conferência
roda antes de qualquer escrita, para que uma pasta errada pare com uma
``PastaPreparadaError`` (e "ERRO: ..." com código 2 no ``main()``) em vez de
um traceback e de uma pasta de saída criada à toa.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import PastaPreparadaError
from .manifesto import CODIFICACAO, NOME_PREPARED

#: Mensagem do --prepared que existe e não é uma pasta (um arquivo, por exemplo).
MSG_NAO_E_PASTA = (
    "{pasta} não é uma pasta; o --prepared deve ser a pasta gravada pelo "
    "run_prepare.py com --out"
)
#: Mensagem de arquivo ausente na pasta preparada.
MSG_ARQUIVO_AUSENTE = (
    "a pasta preparada não tem {caminho}; rode antes o run_prepare.py com "
    "--out {pasta}"
)
#: Mensagem de prepared.json que não é um objeto JSON legível.
MSG_PREPARED_INVALIDO = (
    "{caminho} não é um objeto JSON legível; rode de novo o run_prepare.py com "
    "--out {pasta}"
)


def ler_pasta_preparada(
    pasta: str | Path, exigidos: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Confere a pasta preparada e devolve o conteúdo do ``prepared.json``.

    Não escreve nada: a pasta inexistente continua inexistente.

    Args:
        pasta: pasta gravada pelo ``run_prepare.py`` (o ``--prepared``).
        exigidos: outros arquivos da pasta de que a etapa precisa, conferidos
            depois do ``prepared.json``.

    Returns:
        O objeto lido do ``prepared.json``.

    Raises:
        PastaPreparadaError: o caminho existe e não é uma pasta, falta o
            ``prepared.json`` ou um dos exigidos, ou o ``prepared.json`` não é
            um objeto JSON legível. A mensagem diz o caminho e sugere rodar o
            ``run_prepare.py``.
    """
    pasta = Path(pasta)
    if pasta.exists() and not pasta.is_dir():
        raise PastaPreparadaError(MSG_NAO_E_PASTA.format(pasta=pasta))
    caminho = pasta / NOME_PREPARED
    _exigir_arquivo(caminho, pasta)
    try:
        info = json.loads(caminho.read_text(encoding=CODIFICACAO))
    except (OSError, ValueError) as erro:
        raise PastaPreparadaError(
            MSG_PREPARED_INVALIDO.format(caminho=caminho, pasta=pasta)) from erro
    if not isinstance(info, dict):
        raise PastaPreparadaError(
            MSG_PREPARED_INVALIDO.format(caminho=caminho, pasta=pasta))
    for nome in exigidos:
        _exigir_arquivo(pasta / nome, pasta)
    return info


def _exigir_arquivo(caminho: Path, pasta: Path) -> None:
    """Confere se um arquivo da pasta preparada existe.

    Args:
        caminho: arquivo exigido.
        pasta: pasta preparada, citada na sugestão da mensagem.

    Raises:
        PastaPreparadaError: o arquivo não existe ou não é um arquivo.
    """
    if not caminho.is_file():
        raise PastaPreparadaError(
            MSG_ARQUIVO_AUSENTE.format(caminho=caminho, pasta=pasta))
