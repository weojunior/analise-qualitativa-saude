"""Catálogo dos comandos: opções, saídas e textos de ``catalogo.json``.

O catálogo diz à página o que mostrar e ao servidor o que aceitar. Um teste
confere cada opção contra o parser do script correspondente.
"""

from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from labiialex_pipeline.ngramas_rede import INDICE_SO_DE_BIGRAMAS

from .corpus import montar_problema
from .erros import DadosInvalidos, NaoEncontrado, RequisicaoInvalida

CAMINHO = Path(__file__).resolve().parent / "catalogo.json"

PREPARACAO = "prepare"
ANALISE_COMPLETA = "run_all"
CHD = "chd"
RELATORIO = "report"
EXPLORADOR = "explorador"
KWIC = "kwic"
TESTE_DE_CLASSES = "testar_classes"
#: Comandos que leem o corpus e gravam a preparação.
QUE_PREPARAM = (PREPARACAO, ANALISE_COMPLETA)
#: Comandos que leem de novo os documentos e as listas da preparação.
QUE_RELEEM_O_CORPUS = frozenset({
    KWIC, "lda", "simi", "sentiment", "emotions", "janela", "ngrams", "yake",
    "expressoes", "wordtree", "ngram_net", "resumo", "conceitos", "keyness",
    "mapa_topicos",
})
#: Os mesmos e o que lê de novo só as listas.
QUE_RELEEM_AS_LISTAS = QUE_RELEEM_O_CORPUS | {"associacoes"}

#: O explorador junta as três sem depender de nenhuma em especial.
BASES_DO_EXPLORADOR = ("chd", "simi", "lda")

TIPO_INTEIRO = "inteiro"
TIPO_DECIMAL = "decimal"
TIPO_TEXTO = "texto"
TIPO_ESCOLHA = "escolha"
TIPO_MARCADOR = "marcador"
TIPO_ARQUIVO = "arquivo"
MAX_TEXTO = 1000
PAR = 2
MSG_SO_PARES = "o G2 só vale para pares. Escolha 2 palavras por sequência."
MSG_OPCOES = "Há opção com valor inválido. Corrija e rode de novo."

Comando = dict[str, Any]
Opcao = dict[str, Any]


@lru_cache(maxsize=1)
def carregar() -> dict[str, Any]:
    """Lê o ``catalogo.json`` uma vez.

    Returns:
        O catálogo inteiro, como vai para a página.
    """
    return json.loads(CAMINHO.read_text(encoding="utf-8"))


def listar_comandos() -> list[Comando]:
    """Lista os comandos na ordem do catálogo.

    Returns:
        Os comandos.
    """
    return carregar()["comandos"]


def obter_comando(identificador: str) -> Comando:
    """Acha um comando pelo identificador.

    Args:
        identificador: ``id`` do comando, como ``chd``.

    Returns:
        O comando.

    Raises:
        NaoEncontrado: se o catálogo não tem esse comando.
    """
    for comando in listar_comandos():
        if comando["id"] == identificador:
            return comando
    raise NaoEncontrado(f"A análise {identificador!r} não existe no catálogo.")


def validar_opcoes(
    comando: Comando, opcoes: Any, exigir: bool = True,
) -> dict[str, Any]:
    """Confere as opções de um comando contra o catálogo.

    Args:
        comando: comando do catálogo.
        opcoes: valores pelo ``nome`` da opção. Nulo e texto vazio contam como
            não informados.
        exigir: se a falta de opção obrigatória é erro.

    Returns:
        Só as opções informadas, com o tipo certo.

    Raises:
        RequisicaoInvalida: se ``opcoes`` não é um objeto ou tem opção que o
            comando não conhece.
        DadosInvalidos: se um valor é inválido ou falta uma obrigatória.
    """
    if not isinstance(opcoes, dict):
        raise RequisicaoInvalida("As opções precisam vir num objeto.")
    conhecidas = {o["nome"]: o for o in comando["opcoes"]}
    estranhas = sorted(set(opcoes) - set(conhecidas))
    if estranhas:
        raise RequisicaoInvalida(
            f"{comando['titulo']} não tem a opção {estranhas[0]!r}.")
    validas: dict[str, Any] = {}
    problemas = []
    for nome, opcao in conhecidas.items():
        valor = opcoes.get(nome)
        if isinstance(valor, str):
            valor = valor.strip()
        if valor is None or valor == "":
            if exigir and opcao["obrigatoria"]:
                problemas.append(_problema(opcao, "Preencha este campo."))
            continue
        try:
            validas[nome] = _converter(opcao, valor)
        except ValueError as erro:
            problemas.append(_problema(opcao, str(erro)))
    if (validas.get("indice") == INDICE_SO_DE_BIGRAMAS
            and validas.get("n", PAR) != PAR):
        problemas.append(_problema(conhecidas["indice"], MSG_SO_PARES))
    if problemas:
        raise DadosInvalidos(MSG_OPCOES, problemas)
    return validas


