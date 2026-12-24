#!/usr/bin/env python3
"""Parte 8: emoções (léxico NRC do syuzhet) por documento e por variável.

Completa o módulo de sentimento com as 8 categorias de emoção de Plutchik/NRC
(raiva, antecipação, nojo, medo, alegria, tristeza, surpresa, confiança) mais
valência (negativo/positivo). O R só exporta o léxico NRC em português do
syuzhet instalado (``r/emotions_reference.R``). A contagem é do Python
(``labiialex_pipeline/emotions.py``, RN-12): tokenizador do pipeline, casamento
exato com acento depois do NFC e contagem por ocorrência. Ao léxico exportado
se somam as grafias brasileiras vigentes da tabela de variantes do Acordo
Ortográfico de 1990 (``labiialex_pipeline/variantes_acordo1990.csv``).

Saídas em ``<prepared>/emotions/``: ``emotions_per_doc.csv``,
``emotions_auditoria_tokens.csv``, ``emotions.json``, as médias gerais e por
variável (CSV e PNG) e o léxico exportado (``_lexico_nrc.csv``).

Uso:
    python run_emotions.py --prepared OUT_DIR [--variables grupo,tema]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from pathlib import Path

import pandas as pd

import matplotlib
matplotlib.use("Agg")
# o cifrão de um nome ou de um rótulo não é fórmula do matplotlib
matplotlib.rcParams["text.parse_math"] = False
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import manifesto  # noqa: E402
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline.emotions import (  # noqa: E402
    EMOCOES,
    NOMES_PT,
    SENTIMENTOS,
    TABELA_VARIANTES,
    ContagemDocumento,
    LexicoNrc,
    LinhaAuditoria,
    ResumoVariantes,
    TabelaVariantes,
    aplicar_variantes,
    contar_documentos,
    ler_lexico,
    ler_variantes,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ConfigError,
    EmotionsError,
    PipelineError,
    RscriptError,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from run_sentiment import apagar_sobras  # noqa: E402

R_DIR = Path(__file__).resolve().parent / "r"
#: Script R que exporta o léxico NRC em português do syuzhet.
R_SCRIPT = R_DIR / "emotions_reference.R"
#: Léxico exportado pelo R, na pasta das emoções.
NOME_LEXICO = "_lexico_nrc.csv"
#: Versão do syuzhet gravada pelo R, na pasta das emoções.
NOME_VERSAO = "_syuzhet_versao.txt"
#: Contagem por documento.
NOME_POR_DOC = "emotions_per_doc.csv"
#: Auditoria token a token.
NOME_AUDITORIA = "emotions_auditoria_tokens.csv"
#: Versão do léxico, totais da limpeza e totais da contagem.
NOME_JSON = "emotions.json"
#: Cópia do corpus que versões anteriores gravavam para o R. Traz o texto dos
#: documentos e é apagada a cada rodada (RN-10).
NOME_DOCS_LEGADO = "_docs.csv"
#: Separador dos sentimentos de um token na auditoria.
SEPARADOR_SENTIMENTOS = "|"
#: Código de saída quando o R falha ou o léxico exportado é inválido.
CODIGO_FALHA_R = 3
#: Caracteres do stderr do R mostrados na mensagem de erro.
LIMITE_STDERR = 400
#: Origem do léxico, como o ``emotions.json`` a registra.
FONTE_LEXICO = 'syuzhet::get_sentiment_dictionary("nrc", language = "portuguese")'
#: Tabela de variantes como o ``emotions.json`` a registra, relativa à raiz.
FONTE_VARIANTES = f"{TABELA_VARIANTES.parent.name}/{TABELA_VARIANTES.name}"
#: Base normativa da tabela de variantes.
NORMA_VARIANTES = (
    "Acordo Ortográfico da Língua Portuguesa de 1990, Decreto 6.583/2008, "
    "formas conferidas no VOLP da ABL"
)
#: Rótulo do eixo das médias.
ROTULO_MEDIA = "ocorrências médias por documento"
#: Nomes em português das 8 emoções, na ordem das colunas.
EMOCOES_PT = [NOMES_PT[e] for e in EMOCOES]
#: Colunas do ``emotions_per_doc.csv`` que não são variável do corpus.
COLUNAS_FIXAS: tuple[str, ...] = (
    "doc_id", *(NOMES_PT[s] for s in SENTIMENTOS), "n_tokens", "n_casados")
#: Erro da variável com o nome de uma dessas colunas. Cita só nomes.
ERRO_COLUNA_FIXA = (
    "variável do corpus com o nome de uma coluna das emoções ({colunas}): "
    "{variaveis}. Renomeie a coluna no metadata.csv (ou na planilha do "
    "corpus), refaça a preparação e rode de novo."
)
#: Erro do nome que o ``--variables`` pede e o corpus não tem.
ERRO_VARIAVEL_INEXISTENTE = (
    "o --variables pede {pedidas}, que o corpus não tem. Variáveis do corpus: "
    "{existentes}."
)
#: Com mais valores que isso, a legenda da figura por variável vai para fora
#: do gráfico, em colunas de até ``VALORES_POR_COLUNA`` valores.
VALORES_NA_LEGENDA_INTERNA = 10
VALORES_POR_COLUNA = 25
#: Começo do nome do CSV e da figura de cada variável.
PREFIXO_POR_VARIAVEL = "emotions_by_"
#: O que não cabe em nome de arquivo e vira ``_`` no nome da variável.
FORA_DO_NOME = re.compile(r"[/:\\]")


def main() -> int:
    """Roda a etapa das emoções pela linha de comando.

    Returns:
        0 com sucesso, ``CODIGO_FALHA_R`` se o R falha ou o léxico exportado é
        inválido, ``EXIT_PIPELINE_ERROR`` para outra ``PipelineError`` (as duas
        com "ERRO: ..." no stderr), ou o código do manifesto.
    """
    parser = argparse.ArgumentParser(description="Emoções NRC (léxico do syuzhet)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--variables", default="")
    args = parser.parse_args()

    try:
        codigo, avisos = _executar(args)
    except (RscriptError, EmotionsError) as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return CODIGO_FALHA_R
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "emotions", args, Path(args.prepared),
            le_dicionario=False, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Conta as emoções NRC por documento e grava as saídas da etapa.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos já mostrados, que vão para o
        manifesto. O manifesto só é gravado com código 0.

    Raises:
        RscriptError: se o R não exporta o léxico.
        EmotionsError: se o léxico exportado ou a tabela de variantes é
            inválido.
        PastaPreparadaError: se a pasta preparada não existe ou não serve.
        ConfigError: se uma variável do corpus tem o nome de uma coluna das
            emoções ou se o ``--variables`` pede uma que não existe. Nada é
            gravado.
    """
    prepared = Path(args.prepared)
    info = ler_pasta_preparada(prepared)
    out_dir = prepared / "emotions"
    (out_dir / NOME_DOCS_LEGADO).unlink(missing_ok=True)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)

    var_names = list(dict.fromkeys(v for uci in ucis for v in uci.variables))
    _conferir_colunas_fixas(var_names)
    variables = _variaveis_pedidas(args.variables, var_names)

    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"Exportando o léxico NRC do syuzhet e contando emoções em "
          f"{len(ucis)} documentos ...")
    fonte, versao = _exportar_lexico(out_dir)
    tabela = ler_variantes()
    lexico, resumo = aplicar_variantes(fonte, tabela)
    print(f"Léxico NRC (syuzhet {versao}): {fonte.n_linhas} linhas, "
          f"{fonte.n_repetidas} repetidas e {fonte.n_multipalavra} multipalavra "
          f"fora, {len(fonte.sentimentos_por_palavra)} palavras no léxico.")
    print(f"Variantes do Acordo de 1990 ({tabela.nome}): "
          f"{resumo.n_acrescentadas + resumo.n_substituidas} variantes aplicadas "
          f"({resumo.n_acrescentadas} acrescentadas, {resumo.n_substituidas} "
          f"substituídas), {resumo.n_ja_presentes} já presentes, "
          f"{resumo.n_ausentes} originais fora do léxico, "
          f"{resumo.n_lusitanas_fora} grafias lusitanas fora. "
          f"{len(lexico.sentimentos_por_palavra)} palavras no casamento.")
    contagens, auditoria = contar_documentos(
        ((uci.uci_id, uci.text) for uci in ucis), lexico)

    _gravar_auditoria(auditoria, out_dir / NOME_AUDITORIA)
    _gravar_json(fonte, versao, (tabela, resumo, lexico), contagens,
                 out_dir / NOME_JSON)
    # só as variáveis: o texto não passa pelo quadro (RN-12)
    docs = pd.DataFrame([{"doc_id": uci.uci_id, **uci.variables} for uci in ucis],
                        columns=["doc_id", *var_names])
    emo = _quadro_por_documento(contagens).merge(docs, on="doc_id", how="left")
    emo.to_csv(out_dir / NOME_POR_DOC, sep=";", index=False, encoding="utf-8")

    # médias gerais e por variável
    overall = emo[EMOCOES_PT].mean()
    print("\nEmoções médias (corpus):")
    for e in EMOCOES_PT:
        print(f"  {e:12s} {overall[e]:.2f}")

    # média geral no corpus inteiro (gráfico único, sem estratificar)
    ov = overall.sort_values(ascending=False)
    ov.to_frame("media_corpus").to_csv(out_dir / "emotions_overall.csv",
                                       sep=";", encoding="utf-8")
    ax = ov.plot(kind="bar", figsize=(9, 5), color="#4C72B0", legend=False)
    ax.set_title("Emoções médias no corpus (léxico NRC do syuzhet)")
    ax.set_ylabel(ROTULO_MEDIA)
    ax.set_xlabel("")
    ax.bar_label(ax.containers[0], fmt="%.1f", padding=2, fontsize=9)
    plt.xticks(rotation=30, ha="right")
    plt.tight_layout(); plt.savefig(out_dir / "emotions_overall.png", dpi=130)
    plt.close()
    print("\nMédia geral -> emotions_overall.csv / emotions_overall.png")

    trechos = nomes_por_variavel(var_names)
    gravados: list[str] = []
    for var in variables:
        if emo[var].nunique() > 1:
            grp = emo.groupby(var)[EMOCOES_PT].mean()
            gravados.append(trechos[var])
            nome = f"{PREFIXO_POR_VARIAVEL}{trechos[var]}"
            grp.to_csv(out_dir / f"{nome}.csv", sep=";", encoding="utf-8")
            # gráfico de barras agrupadas
            legenda_fora = len(grp) > VALORES_NA_LEGENDA_INTERNA
            ax = grp.T.plot(kind="bar", figsize=(11, 6), legend=not legenda_fora)
            ax.set_title(f"Emoções médias por '{var}' (léxico NRC do syuzhet)")
            ax.set_ylabel(ROTULO_MEDIA)
            plt.tight_layout()
            if legenda_fora:  # depois do tight_layout, que espremeria o gráfico
                ax.legend(title=var, bbox_to_anchor=(1.01, 1), loc="upper left",
                          ncols=-(-len(grp) // VALORES_POR_COLUNA), fontsize=8)
            plt.savefig(out_dir / f"{nome}.png", dpi=130,
                        bbox_inches="tight" if legenda_fora else None)
            plt.close()
            print(f"\nEmoções por '{var}' -> {nome}.csv / .png")

    avisos = apagar_sobras(out_dir, PREFIXO_POR_VARIAVEL, gravados)
    for linha in manifesto.formatar_avisos(avisos):
        print(linha)

    print(f"\nAuditoria token a token -> {NOME_AUDITORIA}")
    print(f"Resultados em {out_dir}/")
    print("Aviso: NRC é um léxico traduzido automaticamente; trate como exploratório.")
    return 0, avisos


def nomes_por_variavel(variaveis: list[str]) -> dict[str, str]:
    """Dá a cada variável o nome que ela leva nos arquivos.

    É o nome da variável em NFC, com ``/``, ``:`` e barra invertida trocados
    por ``_``. O acento e o espaço ficam. O nome que já é de outra variável,
    sem diferenciar caixa, ganha ``_2``, ``_3`` e assim por diante. Os nomes
    que não mudam são dados antes dos trocados. É a regra dos arquivos da AFC.

    Args:
        variaveis: variáveis do corpus, na ordem do ``metadata.csv``.

    Returns:
        O nome de cada variável nos arquivos, sem repetição.
    """
    proprios = {v: unicodedata.normalize("NFC", v) for v in variaveis}
    limpos = {v: FORA_DO_NOME.sub("_", nome) for v, nome in proprios.items()}
    usados: set[str] = set()
    nomes: dict[str, str] = {}
    for variavel in sorted(variaveis, key=lambda v: limpos[v] != proprios[v]):
        nome, n = limpos[variavel], 1
        while nome.casefold() in usados:
            n += 1
            nome = f"{limpos[variavel]}_{n}"
        nomes[variavel] = nome
        usados.add(nome.casefold())
    return nomes


def _conferir_colunas_fixas(var_names: list[str]) -> None:
    """Para a etapa se uma variável tem o nome de uma coluna das emoções.

    Args:
        var_names: variáveis do corpus, na ordem em que aparecem.

    Raises:
        ConfigError: alguma variável está em ``COLUNAS_FIXAS``.
    """
    conflitos = [v for v in var_names if v in COLUNAS_FIXAS]
    if conflitos:
        raise ConfigError(ERRO_COLUNA_FIXA.format(
            colunas=", ".join(COLUNAS_FIXAS), variaveis=_citar(conflitos)))


def _variaveis_pedidas(opcao: str, var_names: list[str]) -> list[str]:
    """Lê o ``--variables``, ou devolve todas as variáveis do corpus.

    Args:
        opcao: nomes separados por vírgula, ou vazio.
        var_names: variáveis do corpus.

    Returns:
        As variáveis pedidas, na ordem do pedido, ou ``var_names``.

    Raises:
        ConfigError: um nome pedido não é variável do corpus.
    """
    pedidas = [v.strip() for v in opcao.split(",") if v.strip()]
    ausentes = [v for v in pedidas if v not in var_names]
    if ausentes:
        raise ConfigError(ERRO_VARIAVEL_INEXISTENTE.format(
            pedidas=_citar(ausentes), existentes=_citar(var_names)))
    return pedidas or var_names


def _citar(nomes: list[str]) -> str:
    """Nomes entre aspas simples, separados por vírgula."""
    return ", ".join(f"'{nome}'" for nome in nomes)


def _exportar_lexico(out_dir: Path) -> tuple[LexicoNrc, str]:
    """Chama o R para exportar o léxico NRC e lê o que ele gravou.

    Apaga antes o léxico e a versão de uma rodada anterior, para nunca ler
    saída velha, e confere o código de saída do R.

    Args:
        out_dir: pasta das emoções.

    Returns:
        O léxico lido e a versão do syuzhet.

    Raises:
        RscriptError: se o R sai com código diferente de zero ou não grava o
            léxico e a versão.
        EmotionsError: se o léxico gravado é inválido.
    """
    lexico_csv = out_dir / NOME_LEXICO
    versao_txt = out_dir / NOME_VERSAO
    for antigo in (lexico_csv, versao_txt):
        antigo.unlink(missing_ok=True)

    proc = run_rscript(R_SCRIPT, lexico_csv, versao_txt)
    if proc.stdout.strip():
        print(proc.stdout.strip())
    if proc.returncode != 0 or not lexico_csv.is_file() or not versao_txt.is_file():
        detalhe = (proc.stderr or "").strip()[:LIMITE_STDERR]
        raise RscriptError(
            "Falha ao calcular emoções: o R não exportou o léxico NRC do "
            f"syuzhet (código {proc.returncode}). {detalhe}".rstrip())
    versao = versao_txt.read_text(encoding="utf-8").strip()
    return ler_lexico(lexico_csv), versao


def _quadro_por_documento(contagens: list[ContagemDocumento]) -> pd.DataFrame:
    """Monta o quadro por documento com as colunas em português."""
    linhas = [
        {"doc_id": c.doc_id,
         **{NOMES_PT[s]: c.contagens[s] for s in SENTIMENTOS},
         "n_tokens": c.n_tokens, "n_casados": c.n_casados}
        for c in contagens
    ]
    return pd.DataFrame(linhas, columns=list(COLUNAS_FIXAS))


def _gravar_auditoria(auditoria: list[LinhaAuditoria], destino: Path) -> None:
    """Grava uma linha por token, com a marca do casamento por variante.

    As colunas são documento, posição, token, sentimentos e ``variante_de``,
    a entrada original quando o token casou por uma variante do Acordo de 1990.
    """
    quadro = pd.DataFrame(
        [(linha.doc_id, linha.posicao, linha.token,
          SEPARADOR_SENTIMENTOS.join(NOMES_PT[s] for s in linha.sentimentos),
          linha.variante_de)
         for linha in auditoria],
        columns=["doc_id", "posicao", "token", "sentimentos", "variante_de"],
    )
    quadro.to_csv(destino, sep=";", index=False, encoding="utf-8")


def _gravar_json(
    lexico: LexicoNrc, versao: str,
    variantes: tuple[TabelaVariantes, ResumoVariantes, LexicoNrc],
    contagens: list[ContagemDocumento], destino: Path,
) -> None:
    """Grava a versão e os totais do léxico, as variantes e a contagem.

    Args:
        lexico: léxico exportado pelo R, sem as variantes.
        versao: versão do syuzhet.
        variantes: a tabela lida, o resumo da aplicação e o léxico de
            casamento que resultou dela.
        contagens: contagem de cada documento.
        destino: caminho do ``emotions.json``.
    """
    tabela, resumo, casamento = variantes
    dados = {
        "lexico": {
            "fonte": FONTE_LEXICO,
            "versao_syuzhet": versao,
            "sha256_normalizado": lexico.sha256_normalizado,
            "n_linhas": lexico.n_linhas,
            "n_repetidas": lexico.n_repetidas,
            "n_multipalavra": lexico.n_multipalavra,
            "n_palavras": len(lexico.sentimentos_por_palavra),
        },
        "variantes": {
            "fonte": FONTE_VARIANTES,
            "norma": NORMA_VARIANTES,
            "sha256": tabela.sha256,
            "n_linhas": resumo.n_linhas,
            "n_acrescentadas": resumo.n_acrescentadas,
            "n_substituidas": resumo.n_substituidas,
            "n_ja_presentes": resumo.n_ja_presentes,
            "n_ausentes": resumo.n_ausentes,
            "n_lusitanas_fora": resumo.n_lusitanas_fora,
            "n_palavras_casamento": len(casamento.sentimentos_por_palavra),
        },
        "contagem": {
            "metodo": "ocorrência",
            "casamento": "exato, com acento, depois de NFC e minúsculas",
            "n_documentos": len(contagens),
            "n_tokens": sum(c.n_tokens for c in contagens),
            "n_casados": sum(c.n_casados for c in contagens),
        },
    }
    destino.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
