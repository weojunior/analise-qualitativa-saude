"""Comparação de rodadas: números, opções, listas e formas."""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection
from typing import Any

from . import catalogo, listas, preparo
from .analises import calcular_situacoes
from .arquivos import ler_json
from .erros import Conflito, NaoEncontrado, RequisicaoInvalida
from .rodadas import Rodada, conferir_perdida, descrever, ler_lista

MIN_RODADAS = 2
MAX_RODADAS = 4
NAO_RODADA = "não rodada"
MSG_NAO_TERMINOU = (
    "{analise} não terminou na rodada {rodada}. Rode de novo antes de comparar."
)
MSG_EM_CURSO = (
    "{analise} está rodando na rodada {rodada}. Espere terminar para comparar."
)
MSG_NAO_COMPARA = (
    "A lista usada em {rodadas} não está mais no lugar, e não dá para comparar."
)
MSG_ILEGIVEL = "A lista de {rodadas} não pode ser lida, e não dá para comparar."


def comparar(
    rodadas: list[Rodada], vivas: Collection[str] = (),
) -> dict[str, Any]:
    """Põe duas a quatro rodadas lado a lado.

    Args:
        rodadas: rodadas do mesmo estudo.
        vivas: ids das tarefas em curso.

    Returns:
        ``numeros`` e ``opcoes`` com um valor por rodada, e em ``listas`` e
        ``formas`` o que só aparece em cada uma. ``opcoes`` traz só as que
        diferem, da preparação e da CHD, com "não rodada" onde a análise não
        rodou.

    Raises:
        Conflito: se a preparação ou as classes de uma delas não terminaram.
        RequisicaoInvalida: se a quantidade de rodadas não serve.
    """
    if (not MIN_RODADAS <= len(rodadas) <= MAX_RODADAS
            or len({r.id for r in rodadas}) < len(rodadas)):
        raise RequisicaoInvalida(
            f"Escolha de {MIN_RODADAS} a {MAX_RODADAS} rodadas diferentes.")
    _conferir_completas(rodadas, vivas)
    return {
        "rodadas": [{"id": r.id, "nome": descrever(r)["nome"]} for r in rodadas],
        "numeros": _comparar_numeros(rodadas),
        "opcoes": _comparar_opcoes(rodadas),
        "listas": {lista: _comparar_listas(rodadas, lista)
                   for lista in listas.ARQUIVOS},
        "formas": _comparar_conjuntos([_ler_formas(r) for r in rodadas]),
    }


def _conferir_completas(rodadas: list[Rodada], vivas: Collection[str]) -> None:
    """Recusa a rodada em que a preparação ou a CHD parou no meio."""
    for rodada in rodadas:
        situacoes = calcular_situacoes(rodada, vivas)
        for comando in (catalogo.PREPARACAO, catalogo.CHD):
            situacao = situacoes[comando]
            if situacao.incompleta:
                frase = MSG_EM_CURSO if situacao.em_curso else MSG_NAO_TERMINOU
                raise Conflito(frase.format(
                    analise=situacao.titulo, rodada=descrever(rodada)["nome"]))


def _comparar_listas(rodadas: list[Rodada], lista: str) -> dict[str, Any]:
    """Compara uma lista, ou diz de que rodada ela se perdeu."""
    perdidas = [r for r in rodadas if conferir_perdida(r, lista)]
    ilegiveis = [r for r in rodadas if ler_lista(r, lista).ilegivel]
    for frase, ruins in ((MSG_NAO_COMPARA, perdidas), (MSG_ILEGIVEL, ilegiveis)):
        if ruins:
            nomes = ", ".join(descrever(r)["nome"] for r in ruins)
            return {"comparavel": False, "iguais": False, "em_comum": 0,
                    "motivo": frase.format(rodadas=nomes),
                    "so_em_cada": [[] for _ in rodadas]}
    conjuntos = [[_escrever_item(lista, i) for i in ler_lista(r, lista).itens]
                 for r in rodadas]
    return {"comparavel": True, "motivo": None,
            **_comparar_conjuntos(conjuntos, marcar=True)}