def montar_argumentos(comando: Comando, opcoes: dict[str, Any]) -> list[str]:
    """Traduz as opções para a linha de comando do script.

    Args:
        comando: comando do catálogo.
        opcoes: opções já validadas.

    Returns:
        Os argumentos, sem os que têm o valor padrão do script.
    """
    argumentos = [parte for opcao, valor in comando["fixas"].items()
                  for parte in (opcao, valor)]
    for opcao in comando["opcoes"]:
        valor = opcoes.get(opcao["nome"])
        if valor is None or valor == opcao["padrao"]:
            continue
        if opcao["tipo"] == TIPO_MARCADOR:
            argumentos.append(opcao["opcao"])
        else:
            argumentos += escrever_opcao(opcao["opcao"], str(valor))
    return argumentos


def escrever_opcao(opcao: str, valor: str) -> list[str]:
    """Escreve uma opção com valor sem que o valor pareça outra opção.

    Args:
        opcao: nome com hifens, como ``--query``.
        valor: valor da opção.

    Returns:
        Dois argumentos, ou um só com ``=`` quando o valor começa por hífen.
    """
    return [f"{opcao}={valor}"] if valor.startswith("-") else [opcao, valor]


def _problema(opcao: Opcao, mensagem: str) -> dict[str, Any]:
    """Problema de uma opção, com o nome dela para a página marcar o campo."""
    problema = montar_problema(f"{opcao['rotulo']}: {mensagem}")
    return {**problema, "opcao": opcao["nome"]}


def _converter(opcao: Opcao, valor: Any) -> Any:
    """Passa o valor ao tipo da opção.

    Raises:
        ValueError: com a frase para o usuário.
    """
    tipo = opcao["tipo"]
    if tipo == TIPO_MARCADOR:
        if not isinstance(valor, bool):
            raise ValueError("marque ou desmarque a opção.")
        return valor
    if tipo in (TIPO_INTEIRO, TIPO_DECIMAL):
        return _converter_numero(opcao, valor)
    if not isinstance(valor, str) or len(valor) > MAX_TEXTO:
        raise ValueError("escreva um texto curto.")
    if any(ord(c) < ord(" ") for c in valor):
        raise ValueError("tire a quebra de linha ou a tabulação.")
    if tipo == TIPO_ESCOLHA and valor not in [v["valor"] for v in opcao["valores"]]:
        raise ValueError("escolha um dos valores da lista.")
    if tipo == TIPO_ARQUIVO:
        return _converter_arquivo(opcao, valor)
    return valor


def _converter_numero(opcao: Opcao, valor: Any) -> int | float:
    """Converte e confere os limites de um número."""
    inteiro = opcao["tipo"] == TIPO_INTEIRO
    erro = ValueError("escreva um número inteiro." if inteiro
                      else "escreva um número.")
    if isinstance(valor, bool):
        raise erro
    try:
        numero = float(str(valor).replace(",", "."))
    except ValueError as exc:
        raise erro from exc
    if not math.isfinite(numero) or (inteiro and numero != int(numero)):
        raise erro
    minimo, maximo = opcao.get("minimo"), opcao.get("maximo")
    if minimo is not None and numero < minimo:
        raise ValueError(f"o menor valor aceito é {minimo}.")
    if maximo is not None and numero > maximo:
        raise ValueError(f"o maior valor aceito é {maximo}.")
    return int(numero) if inteiro else numero


def _converter_arquivo(opcao: Opcao, valor: str) -> str:
    """Confere um caminho de arquivo escolhido pelo usuário."""
    caminho = Path(valor).expanduser()
    if not caminho.is_absolute():
        raise ValueError("escolha o arquivo pelo caminho completo.")
    if opcao.get("precisa_existir", True) and not caminho.is_file():
        raise ValueError("o arquivo não existe. Escolha de novo.")
    return str(caminho)
