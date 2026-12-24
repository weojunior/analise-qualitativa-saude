"""Leitura de uma preparação gravada: opções, números e formas.

Tudo aqui parte da pasta de saída do pipeline e só lê.
"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
from typing import Any

from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS

from . import catalogo
from .arquivos import ler_json
from .erros import NaoEncontrado

PREPARADO = "prepared.json"
MANIFESTO_DO_PREPARO = "manifesto_prepare.json"
FORMAS = "forms.csv"
SEPARADOR = ";"
MAX_FORMAS_GUARDADAS = 50
#: Nome da coluna do ``forms.csv`` de cada campo da resposta.
COLUNA_LEMA = "lema"
COLUNA_CLASSE = "classe_gramatical"
CHAVES_DO_PREPARO = ("n_uci", "n_uce_total", "n_uce_retained", "n_active_forms")
CHAVES_DA_CHD = ("n_classes", "rand", "estabilidade")
MSG_SEM_PREPARO = "Esta rodada ainda não foi preparada. Prepare o corpus antes."


def ler_caminho(dados: Any, caminho: str) -> Any:
    """Lê um valor de um JSON pelo caminho com pontos.

    Args:
        dados: conteúdo do JSON.
        caminho: chaves separadas por ponto, como ``python.n_classes``.

    Returns:
        O valor, ou None se alguma chave falta.
    """
    for chave in caminho.split("."):
        if not isinstance(dados, dict):
            return None
        dados = dados.get(chave)
    return dados


def ler_data_do_arquivo(caminho: Path) -> str:
    """Lê a data de modificação de um arquivo.

    Args:
        caminho: arquivo existente.

    Returns:
        A data em ISO, em segundos, no fuso local.
    """
    segundos = int(caminho.stat().st_mtime)
    return datetime.fromtimestamp(segundos).astimezone().isoformat()


def ler_data(saida: Path) -> str | None:
    """Lê a data da preparação, pelo manifesto ou pelo arquivo.

    Args:
        saida: pasta de saída.

    Returns:
        A data em ISO, ou None sem preparação.
    """
    preparado = saida / PREPARADO
    if not preparado.is_file():
        return None
    data = ler_caminho(ler_json(saida / MANIFESTO_DO_PREPARO), "data")
    return data or ler_data_do_arquivo(preparado)


def ler_opcoes(saida: Path) -> dict[str, Any]:
    """Recupera do ``prepared.json`` as opções da última preparação.

    Args:
        saida: pasta de saída.

    Returns:
        As opções diferentes do padrão, pelo nome do catálogo. O arquivo da
        chave dos códigos não fica registrado e não volta aqui.
    """
    preparo = ler_json(saida / PREPARADO)
    if not isinstance(preparo, dict):
        return {}
    interno = preparo.get("preprocess") or {}
    falantes = preparo.get("turn_filter")
    trocados = falantes and list(falantes) != list(DEFAULT_DROP_SPEAKERS)
    return tirar_padroes(catalogo.PREPARACAO, {
        "uce_size": preparo.get("uce_size_target"),
        "min_freq": preparo.get("min_freq"),
        "lang": preparo.get("lang"),
        "text_column": preparo.get("text_column"),
        "keep_all_speakers": not falantes,
        "drop_speakers": ",".join(falantes) if trocados else None,
        "no_adverbs": not interno.get("adverbs_active", True),
        "unknown_supplementary": not interno.get("unknown_active", True),
        "min_token_len": interno.get("min_token_len"),
        "anon_prefix": interno.get("anon_prefix"),
        "pseudonimizar": bool(preparo.get("pseudonimizar", False)),
    })


def tirar_padroes(comando: str, opcoes: dict[str, Any]) -> dict[str, Any]:
    """Tira das opções as que têm o valor padrão do script.

    Args:
        comando: id do comando.
        opcoes: valores pelo nome.

    Returns:
        Só as que mudam o resultado.
    """
    padroes = {o["nome"]: o["padrao"]
               for o in catalogo.obter_comando(comando)["opcoes"]}
    return {n: v for n, v in opcoes.items()
            if v is not None and v != padroes.get(n)}


def resumir_numeros(saida: Path) -> dict[str, Any] | None:
    """Reúne os números da preparação e da CHD, para cartões e comparação.

    Args:
        saida: pasta de saída.

    Returns:
        Os números, ou None sem preparação. O que falta vem como None.
    """
    preparo = ler_json(saida / PREPARADO)
    if not isinstance(preparo, dict):
        return None
    numeros = {chave: preparo.get(chave) for chave in CHAVES_DO_PREPARO}
    for numero in catalogo.obter_comando(catalogo.CHD)["numeros"]:
        if numero["chave"] in CHAVES_DA_CHD:
            numeros[numero["chave"]] = ler_caminho(
                ler_json(saida / numero["arquivo"]), numero["caminho"])
    return numeros


def ler_formas(saida: Path) -> list[dict[str, Any]]:
    """Lê a tabela de formas ativas, da mais para a menos frequente.

    Args:
        saida: pasta de saída.

    Returns:
        ``forma``, ``lema``, ``classe_gramatical``, ``vezes`` e ``trechos`` de
        cada forma. Lema e classe só vêm se a tabela trouxer.

    Raises:
        NaoEncontrado: se a rodada não foi preparada.
    """
    caminho = saida / FORMAS
    if not caminho.is_file():
        raise NaoEncontrado(MSG_SEM_PREPARO)
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        formas = [
            {"forma": linha["forme"], "lema": linha.get(COLUNA_LEMA),
             "classe_gramatical": linha.get(COLUNA_CLASSE),
             "vezes": int(linha["frequencia"]), "trechos": int(linha["n_uce"])}
            for linha in csv.DictReader(arquivo, delimiter=SEPARADOR)
        ]
    return sorted(formas, key=lambda f: (-f["vezes"], f["forma"]))


def resumir(saida: Path) -> dict[str, Any] | None:
    """Resume a preparação: data, números e formas mais frequentes.

    Args:
        saida: pasta de saída.

    Returns:
        ``em``, ``numeros``, ``formas`` e ``opcoes`` (as usadas, sem as que têm
        o valor padrão), ou None sem preparação.
    """
    if not (saida / PREPARADO).is_file() or not (saida / FORMAS).is_file():
        return None
    formas = [{c: f[c] for c in ("forma", "vezes", "trechos")}
              for f in ler_formas(saida)[:MAX_FORMAS_GUARDADAS]]
    return {"em": ler_data(saida), "numeros": resumir_numeros(saida),
            "formas": formas, "opcoes": ler_opcoes(saida)}


def comparar(
    atual: dict[str, Any] | None, anterior: dict[str, Any] | None,
) -> dict[str, Any]:
    """Põe lado a lado a preparação atual e a anterior.

    Args:
        atual: resumo da preparação atual, ou None.
        anterior: resumo da preparação anterior, ou None.

    Returns:
        ``atual``, ``anterior``, ``entraram`` e ``sairam`` entre as formas mais
        frequentes. Sem um dos lados, as duas listas ficam vazias.
    """
    entraram: list[str] = []
    sairam: list[str] = []
    if atual and anterior:
        agora = [f["forma"] for f in atual["formas"]]
        antes = [f["forma"] for f in anterior["formas"]]
        entraram = [f for f in agora if f not in antes]
        sairam = [f for f in antes if f not in agora]
    return {"atual": atual, "anterior": anterior, "entraram": entraram,
            "sairam": sairam}
