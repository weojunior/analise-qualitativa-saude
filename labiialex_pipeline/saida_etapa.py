"""Saídas de uma etapa: apagar as antigas, ler a do R e gravar JSON válido.

A pasta de saída de uma etapa só pode mostrar resultado da última rodada. O
relatório mostra todo arquivo que existe, então a figura ou a tabela que uma
rodada nova deixou de gravar apareceria como se fosse dela. Por isso a etapa
abre a pasta com ``abrir_etapa``, que apaga o manifesto antes da primeira
gravação: a rodada interrompida fica sem ele, e nada dela passa por pronto.

O JSON não tem NaN nem infinito, e o ``json`` do Python os grava assim mesmo. Um
navegador recusa o arquivo inteiro, então o número que falta sai como ``null``.

A tabela que o R grava só é lida quando é mesmo a tabela esperada. Vazia, ilegível
ou sem as colunas, a etapa segue só em Python, como quando o R falha.
"""

from __future__ import annotations

import json
import math
import subprocess
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .errors import SaidaError
from .manifesto import PASTA_DA_ETAPA, nome_manifesto
from .rscript import RC_NOT_FOUND
from .saida_r import r_gravou_dados

if TYPE_CHECKING:
    import pandas as pd

MSG_NAO_ABRIU = "não deu para gravar em {pasta}: {erro}"
MSG_NAO_APAGOU = "não deu para apagar {caminho}, de uma rodada anterior: {erro}"
#: Aviso do console depois de apagar as saídas da rodada anterior.
AVISO_APAGADOS_UM = ("1 arquivo de uma rodada anterior foi apagado de "
                     "{pasta}/ antes desta rodada.")
AVISO_APAGADOS = ("{n} arquivos de uma rodada anterior foram apagados de "
                  "{pasta}/ antes desta rodada.")


def abrir_etapa(
    etapa: str, preparada: str | Path, variante: str | None = None,
) -> Path:
    """Abre a pasta da etapa para gravar e apaga o manifesto da rodada anterior.

    Chame depois das conferências e antes da primeira gravação. A etapa recusada
    antes disso mantém o resultado que estava na pasta. A interrompida depois
    fica sem manifesto, e o relatório a deixa de fora.

    Args:
        etapa: nome da etapa, uma chave de ``manifesto.PASTA_DA_ETAPA``.
        preparada: pasta preparada (o ``--prepared``).
        variante: a mesma do ``manifesto.registrar_etapa_cli``.

    Returns:
        A pasta da etapa, que passa a existir.

    Raises:
        SaidaError: a pasta não pode ser criada ou o manifesto não pode ser
            apagado.
    """
    return abrir_pasta(Path(preparada) / PASTA_DA_ETAPA[etapa], etapa, variante)


def abrir_pasta(pasta: Path, etapa: str, variante: str | None = None) -> Path:
    """Faz o que ``abrir_etapa`` faz, com a pasta da etapa já montada."""
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / nome_manifesto(etapa, variante)).unlink(missing_ok=True)
    except OSError as erro:
        raise SaidaError(MSG_NAO_ABRIU.format(
            pasta=pasta, erro=erro.strerror)) from erro
    return pasta


def avisar(avisos: list[str], aviso: str) -> None:
    """Escreve o aviso no console e o guarda para o manifesto da etapa.

    Args:
        avisos: avisos da etapa, que recebe mais um.
        aviso: frase sem o marcador, sem valor de variável e sem texto do corpus.
    """
    # o marcador >>> faz o run_all repassar o aviso ao console
    print(f">>> AVISO: {aviso}")
    avisos.append(aviso)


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
    """Monta o aviso dos arquivos apagados, ou None quando nada foi apagado.

    Args:
        pasta: pasta de saída da etapa. O aviso traz só o nome dela.
        apagados: resultado do ``apagar_saidas_anteriores``.

    Returns:
        A frase com a contagem, sem o marcador, ou None.
    """
    if not apagados:
        return None
    modelo = AVISO_APAGADOS_UM if len(apagados) == 1 else AVISO_APAGADOS
    return modelo.format(n=len(apagados), pasta=pasta.name)


def ler_tabela_do_r(
    proc: subprocess.CompletedProcess[str], saida: Path, colunas: Sequence[str],
    numericas: Sequence[str] = (), **leitura: Any,
) -> pd.DataFrame | None:
    """Lê a tabela que o script R deveria gravar, ou diz que ela não serve.

    Args:
        proc: processo do Rscript.
        saida: CSV gravado pelo script, separado por ponto e vírgula.
        colunas: colunas que a tabela tem de trazer.
        numericas: as que só podem ter número.
        **leitura: opções do ``read_csv``.

    Returns:
        A tabela, ou None quando o R falhou ou o arquivo está vazio, ilegível,
        sem uma das colunas ou com texto onde devia haver número.
    """
    # aqui porque o run_embeddings.py roda num ambiente sem o pandas
    import pandas as pd

    if not r_gravou_dados(proc, saida):
        return None
    try:
        tabela = pd.read_csv(saida, sep=";", encoding="utf-8", **leitura)
    except (OSError, ValueError):
        return None
    if not set(colunas) <= set(tabela.columns):
        return None
    if any(pd.to_numeric(tabela[c], errors="coerce").isna().any() for c in numericas):
        return None
    return tabela


def motivo_sem_r(proc: subprocess.CompletedProcess[str]) -> str:
    """Diz, em frase completa, por que a tabela do R não foi usada."""
    if proc.returncode == RC_NOT_FOUND:
        return ("O R não foi encontrado neste computador. Instale o R ou siga sem a "
                "conferência.")
    if proc.returncode != 0:
        return f"O R falhou (código {proc.returncode} do Rscript)."
    return "O R terminou, mas não gravou a tabela esperada."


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
