"""Leitura dos resultados: ficha de cada análise, classes, tabelas e formas."""

from __future__ import annotations

import csv
import re
from collections import Counter
from collections.abc import Collection
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from labiialex_pipeline.readers import decode_text
from labiialex_pipeline.situacao_etapas import e_de_preparacao_anterior

from . import catalogo, listas, preparo, registros
from .analises import (
    DESATUALIZADA,
    PREFIXO_DO_MANIFESTO,
    Situacao,
    calcular_situacoes,
    conferir_anterior,
)
from .arquivos import ler_json, resolver_arquivo
from .corpus import COLUNAS_RESERVADAS
from .erros import NaoEncontrado, RequisicaoInvalida
from .rodadas import Rodada, ler_lista, ler_nomes

SEPARADORES = ";,\t"
#: Começo da linha de aviso no terminal, que o manifesto não tem.
MARCA_DE_AVISO = re.compile(r"^(>+\s*)?(AVISO|Aviso):\s*")
LIMITE_PADRAO = 500
LIMITE_MAXIMO = 5000
SEM_CLASSE = 0
CASAS_DO_PERCENTUAL = 1
GRUPO_DO_TIPO = {"figura": "figuras", "tabela": "tabelas", "pagina": "paginas",
                 "outro": "outros"}
#: Onde cada análise grava avisos fora do manifesto.
AVISOS_NOS_JSON: dict[str, tuple[tuple[str, str], ...]] = {
    "chd": (("chd/comparison.json", "warnings"),),
    "simi": (("simi/simi_comparison.json", "community_warning"),
             ("simi/simi_comparison.json", "layout_warning")),
    "janela": (("janela/janela_termos.json", "avisos_dos_termos"),),
}
#: Nome do arquivo quando ele difere da variante do manifesto.
ARQUIVO_DA_VARIANTE = {"ngrams_n2": "bigramas", "ngrams_n3": "trigramas"}

Linha = dict[str, str]


def montar(
    rodada: Rodada, analise: str, vivas: Collection[str] = (),
) -> dict[str, Any]:
    """Monta a ficha de resultado de uma análise.

    Args:
        rodada: rodada.
        analise: id do comando.
        vivas: ids das tarefas em curso.

    Returns:
        A resposta da rota de resultados. A CHD traz também as classes.

    Raises:
        NaoEncontrado: se a análise não existe.
    """
    comando = catalogo.obter_comando(analise)
    if comando["interno"]:
        raise NaoEncontrado(f"A análise {analise!r} não tem resultado próprio.")
    situacao = calcular_situacoes(rodada, vivas)[analise]
    ultimo = situacao.manifestos[0] if situacao.manifestos else {}
    ficha = {
        **situacao.para_json(),
        "parametros": ultimo.get("parametros") or {},
        "avisos": _reunir_avisos(rodada, situacao, ultimo),
        "numeros": _ler_numeros(rodada.saida, comando),
        **_listar_arquivos(rodada.saida, comando,
                           situacao.situacao == DESATUALIZADA),
        "como_ler": comando["como_ler"],
        "cuidados": comando["cuidados"],
        "variantes": _listar_variantes(rodada.saida, comando, situacao),
    }
    if analise == catalogo.CHD:
        ficha.update(_ler_classes(rodada))
    return ficha


def descrever_formas(rodada: Rodada) -> dict[str, Any]:
    """Lista as formas ativas e em quais listas da rodada cada uma está.

    Args:
        rodada: rodada.

    Returns:
        ``total`` e ``formas``.

    Raises:
        NaoEncontrado: se a rodada não foi preparada.
    """
    onde: dict[str, list[str]] = {}
    for lista in listas.ARQUIVOS:
        for item in ler_lista(rodada, lista).itens:
            for valor in set(listas.identificar_item(lista, item)):
                onde.setdefault(valor, []).append(lista)
    formas = preparo.ler_formas(rodada.saida)
    return {"total": len(formas),
            "formas": [{**f, "listas": onde.get(f["forma"], [])} for f in formas]}


