#!/usr/bin/env python3
"""Parte 4: análise de similitude (rede de coocorrência), Python x R (igraph).

Uso:
    python run_simi.py --prepared OUT_DIR [--index cooccurrence] [--top 60]

    --index aceita os índices de labiialex_pipeline/similitude_indices.py
    (INDICES). Nome desconhecido sai com "ERRO: ..." e código 2.

Saídas em OUT_DIR/simi/:
    simi_nodes.csv     forma, frequência, comunidade (vazia sem o python-igraph)
    simi_edges.csv     forma_i, forma_j, coocorrência, phi
    simi_graph.png     árvore máxima de similitude (cor = comunidade)
    simi_graph.gexf    a mesma árvore para o Gephi, com as posições do PNG e sem
                       a data do dia no <meta>; como o PNG, é figura: igual
                       entre rodadas na mesma máquina, sem garantia entre
                       máquinas (compare os CSV e o JSON)
    simi_comparison.json   cruzamento Python x R
                           + comunidades (algoritmo, reinícios, modularidade,
                           estabilidade, aviso de igraph ausente)
                           + layout (algoritmo, iterações, convergência, aviso)
                           + aviso do índice (só no binomial e no binomial_z)
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import manifesto  # noqa: E402
from labiialex_pipeline.layout import force_atlas2  # noqa: E402
from labiialex_pipeline.similitude import build_similitude  # noqa: E402
from labiialex_pipeline.similitude_indices import (  # noqa: E402
    INDICES,
    validar_indice,
)
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from labiialex_pipeline.argtypes import positive_int  # noqa: E402
from labiialex_pipeline.errors import EXIT_PIPELINE_ERROR, PipelineError  # noqa: E402

R_DIR = Path(__file__).resolve().parent / "r"
#: Data do dia que o networkx grava no <meta> do GEXF. O atributo é opcional no
#: esquema GEXF 1.2 e o Gephi não o lê; sem ele, o arquivo só muda com a rede.
_GEXF_DATE_RE = re.compile(rb' lastmodifieddate="[^"]*"')
#: Sem posições no GEXF, o Gephi sorteia cada nó entre -500 e 500 (tamanho 10).
#: O layout sai entre -1 e 1 e vai para essa mesma área.
GEXF_POSITION_SCALE = 500.0
#: 0,01 unidade do Gephi, abaixo do que se vê na tela. Arredondar reduz, sem
#: eliminar, a diferença que outra máquina dá nas últimas casas do layout.
GEXF_POSITION_DECIMALS = 2
#: Aviso quando o ForceAtlas2 para no teto de iterações sem convergir.
LAYOUT_WARNING = ("ForceAtlas2 não convergiu em {iterations} iterações; "
                  "o simi_graph.png pode mudar entre máquinas")


def load_dtm(path: Path):
    frame = pd.read_csv(path, sep=";", dtype=str, encoding="utf-8")
    forms = list(frame.columns[1:])
    values = frame.iloc[:, 1:].to_numpy(dtype=np.int8)
    return values, forms


def build_nx_graph(graph):
    """Grafo networkx da árvore máxima, com atributos (para plot e GEXF)."""
    g = nx.Graph()
    for i, form in enumerate(graph.forms):
        attrs = {"label": form, "forma": form, "frequencia": int(graph.frequency[i])}
        if graph.communities is not None:      # sem igraph, sem atributo
            attrs["comunidade"] = int(graph.communities[i])
        g.add_node(i, **attrs)
    for i, j, w in graph.mst_edges:
        g.add_edge(i, j, weight=float(w))
    return g


def compute_positions(graph, g, layout: str):
    """Posições dos nós e o registro do layout para o simi_comparison.json.

    Args:
        graph: resultado da similitude (formas e árvore máxima).
        g: grafo networkx da árvore máxima.
        layout: "fa2" (ForceAtlas2) ou "spring" (Fruchterman-Reingold).

    Returns:
        As posições por nó e os campos layout_* (iterações, convergência e
        aviso valem só para o ForceAtlas2; no spring ficam None).
    """
    if layout == "fa2":
        result = force_atlas2(len(graph.forms), graph.mst_edges)
        coords = result.positions
        warning = (None if result.converged
                   else LAYOUT_WARNING.format(iterations=result.iterations))
        info = {"layout_algorithm": "fa2", "layout_iterations": result.iterations,
                "layout_converged": result.converged, "layout_warning": warning}
        return ({i: (float(coords[i, 0]), float(coords[i, 1])) for i in g.nodes()},
                info)
    info = {"layout_algorithm": "spring", "layout_iterations": None,
            "layout_converged": None, "layout_warning": None}
    return nx.spring_layout(g, weight="weight", seed=42, k=0.6), info


def plot_graph(graph, g, pos, freq, communities, out_path):
    fig, ax = plt.subplots(figsize=(11, 9))
    sizes = 120 + 700 * (freq / freq.max())
    title = "Análise de similitude (árvore máxima"
    if communities is None:                    # sem igraph: uma cor só
        colors = [plt.cm.tab10(0)] * len(g.nodes())
        title += ")"
    else:
        palette = plt.cm.tab10(np.linspace(0, 1, max(communities) + 1))
        colors = [palette[communities[n]] for n in g.nodes()]
        title += "; cor = comunidade)"
    nx.draw_networkx_edges(g, pos, ax=ax, width=[1 + 2 * g[u][v]["weight"] / max(1, freq.max()) for u, v in g.edges()], edge_color="lightgray")
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=sizes, node_color=colors)
    nx.draw_networkx_labels(g, pos, ax=ax,
                            labels={i: graph.forms[i] for i in g.nodes()}, font_size=8)
    ax.set_title(title)
    ax.axis("off")
    fig.tight_layout(); fig.savefig(out_path, dpi=300); plt.close(fig)


def gexf_positions(pos) -> dict[int, dict[str, dict[str, float]]]:
    """Atributo viz de cada nó, com a posição do layout para o Gephi.

    Args:
        pos: posição (x, y) de cada nó, entre -1 e 1, a mesma do PNG.

    Returns:
        {nó: {"position": {"x", "y", "z"}}}, na escala do Gephi, com duas
        casas e z = 0 (o networkx grava "None" quando falta o z).
    """
    return {
        node: {"position": {"x": _gexf_coordinate(x), "y": _gexf_coordinate(y),
                            "z": 0.0}}
        for node, (x, y) in pos.items()
    }


def _gexf_coordinate(value: float) -> float:
    """Coordenada na escala do Gephi; o + 0.0 troca o -0.0 do round por 0.0."""
    return round(float(value) * GEXF_POSITION_SCALE, GEXF_POSITION_DECIMALS) + 0.0


def write_gexf_without_date(g, out_path: Path) -> None:
    """Grava o GEXF do networkx sem a data do dia no <meta>.

    Com a data, rodadas em dias diferentes davam arquivos diferentes e
    quebravam a comparação por hash. O <meta> fica com o creator.

    Args:
        g: grafo networkx da árvore máxima.
        out_path: caminho do simi_graph.gexf.
    """
    buffer = io.BytesIO()
    nx.write_gexf(g, buffer)
    out_path.write_bytes(_GEXF_DATE_RE.sub(b"", buffer.getvalue()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Similitude (Python x R igraph)")
    parser.add_argument("--prepared", required=True)
    # sem choices: nome desconhecido para com SimilitudeError ("ERRO:", código 2)
    parser.add_argument("--index", default="cooccurrence",
                        help="índice de associação: " + ", ".join(INDICES))
    parser.add_argument("--top", type=positive_int, default=60,
                        help="nº de formas mais frequentes")
    parser.add_argument("--layout", choices=["fa2", "spring"], default="fa2",
                        help="fa2 = ForceAtlas2 (Gephi); spring = Fruchterman-Reingold")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "simi", args, Path(args.prepared),
            le_dicionario=False,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Roda a análise de similitude.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa. O manifesto só é gravado com código 0.
    """
    validar_indice(args.index)
    prepared = Path(args.prepared)
    out_dir = prepared / "simi"
    out_dir.mkdir(parents=True, exist_ok=True)

    values, forms = load_dtm(prepared / "dtm.csv")
    n_uce = values.shape[0]
    freq_all = (values > 0).sum(axis=0)
    keep = np.argsort(freq_all)[::-1][: min(args.top, len(forms))]
    keep = np.sort(keep)
    sub = values[:, keep]
    sub_forms = [forms[i] for i in keep]
    print(f"Similitude sobre {len(sub_forms)} formas (top por frequência), "
          f"{n_uce} UCEs, índice '{args.index}'.")

    graph = build_similitude(sub, sub_forms, n_uce, index=args.index)

    # nós e arestas
    pd.DataFrame({
        "forma": graph.forms,
        "frequencia": graph.frequency.astype(int),
        "comunidade": (graph.communities if graph.communities is not None
                       else [None] * len(graph.forms)),   # vazia sem igraph
    }).to_csv(out_dir / "simi_nodes.csv", sep=";", index=False, encoding="utf-8")
    edge_rows = [
        {"forma_i": graph.forms[i], "forma_j": graph.forms[j],
         "peso": round(w, 4),
         "coocorrencia": int(graph.cooccurrence[i, j])}
        for i, j, w in graph.mst_edges
    ]
    pd.DataFrame(edge_rows).to_csv(out_dir / "simi_edges.csv", sep=";", index=False, encoding="utf-8")

    g = build_nx_graph(graph)
    pos, layout_info = compute_positions(graph, g, args.layout)
    if layout_info["layout_warning"]:
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {layout_info['layout_warning']}")
    plot_graph(graph, g, pos, graph.frequency, graph.communities, out_dir / "simi_graph.png")
    # GEXF para abrir no Gephi (atributos: forma, frequência, comunidade; peso
    # nas arestas; posição do PNG em viz)
    nx.set_node_attributes(g, gexf_positions(pos), "viz")
    write_gexf_without_date(g, out_dir / "simi_graph.gexf")
    print(f"GEXF para o Gephi: {out_dir / 'simi_graph.gexf'} (layout '{args.layout}')")

    # cruzamento com R igraph (mesma matriz de similaridade -> árvore máxima)
    sim_path = out_dir / "_sim_matrix.csv"
    pd.DataFrame(graph.similarity, index=graph.forms, columns=graph.forms).to_csv(
        sim_path, sep=";", encoding="utf-8")
    r_edges = out_dir / "simi_edges_r.csv"
    proc = run_rscript(R_DIR / "simi_reference.R", sim_path, r_edges)
    print(proc.stdout.strip() or proc.stderr.strip()[:300])

    comparison = {"n_forms": len(sub_forms), "n_uce": int(n_uce),
                  "index": args.index,
                  "n_communities": graph.detection.n_communities,
                  **graph.detection.summary(), **layout_info}
    if graph.index_warning is not None:
        # só no binomial e no binomial_z: o json do índice padrão não muda
        comparison["index_warning"] = graph.index_warning.mensagem
        comparison[graph.index_warning.campo] = graph.index_warning.pares
        if graph.index_warning.mensagem:
            # o marcador >>> faz o run_all repassar o aviso ao console
            print(f"\n>>> AVISO: {graph.index_warning.mensagem}")
    py_w = sum(w for _, _, w in graph.mst_edges)
    comparison["python_mst_total_weight"] = round(float(py_w), 4)
    if r_edges.exists():
        r_df = pd.read_csv(r_edges, sep=";")
        comparison["r_mst_total_weight"] = round(float(r_df["peso"].sum()), 4)
        py_set = {frozenset((graph.forms[i], graph.forms[j])) for i, j, _ in graph.mst_edges}
        r_set = {frozenset((str(a), str(b))) for a, b in zip(r_df["forma_i"], r_df["forma_j"])}
        inter = len(py_set & r_set)
        union = len(py_set | r_set)
        comparison["mst_edge_jaccard_py_vs_r"] = round(inter / union, 4) if union else 0.0
        print(f"\n>>> Árvore máxima: peso total Python={py_w:.2f} vs R={r_df['peso'].sum():.2f}; "
              f"arestas em comum (Jaccard) = {comparison['mst_edge_jaccard_py_vs_r']}")

    (out_dir / "simi_comparison.json").write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    if comparison["community_warning"]:
        # o marcador >>> faz o run_all repassar o aviso ao console
        print(f"\n>>> AVISO: {comparison['community_warning']}")
        print(f"\nResultados em {out_dir}/")
        return 0
    print(f"\nComunidades encontradas: {comparison['n_communities']}")
    if graph.detection.restarts:
        print(f"  Louvain, melhor de {graph.detection.restarts} reinícios: "
              f"modularidade {comparison['community_modularity']}; "
              f"{graph.detection.restarts_best} reinícios chegaram a esta partição")
    nodes = pd.read_csv(out_dir / "simi_nodes.csv", sep=";")
    for com in sorted(nodes["comunidade"].unique()):
        top = nodes[nodes["comunidade"] == com].nlargest(8, "frequencia")["forma"].tolist()
        print(f"  Comunidade {com}: {', '.join(top)}")
    print(f"\nResultados em {out_dir}/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
