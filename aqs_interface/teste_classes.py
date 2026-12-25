"""Teste de números de classes: uma CHD por valor, numa pasta à parte.

Cada valor roda numa cópia só dos arquivos da preparação, em
``teste_classes/k<k>/``. A CHD da rodada não muda.
"""

from __future__ import annotations

import os
import shutil
import threading
from pathlib import Path
from typing import Any

from . import catalogo, preparo
from .arquivos import conferir_dentro, ler_json
from .avisos import traduzir
from .erros import (
    MSG_ATALHO,
    ArquivoDanificado,
    Conflito,
    DadosInvalidos,
    NaoEncontrado,
)
from .resultados import COLUNAS_DOS_TERMOS, TERMOS
from .rodadas import MANIFESTO_DA_CHD, PASTA_DO_TESTE, Rodada
from .tabelas import ler_csv

MAX_VALORES = 6
MAX_FORMAS = 6
PREFIXO_DO_VALOR = "k"
#: O que o ``run_chd.py`` lê da preparação.
ARQUIVOS_DO_PREPARO = (
    preparo.PREPARADO, preparo.MANIFESTO_DO_PREPARO, "dtm.csv", "uce_meta.csv",
    "uce_texts.csv",
)
COMPARACAO = "chd/comparison.json"
REFAZER = "Teste de novo."
#: Figura que compara os números testados, ao lado das pastas de cada um.
FIGURA = "numero_de_classes.png"
FIGURA_PARCIAL = "numero_de_classes_parcial.png"
MSG_SEM_FIGURA = "Nenhum número de classes testado na preparação atual."
#: O desenho não aceita dois pedidos ao mesmo tempo.
_TRAVA_DO_DESENHO = threading.Lock()


def listar_valores(opcoes: dict[str, Any]) -> list[int]:
    """Lista os números de classes pedidos.

    Args:
        opcoes: ``de`` e ``ate``, já validados pelo catálogo.

    Returns:
        Os valores, do menor ao maior.

    Raises:
        DadosInvalidos: se a faixa está invertida ou é longa demais.
    """
    padroes = {o["nome"]: o["padrao"] for o in
               catalogo.obter_comando(catalogo.TESTE_DE_CLASSES)["opcoes"]}
    de, ate = (opcoes.get(nome, padroes[nome]) for nome in ("de", "ate"))
    if not de <= ate < de + MAX_VALORES:
        raise DadosInvalidos(
            f"Escolha uma faixa crescente, com até {MAX_VALORES} valores.")
    return list(range(de, ate + 1))


def achar_pasta(rodada: Rodada, k: int) -> Path:
    """Pasta do teste de um número de classes."""
    return rodada.pasta / PASTA_DO_TESTE / f"{PREFIXO_DO_VALOR}{k}"


def montar_argumentos(rodada: Rodada, k: int) -> list[str]:
    """Argumentos do ``run_chd.py`` para um valor.

    Args:
        rodada: rodada da interface.
        k: número de classes.

    Returns:
        Os argumentos da linha de comando.
    """
    return ["--prepared", str(achar_pasta(rodada, k)), "--n-classes", str(k),
            "--stability"]


def preparar_pasta(rodada: Rodada, k: int) -> None:
    """Refaz a pasta do teste só com os arquivos da preparação.

    Args:
        rodada: rodada da interface, preparada.
        k: número de classes.

    Raises:
        Conflito: se a pasta dos testes é um atalho para fora da rodada.
    """
    pasta = achar_pasta(rodada, k)
    if not conferir_dentro(pasta.parent, rodada.pasta):
        raise Conflito(MSG_ATALHO.format(pasta=PASTA_DO_TESTE))
    if pasta.is_symlink():
        pasta.unlink()
    elif pasta.is_dir():
        shutil.rmtree(pasta)
    pasta.mkdir(parents=True)
    for nome in ARQUIVOS_DO_PREPARO:
        if (rodada.saida / nome).is_file():
            shutil.copyfile(rodada.saida / nome, pasta / nome)


