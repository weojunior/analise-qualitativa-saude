#!/usr/bin/env python3
"""Janela deslizante de termos ao longo do corpus. Fora do run_all.py.

Uso:
    python run_janela.py --prepared OUT_DIR --termos comida,enjoo \
        --tamanho 50 --passo 10 [--modo por_uci|global]

Lê o dicionário e o corpus da preparação, monta a sequência de lemas ativos
de cada UCI (com o estado do lema da preparação, RN-11) e conta os termos em
janelas de ``--tamanho`` lemas que andam ``--passo`` lemas. No modo
``por_uci`` (padrão) a janela não atravessa a fronteira entre UCIs. No modo
``global`` a sequência é o corpus concatenado, como no 1.20.1.

Saídas em ``OUT_DIR/janela/``:
    janela_termos.csv     uci_id, janela, inicio, fim, termo, contagem,
                          proporcao, presenca
    janela_termos.json    parâmetros, termos, cobertura e fronteiras
    janela_termos.png     proporção de cada termo ao longo do corpus
    manifesto_janela.json

Nenhum texto do corpus vai para as saídas nem para o console, que mostra só
contagens, caminhos e os termos digitados.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
# o cifrão de um nome ou de um rótulo não é fórmula do matplotlib
matplotlib.rcParams["text.parse_math"] = False
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import Lexique, manifesto  # noqa: E402
from labiialex_pipeline.argtypes import positive_int  # noqa: E402
from labiialex_pipeline.corpus import (  # noqa: E402
    build_lemma_states, import_prepared, segment_uces,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR, JanelaError, PipelineError,
)
from labiialex_pipeline.janela import (  # noqa: E402
    COLUNAS, MODO_GLOBAL, MODO_POR_UCI, MODOS, ResultadoDaJanela,
    TermoResolvido, calcular_janelas, linhas_do_csv, resolver_termos,
    separar_termos, validar_tamanho_e_passo,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402

#: Nome da etapa no manifesto e pasta das saídas.
ETAPA = "janela"
PASTA_DA_SAIDA = "janela"
#: Arquivos gravados.
ARQUIVO_CSV = "janela_termos.csv"
ARQUIVO_JSON = "janela_termos.json"
ARQUIVO_PNG = "janela_termos.png"
SAIDAS: tuple[str, ...] = (ARQUIVO_CSV, ARQUIVO_JSON, ARQUIVO_PNG)
#: Chave do ``prepared.json`` com a pasta do dicionário.
CHAVE_DICIONARIO = "dictionaries"
CHAVE_LINGUA = "lang"
LINGUA_PADRAO = "pt"
#: Tamanho-alvo da UCE quando o ``prepared.json`` não traz.
CHAVE_UCE = "uce_size_target"
UCE_PADRAO = 40
#: Separador e fim de linha do CSV e do JSON.
SEPARADOR = ";"
FIM_DE_LINHA = "\n"
#: Unidade da janela, registrada no JSON.
UNIDADE = "lemas ativos"
#: Figura: tamanho em polegadas, DPI e cor das fronteiras.
TAMANHO_DA_FIGURA = (11, 5)
DPI = 150
COR_DA_FRONTEIRA = "lightgray"


def main() -> int:
    """Ponto de entrada: janela deslizante de termos da pasta preparada."""
    parser = argparse.ArgumentParser(
        description="Janela deslizante de termos (fora do run_all)")
    parser.add_argument("--prepared", required=True,
                        help="pasta gravada pelo run_prepare.py")
    parser.add_argument("--termos", required=True,
                        help="de 1 a 6 termos separados por vírgula")
    parser.add_argument("--tamanho", type=positive_int, required=True,
                        help="tamanho da janela, em lemas ativos")
    parser.add_argument("--passo", type=positive_int, required=True,
                        help="passo entre janelas, em lemas ativos (no máximo "
                             "o tamanho)")
    parser.add_argument("--modo", choices=MODOS, default=MODO_POR_UCI,
                        help="por_uci (padrão: a janela não atravessa a "
                             "fronteira entre UCIs) ou global (corpus "
                             "concatenado, como o 1.20.1)")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            ETAPA, args, Path(args.prepared))
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Confere as entradas, conta os termos e grava as saídas.

    Tudo o que pode parar a etapa é conferido antes de criar a pasta
    ``janela``: termos, tamanho e passo, pasta preparada, caminhos de saída,
    dicionário, corpus e termos fora dos lemas ativos.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        0. O manifesto é gravado pelo ``main``.

    Raises:
        PipelineError: entrada ausente ou inválida.
    """
    termos = separar_termos(args.termos)
    validar_tamanho_e_passo(args.tamanho, args.passo)
    prepared = Path(args.prepared)
    info = ler_pasta_preparada(prepared)
    if CHAVE_DICIONARIO not in info:
        raise JanelaError(f"o prepared.json de {prepared} não diz a pasta do "
                          "dicionário; rode de novo o run_prepare.py")
    out_dir = prepared / PASTA_DA_SAIDA
    _conferir_saidas(out_dir)
    processor, unidades = _sequencias(info)
    vocabulario = {lema for _, lemas in unidades for lema in lemas}
    resolvidos, avisos = resolver_termos(
        termos, lambda t: processor.lemma(processor.query_form(t)), vocabulario)
    resultado = calcular_janelas(
        unidades, [r.forma for r in resolvidos], args.tamanho, args.passo,
        args.modo)
    n_sem_lema = sum(not lemas for _, lemas in unidades)
    resumo = _resumo(resolvidos, avisos, resultado, len(unidades), n_sem_lema)

    abrir_etapa(ETAPA, prepared)
    with (out_dir / ARQUIVO_CSV).open("w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida, delimiter=SEPARADOR,
                              lineterminator=FIM_DE_LINHA)
        escritor.writerow(COLUNAS)
        escritor.writerows(linhas_do_csv(resultado))
    (out_dir / ARQUIVO_JSON).write_text(
        json.dumps(resumo, ensure_ascii=False, indent=2) + FIM_DE_LINHA,
        encoding="utf-8")
    _desenhar(resultado, out_dir / ARQUIVO_PNG)
    _imprimir(resumo, avisos, out_dir)
    return 0


