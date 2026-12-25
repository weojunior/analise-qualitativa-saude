"""Leva a interpretação breve do pipeline para as respostas da interface.

O texto é todo de ``labiialex_pipeline.interpretacao``. Aqui se decide o que
pode ser interpretado, que é só o resultado da preparação atual.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from labiialex_pipeline.interpretacao import (
    Interpretacao,
    interpretar,
    interpretar_teste_de_classes,
)

from . import catalogo, rodadas
from .analises import PRONTA, Situacao
from .rodadas import Rodada

ETAPA_DOS_EXTRAS = "extras"


def ler_nomes_dados(rodada: Rodada) -> dict[str, str]:
    """Lê os nomes que a pessoa deu às classes da divisão atual.

    Args:
        rodada: rodada.

    Returns:
        O nome de cada classe que tem um, sem as notas.
    """
    return {classe: dado["nome"]
            for classe, dado in rodadas.ler_nomes(rodada)["nomes_classes"].items()
            if isinstance(dado, dict) and dado.get("nome")}


def ler_analise(
    rodada: Rodada, comando: catalogo.Comando, situacao: Situacao,
) -> dict[str | None, Interpretacao]:
    """Interpreta cada resultado atual de uma análise.

    Args:
        rodada: rodada.
        comando: comando do catálogo.
        situacao: situação da análise.

    Returns:
        A interpretação pela variante, que é None na análise de resultado
        único. Resultado velho, sem conferência ou sendo refeito fica de fora.
    """
    if comando["id"] == catalogo.PREPARACAO:
        atuais: list[str | None] = [None] if situacao.situacao == PRONTA else []
    else:
        atuais = [v.nome for v in situacao.variantes if v.atual]
    refazendo = situacao.em_curso and not comando["varias"]
    if not atuais or refazendo or (situacao.incompleta and not comando["varias"]):
        return {}
    etapa = _achar_etapa(comando)
    nomes = ler_nomes_dados(rodada)
    return {nome: interpretar(rodada.saida, etapa, nome, nomes) for nome in atuais}


def ler_teste(valores: Iterable[Mapping[str, Any]]) -> dict[str, Any] | None:
    """Interpreta o teste de números de classes.

    Args:
        valores: um item por número testado.

    Returns:
        ``frases`` e ``cautela``, ou None sem nada a dizer.
    """
    return para_json(interpretar_teste_de_classes(valores))


def para_json(lida: Interpretacao | None) -> dict[str, Any] | None:
    """Monta a parte pública de uma interpretação.

    Args:
        lida: interpretação, ou None.

    Returns:
        ``frases`` e ``cautela``, ou None sem nada a dizer.
    """
    if lida is None or not (lida.frases or lida.cautela):
        return None
    return {"frases": list(lida.frases), "cautela": lida.cautela}


def _achar_etapa(comando: catalogo.Comando) -> str:
    """Nome da etapa no pipeline, em que os extras são uma só."""
    pasta = Path(comando["manifestos"][0]).parent.as_posix()
    return ETAPA_DOS_EXTRAS if pasta == ETAPA_DOS_EXTRAS else comando["id"]
