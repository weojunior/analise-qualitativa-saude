#!/usr/bin/env python3
"""Parte 9: análises complementares (nuvem, n-gramas, árvore de palavras, heatmap, YAKE).

Uso:
    python run_extras.py --prepared OUT_DIR --what wordcloud
    python run_extras.py --prepared OUT_DIR --what ngrams --n 2
    python run_extras.py --prepared OUT_DIR --what wordtree --query criança --direction right
    python run_extras.py --prepared OUT_DIR --what heatmap        (requer Parte 2)
    python run_extras.py --prepared OUT_DIR --what yake --n 3
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    segment_uces,
)
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline import extras, manifesto  # noqa: E402
from labiialex_pipeline.kwic import query_file_stem  # noqa: E402
from labiialex_pipeline.argtypes import positive_int  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402
from labiialex_pipeline.tokenize import tokenize  # noqa: E402
from labiialex_pipeline.errors import EXIT_PIPELINE_ERROR, PipelineError  # noqa: E402

#: Subcomandos que carregam o dicionário. Os outros leem só a matriz da preparação.
LEEM_O_DICIONARIO = ("ngrams", "wordtree", "yake")
#: Com menos de 2 colunas a figura do heatmap fica mais estreita que o título.
HEATMAP_MIN_COLUMNS = 2
#: Semente da nuvem: fixa a posição e a cor das palavras, e a imagem se repete.
WORDCLOUD_RANDOM_STATE = 0


def _load(prepared: Path):
    info = json.loads((prepared / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)
    # o mesmo estado do lema da preparação, para n-gramas e YAKE (RN-11)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    return info, processor, ucis


def _segment(ucis, processor, info):
    out = []
    for uci in ucis:
        out.extend(segment_uces(uci, processor, uce_size=info.get("uce_size_target", 40)))
    return out


def do_wordcloud(prepared, out_dir):
    from wordcloud import WordCloud
    forms = pd.read_csv(prepared / "forms.csv", sep=";", encoding="utf-8")
    freq = dict(zip(forms["forme"].astype(str), forms["frequencia"].astype(int)))
    wc = WordCloud(width=1100, height=750, background_color="white",
                   colormap="viridis", random_state=WORDCLOUD_RANDOM_STATE,
                   ).generate_from_frequencies(freq)
    wc.to_file(str(out_dir / "wordcloud.png"))
    print(f"Nuvem de palavras -> {out_dir / 'wordcloud.png'} ({len(freq)} formas)")


def do_ngrams(prepared, out_dir, processor, ucis, info, n):
    uces = _segment(ucis, processor, info)
    counts = extras.ngram_counts(uces, n=n)
    rows = [{"ngrama": " ".join(g), "frequencia": c} for g, c in counts.most_common(200)]
    label = {2: "bigramas", 3: "trigramas"}.get(n, f"{n}-gramas")
    path = out_dir / f"{label}.csv"
    pd.DataFrame(rows, columns=["ngrama", "frequencia"]).to_csv(
        path, sep=";", index=False, encoding="utf-8")
    print(f"{label.capitalize()} -> {path}")
    for r in rows[:12]:
        print(f"  {r['frequencia']:4d}  {r['ngrama']}")


def do_wordtree(prepared, out_dir, processor, ucis, query, direction, depth):
    tree = extras.word_tree(ucis, processor, query, direction=direction, depth=depth)
    lines = extras.render_word_tree(tree)
    path = out_dir / f"wordtree_{query_file_stem(query)}_{direction}.txt"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Árvore de palavras ('{query}', {direction}) -> {path}\n")
    print("\n".join(lines[:25]))


def do_heatmap(prepared, out_dir, top):
    chd = prepared / "chd" / "chd_classes.csv"
    if not chd.exists():
        print("Heatmap requer a Parte 2 (run_chd.py)."); return
    frame = pd.read_csv(prepared / "dtm.csv", sep=";", dtype=str, encoding="utf-8")
    forms = list(frame.columns[1:])
    dtm = frame.iloc[:, 1:].to_numpy(dtype=float)
    uce_ids = frame.iloc[:, 0].astype(str).tolist()
    meta = pd.read_csv(chd, sep=";", dtype=str, encoding="utf-8").set_index("uce_id")
    assignments = np.array([int(meta.loc[u, "classe_py"]) for u in uce_ids])
    n_classes = int(assignments.max())
    mat, rows, cols = extras.form_class_proportions(dtm, assignments, forms, n_classes, top=top)
    width = 1.4 * max(n_classes, HEATMAP_MIN_COLUMNS) + 2
    fig, ax = plt.subplots(figsize=(width, 0.32 * len(rows) + 1))
    im = ax.imshow(mat, aspect="auto", cmap="YlOrRd")
    ax.set_xticks(range(n_classes)); ax.set_xticklabels(cols)
    ax.set_yticks(range(len(rows))); ax.set_yticklabels(rows, fontsize=8)
    ax.set_title("Proporção de presença da forma por classe")
    fig.colorbar(im, ax=ax, shrink=0.7)
    fig.tight_layout(); fig.savefig(out_dir / "heatmap_forms_classes.png", dpi=130)
    plt.close(fig)
    print(f"Heatmap -> {out_dir / 'heatmap_forms_classes.png'}")


def do_yake(prepared, out_dir, processor, ucis, info, n):
    text = "\n".join(u.text for u in ucis)
    # mapeia lema -> superfície: toda forma não ativa (suplementar ou stopword,
    # em qualquer flexão presente no corpus) vira stopword do YAKE.
    surface_stops = {tok for tok in set(tokenize(text)) if not processor.is_active(tok)}
    kws = extras.yake_keyphrases(text, lang=info.get("lang", "pt"), n=n, top=30,
                                 stopwords=surface_stops)
    rows = [{"expressao": k, "score_yake": round(s, 4)} for k, s in kws]
    path = out_dir / "yake_keyphrases.csv"
    pd.DataFrame(rows, columns=["expressao", "score_yake"]).to_csv(
        path, sep=";", index=False, encoding="utf-8")
    print(f"YAKE (menor score = mais relevante) -> {path}")
    for r in rows[:15]:
        print(f"  {r['score_yake']:.4f}  {r['expressao']}")


def _variante(args: argparse.Namespace) -> str:
    """Nomeia a chamada do extras, para o manifesto não sobrescrever outro.

    Args:
        args: argumentos da linha de comando.

    Returns:
        O subcomando, com o n nos n-gramas e no YAKE e com o termo em NFC e a
        direção na árvore de palavras, como no nome do arquivo da árvore.
    """
    if args.what in ("ngrams", "yake"):
        return f"{args.what}_n{args.n}"
    if args.what == "wordtree":
        return f"wordtree_{query_file_stem(args.query)}_{args.direction}"
    return args.what


def main() -> int:
    p = argparse.ArgumentParser(description="Análises complementares")
    p.add_argument("--prepared", required=True)
    p.add_argument("--what", required=True,
                   choices=["wordcloud", "ngrams", "wordtree", "heatmap", "yake"])
    p.add_argument("--n", type=positive_int, default=2, help="n para n-gramas/YAKE")
    p.add_argument("--query", default="", help="palavra-chave (wordtree)")
    p.add_argument("--direction", choices=["right", "left"], default="right")
    p.add_argument("--depth", type=positive_int, default=2)
    p.add_argument("--top", type=positive_int, default=30, help="formas no heatmap")
    args = p.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "extras", args, Path(args.prepared), variante=_variante(args),
            le_dicionario=args.what in LEEM_O_DICIONARIO,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Roda a análise complementar pedida.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa. O manifesto só é gravado com código 0.
    """
    prepared = Path(args.prepared)
    out_dir = prepared / "extras"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.what == "wordcloud":
        do_wordcloud(prepared, out_dir)
    elif args.what == "heatmap":
        do_heatmap(prepared, out_dir, args.top)
    else:
        info, processor, ucis = _load(prepared)
        if args.what == "ngrams":
            do_ngrams(prepared, out_dir, processor, ucis, info, args.n)
        elif args.what == "wordtree":
            if not args.query:
                print("Informe --query para a árvore de palavras."); return 2
            do_wordtree(prepared, out_dir, processor, ucis, args.query,
                        args.direction, args.depth)
        elif args.what == "yake":
            do_yake(prepared, out_dir, processor, ucis, info, args.n)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
