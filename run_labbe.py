#!/usr/bin/env python3
"""Distância intertextual de Labbé entre os grupos (textos).

Agrega o corpus em uma tabela forma × grupo, somando as ocorrências de cada
forma ativa por grupo (``dtm_contagens.csv`` da preparação), e calcula a
distância de Labbé pelo port em Python do ``distance-labbe.R`` do IRaMuTeQ 0.8
alpha 7 (``labiialex_pipeline.labbe``), sem depender do R. Numa preparação
anterior ao ``dtm_contagens.csv``, soma o ``dtm.csv`` binário e avisa. Gera a
matriz de distâncias, um heatmap e um agrupamento hierárquico dos grupos por
proximidade lexical, o que complementa a análise de saturação (quais grupos se
parecem entre si).

Uso:
    python run_labbe.py --prepared OUT_DIR [--by grupo]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import dendrogram, linkage
from scipy.spatial.distance import squareform

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import manifesto  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    LabbeError,
    PipelineError,
)
from labiialex_pipeline.labbe import MIN_TEXTOS, distancia_labbe  # noqa: E402
from labiialex_pipeline.matrix import NOME_DTM, NOME_DTM_CONTAGENS  # noqa: E402

#: Código de saída quando a distância não pode ser calculada.
CODIGO_FALHA = 3

#: Colunas do uce_meta que não são variáveis de grupo (ids e contagens n_*).
COLUNAS_NAO_VARIAVEIS = {"uce_id", "uci_id"}

#: Menor total de grupo recomendado: o texto mais curto deve passar de 1.000
#: palavras (Labbé e Labbé 2003, parágrafo 24, https://doi.org/10.4000/corpus.31).
MIN_OCORRENCIAS_POR_GRUPO = 1000

#: Maior razão recomendada entre o maior e o menor total de grupo (idem).
MAX_RAZAO_ENTRE_TOTAIS = 10

#: Aviso da preparação sem o ``dtm_contagens.csv``.
AVISO_PREPARACAO_ANTIGA = (
    f"a pasta preparada não tem o {NOME_DTM_CONTAGENS} (preparação anterior a "
    f"ele). A tabela forma x grupo soma o {NOME_DTM}, que conta UCEs com a "
    "forma, e o método de Labbé pede ocorrências. Rode o run_prepare.py de "
    "novo para usar as ocorrências."
)


def escolher_matriz(prepared: Path) -> tuple[Path, bool]:
    """Escolhe a matriz UCE x forma que a tabela forma x grupo soma.

    Args:
        prepared: pasta preparada.

    Returns:
        O caminho do ``dtm_contagens.csv`` e True quando ele existe. Senão, o
        do ``dtm.csv`` binário e False (preparação antiga).
    """
    contagens = prepared / NOME_DTM_CONTAGENS
    if contagens.is_file():
        return contagens, True
    return prepared / NOME_DTM, False


def aviso_de_tamanho(totais: pd.Series, ocorrencias: bool) -> str | None:
    """Confere as condições de uso de Labbé e Labbé (2003, parágrafo 24).

    Args:
        totais: total de cada grupo na tabela forma x grupo.
        ocorrencias: True se os totais são ocorrências, False se são somas
            de presença por UCE (preparação antiga).

    Returns:
        O texto do aviso, com os totais, quando o menor total fica abaixo de
        ``MIN_OCORRENCIAS_POR_GRUPO`` ou a razão entre o maior e o menor passa
        de ``MAX_RAZAO_ENTRE_TOTAIS``. None quando as duas condições valem.
    """
    menor = int(totais.min())
    maior = int(totais.max())
    razao = maior / menor if menor > 0 else float("inf")
    if menor >= MIN_OCORRENCIAS_POR_GRUPO and razao <= MAX_RAZAO_ENTRE_TOTAIS:
        return None
    unidade = "ocorrências" if ocorrencias else "UCEs com a forma, não ocorrências"
    lista = ", ".join(f"{grupo}={int(total)}" for grupo, total in totais.items())
    return (
        f"a distância de Labbé pede pelo menos {MIN_OCORRENCIAS_POR_GRUPO} "
        f"ocorrências no menor grupo e razão de no máximo "
        f"{MAX_RAZAO_ENTRE_TOTAIS} entre o maior e o menor total (Labbé e Labbé "
        f"2003, parágrafo 24). Aqui o menor total é {menor} e a razão é "
        f"{razao:.3f}. Totais por grupo ({unidade}): {lista}. O cálculo segue, "
        "mas leia as distâncias com cautela."
    )


def aggregate_form_by_group(
    prepared: Path, by: str, matriz: Path | None = None,
) -> pd.DataFrame:
    """Soma a matriz UCE x forma por grupo e devolve a tabela forma x grupo.

    Args:
        prepared: pasta preparada, com a matriz e o ``uce_meta.csv``.
        by: variável de grupo do ``uce_meta.csv``.
        matriz: CSV UCE x forma a somar. Se None, o de ``escolher_matriz``.

    Returns:
        Tabela forma x grupo, sem as formas de total zero.
    """
    if matriz is None:
        matriz, _ = escolher_matriz(prepared)
    dtm = pd.read_csv(matriz, sep=";", dtype=str, encoding="utf-8")
    uce_ids = dtm.iloc[:, 0].astype(str)
    forms = list(dtm.columns[1:])
    values = dtm.iloc[:, 1:].to_numpy(dtype=np.int64)

    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str, encoding="utf-8")
    gmap = dict(zip(meta["uce_id"].astype(str), meta[by].astype(str)))
    groups = uce_ids.map(gmap)
    valid = groups.notna() & ~groups.isin(["", "nan", "None"])
    values, groups = values[valid.to_numpy()], groups[valid]

    table = pd.DataFrame(values, columns=forms)
    table[by] = groups.to_numpy()
    grouped = table.groupby(by).sum().T            # forma × grupo
    grouped = grouped.loc[grouped.sum(axis=1) > 0]  # descarta formas zeradas
    grouped.columns = [str(c) for c in grouped.columns]
    return grouped


def _variaveis_disponiveis(prepared: Path) -> list[str]:
    """Lista as variáveis de grupo do metadata (exclui ids e colunas de contagem)."""
    meta = pd.read_csv(prepared / "uce_meta.csv", sep=";", dtype=str,
                       encoding="utf-8", nrows=0)
    return [c for c in meta.columns
            if c not in COLUNAS_NAO_VARIAVEIS and not c.startswith("n_")]


def main() -> int:
    parser = argparse.ArgumentParser(description="Distância de Labbé entre grupos")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--by", default=None,
                        help="variável de grupo do metadata; se omitida, usa "
                             "'grupo' ou a primeira disponível")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "labbe", args, Path(args.prepared),
            le_dicionario=False,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Calcula a distância de Labbé entre grupos.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa. O manifesto só é gravado com código 0.
    """
    prepared = Path(args.prepared)
    out_dir = prepared / "labbe"
    out_dir.mkdir(parents=True, exist_ok=True)

    disponiveis = _variaveis_disponiveis(prepared)
    if args.by:
        by = args.by if args.by in disponiveis else None
    else:
        by = "grupo" if "grupo" in disponiveis else (disponiveis[0] if disponiveis else None)
    if by is None:
        alvo = f"'{args.by}'" if args.by else "de grupo"
        disp = ", ".join(disponiveis) or "nenhuma"
        print(f"[pulado] distância de Labbé: variável {alvo} não encontrada no "
              f"metadata (disponíveis: {disp}). Informe --by NOME.")
        return 0
    if not args.by and by != "grupo":
        print(f"Variável de grupo detectada automaticamente: '{by}'")

    matriz, ocorrencias = escolher_matriz(prepared)
    if not ocorrencias:
        print(f">>> AVISO: {AVISO_PREPARACAO_ANTIGA}")
    table = aggregate_form_by_group(prepared, by, matriz)
    if table.shape[1] < MIN_TEXTOS:
        grupos = ", ".join(table.columns) or "nenhum"
        print(f"[pulado] distância de Labbé: a variável '{by}' tem "
              f"{table.shape[1]} grupo(s) ({grupos}); são precisos pelo menos "
              f"{MIN_TEXTOS} para haver um par.")
        return 0
    table_path = out_dir / "_labbe_table.csv"
    table.to_csv(table_path, sep=";", encoding="utf-8")
    print(f"Tabela forma × {by}: {table.shape[0]} formas × {table.shape[1]} grupos")
    aviso = aviso_de_tamanho(table.sum(axis=0), ocorrencias)
    if aviso is not None:
        print(f">>> AVISO: {aviso}")

    out_csv = out_dir / "labbe_distance.csv"
    try:
        sym = distancia_labbe(table)  # simétrica, diagonal zero
    except LabbeError as exc:
        print(f"Falha ao calcular a distância de Labbé: {exc}")
        return CODIGO_FALHA
    sym.to_csv(out_csv, sep=";", encoding="utf-8")
    m = sym.to_numpy(dtype=float)
    labels = [str(c) for c in sym.columns]

    # pares mais próximos / mais distantes
    iu = np.triu_indices(len(labels), k=1)
    pairs = sorted(((m[i, j], labels[i], labels[j]) for i, j in zip(*iu)))
    print("\nGrupos mais próximos (menor distância de Labbé):")
    for d, a, b in pairs[:3]:
        print(f"  {a} ~ {b}: {d:.4f}")
    print("Grupos mais distantes:")
    for d, a, b in pairs[-3:]:
        print(f"  {a} ~ {b}: {d:.4f}")

    # heatmap
    fig, ax = plt.subplots(figsize=(7, 6))
    im = ax.imshow(m, cmap="viridis")
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_yticks(range(len(labels))); ax.set_yticklabels(labels)
    for i in range(len(labels)):
        for j in range(len(labels)):
            ax.text(j, i, f"{m[i, j]:.2f}", ha="center", va="center",
                    color="white" if m[i, j] < m.max() * 0.6 else "black", fontsize=8)
    ax.set_title("Distância intertextual de Labbé entre grupos")
    fig.colorbar(im, ax=ax, shrink=0.8, label="distância")
    fig.tight_layout(); fig.savefig(out_dir / "labbe_heatmap.png", dpi=300); plt.close(fig)

    # agrupamento hierárquico dos grupos por proximidade lexical
    if len(labels) >= 3:
        link = linkage(squareform(m, checks=False), method="average")
        fig, ax = plt.subplots(figsize=(8, 4))
        dendrogram(link, labels=labels, ax=ax)
        ax.set_title("Agrupamento dos grupos (distância de Labbé, ligação média)")
        ax.set_ylabel("distância")
        fig.tight_layout(); fig.savefig(out_dir / "labbe_clusters.png", dpi=300); plt.close(fig)

    print(f"\nResultados em {out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