def ler_tabela(
    rodada: Rodada, arquivo: str, inicio: int = 0, limite: int = LIMITE_PADRAO,
) -> dict[str, Any]:
    """Lê uma parte de um CSV da saída.

    Args:
        rodada: rodada.
        arquivo: caminho relativo à saída.
        inicio: primeira linha, a partir de 0.
        limite: máximo de linhas.

    Returns:
        ``colunas``, ``tipos``, ``linhas`` (células em texto) e ``total``.

    Raises:
        NaoEncontrado: se o arquivo não existe ou fica fora da saída.
        RequisicaoInvalida: se o arquivo não é CSV ou os números são inválidos.
    """
    if not arquivo.lower().endswith(".csv"):
        raise RequisicaoInvalida("Só arquivo CSV abre como tabela.")
    if inicio < 0 or not 1 <= limite <= LIMITE_MAXIMO:
        raise RequisicaoInvalida(
            f"Peça de 1 a {LIMITE_MAXIMO} linhas, a partir da linha 0.")
    caminho = resolver_arquivo(rodada.saida, arquivo)
    texto = decode_text(caminho.read_bytes(), caminho.name)
    primeira = texto.split("\n", 1)[0]
    separador = max(SEPARADORES, key=primeira.count)
    linhas = list(csv.reader(texto.splitlines(keepends=True), delimiter=separador))
    colunas = linhas[0] if linhas else []
    corpo = linhas[1:]
    return {
        "arquivo": arquivo, "colunas": colunas,
        "tipos": [_descobrir_tipo(corpo, i) for i in range(len(colunas))],
        "linhas": corpo[inicio:inicio + limite],
        "inicio": inicio, "limite": limite, "total": len(corpo),
    }


def ler_csv(caminho: Path) -> list[Linha]:
    """Lê um CSV do pipeline (separado por ``;``) em dicionários.

    Args:
        caminho: arquivo.

    Returns:
        Uma linha por registro, vazio se o arquivo falta.
    """
    if not caminho.is_file():
        return []
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=preparo.SEPARADOR))


def separar_variaveis(linha: Linha) -> Linha:
    """Tira de uma linha do ``uce_meta.csv`` as colunas do pipeline.

    Args:
        linha: linha lida.

    Returns:
        Só as variáveis do estudo.
    """
    return {c: v for c, v in linha.items() if c not in COLUNAS_RESERVADAS}


def _reunir_avisos(
    rodada: Rodada, situacao: Situacao, manifesto: dict[str, Any],
) -> list[str]:
    """Junta os avisos do manifesto, dos JSON e da tarefa que fez o resultado."""
    avisos = list(manifesto.get("avisos") or [])
    for arquivo, caminho in AVISOS_NOS_JSON.get(situacao.analise, ()):
        valor = preparo.ler_caminho(ler_json(rodada.saida / arquivo), caminho)
        avisos += valor if isinstance(valor, list) else [valor] if valor else []
    avisos += _ler_avisos_da_tarefa(rodada, situacao)
    limpos = (MARCA_DE_AVISO.sub("", str(aviso)).strip() for aviso in avisos)
    return list(dict.fromkeys(limpos))


def _ler_avisos_da_tarefa(rodada: Rodada, situacao: Situacao) -> list[str]:
    """Avisos da última tarefa concluída, se foi ela que fez o resultado."""
    if rodada.do_terminal:
        return []
    for registro in registros.listar(rodada.registros):
        if (registro["comando"] == situacao.analise
                and registro["situacao"] == registros.CONCLUIDA):
            de_outra = (
                conferir_anterior(situacao.rodada_em, registro.get("inicio"))
                or conferir_anterior(registro.get("fim"), situacao.rodada_em))
            return [] if de_outra else registro.get("avisos") or []
    return []


def _ler_numeros(saida: Path, comando: catalogo.Comando) -> list[dict[str, Any]]:
    """Lê os números que o catálogo declara, sem os que faltam."""
    numeros = []
    for numero in comando["numeros"]:
        valor = preparo.ler_caminho(
            ler_json(saida / numero["arquivo"]), numero["caminho"])
        if valor is not None:
            numeros.append({"chave": numero["chave"], "rotulo": numero["rotulo"],
                            "valor": valor, "formato": numero["formato"],
                            "ajuda": numero["ajuda"]})
    return numeros


def _listar_arquivos(
    saida: Path, comando: catalogo.Comando, velha: bool,
) -> dict[str, list[dict[str, Any]]]:
    """Lista os arquivos da análise por tipo, os principais primeiro."""
    grupos: dict[str, list[dict[str, Any]]] = {g: [] for g in GRUPO_DO_TIPO.values()}
    declaradas = comando["saidas"]
    # o padrão mais longo decide: specificities_x_r.csv não é specificities_x.csv
    por_tamanho = sorted(declaradas, key=lambda s: -len(s["arquivo"]))
    achados = {p.relative_to(saida).as_posix(): p
               for s in declaradas for p in saida.glob(s["arquivo"]) if p.is_file()}
    donos = {nome: next(s for s in por_tamanho if fnmatchcase(nome, s["arquivo"]))
             for nome in achados}
    for declarada in sorted(declaradas, key=lambda s: not s["principal"]):
        for nome in sorted(n for n, dono in donos.items() if dono is declarada):
            grupos[GRUPO_DO_TIPO[declarada["tipo"]]].append({
                "arquivo": nome, "titulo": declarada["titulo"],
                "descricao": declarada["descricao"],
                "principal": declarada["principal"],
                "tamanho": achados[nome].stat().st_size,
                "desatualizado": velha or e_de_preparacao_anterior(
                    achados[nome], saida),
            })
    return grupos