def _comparar_numeros(rodadas: list[Rodada]) -> list[dict[str, Any]]:
    """Uma linha por número da preparação e da CHD, sem as vazias."""
    linhas = []
    for comando in (catalogo.PREPARACAO, catalogo.CHD):
        for numero in catalogo.obter_comando(comando)["numeros"]:
            valores = [
                preparo.ler_caminho(ler_json(r.saida / numero["arquivo"]),
                                    numero["caminho"]) for r in rodadas]
            if any(v is not None for v in valores):
                linhas.append({"chave": numero["chave"], "rotulo": numero["rotulo"],
                               "formato": numero["formato"], "valores": valores})
    return linhas


def _comparar_opcoes(rodadas: list[Rodada]) -> list[dict[str, Any]]:
    """Opções da preparação e da CHD que mudam entre as rodadas."""
    linhas = []
    for identificador in (catalogo.PREPARACAO, catalogo.CHD):
        comando = catalogo.obter_comando(identificador)
        usadas = [_ler_usadas(r, comando) for r in rodadas]
        for opcao in comando["opcoes"]:
            # a análise que não rodou não faz do padrão da outra uma diferença
            valores = [_ler_valor(u or {}, opcao) for u in usadas]
            if any(v != valores[0] for v in valores):
                linhas.append({
                    "comando": identificador, "titulo": comando["titulo"],
                    "nome": opcao["nome"], "rotulo": opcao["rotulo"],
                    "valores": [NAO_RODADA if u is None else v
                                for u, v in zip(usadas, valores)]})
    return linhas


def _ler_valor(usadas: dict[str, Any], opcao: catalogo.Opcao) -> Any:
    """Valor usado, ou o padrão do comando quando ele não foi informado."""
    valor = usadas.get(opcao["nome"])
    return opcao["padrao"] if valor is None or valor == "" else valor


def _ler_usadas(rodada: Rodada, comando: catalogo.Comando) -> dict[str, Any] | None:
    """Opções com que o resultado foi feito, ou None sem resultado."""
    if comando["id"] == catalogo.PREPARACAO:
        return preparo.ler_opcoes(rodada.saida) if rodada.preparada else None
    manifesto = ler_json(rodada.saida / comando["manifestos"][0])
    return preparo.ler_caminho(manifesto, "parametros")


def _ler_formas(rodada: Rodada) -> list[str]:
    """Formas ativas da rodada, vazio sem preparação."""
    try:
        return [f["forma"] for f in preparo.ler_formas(rodada.saida)]
    except NaoEncontrado:
        return []


def _escrever_item(lista: str, item: listas.Item) -> str:
    """Escreve um item de lista em uma linha."""
    if lista == listas.SINONIMOS:
        return f"{item['variante']} → {item['canonico']}"
    if (lista == listas.EXPRESSOES
            and item["forma"] != listas.juntar(item["expressao"])):
        return f"{item['expressao']} → {item['forma']}"
    return item[listas.CAMPOS[lista][0]]


def _comparar_conjuntos(
    conjuntos: list[list[str]], marcar: bool = False,
) -> dict[str, Any]:
    """Separa o que só um dos lados tem do que todos têm.

    Args:
        conjuntos: itens de cada rodada.
        marcar: se a resposta diz ``iguais``.

    Returns:
        ``so_em_cada`` (na ordem das rodadas) e ``em_comum`` (quantos).
    """
    quantas = Counter(item for conjunto in conjuntos for item in set(conjunto))
    resposta: dict[str, Any] = {}
    if marcar:
        resposta["iguais"] = all(n == len(conjuntos) for n in quantas.values())
    resposta["so_em_cada"] = [
        sorted(i for i in set(conjunto) if quantas[i] == 1) for conjunto in conjuntos]
    resposta["em_comum"] = sum(n == len(conjuntos) for n in quantas.values())
    return resposta