def descrever(rodada: Rodada) -> dict[str, Any]:
    """Descreve os testes já feitos na rodada.

    Args:
        rodada: rodada.

    Returns:
        ``preparada_em`` e, em ``valores``, um item por número testado.
    """
    preparada_em = preparo.ler_data(rodada.saida)
    base = rodada.pasta / PASTA_DO_TESTE
    valores = []
    if not rodada.do_terminal and base.is_dir():
        for pasta in base.glob(f"{PREFIXO_DO_VALOR}*"):
            numero = pasta.name.removeprefix(PREFIXO_DO_VALOR)
            comparacao = ler_json(pasta / COMPARACAO)
            data = preparo.ler_caminho(ler_json(pasta / MANIFESTO_DA_CHD), "data")
            # sem o manifesto, a CHD do teste não terminou
            if numero.isdigit() and data and isinstance(comparacao, dict):
                valores.append(_descrever_valor(
                    pasta, int(numero), comparacao, data, preparada_em))
    return {"preparada_em": preparada_em,
            "valores": sorted(valores, key=lambda v: v["k"])}


def desenhar(rodada: Rodada, tinta: str) -> Path:
    """Grava a figura que compara os números de classes testados.

    Args:
        rodada: rodada da interface.
        tinta: cor das linhas, a de agora, porque o programa pode ter aberto antes
            de a pessoa a trocar.

    Returns:
        O caminho do PNG, com os testes feitos até agora.

    Raises:
        NaoEncontrado: se não há teste da preparação atual.
        Conflito: se a pasta dos testes é um atalho para fora da rodada.
    """
    # o matplotlib demora a carregar, e só esta figura precisa dele aqui
    from labiialex_pipeline.figuras_classes import desenhar_teste_de_classes

    valores = descrever(rodada)["valores"]
    if not valores:
        raise NaoEncontrado(MSG_SEM_FIGURA)
    pasta = rodada.pasta / PASTA_DO_TESTE
    if not conferir_dentro(pasta, rodada.pasta):
        raise Conflito(MSG_ATALHO.format(pasta=PASTA_DO_TESTE))
    with _TRAVA_DO_DESENHO:
        if not desenhar_teste_de_classes(pasta / FIGURA_PARCIAL, valores, tinta):
            (pasta / FIGURA).unlink(missing_ok=True)
            raise NaoEncontrado(MSG_SEM_FIGURA)
        os.replace(pasta / FIGURA_PARCIAL, pasta / FIGURA)
    return pasta / FIGURA


def _descrever_valor(
    pasta: Path, k: int, comparacao: dict[str, Any], data: str,
    preparada_em: str | None,
) -> dict[str, Any]:
    """Números e primeiras palavras de um teste."""
    tamanhos = {
        int(classe): n for classe, n in
        (preparo.ler_caminho(comparacao, "python.class_sizes") or {}).items()
        if int(classe) != 0}
    avisos = [traduzir(str(a)) for a in comparacao.get("warnings") or []]
    try:
        termos = ler_csv(pasta, TERMOS, COLUNAS_DOS_TERMOS, REFAZER)
    except ArquivoDanificado as erro:
        termos = []
        avisos.insert(0, str(erro))
    return {
        "k": k, "rodada_em": data,
        "desatualizado": preparo.ler_data(pasta) != preparada_em,
        "n_classes": preparo.ler_caminho(comparacao, "python.n_classes"),
        "tamanhos": [tamanhos[c] for c in sorted(tamanhos)],
        "menor_classe": min(tamanhos.values(), default=None),
        "percentual_classificado": preparo.ler_caminho(
            comparacao, "selecao.percentual"),
        "rand": preparo.ler_caminho(
            comparacao, "r_reference.adjusted_rand_index_vs_python"),
        "estabilidade": preparo.ler_caminho(comparacao, "stability.stability"),
        "classes": [
            {"classe": classe, "n_uce": tamanhos[classe],
             "formas": [t["forma"] for t in termos if t["sinal"] == "+"
                        and t["classe"] == str(classe)][:MAX_FORMAS]}
            for classe in sorted(tamanhos)],
        "avisos": avisos,
    }