def _listar_variantes(
    saida: Path, comando: catalogo.Comando, situacao: Situacao,
) -> list[dict[str, Any]]:
    """Lista cada rodada guardada de uma análise que aceita várias."""
    if not comando["varias"]:
        return []
    pasta = saida / Path(comando["manifestos"][0]).parent
    prefixo = "kwic_" if comando["id"] == catalogo.KWIC else ""
    parametros = {m["variante"]: m.get("parametros") for m in situacao.manifestos}
    variantes = []
    for variante in sorted(situacao.variantes, reverse=True,
                           key=lambda v: (v.rodada_em or "", v.nome or "")):
        base = ARQUIVO_DA_VARIANTE.get(variante.nome, f"{prefixo}{variante.nome}")
        variantes.append({
            "variante": variante.nome, "rodada_em": variante.rodada_em,
            "situacao": variante.situacao, "motivo": variante.motivo,
            "parametros": parametros.get(variante.nome) or {},
            "arquivos": sorted(
                p.relative_to(saida).as_posix() for p in pasta.iterdir()
                if p.stem == base and not p.name.startswith(PREFIXO_DO_MANIFESTO)),
        })
    return variantes


def _ler_classes(rodada: Rodada) -> dict[str, Any]:
    """Monta as classes da CHD, com palavras, trechos típicos e nomes."""
    pasta = rodada.saida / "chd"
    trechos = {linha["uce_id"]: linha for linha in ler_csv(pasta / "chd_classes.csv")}
    tamanhos = Counter(int(t["classe_py"]) for t in trechos.values())
    classificados = sum(n for c, n in tamanhos.items() if c != SEM_CLASSE)
    nomes = ler_nomes(rodada)
    termos = ler_csv(pasta / "characteristic_terms.csv")
    segmentos = ler_csv(pasta / "typical_segments.csv")
    comparacao = ler_json(pasta / "comparison.json")
    classes = []
    for rotulo in ler_csv(pasta / "rotulos_classes.csv"):
        classe = rotulo["classe"]
        nome = nomes["nomes_classes"].get(classe, {})
        n_uce = int(rotulo["n_uce"])
        classes.append({
            "classe": int(classe), "n_uce": n_uce,
            "percentual": round(100 * n_uce / classificados, CASAS_DO_PERCENTUAL)
            if classificados else None,
            "rotulo_sugerido": rotulo["rotulo"],
            "nome": nome.get("nome") or None, "nota": nome.get("nota") or None,
            "termos": _separar_termos(termos, classe, "+"),
            "antiperfil": _separar_termos(termos, classe, "-"),
            "trechos": [_montar_trecho(s, trechos.get(s["uce_id"], {}))
                        for s in segmentos if s["classe"] == classe],
        })
    return {
        "classes": classes, "n_total": len(trechos),
        "n_sem_classe": tamanhos[SEM_CLASSE],
        "rand": preparo.ler_caminho(
            comparacao, "r_reference.adjusted_rand_index_vs_python"),
        "estabilidade": preparo.ler_caminho(comparacao, "stability.stability"),
        "nomes_de_outra_analise": nomes["nomes_de_outra_analise"],
        "nomes_antigos": nomes["nomes_antigos"],
    }


def _separar_termos(
    termos: list[Linha], classe: str, sinal: str,
) -> list[dict[str, Any]]:
    """Palavras de uma classe com o sinal pedido, na ordem do arquivo."""
    return [
        {"forma": t["forma"], "qui2": float(t["qui2"]),
         "n_classe": int(t["n_classe"]), "n_total": int(t["n_total"])}
        for t in termos if t["classe"] == classe and t["sinal"] == sinal
    ]


def _montar_trecho(segmento: Linha, origem: Linha) -> dict[str, Any]:
    """Trecho típico com o documento e as variáveis dele."""
    return {
        "rank": int(segmento["rank"]), "uce_id": segmento["uce_id"],
        "uci_id": origem.get("uci_id"), "texto": segmento["texto"],
        "score": float(segmento["score"]), "variaveis": separar_variaveis(origem),
    }


def _descobrir_tipo(linhas: list[list[str]], coluna: int) -> str:
    """Diz se todas as células preenchidas da coluna são números."""
    celulas = [linha[coluna] for linha in linhas
               if len(linha) > coluna and linha[coluna].strip()]
    try:
        for celula in celulas:
            float(celula)
    except ValueError:
        return "texto"
    return "numero" if celulas else "texto"
