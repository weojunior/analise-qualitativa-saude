"""Leitura de uma preparação gravada: opções, números e formas.

Tudo aqui parte da pasta de saída do pipeline e só lê.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from labiialex_pipeline.readers import DEFAULT_DROP_SPEAKERS

from . import catalogo
from .arquivos import ler_json
from .erros import ArquivoDanificado, NaoEncontrado
from .tabelas import conferir_valores, ler_csv

PREPARADO = "prepared.json"
MANIFESTO_DO_PREPARO = "manifesto_prepare.json"
FORMAS = "forms.csv"
AUDITORIA = "auditoria_preparo.json"
TURNOS = "turnos_retirados.csv"
MAX_FORMAS_GUARDADAS = 50
CASAS_DO_PERCENTUAL = 1
#: Nome da coluna do ``forms.csv`` de cada campo da resposta.
COLUNA_LEMA = "lema"
COLUNA_CLASSE = "classe_gramatical"
CHAVES_DO_PREPARO = ("n_uci", "n_uce_total", "n_uce_retained", "n_active_forms")
CHAVES_DAS_LISTAS = ("stopwords", "synonyms", "expressions")
CHAVES_DA_CHD = ("n_classes", "rand", "estabilidade")
COLUNAS_DAS_FORMAS = ("forme", "frequencia", "n_uce")
REFAZER = "Prepare de novo."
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


def ler_iso(data: Any) -> datetime | None:
    """Converte uma data gravada e completa o fuso local quando ele falta.

    Args:
        data: valor lido de um arquivo.

    Returns:
        A data, ou None se ela não é legível.
    """
    try:
        return datetime.fromisoformat(data).astimezone()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def ler_marca(saida: Path) -> tuple[int, ...]:
    """Data exata dos arquivos da preparação, para notar a troca.

    Args:
        saida: pasta de saída.

    Returns:
        Uma data por arquivo que existe.
    """
    return tuple(caminho.stat().st_mtime_ns
                 for nome in (PREPARADO, MANIFESTO_DO_PREPARO)
                 if (caminho := saida / nome).is_file())


def ler_preparado(saida: Path) -> dict[str, Any] | None:
    """Lê o ``prepared.json``.

    Args:
        saida: pasta de saída.

    Returns:
        O conteúdo, ou None se o arquivo falta, está ilegível ou tem as listas
        ou o corpus num formato que o pipeline não grava.
    """
    dados = ler_json(saida / PREPARADO)
    if not isinstance(dados, dict):
        return None
    interno = dados.get("preprocess") or {}
    if not isinstance(interno, dict) or not isinstance(dados.get("corpus_dir"), str):
        return None
    if not all(isinstance(interno.get(c), str | None) for c in CHAVES_DAS_LISTAS):
        return None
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
    return data if ler_iso(data) else ler_data_do_arquivo(preparado)


def ler_opcoes(saida: Path) -> dict[str, Any]:
    """Recupera do ``prepared.json`` as opções da última preparação.

    Args:
        saida: pasta de saída.

    Returns:
        As opções diferentes do padrão, pelo nome do catálogo. O arquivo da
        chave dos códigos não fica registrado e não volta aqui.
    """
    preparo = ler_preparado(saida)
    if preparo is None:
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
    preparo = ler_preparado(saida)
    if preparo is None:
        return None
    numeros = {chave: preparo.get(chave) for chave in CHAVES_DO_PREPARO}
    for numero in catalogo.obter_comando(catalogo.CHD)["numeros"]:
        if numero["chave"] in CHAVES_DA_CHD:
            numeros[numero["chave"]] = ler_caminho(
                ler_json(saida / numero["arquivo"]), numero["caminho"])
    return numeros


def ler_turnos(saida: Path) -> dict[str, Any] | None:
    """Diz quanto do texto saiu com o filtro de falantes.

    Args:
        saida: pasta de saída.

    Returns:
        ``turnos``, ``percentual_das_palavras`` e ``arquivo`` (a tabela com o
        texto retirado, ou None se nada saiu), ou None em preparação de versão
        que não contava.
    """
    limpeza = ler_caminho(ler_json(saida / AUDITORIA), "limpeza")
    turnos, retiradas, total = (
        ler_caminho(limpeza, chave) for chave in
        ("turnos_retirados", "palavras_retiradas", "palavras_do_texto"))
    if not all(isinstance(n, int) for n in (turnos, retiradas, total)):
        return None
    return {"turnos": turnos,
            "percentual_das_palavras": round(
                100 * retiradas / total, CASAS_DO_PERCENTUAL) if total else 0.0,
            "arquivo": TURNOS if (saida / TURNOS).is_file() else None}


def ler_formas(saida: Path) -> list[dict[str, Any]]:
    """Lê a tabela de formas ativas, da mais para a menos frequente.

    Args:
        saida: pasta de saída.

    Returns:
        ``forma``, ``lema``, ``classe_gramatical``, ``vezes`` e ``trechos`` de
        cada forma. Lema e classe só vêm se a tabela trouxer.

    Raises:
        NaoEncontrado: se a rodada não foi preparada.
        ArquivoDanificado: se a tabela está pela metade ou ilegível.
    """
    if not (saida / FORMAS).is_file():
        raise NaoEncontrado(MSG_SEM_PREPARO)
    declaradas = ler_caminho(ler_preparado(saida), "n_active_forms")
    linhas = ler_csv(saida, FORMAS, COLUNAS_DAS_FORMAS, REFAZER,
                     declaradas if isinstance(declaradas, int) else None)
    with conferir_valores(FORMAS, REFAZER):
        formas = [
            {"forma": linha["forme"], "lema": linha.get(COLUNA_LEMA),
             "classe_gramatical": linha.get(COLUNA_CLASSE),
             "vezes": int(linha["frequencia"]), "trechos": int(linha["n_uce"])}
            for linha in linhas
        ]
    return sorted(formas, key=lambda f: (-f["vezes"], f["forma"]))


def resumir(saida: Path) -> dict[str, Any] | None:
    """Resume a preparação: data, números e formas mais frequentes.

    Args:
        saida: pasta de saída.

    Returns:
        ``em``, ``numeros``, ``formas``, ``turnos_retirados`` (de ``ler_turnos``),
        ``opcoes`` (as usadas, sem as que têm o valor padrão) e ``danificado`` (a frase,
        quando a tabela de formas não pode ser lida), ou None sem preparação.
    """
    if not (saida / PREPARADO).is_file() or not (saida / FORMAS).is_file():
        return None
    formas, danificado = [], None
    try:
        formas = [{c: f[c] for c in ("forma", "vezes", "trechos")}
                  for f in ler_formas(saida)[:MAX_FORMAS_GUARDADAS]]
    except ArquivoDanificado as erro:
        danificado = str(erro)
    return {"em": ler_data(saida), "numeros": resumir_numeros(saida),
            "formas": formas, "turnos_retirados": ler_turnos(saida),
            "opcoes": ler_opcoes(saida), "danificado": danificado}


def ler_resumo(caminho: Path) -> dict[str, Any] | None:
    """Lê um resumo guardado por ``resumir``.

    Args:
        caminho: arquivo do resumo.

    Returns:
        O resumo, ou None se ele falta ou não tem as formas.
    """
    dados = ler_json(caminho)
    formas = ler_caminho(dados, "formas")
    if not isinstance(formas, list) or not all(
            isinstance(f, dict) and "forma" in f for f in formas):
        return None
    return dados


def comparar(
    atual: dict[str, Any] | None, anterior: dict[str, Any] | None,
) -> dict[str, Any]:
    """Põe lado a lado a preparação atual e a anterior.

    Args:
        atual: resumo da preparação atual, ou None.
        anterior: resumo da preparação anterior, ou None.

    Returns:
        ``atual``, ``anterior``, ``entraram`` e ``sairam`` entre as formas mais
        frequentes. Sem um dos lados, ou com um danificado, as duas listas ficam
        vazias.
    """
    entraram: list[str] = []
    sairam: list[str] = []
    danificado = any(r and r.get("danificado") for r in (atual, anterior))
    if atual and anterior and not danificado:
        agora = [f["forma"] for f in atual["formas"]]
        antes = [f["forma"] for f in anterior["formas"]]
        entraram = [f for f in agora if f not in antes]
        sairam = [f for f in antes if f not in agora]
    return {"atual": atual, "anterior": anterior, "entraram": entraram,
            "sairam": sairam}
