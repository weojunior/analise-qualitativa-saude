#!/usr/bin/env python3
"""Parte 5b: concordâncias KWIC (keyword in context).

Uso:
    python run_kwic.py --prepared OUT_DIR --query alimentação [--mode lemma] [--window 6]

Saída: OUT_DIR/kwic/kwic_<query>.csv  e amostra no terminal.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import Lexique, manifesto  # noqa: E402
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline.argtypes import non_negative_int  # noqa: E402
from labiialex_pipeline.kwic import concordance  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402
from labiialex_pipeline.errors import EXIT_PIPELINE_ERROR, PipelineError  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Concordâncias KWIC")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--query", required=True)
    parser.add_argument("--mode", choices=["lemma", "exact"], default="lemma")
    parser.add_argument("--window", type=non_negative_int, default=6)
    parser.add_argument("--max", type=non_negative_int, default=40,
                        help="linhas mostradas no terminal")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "kwic", args, Path(args.prepared), variante=args.query,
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
    prepared = Path(args.prepared)
    info = json.loads((prepared / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)

    lines = concordance(ucis, processor, args.query, window=args.window, mode=args.mode)
    out_dir = prepared / "kwic"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w]+", "_", args.query)
    rows = [{"uci_id": kl.uci_id, **kl.variables, "esquerda": kl.left,
             "palavra": kl.keyword, "direita": kl.right} for kl in lines]
    # Colunas tiradas do corpus, para o CSV ter cabeçalho mesmo sem ocorrências.
    variables = list(dict.fromkeys(k for uci in ucis for k in uci.variables))
    columns = ["uci_id", *variables, "esquerda", "palavra", "direita"]
    out_path = out_dir / f"kwic_{safe}.csv"
    pd.DataFrame(rows, columns=columns).to_csv(out_path, sep=";", index=False,
                                               encoding="utf-8")

    print(f"'{args.query}' (modo {args.mode}): {len(lines)} ocorrências em "
          f"{len({kl.uci_id for kl in lines})} documentos.")
    print(f"Concordância completa em {out_path}\n")
    for kl in lines[: args.max]:
        print(f"  [{kl.uci_id}] ...{kl.left:>40s} [ {kl.keyword} ] {kl.right}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
