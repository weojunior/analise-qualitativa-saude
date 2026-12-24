#!/usr/bin/env python3
"""Parte 5b: concordâncias KWIC (keyword in context).

Uso:
    python run_kwic.py --prepared OUT_DIR --query alimentação [--mode lemma] [--window 6]
    python run_kwic.py --prepared OUT_DIR --query "alimenta.*" --mode regex

Saída: OUT_DIR/kwic/kwic_<consulta em NFC>_<modo>.csv e amostra no terminal.
No modo regex, OUT_DIR/kwic/kwic_<stem>_regex_<hash>.csv, e o terminal mostra
só as contagens e as formas casadas, sem o contexto.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import Lexique, manifesto  # noqa: E402
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline.argtypes import non_negative_int  # noqa: E402
from labiialex_pipeline.kwic import (  # noqa: E402
    DEFAULT_KWIC_MODE, KWIC_MODES, MODO_REGEX, KwicLine, concordance,
    kwic_file_name, kwic_variant, validar_consulta,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402
from labiialex_pipeline.errors import EXIT_PIPELINE_ERROR, PipelineError  # noqa: E402


#: Colunas fixas do CSV do KWIC.
COL_UCI = "uci_id"
COL_ESQUERDA = "esquerda"
COL_PALAVRA = "palavra"
COL_DIREITA = "direita"
KWIC_COLUMNS: tuple[str, ...] = (COL_UCI, COL_ESQUERDA, COL_PALAVRA, COL_DIREITA)
#: Prefixo da variável do corpus que tem o nome de uma coluna fixa do KWIC.
VAR_PREFIX = "var_"
#: Avisos do console do modo regex, que não mostra o contexto.
AVISO_CONTEXTO = (
    ">>> AVISO: o {nome} traz o contexto de cada ocorrência, com texto do "
    "corpus. Não o versione nem o compartilhe."
)
AVISO_FORMAS = (
    ">>> AVISO: as formas casadas são vocabulário do corpus e podem trazer "
    "nome próprio que escapou da anonimização."
)


def _variable_column(name: str) -> str:
    """Nome da coluna de uma variável do corpus no CSV do KWIC.

    Args:
        name: nome da variável no metadata ou na planilha.

    Returns:
        O nome, com ``VAR_PREFIX`` na frente quando ele coincide com uma
        coluna fixa do KWIC (``palavra`` vira ``var_palavra``).
    """
    return f"{VAR_PREFIX}{name}" if name in KWIC_COLUMNS else name


def main() -> int:
    parser = argparse.ArgumentParser(description="Concordâncias KWIC")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--mode", choices=KWIC_MODES, default=DEFAULT_KWIC_MODE,
                        help="lemma (padrão), exact ou regex (expressão "
                             "regular casada com a forma inteira)")
    parser.add_argument("--window", type=non_negative_int, default=6)
    parser.add_argument("--max", type=non_negative_int, default=40,
                        help="linhas mostradas no terminal (no modo regex, "
                             "formas casadas)")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "kwic", args, Path(args.prepared),
            variante=kwic_variant(args.query, args.mode),
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Grava a concordância do termo.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa. O manifesto só é gravado com código 0.
    """
    validar_consulta(args.query, args.mode)
    prepared = Path(args.prepared)
    info = ler_pasta_preparada(prepared)
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)

    lines = concordance(ucis, processor, args.query, window=args.window, mode=args.mode)
    out_dir = prepared / "kwic"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = [{COL_UCI: kl.uci_id,
             **{_variable_column(k): v for k, v in kl.variables.items()},
             COL_ESQUERDA: kl.left, COL_PALAVRA: kl.keyword, COL_DIREITA: kl.right}
            for kl in lines]
    # Colunas tiradas do corpus, para o CSV ter cabeçalho mesmo sem ocorrências.
    variables = list(dict.fromkeys(
        _variable_column(k) for uci in ucis for k in uci.variables))
    columns = [COL_UCI, *variables, COL_ESQUERDA, COL_PALAVRA, COL_DIREITA]
    out_path = out_dir / kwic_file_name(args.query, args.mode)
    pd.DataFrame(rows, columns=columns).to_csv(out_path, sep=";", index=False,
                                               encoding="utf-8")

    if args.mode == MODO_REGEX:
        _imprimir_regex(args.query, lines, out_path, args.max)
        return 0
    print(f"'{args.query}' (modo {args.mode}): {len(lines)} ocorrências em "
          f"{len({kl.uci_id for kl in lines})} documentos.")
    print(f"Concordância completa em {out_path}\n")
    for kl in lines[: args.max]:
        print(f"  [{kl.uci_id}] ...{kl.left:>40s} [ {kl.keyword} ] {kl.right}")
    return 0


def _imprimir_regex(
    query: str, lines: list[KwicLine], out_path: Path, maximo: int,
) -> None:
    """Mostra o resumo do modo regex, sem nenhuma linha de contexto.

    O console traz as contagens, as formas casadas com a contagem de cada uma
    (vocabulário, em ordem de contagem decrescente e de ponto de código) e o
    caminho do CSV, que é o único lugar do contexto.

    Args:
        query: Expressão como veio da linha de comando.
        lines: Linhas da concordância.
        out_path: Caminho do CSV gravado.
        maximo: Formas mostradas no máximo (``--max``).
    """
    formas = sorted(Counter(kl.keyword for kl in lines).items(),
                    key=lambda item: (-item[1], item[0]))
    print(f"'{query}' (modo {MODO_REGEX}): {len(lines)} ocorrências em "
          f"{len({kl.uci_id for kl in lines})} documentos, "
          f"{len(formas)} formas distintas.")
    print(f"Concordância completa em {out_path}")
    for forma, contagem in formas[:maximo]:
        print(f"  {forma}: {contagem}")
    if len(formas) > maximo:
        print(f"  (mais {len(formas) - maximo} formas no CSV)")
    print(AVISO_CONTEXTO.format(nome=out_path.name))
    print(AVISO_FORMAS)


if __name__ == "__main__":
    raise SystemExit(main())
