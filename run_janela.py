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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import Lexique, figuras, manifesto  # noqa: E402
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
#: Altura do painel de cada termo e do resto da figura, em polegadas.
ALTURA_DO_PAINEL = 1.05
MARGEM_DA_FIGURA = 1.1
#: Trecho com mais janelas que isto sai só com a linha, sem a marca de cada uma.
MAX_PONTOS_COM_MARCA = 40
#: Maior nome de documento escrito na figura.
MAX_NOME_DO_DOCUMENTO = 24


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
    with figuras.estilo():
        fig, eixos = figuras.nova(
            altura=len(resultado.termos) * ALTURA_DO_PAINEL + MARGEM_DA_FIGURA,
            nrows=len(resultado.termos), sharex=True, sharey=True, squeeze=False)
        for indice, (ax, termo) in enumerate(zip(eixos[:, 0], resultado.termos)):
            for fronteira in resultado.fronteiras[1:]:
                ax.axvline(fronteira.inicio - 0.5, color=figuras.LINHA, lw=0.6,
                           zorder=0)
            for pontos in trechos.values():
                xs, ys = zip(*((x, valores[indice]) for x, valores in pontos))
                ax.fill_between(xs, ys, color=figuras.COR_PRINCIPAL, alpha=0.15,
                                linewidth=0)
                ax.plot(xs, ys, "o-", color=figuras.COR_PRINCIPAL, lw=1.2,
                        ms=2.2 if len(pontos) <= MAX_PONTOS_COM_MARCA else 0,
                        clip_on=False, zorder=3)
            # altura fixa: os nomes dos documentos ficam acima do título
            ax.set_title(figuras.encurtar(termo), fontsize=figuras.CORPO, y=1.0, pad=3)
        ultimo = eixos[-1, 0]
        ultimo.set_ylim(0)
        ultimo.locator_params(axis="y", nbins=3)
        ultimo.set_xlim(0.5, resultado.fronteiras[-1].fim + 0.5)
        ultimo.set_xlabel("posição no corpus (palavras analisadas)")
        fig.supylabel("proporção na janela", fontsize=figuras.CORPO)
        for ax in eixos[:, 0]:
            figuras.usar_virgula(ax.yaxis)
            ax.tick_params(axis="x", bottom=ax is ultimo)
        _nomear_documentos(eixos[0, 0], resultado)
        modo = ("A janela não passa de um documento a outro."
                if resultado.modo == MODO_POR_UCI
                else "A janela atravessa os documentos.")
        figuras.anotar(
            fig, f"Janela de {resultado.tamanho} palavras analisadas, a cada "
                 f"{resultado.passo}. Linha vertical: começo de um documento. {modo}")
        figuras.salvar(fig, caminho)


def _nomear_documentos(ax: Any, resultado: ResultadoDaJanela) -> None:
    """Escreve o nome de cada documento no alto do primeiro painel.

    Deitado quando todos cabem no trecho deles, em pé quando só assim cabem, e
    nenhum quando o trecho é mais estreito que a letra.

    Args:
        ax: primeiro painel, com os limites finais.
        resultado: o cálculo, com o começo e o fim de cada documento.
    """
    alto = ax.secondary_xaxis("top")
    alto.spines["top"].set_visible(False)
    alto.tick_params(length=0, pad=figuras.CORPO * 1.7, labelsize=figuras.CORPO_MENOR,
                     labelcolor=figuras.TINTA_SECUNDARIA)
    fig = ax.figure
    fig.canvas.draw()
    fronteiras = resultado.fronteiras
    ponto = ax.get_window_extent().width / fronteiras[-1].fim * 72 / fig.dpi
    trechos = [(f.fim - f.inicio + 1) * ponto for f in fronteiras]
    nomes = [figuras.encurtar(f.uci_id, MAX_NOME_DO_DOCUMENTO) for f in fronteiras]
    if min(trechos) < figuras.CORPO_MENOR * 1.1:
        alto.set_xticks([])
        return
    cabem = all(len(nome) * figuras.CORPO_MENOR * 0.55 < trecho
                for nome, trecho in zip(nomes, trechos))
    alto.set_xticks([(f.inicio + f.fim) / 2 for f in fronteiras], nomes,
                    rotation=0 if cabem else 90)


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