def _sequencias(info: dict[str, Any]) -> tuple[Any, list[tuple[str, list[str]]]]:
    """Lemas ativos de cada UCI, na ordem do corpus e do texto.

    Lê o dicionário e o corpus como o ``run_extras.py --what conceitos`` e
    segmenta em UCEs com o tamanho da preparação, para que o lema e o estado
    de cada forma sejam os da matriz (RN-11).

    Args:
        info: conteúdo do ``prepared.json``.

    Returns:
        O pré-processador, com o estado do lema do corpus, e
        ``(uci_id, lemas ativos)`` de cada UCI.

    Raises:
        PipelineError: dicionário ou corpus ilegíveis.
    """
    lexique = Lexique.load(Path(info[CHAVE_DICIONARIO]),
                           lang=info.get(CHAVE_LINGUA, LINGUA_PADRAO))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    tamanho_uce = info.get(CHAVE_UCE, UCE_PADRAO)
    unidades = []
    for uci in ucis:
        uces = segment_uces(uci, processor, tamanho_uce)
        unidades.append(
            (uci.uci_id, [lema for uce in uces for lema in uce.active_lemmas]))
    return processor, unidades


def _conferir_saidas(out_dir: Path) -> None:
    """Para quando a pasta ``janela`` ou uma saída não pode ser gravada.

    Args:
        out_dir: pasta ``janela``.

    Raises:
        JanelaError: ``janela`` existe e não é pasta, ou uma saída existe e
            não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise JanelaError(f"{out_dir} existe e não é uma pasta; remova ou "
                          "renomeie antes de rodar a janela")
    for nome in SAIDAS:
        caminho = out_dir / nome
        if caminho.exists() and not caminho.is_file():
            raise JanelaError(f"{caminho} existe e não é um arquivo; remova ou "
                              "renomeie antes de rodar a janela")


def _resumo(
    resolvidos: list[TermoResolvido], avisos: list[str],
    resultado: ResultadoDaJanela, n_uci: int, n_uci_sem_lema: int,
) -> dict[str, Any]:
    """Monta o JSON da etapa, só com parâmetros, termos, ids e números.

    Args:
        resolvidos: termos que entraram e as formas deles.
        avisos: avisos dos termos fora ou repetidos.
        resultado: o cálculo.
        n_uci: UCIs do corpus.
        n_uci_sem_lema: UCIs sem lema ativo, que ficam sem janela.

    Returns:
        O dicionário, com as chaves na ordem de gravação.
    """
    cobertura = resultado.cobertura
    return {
        "modo": resultado.modo,
        "unidade": UNIDADE,
        "tamanho": resultado.tamanho,
        "passo": resultado.passo,
        "termos": [{"termo": r.termo, "forma": r.forma} for r in resolvidos],
        "avisos_dos_termos": avisos,
        "n_uci": n_uci,
        "n_uci_sem_lema": n_uci_sem_lema,
        "n_lemas": sum(c.n_lemas for c in cobertura),
        "n_janelas": len(resultado.janelas),
        "n_janelas_unicas": sum(c.janela_unica for c in cobertura),
        "n_janelas_que_atravessam": resultado.n_janelas_que_atravessam,
        "lemas_cobertos": sum(c.lemas_cobertos for c in cobertura),
        "lemas_nao_cobertos": sum(c.lemas_nao_cobertos for c in cobertura),
        "n_unidades_com_cauda": sum(
            c.lemas_nao_cobertos > 0 for c in cobertura),
        "cobertura": [
            {"uci_id": c.uci_id, "n_lemas": c.n_lemas, "n_janelas": c.n_janelas,
             "janela_unica": c.janela_unica, "lemas_cobertos": c.lemas_cobertos,
             "lemas_nao_cobertos": c.lemas_nao_cobertos}
            for c in cobertura],
        "fronteiras": [
            {"uci_id": f.uci_id, "inicio": f.inicio, "fim": f.fim}
            for f in resultado.fronteiras],
    }


def _desenhar(resultado: ResultadoDaJanela, caminho: Path) -> None:
    """Desenha a proporção de cada termo ao longo do corpus.

    O eixo x é a posição do centro da janela na sequência concatenada dos
    lemas ativos, nos dois modos. No modo por UCI cada UCI é um trecho
    separado da curva. As linhas verticais marcam o início de cada UCI.

    Args:
        resultado: o cálculo.
        caminho: arquivo PNG.
    """
    deslocamento = {f.uci_id: f.inicio - 1 for f in resultado.fronteiras}
    trechos: dict[str, list[tuple[float, list[float]]]] = {}
    for janela in resultado.janelas:
        base = (deslocamento.get(janela.uci_id, 0)
                if resultado.modo == MODO_POR_UCI else 0)
        centro = base + (janela.inicio + janela.fim) / 2
        efetivo = janela.fim - janela.inicio + 1
        chave = janela.uci_id if resultado.modo == MODO_POR_UCI else ""
        trechos.setdefault(chave, []).append(
            (centro, [c / efetivo for c in janela.contagens]))
    fig, ax = plt.subplots(figsize=TAMANHO_DA_FIGURA)
    cores = plt.rcParams["axes.prop_cycle"].by_key()["color"]
    for fronteira in resultado.fronteiras[1:]:
        ax.axvline(fronteira.inicio - 0.5, color=COR_DA_FRONTEIRA, lw=0.8)
    for indice, termo in enumerate(resultado.termos):
        cor = cores[indice % len(cores)]
        for numero, pontos in enumerate(trechos.values()):
            ax.plot([p[0] for p in pontos], [p[1][indice] for p in pontos],
                    color=cor, marker="." if len(pontos) == 1 else None,
                    label=termo if numero == 0 else None)
    ax.set_xlabel("posição no corpus (lemas ativos; linhas: início de cada UCI)")
    ax.set_ylabel("proporção na janela")
    modo = ("por UCI" if resultado.modo == MODO_POR_UCI
            else "global, atravessa as UCIs")
    ax.set_title(f"Janela deslizante de termos ({modo}; tamanho "
                 f"{resultado.tamanho}, passo {resultado.passo})")
    ax.legend()
    fig.tight_layout()
    fig.savefig(caminho, dpi=DPI)
    plt.close(fig)


def _imprimir(resumo: dict[str, Any], avisos: list[str], out_dir: Path) -> None:
    """Mostra no console só contagens, caminhos e os avisos.

    Args:
        resumo: o JSON da etapa.
        avisos: avisos dos termos fora ou repetidos.
        out_dir: pasta ``janela``.
    """
    print(f"Janela deslizante ({resumo['modo']}, tamanho {resumo['tamanho']}, "
          f"passo {resumo['passo']}): {len(resumo['termos'])} termos, "
          f"{resumo['n_janelas']} janelas em {resumo['n_uci']} UCIs com "
          f"{resumo['n_lemas']} lemas ativos")
    print(f"Saídas em {out_dir}")
    for aviso in avisos:
        print(f">>> AVISO: {aviso}")
    if resumo["n_uci_sem_lema"]:
        print(f">>> AVISO: {resumo['n_uci_sem_lema']} UCIs sem lema ativo "
              "ficaram sem janela.")
    if resumo["n_janelas_unicas"]:
        print(f">>> AVISO: {resumo['n_janelas_unicas']} unidades menores que a "
              f"janela de {resumo['tamanho']} lemas viraram janela única; a "
              "proporção delas divide pelo número de lemas da unidade.")
    if resumo["lemas_nao_cobertos"]:
        print(f">>> AVISO: {resumo['lemas_nao_cobertos']} lemas ativos de "
              f"{resumo['n_unidades_com_cauda']} unidades ficaram na cauda, "
              "fora de qualquer janela (só janelas inteiras; ver a cobertura "
              f"no {ARQUIVO_JSON}).")
    if resumo["modo"] == MODO_GLOBAL:
        print(f">>> AVISO: modo global: {resumo['n_janelas_que_atravessam']} "
              "janelas atravessam a fronteira entre UCIs e misturam "
              "documentos; a ordem dos documentos é a do corpus, não uma "
              "ordem no tempo.")


if __name__ == "__main__":
    raise SystemExit(main())
