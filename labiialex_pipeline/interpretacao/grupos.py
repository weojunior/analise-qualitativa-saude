"""Documentos de cada grupo do ``metadata.csv``, para a cautela do grupo pequeno.

O resultado de um grupo de um documento só é o daquela pessoa, e não o do grupo.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence

from .base import (
    ERROS_DE_DADO,
    Contexto,
    citar_grupos,
    contar,
    e_ausente,
    juntar,
    ler_texto,
    nomear_variavel,
)

ARQUIVO_DOS_TRECHOS = "uce_meta.csv"
#: Colunas do ``uce_meta.csv`` que não são variável do estudo.
COLUNAS_DO_PIPELINE = frozenset({"uce_id", "uci_id", "n_tokens", "n_active"})
#: Variável que o importador põe no documento sem nenhuma, com o nome dele.
VARIAVEL_DO_IMPORTADOR = "source"


def contar_documentos_por_grupo(ctx: Contexto, variavel: str) -> dict[str, int]:
    """Conta os documentos de cada valor de uma variável.

    Args:
        ctx: contexto da interpretação.
        variavel: nome da variável, como no ``metadata.csv``.

    Returns:
        O número de documentos por grupo, sem os documentos sem valor.

    Raises:
        SemDado: se a tabela dos trechos não tem a variável.
        OSError: se a tabela não existe.
    """
    grupos: dict[str, set[str]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_DOS_TRECHOS, "uci_id", variavel):
        if not e_ausente(linha[variavel]):
            grupos.setdefault(ler_texto(linha[variavel]), set()).add(linha["uci_id"])
    return {grupo: len(documentos) for grupo, documentos in grupos.items()}


def e_nome_de_documento(ctx: Contexto, variavel: str) -> bool:
    """Diz se a variável só repete o nome do documento.

    A frase não cita nome de documento, e o grupo dessa variável é um.
    """
    try:
        linhas = ctx.ler_tabela(ARQUIVO_DOS_TRECHOS, "uci_id", variavel)
    except ERROS_DE_DADO:
        return variavel == VARIAVEL_DO_IMPORTADOR
    return bool(linhas) and all(li[variavel] == li["uci_id"] for li in linhas)


def achar_variavel_dos_grupos(ctx: Contexto, grupos: Iterable[str]) -> str | None:
    """Acha a primeira variável que tem todos os grupos entre os valores dela."""
    procurados = set(grupos)
    linhas = ctx.ler_tabela(ARQUIVO_DOS_TRECHOS, "uci_id")
    if not linhas:
        return None
    return next(
        (variavel for variavel in linhas[0] if variavel not in COLUNAS_DO_PIPELINE
         and procurados <= {" ".join(li[variavel].split()) for li in linhas}), None)


def avisar_grupo_de_um_documento(
    ctx: Contexto, citados: Mapping[str, Sequence[str] | None],
) -> str | None:
    """Avisa do grupo que é um documento só.

    Args:
        ctx: contexto da interpretação.
        citados: variáveis e os grupos dela que interessam, ou None para todos.

    Returns:
        A frase, ou None quando nenhum grupo é de um documento só.
    """
    achados: list[tuple[str, list[str], int]] = []
    for variavel, grupos in citados.items():
        try:
            documentos = contar_documentos_por_grupo(ctx, variavel)
        except ERROS_DE_DADO:
            continue
        if e_nome_de_documento(ctx, variavel):
            continue
        sozinhos = [g for g, n in documentos.items()
                    if n == 1 and (grupos is None or g in grupos)]
        if sozinhos:
            achados.append((variavel, sozinhos, len(documentos)))
    if not achados:
        return None
    if len(achados) == 1 and len(achados[0][1]) == 1:
        variavel, sozinhos, _ = achados[0]
        return (f"{citar_grupos(sozinhos, variavel)} tem 1 documento só: o resultado é "
                "dele, e não do grupo.")
    partes = juntar([f"{len(sozinhos)} dos {contar(total, 'grupo')} de "
                     f"{nomear_variavel(variavel)}"
                     for variavel, sozinhos, total in achados])
    return (f"Têm 1 documento só {partes}: o resultado é do documento, e não do grupo.")
