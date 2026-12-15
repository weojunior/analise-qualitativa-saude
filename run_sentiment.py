#!/usr/bin/env python3
"""Parte 5c: sentimento pt-BR (léxico + negação). Baseline transparente, não clínico.

Uso:
    python run_sentiment.py --prepared OUT_DIR [--level uci] [--lexicon meu_lexico.csv]

--lexicon (opcional): CSV com colunas 'forma' e 'polaridade' (pos, neg ou neu)
para ajustar o léxico-semente ao seu domínio. A entrada do usuário substitui a
polaridade da semente: pos e neg movem o termo para o conjunto indicado, e neu
o tira dos dois. Com o mesmo termo em mais de uma linha, vale a última. O
separador (tab, ponto e vírgula ou vírgula) sai da primeira linha. Polaridade
desconhecida para com erro e o número da linha.

Saída: OUT_DIR/sentiment/sentiment_<level>.csv + resumo por variável.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    manifesto,
    segment_uces,
)
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline.preprocess import (  # noqa: E402
    SYNONYM_DELIMITERS,
    Preprocessor,
    load_preprocessor,
    read_config_text,
)
from labiialex_pipeline.sentiment import (  # noqa: E402
    SEED_NEGATIVE,
    SEED_POSITIVE,
    label_for,
    score_text,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ConfigError,
    PipelineError,
)

#: Colunas do léxico do usuário (--lexicon).
COL_FORMA = "forma"
COL_POLARIDADE = "polaridade"
#: Polaridades aceitas no léxico do usuário.
POLARIDADE_POSITIVA = "pos"
POLARIDADE_NEGATIVA = "neg"
POLARIDADE_NEUTRA = "neu"
POLARIDADES: tuple[str, ...] = (
    POLARIDADE_POSITIVA, POLARIDADE_NEGATIVA, POLARIDADE_NEUTRA,
)


def load_extra_lexicon(
    path: Path, processor: Preprocessor,
) -> tuple[frozenset[str], frozenset[str]]:
    """Ajusta o léxico semente com os termos do arquivo do usuário.

    O arquivo tem as colunas ``forma`` e ``polaridade``. O separador (tab,
    ponto e vírgula ou vírgula) sai da primeira linha, como nos sinônimos. A
    polaridade é ``pos``, ``neg`` ou ``neu``, sem diferenciar caixa. A entrada
    do usuário substitui a da semente: ``pos`` e ``neg`` põem o lema só no
    conjunto indicado, e ``neu`` o tira dos dois. Quando o mesmo lema aparece
    em mais de uma linha (a mesma forma repetida ou duas formas do mesmo
    lema), vale a última linha.

    Args:
        path: Caminho do CSV do léxico do usuário.
        processor: Pré-processador da preparação, que dá o lema de cada forma.

    Returns:
        Os conjuntos de lemas positivos e negativos.

    Raises:
        ConfigError: se o arquivo não pode ser lido, se falta a coluna
            ``forma`` ou ``polaridade``, ou se uma linha traz polaridade
            desconhecida (a mensagem dá o número da linha).
    """
    pos, neg = set(SEED_POSITIVE), set(SEED_NEGATIVE)
    lines = read_config_text(path).splitlines()
    if not lines:
        return frozenset(pos), frozenset(neg)
    delimiter = next((d for d in SYNONYM_DELIMITERS if d in lines[0]), ",")
    reader = csv.DictReader(lines, delimiter=delimiter)
    header = [h.strip().lower() for h in reader.fieldnames or []]
    missing = [c for c in (COL_FORMA, COL_POLARIDADE) if c not in header]
    if missing:
        raise ConfigError(
            f"Léxico {path}: falta a coluna {', '.join(missing)} no cabeçalho "
            f"(esperado {COL_FORMA}{delimiter}{COL_POLARIDADE})."
        )
    reader.fieldnames = header
    escolhas: dict[str, str] = {}   # lema -> polaridade, a última linha vence
    for row in reader:
        form = (row.get(COL_FORMA) or "").lower().strip()
        polarity = (row.get(COL_POLARIDADE) or "").lower().strip()
        if not form:
            continue
        if polarity not in POLARIDADES:
            raise ConfigError(
                f"Léxico {path}, linha {reader.line_num}: polaridade "
                f"desconhecida {polarity!r}; use {', '.join(POLARIDADES)}."
            )
        escolhas[processor.lemma(form)] = polarity
    for lemma, polarity in escolhas.items():
        pos.discard(lemma)
        neg.discard(lemma)
        if polarity == POLARIDADE_POSITIVA:
            pos.add(lemma)
        elif polarity == POLARIDADE_NEGATIVA:
            neg.add(lemma)
    return frozenset(pos), frozenset(neg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentimento pt-BR (léxico + negação)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--level", choices=["uci", "uce"], default="uci")
    parser.add_argument("--lexicon", default="")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "sentiment", args, Path(args.prepared),
            arquivos={"lexicon": args.lexicon or None},
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Pontua o sentimento por documento.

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

    positive, negative = SEED_POSITIVE, SEED_NEGATIVE
    if args.lexicon:
        positive, negative = load_extra_lexicon(Path(args.lexicon), processor)
    print(f"Léxico: {len(positive)} positivos, {len(negative)} negativos.")

    rows = []
    if args.level == "uci":
        for uci in ucis:
            score, npos, nneg = score_text(uci.text, processor, positive, negative)
            rows.append({"doc_id": uci.uci_id, **uci.variables,
                         "score": score, "n_pos": npos, "n_neg": nneg,
                         "rotulo": label_for(score)})
    else:
        # o mesmo estado do lema da preparação (RN-11); o escore não o usa
        processor.set_lemma_states(build_lemma_states(ucis, processor))
        for uci in ucis:
            for uce in segment_uces(uci, processor, uce_size=info.get("uce_size_target", 40)):
                score, npos, nneg = score_text(uce.text, processor, positive, negative)
                rows.append({"doc_id": uce.uce_id, "uci_id": uci.uci_id, **uci.variables,
                             "score": score, "n_pos": npos, "n_neg": nneg,
                             "rotulo": label_for(score)})

    frame = pd.DataFrame(rows)
    out_dir = prepared / "sentiment"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"sentiment_{args.level}.csv"
    frame.to_csv(out_path, sep=";", index=False, encoding="utf-8")

    print(f"\nDistribuição geral: "
          f"{dict(frame['rotulo'].value_counts())}")
    var_cols = [c for c in frame.columns
                if c not in {"doc_id", "uci_id", "score", "n_pos", "n_neg", "rotulo"}]
    for var in var_cols:
        if frame[var].nunique() > 1:
            print(f"\nScore médio por '{var}':")
            print(frame.groupby(var)["score"].mean().round(2).to_string())
    print(f"\nResultados em {out_path}")
    print("Aviso: baseline lexical, não validado clinicamente; amplie o léxico ao seu domínio.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
