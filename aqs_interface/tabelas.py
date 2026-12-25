"""Leitura das tabelas do pipeline, que diz quando o arquivo está danificado."""

from __future__ import annotations

import csv
import io
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from pathlib import Path

from .erros import ArquivoDanificado

SEPARADOR = ";"
CODIFICACAO = "utf-8-sig"
FIM_DE_LINHA = "\n"
BYTE_NULO = "\0"

Linha = dict[str, str]


def ler_csv(
    base: Path, relativo: str, colunas: Collection[str], refazer: str,
    minimo: int | None = None,
) -> list[Linha]:
    """Lê um CSV do pipeline (separado por ``;``) em dicionários.

    Args:
        base: pasta de saída.
        relativo: caminho do arquivo dentro dela.
        colunas: colunas que ele precisa ter.
        refazer: frase que diz como fazer o arquivo de novo.
        minimo: quantas linhas outro arquivo diz que ele tem.

    Returns:
        Uma linha por registro, vazio se o arquivo falta.

    Raises:
        ArquivoDanificado: se ele está pela metade, sem coluna, com linha a
            menos ou em outra codificação.
    """
    caminho = base / relativo
    if not caminho.is_file():
        return []
    dano = ArquivoDanificado(relativo, refazer)
    try:
        texto = caminho.read_bytes().decode(CODIFICACAO)
        leitor = csv.DictReader(io.StringIO(texto, newline=""),
                                delimiter=SEPARADOR, strict=True)
        linhas = list(leitor)
    except (UnicodeDecodeError, csv.Error) as erro:
        raise dano from erro
    # o pipeline sempre fecha a última linha, então sem ela falta um pedaço
    if BYTE_NULO in texto or not texto.endswith(FIM_DE_LINHA):
        raise dano
    if not set(colunas) <= set(leitor.fieldnames or ()):
        raise dano
    if any(None in linha or None in linha.values() for linha in linhas):
        raise dano
    if minimo is not None and len(linhas) < minimo:
        raise dano
    return linhas


@contextmanager
def conferir_valores(relativo: str, refazer: str) -> Iterator[None]:
    """Trata valor que não se converte como dano do arquivo.

    Args:
        relativo: caminho do arquivo dentro da saída.
        refazer: frase que diz como fazer o arquivo de novo.

    Yields:
        Nada. O bloco converte os valores lidos.

    Raises:
        ArquivoDanificado: se um valor não é do tipo esperado.
    """
    try:
        yield
    except ValueError as erro:
        raise ArquivoDanificado(relativo, refazer) from erro
