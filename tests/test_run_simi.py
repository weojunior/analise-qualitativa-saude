# Requisitos: RN-07, RN-18, RN-19, RN-20, RN-21, RN-22, RN-23, RN-24, RNF-01,
# RNF-08
"""Testes do run_simi.py: comunidades sem o igraph, GEXF do Gephi e layout.

Sem o igraph, a similitude grava a árvore máxima e avisa no console e no
simi_comparison.json, com a coluna de comunidade vazia no simi_nodes.csv.
O GEXF sai sem a data do dia e com as posições do layout do PNG. O
ForceAtlas2 registra no json as iterações e se convergiu, e avisa quando para
no teto sem convergir.
O Rscript fica fora do teste. O networkx também, porque o python3 do sistema
não o tem: o módulo falso guarda os atributos que o run_simi.py passa a cada
nó, inclusive os de set_node_attributes, e grava esses atributos no GEXF,
depois do cabeçalho que o networkx 3.6.1 grava, com a data do dia no <meta>.
"""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import subprocess
import sys
import time
import types
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

import networkx as nx
import numpy as np
import pandas as pd
import pytest

from labiialex_pipeline import figuras, layout, similitude

WARNING_LINE = (">>> AVISO: python-igraph não instalado; comunidades de Louvain "
                "não calculadas")
#: Cabeçalho do GEXF do networkx 3.6.1, copiado de um arquivo real; {day} é a
#: data que o networkx tira de time.strftime("%Y-%m-%d").
NETWORKX_GEXF_HEADER = (
    "<?xml version='1.0' encoding='utf-8'?>\n"
    '<gexf xmlns="http://www.gexf.net/1.2draft" '
    'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
    'xsi:schemaLocation="http://www.gexf.net/1.2draft '
    'http://www.gexf.net/1.2draft/gexf.xsd" version="1.2">\n'
    '  <meta lastmodifieddate="{day}">\n'
    "    <creator>NetworkX 3.6.1</creator>\n"
    "  </meta>\n"
)
DTM = (
    "uce;comida;sonda;dieta;febre\n"
    "1;1;1;0;0\n"
    "2;0;1;1;0\n"
    "3;0;0;1;1\n"
    "4;1;0;0;1\n"
    "5;1;1;0;0\n"
)


class _FakeGraph:
    """Grafo mínimo: nós com atributos e arestas com peso."""

    def __init__(self) -> None:
        self.attrs: dict[int, dict[str, object]] = {}
        self.adj: dict[int, dict[int, dict[str, float]]] = {}

    def add_node(self, node: int, **attrs: object) -> None:
        self.attrs[node] = attrs
        self.adj.setdefault(node, {})

    def add_edge(self, u: int, v: int, **attrs: float) -> None:
        self.adj.setdefault(u, {})[v] = attrs
        self.adj.setdefault(v, {})[u] = attrs

    def nodes(self) -> list[int]:
        return list(self.attrs)

    def edges(self) -> list[tuple[int, int]]:
        return [(u, v) for u in self.adj for v in self.adj[u] if u < v]

    def __getitem__(self, node: int) -> dict[int, dict[str, float]]:
        return self.adj[node]


def _fake_networkx() -> types.ModuleType:
    """networkx falso: desenho sem efeito e GEXF com os atributos dos nós."""
    fake = types.ModuleType("networkx")
    fake.Graph = _FakeGraph
    for name in ("draw_networkx_edges", "draw_networkx_nodes",
                 "draw_networkx_labels"):
        setattr(fake, name, lambda *args, **kwargs: None)
    fake.spring_layout = lambda g, **kwargs: {n: (0.0, 0.0) for n in g.nodes()}

    def set_node_attributes(g: _FakeGraph, values: dict[int, object],
                            name: str) -> None:
        """Como o networkx: values[nó] vira o atributo name do nó."""
        for node, value in values.items():
            g.attrs[node][name] = value

    fake.set_node_attributes = set_node_attributes

    def write_gexf(g: _FakeGraph, path: Path | BinaryIO) -> None:
        """Como o networkx: aceita caminho ou arquivo binário aberto."""
        header = NETWORKX_GEXF_HEADER.format(day=time.strftime("%Y-%m-%d"))
        data = (header + json.dumps(g.attrs, ensure_ascii=False)).encode("utf-8")
        if isinstance(path, (str, Path)):
            Path(path).write_bytes(data)
        else:
            path.write(data)

    fake.write_gexf = write_gexf
    return fake


@pytest.fixture
def run_simi(monkeypatch: pytest.MonkeyPatch) -> Iterator[types.ModuleType]:
    """Importa o run_simi.py com o networkx falso."""
    monkeypatch.setitem(sys.modules, "networkx", _fake_networkx())
    sys.modules.pop("run_simi", None)
    yield importlib.import_module("run_simi")
    sys.modules.pop("run_simi", None)


def _fake_run_rscript(*args: object) -> subprocess.CompletedProcess:
    """Substitui o Rscript; grava o simi_edges_r.csv com uma ligação."""
    Path(str(args[2])).write_text(
        "forma_i;forma_j;peso\ncomida;sonda;2\n", encoding="utf-8")
    return subprocess.CompletedProcess(args=list(args), returncode=0,
                                       stdout="", stderr="")


def _write_prepared_json(folder: Path) -> None:
    """Grava o prepared.json mínimo que a conferência da pasta exige."""
    (folder / "prepared.json").write_text("{}", encoding="utf-8")


def _run(run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch,
         tmp_path: Path, *extra_args: str) -> Path:
    """Roda o run_simi.py sobre uma DTM de 5 UCEs e 4 formas."""
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv",
                        ["run_simi.py", "--prepared", str(tmp_path), *extra_args])
    assert run_simi.main() == 0
    return tmp_path / "simi"


@pytest.fixture
def without_igraph(monkeypatch: pytest.MonkeyPatch) -> None:
    """None em sys.modules faz o import do igraph levantar ImportError."""
    monkeypatch.setitem(sys.modules, "igraph", None)


@pytest.fixture
def with_communities(monkeypatch: pytest.MonkeyPatch) -> None:
    """Detecção falsa com duas comunidades, no lugar do igraph."""
    detection = similitude.CommunityDetection(
        np.array([0, 0, 1, 1]), "louvain", 20, 20, 0.5)
    monkeypatch.setattr(similitude, "detect_communities",
                        lambda n_nodes, edges, algorithm="louvain": detection)


@pytest.mark.usefixtures("without_igraph")
def test_main_without_igraph_prints_warning(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    _run(run_simi, monkeypatch, tmp_path)

    # Assert: o marcador >>> faz o run_all repassar a linha ao console
    assert WARNING_LINE in capsys.readouterr().out.splitlines()


@pytest.mark.usefixtures("without_igraph")
def test_main_without_igraph_marks_communities_missing_in_json(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    comparison = json.loads(
        (simi / "simi_comparison.json").read_text(encoding="utf-8"))
    assert comparison["n_communities"] is None
    assert comparison["community_algorithm"] == "ausente"
    assert comparison["community_warning"] == (
        "python-igraph não instalado; comunidades de Louvain não calculadas")


@pytest.mark.usefixtures("without_igraph")
def test_main_without_igraph_leaves_community_column_empty(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert: nenhuma forma aparece na comunidade 0
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    assert list(nodes.columns) == ["forma", "frequencia", "comunidade"]
    assert nodes["comunidade"].isna().all()


@pytest.mark.usefixtures("without_igraph")
def test_main_without_igraph_writes_tree_and_gexf(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert: a árvore máxima não depende das comunidades
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    assert len(edges) == 3
    assert (simi / "simi_graph.png").exists()
    assert "comunidade" not in (simi / "simi_graph.gexf").read_text(
        encoding="utf-8")


@pytest.mark.usefixtures("with_communities")
def test_main_with_communities_writes_labels_without_warning(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    comparison = json.loads(
        (simi / "simi_comparison.json").read_text(encoding="utf-8"))
    assert nodes["comunidade"].tolist() == [0, 0, 1, 1]
    assert comparison["n_communities"] == 2
    assert comparison["community_warning"] is None
    assert "AVISO" not in capsys.readouterr().out


@pytest.mark.usefixtures("without_igraph")
def test_main_writes_gexf_without_date_keeping_creator(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert: sai só a data; o <meta> e o creator ficam
    gexf = (simi / "simi_graph.gexf").read_text(encoding="utf-8")
    assert "lastmodifieddate" not in gexf
    assert "  <meta>\n    <creator>NetworkX 3.6.1</creator>\n  </meta>\n" in gexf


@pytest.mark.usefixtures("without_igraph")
def test_main_writes_same_gexf_on_different_days(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-01 O GEXF gravado em dias diferentes é idêntico."""
    # Arrange
    gexfs = []

    # Act: duas rodadas, cada uma num dia
    for day in ("2026-10-14", "2027-03-01"):
        monkeypatch.setattr(time, "strftime", lambda fmt, *args, d=day: d)
        prepared = tmp_path / day
        prepared.mkdir()
        gexfs.append((_run(run_simi, monkeypatch, prepared)
                      / "simi_graph.gexf").read_bytes())

    # Assert
    assert gexfs[0] == gexfs[1]


def _gexf_node_attrs(gexf: str) -> dict[str, dict[str, object]]:
    """Atributos dos nós que o networkx falso grava depois do <meta>."""
    return json.loads(gexf.split("  </meta>\n", 1)[1])


@pytest.mark.parametrize("pos", [
    {0: (1.0, -0.5), 1: (0.123456, 0.0)},
    {0: np.array([1.0, -0.5]), 1: np.array([0.123456, 0.0])},   # spring
])
def test_gexf_positions_scales_to_gephi_area_with_two_decimals(
    run_simi: types.ModuleType, pos: dict[int, object],
) -> None:
    # Act
    viz = run_simi.gexf_positions(pos)

    # Assert: [-1, 1] vai para [-500, 500], a área que o Gephi sorteia
    assert viz == {
        0: {"position": {"x": 500.0, "y": -250.0, "z": 0.0}},
        1: {"position": {"x": 61.73, "y": 0.0, "z": 0.0}},
    }


def test_gexf_positions_writes_negative_zero_as_zero(
    run_simi: types.ModuleType,
) -> None:
    # Act: -0,000001 x 500 arredonda para -0.0
    viz = run_simi.gexf_positions({0: (-0.000001, 0.5)})

    # Assert: o networkx grava str(x) no GEXF
    assert str(viz[0]["position"]["x"]) == "0.0"


@pytest.mark.usefixtures("without_igraph")
def test_main_writes_png_layout_positions_to_gexf(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange: guarda as posições que vão para o PNG
    plotted: dict[int, tuple[float, float]] = {}
    monkeypatch.setattr(run_simi, "plot_graph",
                        lambda graph, g, pos, *args: plotted.update(pos))

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert: cada nó do GEXF tem a posição do PNG na escala do Gephi
    attrs = _gexf_node_attrs(
        (simi / "simi_graph.gexf").read_text(encoding="utf-8"))
    assert len(plotted) == len(attrs) == 4
    for node, (x, y) in plotted.items():
        assert attrs[str(node)]["viz"] == {"position": {
            "x": round(x * 500, 2), "y": round(y * 500, 2), "z": 0.0}}


def _read_comparison(simi: Path) -> dict[str, object]:
    """Lê o simi_comparison.json da rodada."""
    return json.loads((simi / "simi_comparison.json").read_text(encoding="utf-8"))


@pytest.mark.usefixtures("with_communities")
def test_main_records_converged_layout_in_json(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    comparison = _read_comparison(_run(run_simi, monkeypatch, tmp_path))

    # Assert
    assert comparison["layout_algorithm"] == "fa2"
    assert comparison["layout_converged"] is True
    assert 0 < comparison["layout_iterations"] < layout.MAX_ITERATIONS
    assert comparison["layout_warning"] is None
    assert "AVISO" not in capsys.readouterr().out


@pytest.mark.usefixtures("with_communities")
def test_main_does_not_write_bug_demo_in_json(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verifica que o simi_comparison.json e o console não trazem a demonstração
    do defeito do simi.R (d com ncol), que não descreve resultado do IRaMuTeQ."""
    # Act
    comparison = _read_comparison(_run(run_simi, monkeypatch, tmp_path))

    # Assert
    assert "bug_demo" not in comparison
    assert "Bug simi.R" not in capsys.readouterr().out


@pytest.mark.usefixtures("with_communities")
def test_main_warns_when_layout_stops_at_iteration_cap(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange: ForceAtlas2 que para no teto sem convergir
    stuck = layout.LayoutResult(np.zeros((4, 2)), layout.MAX_ITERATIONS, False)
    monkeypatch.setattr(run_simi, "force_atlas2", lambda n_nodes, edges: stuck)
    expected = (f"ForceAtlas2 não convergiu em {layout.MAX_ITERATIONS} "
                "iterações; o simi_graph.png pode mudar entre máquinas")

    # Act
    comparison = _read_comparison(_run(run_simi, monkeypatch, tmp_path))

    # Assert: o marcador >>> faz o run_all repassar o aviso ao console
    assert comparison["layout_converged"] is False
    assert comparison["layout_warning"] == expected
    assert f">>> AVISO: {expected}" in capsys.readouterr().out.splitlines()


@pytest.mark.usefixtures("with_communities")
def test_main_with_spring_layout_leaves_convergence_fields_empty(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Act
    comparison = _read_comparison(
        _run(run_simi, monkeypatch, tmp_path, "--layout", "spring"))

    # Assert
    assert comparison["layout_algorithm"] == "spring"
    assert comparison["layout_iterations"] is None
    assert comparison["layout_converged"] is None
    assert comparison["layout_warning"] is None


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [("--top", "0"), ("--top", "-5")],
)
def test_main_with_invalid_number_stops_at_argparse(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RNF-08 número fora do intervalo para no argparse, com código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_simi.py", "--prepared", str(tmp_path / "nao_existe"), opcao, valor,
    ])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_simi.main()

    # Assert
    err = capsys.readouterr().err
    assert stop.value.code == 2
    assert opcao in err
    assert "Traceback" not in err


def _run_with_index(run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch,
                    tmp_path: Path, index: str) -> int:
    """Roda o run_simi.py com o --index dado e devolve o código de saída."""
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared",
                                      str(tmp_path), "--index", index])
    return run_simi.main()


def test_main_with_unknown_index_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-18 RNF-08 Índice desconhecido sai com ERRO: e código 2, sem traceback."""
    # Act
    code = _run_with_index(run_simi, monkeypatch, tmp_path, "inexistente")

    # Assert: nada foi gravado na pasta da similitude
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "inexistente" in err
    assert "Traceback" not in err
    assert not (tmp_path / "simi").exists()


@pytest.mark.usefixtures("with_communities")
@pytest.mark.parametrize("index", ["prcooc", "stiles", "chi_squared",
                                   "binomial_log", "yule2"])
def test_main_accepts_new_index_names(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    index: str,
) -> None:
    """RN-18 O --index aceita os nomes novos e registra o índice no json."""
    # Act
    code = _run_with_index(run_simi, monkeypatch, tmp_path, index)

    # Assert
    assert code == 0
    assert _read_comparison(tmp_path / "simi")["index"] == index


@pytest.mark.usefixtures("with_communities")
def test_main_with_cooccurrence_writes_no_index_warning_fields(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-18 Com o índice padrão o json não ganha campo novo."""
    # Act
    comparison = _read_comparison(_run(run_simi, monkeypatch, tmp_path))

    # Assert
    assert not {"index_warning", "binomial_saturated_pairs",
                "binomial_z_low_expected_pairs"} & set(comparison)
    assert "AVISO" not in capsys.readouterr().out


@pytest.mark.usefixtures("with_communities")
def test_main_with_binomial_records_saturated_pairs_in_json(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-18 O binomial grava no json os pares saturados, sem aviso quando 0."""
    # Act
    code = _run_with_index(run_simi, monkeypatch, tmp_path, "binomial")

    # Assert: 5 UCEs não saturam nenhum par
    comparison = _read_comparison(tmp_path / "simi")
    assert code == 0
    assert comparison["binomial_saturated_pairs"] == 0
    assert comparison["index_warning"] is None
    assert "AVISO" not in capsys.readouterr().out


@pytest.mark.usefixtures("with_communities")
def test_main_with_binomial_z_warns_about_low_expected_pairs(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-18 O binomial_z avisa no console e no json os pares de esperada baixa."""
    # Act
    code = _run_with_index(run_simi, monkeypatch, tmp_path, "binomial_z")

    # Assert: em 5 UCEs todo par com coocorrência tem esperada menor que 5
    comparison = _read_comparison(tmp_path / "simi")
    out = capsys.readouterr().out
    assert code == 0
    assert comparison["binomial_z_low_expected_pairs"] == 4
    assert comparison["index_warning"]
    assert f">>> AVISO: {comparison['index_warning']}" in out.splitlines()


@pytest.mark.usefixtures("without_igraph")
def test_main_top_keeps_most_frequent_forms(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 O --top 2 fica com comida e sonda (3 UCEs), sem empate no corte."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--top", "2")

    # Assert
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    assert nodes["forma"].tolist() == ["comida", "sonda"]


#: dieta e febre empatam com 2 UCEs; dieta vem antes na coluna e na forma.
DTM_TIE_AT_CUT = (
    "uce;sonda;dieta;comida;febre\n"
    "1;1;1;0;1\n"
    "2;1;1;1;0\n"
    "3;1;0;0;1\n"
)
#: O mesmo empate com febre na coluna anterior: a coluna e a forma divergem.
DTM_TIE_AT_CUT_FORM_AFTER = (
    "uce;sonda;febre;comida;dieta\n"
    "1;1;1;0;1\n"
    "2;1;0;1;1\n"
    "3;1;1;0;0\n"
)


@pytest.mark.usefixtures("without_igraph")
@pytest.mark.parametrize("dtm", [DTM_TIE_AT_CUT, DTM_TIE_AT_CUT_FORM_AFTER],
                         ids=["forma_e_coluna_antes", "forma_antes_coluna_depois"])
def test_main_top_breaks_tie_at_cut_by_form(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    dtm: str,
) -> None:
    """RN-19 O --top 2 fica com sonda e dieta: dieta empata com febre e vem antes.

    No segundo caso febre vem antes na coluna, e o desempate pela coluna
    ficaria com febre. O primeiro caso derruba o ``argsort`` antigo.
    """
    # Arrange
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(dtm, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--top", "2"])

    # Act
    code = run_simi.main()

    # Assert
    nodes = pd.read_csv(tmp_path / "simi" / "simi_nodes.csv", sep=";")
    assert code == 0
    assert nodes["forma"].tolist() == ["sonda", "dieta"]


#: Chaves das opções de seleção no simi_comparison.json (só fora do padrão).
OPTION_KEYS = {"grafo", "comunidades", "seuil", "seuil_warning",
               "seuil_removed_forms"}


@pytest.mark.usefixtures("with_communities")
def test_main_with_default_options_writes_no_option_fields(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 Com os padrões o json não ganha campo novo (hash do run_all igual)."""
    # Act
    comparison = _read_comparison(_run(run_simi, monkeypatch, tmp_path))

    # Assert
    assert not OPTION_KEYS & set(comparison)


@pytest.mark.usefixtures("without_igraph")
def test_main_with_complete_graph_writes_every_positive_pair(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 O grafo completo vai ao simi_edges.csv e o json registra a opção."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--grafo", "completo")

    # Assert: 4 pares coocorrem; comida x dieta e sonda x febre não
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    comparison = _read_comparison(simi)
    assert len(edges) == 4
    assert comparison["grafo"] == "completo"
    assert not {"comunidades", "seuil"} & set(comparison)


@pytest.mark.usefixtures("without_igraph")
def test_main_with_threshold_drops_forms_from_outputs_and_lists_them(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 As formas tiradas somem dos CSV e do GEXF e ficam listadas no json."""
    # Act: só comida x sonda (2 UCEs) passa de 1
    simi = _run(run_simi, monkeypatch, tmp_path, "--seuil", "1")

    # Assert
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    gexf = (simi / "simi_graph.gexf").read_text(encoding="utf-8")
    comparison = _read_comparison(simi)
    assert nodes["forma"].tolist() == ["comida", "sonda"]
    assert edges[["forma_i", "forma_j"]].values.tolist() == [["comida", "sonda"]]
    assert "dieta" not in gexf and "febre" not in gexf
    assert comparison["seuil"] == 1.0
    assert comparison["seuil_removed_forms"] == ["dieta", "febre"]
    assert comparison["seuil_warning"] is None
    assert comparison["n_forms"] == 4


@pytest.mark.usefixtures("without_igraph")
def test_main_with_threshold_above_maximum_warns_and_keeps_edges(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-19 Limiar acima do máximo avisa no console e no json, sem tirar aresta."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--seuil", "5")

    # Assert
    comparison = _read_comparison(simi)
    out = capsys.readouterr().out
    assert len(pd.read_csv(simi / "simi_edges.csv", sep=";")) == 3
    assert comparison["seuil_warning"].startswith("limiar 5.0 maior ou igual")
    assert f">>> AVISO: {comparison['seuil_warning']}" in out.splitlines()
    assert comparison["seuil_removed_forms"] == []


def test_main_with_threshold_leaving_no_form_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-19 RNF-08 Limiar sem forma no grafo sai com ERRO: e código 2."""
    # Arrange: nenhuma forma coocorre com outra
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;comida;sonda\n1;1;0\n2;0;1\n", encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--seuil", "-1"])

    # Act
    code = run_simi.main()

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "Traceback" not in err
    assert not (tmp_path / "simi" / "manifesto_simi.json").exists()


@pytest.mark.usefixtures("without_igraph")
def test_main_with_edge_betweenness_records_option_and_warning(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 O json registra o edge betweenness, também no aviso sem igraph."""
    # Act
    comparison = _read_comparison(_run(
        run_simi, monkeypatch, tmp_path, "--comunidades", "edge_betweenness"))

    # Assert
    assert comparison["comunidades"] == "edge_betweenness"
    assert "edge betweenness" in comparison["community_warning"]


def test_main_with_edge_betweenness_detects_communities(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-19 Com o igraph, o edge betweenness dá a partição e a modularidade."""
    # Arrange
    pytest.importorskip("igraph")

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path,
                "--comunidades", "edge_betweenness")

    # Assert
    comparison = _read_comparison(simi)
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    assert comparison["community_algorithm"] == "edge_betweenness"
    assert comparison["community_modularity"] is not None
    assert comparison["community_stability"] is None
    assert nodes["comunidade"].notna().all()


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [("--grafo", "estrela"), ("--comunidades", "walktrap"), ("--seuil", "nan"),
     ("--seuil", "alto")],
)
def test_main_with_invalid_option_value_stops_at_argparse(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RN-19 RNF-08 Valor fora das opções para no argparse, com código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", [
        "run_simi.py", "--prepared", str(tmp_path / "nao_existe"), opcao, valor,
    ])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_simi.main()

    # Assert
    err = capsys.readouterr().err
    assert stop.value.code == 2
    assert opcao in err
    assert "Traceback" not in err


def _louvain_with_runs(n_nodes: int, edges: object,
                       algorithm: str = "louvain") -> similitude.CommunityDetection:
    """Detecção falsa com três reinícios guardados; o 2º muda a forma dieta.

    Fora da rede de 4 formas (rede da palavra), uma comunidade só.
    """
    if n_nodes != 4:
        return similitude.CommunityDetection(
            np.zeros(n_nodes, dtype=int), "louvain", 1, 1, 0.0,
            runs=(similitude.LouvainRun(0, (0,) * n_nodes, 0.0),))
    chosen = (0, 0, 1, 1)
    runs = (similitude.LouvainRun(0, chosen, 0.5),
            similitude.LouvainRun(1, (0, 0, 0, 1), 0.3),
            similitude.LouvainRun(2, chosen, 0.5))
    return similitude.CommunityDetection(
        np.array(chosen), "louvain", 3, 2, 0.5, runs=runs)


@pytest.fixture
def with_louvain_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Louvain falso com reinícios, no lugar do igraph."""
    monkeypatch.setattr(similitude, "detect_communities", _louvain_with_runs)


def _read_sensitivity(simi: Path) -> dict[str, object]:
    """Lê o simi_sensibilidade.json da rodada."""
    return json.loads(
        (simi / "simi_sensibilidade.json").read_text(encoding="utf-8"))


@pytest.mark.usefixtures("with_louvain_runs")
def test_main_with_communities_writes_sensitivity_files(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-21 Com comunidades, a pasta simi ganha o json e o CSV por forma."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    sensitivity = _read_sensitivity(simi)
    forms = pd.read_csv(simi / "simi_sensibilidade_formas.csv", sep=";")
    assert sensitivity["n_reinicios"] == 3
    assert [r["semente"] for r in sensitivity["reinicios"]] == [0, 1, 2]
    assert sensitivity["semente_escolhida"] == 0
    assert forms["forma"].tolist() == ["comida", "sonda", "dieta", "febre"]
    assert forms["fracao_mesma_comunidade"].tolist() == pytest.approx(
        [1.0, 1.0, 2 / 3, 1.0])


@pytest.mark.usefixtures("with_louvain_runs")
def test_main_sensitivity_keeps_comparison_and_console(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-21 A sensibilidade não muda o simi_comparison.json nem o console."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert: as chaves de antes do B3-3 e nenhuma linha nova no log
    comparison = _read_comparison(simi)
    out = capsys.readouterr().out
    assert not {k for k in comparison if "sensib" in k or "reinicios" in k}
    assert "sensibilidade" not in out.lower()
    assert _read_comparison(simi)["community_restarts_best"] == 2


@pytest.mark.usefixtures("without_igraph")
def test_main_without_igraph_writes_no_sensitivity(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-21 Sem comunidades não há sensibilidade, nem arquivo antigo."""
    # Arrange: arquivos de uma rodada anterior com comunidades
    simi = tmp_path / "simi"
    simi.mkdir()
    (simi / "simi_sensibilidade.json").write_text("{}", encoding="utf-8")
    (simi / "simi_sensibilidade_formas.csv").write_text("x", encoding="utf-8")

    # Act
    _run(run_simi, monkeypatch, tmp_path)

    # Assert
    assert not (simi / "simi_sensibilidade.json").exists()
    assert not (simi / "simi_sensibilidade_formas.csv").exists()


def test_main_with_edge_betweenness_records_deterministic_sensitivity(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-21 No edge betweenness o json registra o determinismo, sem CSV."""
    # Arrange
    detection = similitude.CommunityDetection(
        np.array([0, 0, 1, 1]), "edge_betweenness", 0, 0, 0.4,
        requested="edge_betweenness")
    monkeypatch.setattr(similitude, "detect_communities",
                        lambda n_nodes, edges, algorithm="louvain": detection)

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path,
                "--comunidades", "edge_betweenness")

    # Assert
    sensitivity = _read_sensitivity(simi)
    assert sensitivity["algoritmo"] == "edge_betweenness"
    assert sensitivity["deterministico"] is True
    assert sensitivity["reinicios"] == []
    assert not (simi / "simi_sensibilidade_formas.csv").exists()


def test_main_with_igraph_writes_twenty_restarts(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-21 Com o python-igraph, os 20 reinícios do Louvain vão ao json."""
    # Arrange
    pytest.importorskip("igraph")

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    sensitivity = _read_sensitivity(simi)
    comparison = _read_comparison(simi)
    assert sensitivity["n_reinicios"] == 20
    assert [r["semente"] for r in sensitivity["reinicios"]] == list(range(20))
    assert sensitivity["reinicios_iguais_a_escolhida"] == (
        comparison["community_restarts_best"])


#: Arquivos da rede padrão que o --palavra não pode mudar.
DEFAULT_OUTPUTS = ("simi_nodes.csv", "simi_edges.csv", "simi_comparison.json",
                   "simi_graph.gexf", "simi_sensibilidade.json",
                   "simi_sensibilidade_formas.csv")
#: Arquivos de grafo da rede da palavra, além do json.
WORD_GRAPH_SUFFIXES = ("_arestas.csv", "_nos.csv", ".png", ".gexf")


def _read_word_json(simi: Path, name: str) -> dict[str, object]:
    """Lê o simi_palavra_<nome>.json da rodada."""
    return json.loads(
        (simi / f"simi_palavra_{name}.json").read_text(encoding="utf-8"))


@pytest.mark.usefixtures("with_louvain_runs")
def test_main_with_word_writes_own_files_and_keeps_default_outputs(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 A rede da palavra tem arquivos próprios e não muda a rede padrão."""
    # Arrange
    (tmp_path / "padrao").mkdir()
    (tmp_path / "palavra").mkdir()

    # Act
    default = _run(run_simi, monkeypatch, tmp_path / "padrao")
    word = _run(run_simi, monkeypatch, tmp_path / "palavra",
                "--palavra", "comida")

    # Assert
    for name in DEFAULT_OUTPUTS:
        assert (word / name).read_bytes() == (default / name).read_bytes(), name
    for suffix in WORD_GRAPH_SUFFIXES:
        assert (word / f"simi_palavra_comida{suffix}").exists(), suffix
    assert not list(default.glob("simi_palavra_*"))


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_records_neighbors_degree_and_strength(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-20 O json da palavra traz vizinhos, grau, força e o peso das arestas."""
    # Act: comida coocorre com sonda (2 UCEs) e febre (1), nunca com dieta
    simi = _run(run_simi, monkeypatch, tmp_path, "--palavra", "comida")

    # Assert
    summary = _read_word_json(simi, "comida")
    edges = pd.read_csv(simi / "simi_palavra_comida_arestas.csv", sep=";")
    out = capsys.readouterr().out
    assert summary["forma"] == "comida"
    assert summary["vizinhos"] == [{"forma": "sonda", "peso": 2.0},
                                   {"forma": "febre", "peso": 1.0}]
    assert (summary["n_vizinhos"], summary["grau"], summary["forca"]) == (2, 2, 3.0)
    assert edges[["forma_i", "forma_j"]].values.tolist() == [
        ["comida", "sonda"], ["comida", "febre"]]
    assert "Rede da palavra 'comida': 2 vizinhos" in out


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_without_association_warns_without_graph_files(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-20 Forma sem associação: aviso, json com 0 vizinhos e código 0."""
    # Arrange: agua aparece, mas nunca junto de outra forma
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;comida;sonda;agua\n1;1;1;0\n2;0;0;1\n3;1;1;0\n", encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--palavra", "agua"])

    # Act
    code = run_simi.main()

    # Assert
    simi = tmp_path / "simi"
    summary = _read_word_json(simi, "agua")
    assert code == 0
    assert summary["n_vizinhos"] == 0
    assert summary["arestas"] == []
    assert f">>> AVISO: {summary['aviso']}" in capsys.readouterr().out.splitlines()
    for suffix in WORD_GRAPH_SUFFIXES:
        assert not (simi / f"simi_palavra_agua{suffix}").exists(), suffix


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_uses_graph_threshold_and_community_options(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 A rede da palavra segue o --grafo, o --seuil e o --comunidades."""
    # Act: no grafo completo, o limiar 1 tira comida x febre (1 UCE)
    simi = _run(run_simi, monkeypatch, tmp_path, "--palavra", "comida",
                "--grafo", "completo", "--seuil", "1",
                "--comunidades", "edge_betweenness")

    # Assert
    summary = _read_word_json(simi, "comida")
    assert (summary["grafo"], summary["seuil"], summary["comunidades"]) == (
        "completo", 1.0, "edge_betweenness")
    assert summary["vizinhos"] == [{"forma": "sonda", "peso": 2.0}]
    assert summary["formas_tiradas_pelo_limiar"] == ["febre"]
    assert "edge betweenness" in summary["community_warning"]
    assert summary["seuil_warning"] is None


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_ignores_threshold_above_word_maximum(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-20 O limiar compara com o máximo da matriz da palavra, não da rede.

    febre coocorre uma vez com comida e uma com dieta. O limiar 1,5 fica
    abaixo do máximo da rede inteira (comida x sonda, 2) e acima do da palavra.
    """
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--palavra", "febre",
                "--seuil", "1.5")

    # Assert: nenhuma aresta da palavra sai, e o aviso vai ao json e ao console
    summary = _read_word_json(simi, "febre")
    out = capsys.readouterr().out
    assert [v["forma"] for v in summary["vizinhos"]] == ["comida", "dieta"]
    assert summary["seuil_warning"].startswith("limiar 1.5 maior ou igual")
    assert (f">>> AVISO: rede da palavra: {summary['seuil_warning']}"
            in out.splitlines())


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_without_association_removes_old_graph_files(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 A rede vazia apaga os arquivos de grafo de uma rodada anterior."""
    # Arrange: agua nunca aparece junto de outra forma
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;comida;sonda;agua\n1;1;1;0\n2;0;0;1\n3;1;1;0\n", encoding="utf-8")
    simi = tmp_path / "simi"
    simi.mkdir()
    for suffix in WORD_GRAPH_SUFFIXES:
        (simi / f"simi_palavra_agua{suffix}").write_text("x", encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--palavra", "agua"])

    # Act
    code = run_simi.main()

    # Assert
    assert code == 0
    for suffix in WORD_GRAPH_SUFFIXES:
        assert not (simi / f"simi_palavra_agua{suffix}").exists(), suffix


@pytest.mark.usefixtures("without_igraph")
def test_main_with_word_in_nfd_finds_the_nfc_form(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 A forma colada em NFD (nome de arquivo do macOS) vale como NFC."""
    # Arrange
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;ação;sonda\n1;1;1\n2;1;1\n", encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--palavra", "ac\u0327a\u0303o"])

    # Act
    code = run_simi.main()

    # Assert
    assert code == 0
    assert _read_word_json(tmp_path / "simi", "acao")["forma"] == "ação"


@pytest.mark.parametrize(("extra", "fragment"), [
    (["--palavra", "pao"], "não aparece"),
    (["--top", "2", "--palavra", "dieta"], "--top"),
], ids=["inexistente", "fora_do_top"])
def test_main_with_unselected_word_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], extra: list[str], fragment: str,
) -> None:
    """RN-20 RNF-08 Forma ausente ou fora do --top sai com ERRO: e código 2."""
    # Arrange
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv",
                        ["run_simi.py", "--prepared", str(tmp_path), *extra])

    # Act
    code = run_simi.main()

    # Assert: nada foi gravado na pasta da similitude
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert fragment in err
    assert "Traceback" not in err
    assert not (tmp_path / "simi").exists()


def test_manifest_parameters_leave_out_word_when_not_given(
    run_simi: types.ModuleType,
) -> None:
    """RN-20 Sem --palavra, o manifesto fica como antes (hash do run_all igual)."""
    # Arrange
    default = argparse.Namespace(prepared="x", index="cooccurrence", top=60,
                                 layout="fa2", grafo="arvore",
                                 comunidades="louvain", seuil=None, palavra=None)
    word = argparse.Namespace(**{**vars(default), "palavra": "comida"})

    # Act / Assert
    assert "palavra" not in run_simi.manifest_parameters(default)
    assert run_simi.manifest_parameters(word)["palavra"] == "comida"


# ------------------------------------------------------------------ janela
#: Sequências das UCEs para o --janela: comida e sonda vizinhas uma vez, sonda
#: e febre uma vez, dieta e febre duas vezes; comida e febre só a 2 posições.
WINDOW_SEQUENCES = [["comida", "sonda", "febre", "dieta"], ["dieta", "febre"]]


def _fake_sequences(monkeypatch: pytest.MonkeyPatch,
                    run_simi: types.ModuleType) -> None:
    """Troca a leitura do corpus pelas sequências de WINDOW_SEQUENCES."""
    monkeypatch.setattr(run_simi, "load_sequences",
                        lambda prepared: WINDOW_SEQUENCES)


@pytest.mark.usefixtures("without_igraph")
def test_main_with_window_uses_window_counts_as_edge_weights(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-22 Com --janela, o peso da aresta é a contagem por janela."""
    # Arrange
    _fake_sequences(monkeypatch, run_simi)

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--janela", "1",
                "--grafo", "completo")

    # Assert: a coocorrência por UCE da DTM continua na sua coluna
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    weights = {frozenset((i, j)): w for i, j, w in
               zip(edges["forma_i"], edges["forma_j"], edges["peso"])}
    assert weights == {frozenset(("comida", "sonda")): 1.0,
                       frozenset(("sonda", "febre")): 1.0,
                       frozenset(("dieta", "febre")): 2.0}
    assert _read_comparison(simi)["janela"] == 1
    assert ("Coocorrência por janela de 1 posição na UCE."
            in capsys.readouterr().out.splitlines())


@pytest.mark.usefixtures("without_igraph")
def test_main_with_wider_window_links_more_distant_forms(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-22 Com N = 2, comida e febre (a 2 posições) passam a coocorrer."""
    # Arrange
    _fake_sequences(monkeypatch, run_simi)

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--janela", "2",
                "--grafo", "completo")

    # Assert
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    pairs = {frozenset((i, j)) for i, j in zip(edges["forma_i"], edges["forma_j"])}
    assert frozenset(("comida", "febre")) in pairs


@pytest.mark.parametrize("index", ["jaccard", "binomial_log"])
def test_main_with_window_and_other_index_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], index: str,
) -> None:
    """RN-22 RNF-08 --janela com outro índice sai com ERRO: e código 2."""
    # Arrange
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--janela", "2", "--index", index])

    # Act
    code = run_simi.main()

    # Assert: nada foi gravado na pasta da similitude
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "cooccurrence" in err
    assert "Traceback" not in err
    assert not (tmp_path / "simi").exists()


def test_main_with_window_without_prepared_json_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-22 RNF-08 --janela sem o prepared.json sai com ERRO: e código 2."""
    # Arrange: só a DTM na pasta
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--janela", "2"])

    # Act
    code = run_simi.main()

    # Assert
    err = capsys.readouterr().err
    assert code == 2
    assert err.startswith("ERRO: ")
    assert "prepared.json" in err
    assert not (tmp_path / "simi").exists()


def test_main_with_zero_window_stops_at_argparse(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-22 --janela 0 para no argparse, com o nome da opção e código 2."""
    # Arrange
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path),
                                      "--janela", "0"])

    # Act
    with pytest.raises(SystemExit) as stop:
        run_simi.main()

    # Assert
    assert stop.value.code == 2
    assert "--janela" in capsys.readouterr().err


@pytest.mark.usefixtures("without_igraph")
def test_main_without_window_does_not_read_the_corpus(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-22 Sem --janela, a similitude lê só a DTM, como antes."""
    # Arrange
    def _fail(prepared: Path) -> list[list[str]]:
        raise AssertionError("o corpus não deve ser lido sem --janela")

    monkeypatch.setattr(run_simi, "load_sequences", _fail)

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    assert "janela" not in _read_comparison(simi)


@pytest.mark.usefixtures("without_igraph")
def test_main_with_window_records_it_in_word_network(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 RN-22 A rede da palavra registra a janela da rede padrão."""
    # Arrange
    _fake_sequences(monkeypatch, run_simi)

    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--janela", "1",
                "--palavra", "febre")

    # Assert
    summary = _read_word_json(simi, "febre")
    assert summary["janela"] == 1
    assert summary["vizinhos"] == [{"forma": "sonda", "peso": 1.0},
                                   {"forma": "dieta", "peso": 2.0}]


def test_manifest_parameters_leave_out_window_when_not_given(
    run_simi: types.ModuleType,
) -> None:
    """RN-22 Sem --janela, o manifesto fica como antes (hash do run_all igual)."""
    # Arrange
    default = argparse.Namespace(prepared="x", index="cooccurrence", top=60,
                                 layout="fa2", grafo="arvore",
                                 comunidades="louvain", seuil=None, palavra=None,
                                 janela=None)
    window = argparse.Namespace(**{**vars(default), "janela": 3})

    # Act / Assert
    assert "janela" not in run_simi.manifest_parameters(default)
    assert run_simi.manifest_parameters(window)["janela"] == 3


def test_load_sequences_gives_the_forms_of_each_dtm_row(
    run_simi: types.ModuleType, preparada: Path,
) -> None:
    """RN-22 A sequência da janela é a mesma que entra na matriz da preparação.

    Restritas às formas da DTM, as formas de cada sequência são as da linha
    da UCE na DTM (comparadas como multiconjunto, sem as UCEs vazias).
    """
    # Arrange
    frame = pd.read_csv(preparada / "dtm.csv", sep=";", dtype=str,
                        encoding="utf-8")
    forms = list(frame.columns[1:])
    values = frame.iloc[:, 1:].to_numpy(dtype=int)
    dtm_rows = sorted(sorted(f for f, v in zip(forms, row) if v) for row in values)

    # Act
    sequences = run_simi.load_sequences(preparada)

    # Assert
    kept = set(forms)
    from_sequences = sorted(
        sorted(set(s) & kept) for s in sequences if set(s) & kept)
    assert from_sequences == dtm_rows
    assert any(len(s) != len(set(s)) for s in sequences)   # a ordem e a repetição


@pytest.mark.usefixtures("without_igraph")
def test_main_with_window_on_prepared_folder_reads_dictionary(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch,
    preparada: Path,
) -> None:
    """RN-22 Com --janela, o manifesto registra o dicionário em uso e a janela."""
    # Arrange
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared",
                                      str(preparada), "--janela", "3"])

    # Act
    code = run_simi.main()

    # Assert
    manifest = json.loads(
        (preparada / "simi" / "manifesto_simi.json").read_text(encoding="utf-8"))
    assert code == 0
    assert _read_comparison(preparada / "simi")["janela"] == 3
    assert manifest["parametros"]["janela"] == 3
    assert manifest["dicionario"]["fonte"] == "em uso"


# ------------------------------------------------------------ centralidades
def _read_centralities(simi: Path) -> pd.DataFrame:
    """Lê o simi_centralidades.csv da rodada."""
    return pd.read_csv(simi / "simi_centralidades.csv", sep=";",
                       encoding="utf-8")


@pytest.mark.usefixtures("without_igraph")
def test_main_writes_centralities_of_drawn_graph(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-23 Uma linha por forma do grafo desenhado, grau e força das arestas."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--grafo", "completo")

    # Assert
    centralities = _read_centralities(simi)
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    assert list(centralities.columns) == ["forma", "grau", "forca",
                                          "intermediacao", "proximidade",
                                          "autovetor"]
    assert centralities["forma"].tolist() == nodes["forma"].tolist()
    for form, degree, strength in zip(centralities["forma"],
                                      centralities["grau"],
                                      centralities["forca"]):
        touching = edges[(edges["forma_i"] == form) | (edges["forma_j"] == form)]
        assert degree == len(touching), form
        assert strength == pytest.approx(touching["peso"].sum()), form
    assert centralities["autovetor"].max() == 1.0


@pytest.mark.usefixtures("without_igraph")
def test_main_centralities_follow_threshold(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-23 As formas que o limiar tira ficam fora das centralidades."""
    # Act: no grafo completo, o limiar 1 deixa só comida x sonda (2 UCEs)
    simi = _run(run_simi, monkeypatch, tmp_path, "--grafo", "completo",
                "--seuil", "1")

    # Assert
    centralities = _read_centralities(simi)
    assert centralities["forma"].tolist() == ["comida", "sonda"]
    assert centralities["intermediacao"].isna().all()   # 2 formas: NaN no igraph
    assert centralities["proximidade"].tolist() == [1.0, 1.0]


@pytest.mark.usefixtures("without_igraph")
def test_main_centralities_keep_comparison_and_console(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-23 As centralidades não mudam o simi_comparison.json nem o console."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    out = capsys.readouterr().out.lower()
    assert not {k for k in _read_comparison(simi) if "centralid" in k}
    assert "centralidade" not in out
    assert "intermedia" not in out


# ----------------------------------------------------------- Pajek e GraphML
#: Espaço de nomes do GraphML, para ler o arquivo sem o networkx.
GRAPHML_NS = {"g": "http://graphml.graphdrawing.org/xmlns"}


def _pajek_vertices(simi: Path) -> list[list[str]]:
    """Linhas de vértice do simi_graph.net, quebradas em campos."""
    lines = (simi / "simi_graph.net").read_text(encoding="utf-8").splitlines()
    n_vertices = int(lines[0].split()[1])
    return [line.split() for line in lines[1: 1 + n_vertices]]


def _graphml_forms_and_weights(
    simi: Path,
) -> tuple[list[str], dict[frozenset[str], float]]:
    """Formas dos nós e peso de cada aresta do simi_graph.graphml."""
    root = ET.parse(simi / "simi_graph.graphml").getroot()
    graph = root.find("g:graph", GRAPHML_NS)
    form = {node.get("id"): node.find("g:data[@key='forma']", GRAPHML_NS).text
            for node in graph.findall("g:node", GRAPHML_NS)}
    weights = {
        frozenset((form[edge.get("source")], form[edge.get("target")])):
            float(edge.find("g:data[@key='weight']", GRAPHML_NS).text)
        for edge in graph.findall("g:edge", GRAPHML_NS)}
    return list(form.values()), weights


def _edge_weights(simi: Path) -> dict[frozenset[str], float]:
    """Peso de cada aresta do simi_edges.csv, arredondado a 4 casas."""
    edges = pd.read_csv(simi / "simi_edges.csv", sep=";")
    return {frozenset((i, j)): w for i, j, w in
            zip(edges["forma_i"], edges["forma_j"], edges["peso"])}


@pytest.mark.usefixtures("with_communities")
def test_main_writes_pajek_and_graphml_of_drawn_graph(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-24 Pajek e GraphML trazem as formas, comunidades e arestas do grafo."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path, "--grafo", "completo")

    # Assert
    nodes = pd.read_csv(simi / "simi_nodes.csv", sep=";")
    vertices = _pajek_vertices(simi)
    forms, weights = _graphml_forms_and_weights(simi)
    assert [v[1].strip('"') for v in vertices] == nodes["forma"].tolist()
    assert [int(v[v.index("comunidade") + 1]) for v in vertices] == (
        nodes["comunidade"].tolist())
    assert forms == nodes["forma"].tolist()
    assert {k: round(w, 4) for k, w in weights.items()} == _edge_weights(simi)


@pytest.mark.usefixtures("without_igraph")
def test_main_exports_without_communities_and_without_removed_forms(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-24 Sem igraph, sem comunidade; as formas tiradas pelo limiar saem."""
    # Act: no grafo completo, o limiar 1 deixa só comida x sonda
    simi = _run(run_simi, monkeypatch, tmp_path, "--grafo", "completo",
                "--seuil", "1")

    # Assert
    vertices = _pajek_vertices(simi)
    forms, weights = _graphml_forms_and_weights(simi)
    assert [v[1].strip('"') for v in vertices] == ["comida", "sonda"]
    assert all("comunidade" not in v for v in vertices)
    assert forms == ["comida", "sonda"]
    assert weights == {frozenset(("comida", "sonda")): 2.0}


@pytest.mark.usefixtures("without_igraph")
def test_main_writes_same_exports_in_two_runs(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RNF-01 RN-24 Duas rodadas gravam Pajek e GraphML iguais byte a byte."""
    # Arrange
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()

    # Act
    first = _run(run_simi, monkeypatch, tmp_path / "a")
    second = _run(run_simi, monkeypatch, tmp_path / "b")

    # Assert
    for name in ("simi_graph.net", "simi_graph.graphml",
                 "simi_centralidades.csv"):
        assert (first / name).read_bytes() == (second / name).read_bytes(), name


@pytest.mark.usefixtures("without_igraph")
def test_main_exports_keep_console(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-24 A exportação não acrescenta linha ao console nem ao json."""
    # Act
    simi = _run(run_simi, monkeypatch, tmp_path)

    # Assert
    out = capsys.readouterr().out.lower()
    assert "pajek" not in out
    assert "graphml" not in out
    assert "simi_graph.net" not in out
    assert not {k for k in _read_comparison(simi)
                if "pajek" in k or "graphml" in k}


# ------------------------------------------- janela de ponta a ponta (texto)
#: Léxico sintético do estado do lema (tests/fixtures/lema): faum (nom, ativa)
#: e fadois (pre, suplementar) são do mesmo lema, lemaum.
LEMMA_FIXTURE = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Dois documentos de frases curtas. faum aparece antes de fadois, então o
#: lemaum é ativo (RN-11) e fadois entra na sequência como lemaum. Com
#: --uce-size 3, cada documento vira três UCEs. As demais formas ficam fora do
#: léxico e são ativas, com lema igual à forma.
WINDOW_DOCUMENTS = {
    "doc1.txt": ("faum gato zebu. casa fadois gato. zebu casa gato. "
                 "fadois zebu casa. gato casa zebu. zebu gato fadois.\n"),
    "doc2.txt": ("casa zebu gato. fadois casa zebu. gato fadois casa. "
                 "zebu gato casa. casa gato zebu. gato zebu fadois.\n"),
}
#: Contagem por janela de 1 posição, refeita à mão sobre as seis UCEs.
#: Sequência em ordem alfabética, lemaum suplementar (sem o estado do lema)
#: ou o --uce-size padrão (duas UCEs) dariam outros números.
WINDOW_TEXT_WEIGHTS = {
    frozenset(("casa", "gato")): 5.0, frozenset(("casa", "lemaum")): 3.0,
    frozenset(("casa", "zebu")): 6.0, frozenset(("gato", "lemaum")): 5.0,
    frozenset(("gato", "zebu")): 7.0, frozenset(("lemaum", "zebu")): 2.0,
}


@pytest.mark.usefixtures("without_igraph")
def test_main_with_window_counts_pairs_from_prepared_text(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-22 RN-11 Do texto à aresta: ordem, estado do lema e --uce-size.

    O corpus é preparado com --uce-size 3, e a janela relê a mesma
    sequência: na ordem do texto, com fadois no lema ativo de faum e com o
    corte em UCEs da preparação.
    """
    # Arrange
    import run_prepare
    from labiialex_pipeline import rscript

    dictionary = tmp_path / "dicionario"
    dictionary.mkdir()
    for name in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(LEMMA_FIXTURE / name, dictionary / name)
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for name, text in WINDOW_DOCUMENTS.items():
        (corpus / name).write_text(text, encoding="utf-8")
    prepared = tmp_path / "saida"
    monkeypatch.setattr(rscript, "RSCRIPT", "rscript_que_nao_existe")
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(prepared),
        "--dictionaries", str(dictionary), "--uce-size", "3",
        "--min-freq", "1"])
    assert run_prepare.main() == 0
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", [
        "run_simi.py", "--prepared", str(prepared), "--janela", "1",
        "--grafo", "completo"])

    # Act
    code = run_simi.main()

    # Assert
    edges = pd.read_csv(prepared / "simi" / "simi_edges.csv", sep=";")
    weights = {frozenset((i, j)): w for i, j, w in
               zip(edges["forma_i"], edges["forma_j"], edges["peso"])}
    assert code == 0
    assert weights == WINDOW_TEXT_WEIGHTS


# ------------------------------------------- formas "nan", "null" e "na"


@pytest.mark.usefixtures("with_communities")
def test_main_with_forms_that_pandas_reads_as_missing_keeps_them_as_text(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-07 "nan", "null" e "na" saem no console e batem com a árvore do R."""
    # Arrange: o R falso devolve a árvore do Python
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        DTM.replace("comida;sonda;dieta;febre", "nan;null;na;febre"),
        encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", _r_equal_to_python)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path)])

    # Act
    code = run_simi.main()

    # Assert
    out = capsys.readouterr().out
    assert code == 0
    assert "Comunidade 0: nan, null" in out
    assert "Comunidade 1: na, febre" in out
    assert _read_comparison(tmp_path / "simi")["mst_edge_jaccard_py_vs_r"] == 1.0


# ------------------------------------------- saída do R de rodada anterior


def _r_equal_to_python(*args: object) -> subprocess.CompletedProcess:
    """R falso: grava as arestas que o Python acabou de gravar."""
    out = Path(str(args[2]))
    shutil.copy(out.parent / "simi_edges.csv", out)
    return subprocess.CompletedProcess(list(args), 0, "ok", "")


@pytest.mark.usefixtures("without_igraph")
@pytest.mark.parametrize("code_r", [127, 1])
def test_main_does_not_compare_with_the_r_output_of_a_previous_run(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str], code_r: int,
) -> None:
    """RN-07 Sem o R, a árvore antiga dele não entra na comparação."""
    # Arrange: a 1ª rodada tem o R, e na 2ª ele falha
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path)])
    monkeypatch.setattr(run_simi, "run_rscript", _r_equal_to_python)
    run_simi.main()
    assert "mst_edge_jaccard_py_vs_r" in _read_comparison(tmp_path / "simi")
    capsys.readouterr()
    monkeypatch.setattr(run_simi, "run_rscript", lambda *args: (
        subprocess.CompletedProcess(list(args), code_r, "", "falha do R")))

    # Act
    code = run_simi.main()

    # Assert
    out = capsys.readouterr().out
    comparison = _read_comparison(tmp_path / "simi")
    assert code == 0
    assert "mst_edge_jaccard_py_vs_r" not in comparison
    assert "r_mst_total_weight" not in comparison
    assert not (tmp_path / "simi" / "simi_edges_r.csv").exists()
    assert out.count(">>> AVISO: o R não gravou simi_edges_r.csv") == 1
    assert any("simi_edges_r.csv" in aviso
               for aviso in _manifest_warnings(tmp_path))


def _r_with_error_after_writing(*args: object) -> subprocess.CompletedProcess:
    """R falso: grava a árvore inteira e termina com código 1."""
    _r_equal_to_python(*args)
    return subprocess.CompletedProcess(list(args), 1, "", "erro no fim")


def _r_that_writes(content: str) -> Callable[..., subprocess.CompletedProcess]:
    """R falso: grava ``content`` como saída e termina com código 0."""

    def fake(*args: object) -> subprocess.CompletedProcess:
        Path(str(args[2])).write_text(content, encoding="utf-8")
        return subprocess.CompletedProcess(list(args), 0, "", "")

    return fake


@pytest.mark.usefixtures("without_igraph")
@pytest.mark.parametrize(
    "fake_r",
    [_r_with_error_after_writing, _r_that_writes(""),
     _r_that_writes("forma_i;forma_j;peso\n")],
    ids=["codigo_1", "vazio", "so_cabecalho"],
)
def test_main_with_unusable_r_output_warns_and_does_not_compare(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    fake_r: Callable[..., subprocess.CompletedProcess],
) -> None:
    """RN-07 R com erro ou saída sem dados: aviso, e nenhum Jaccard."""
    # Arrange
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(DTM, encoding="utf-8")
    monkeypatch.setattr(run_simi, "run_rscript", fake_r)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path)])

    # Act
    code = run_simi.main()

    # Assert
    assert code == 0
    assert "mst_edge_jaccard_py_vs_r" not in _read_comparison(tmp_path / "simi")
    assert capsys.readouterr().out.count(
        ">>> AVISO: o R não gravou simi_edges_r.csv") == 1


@pytest.mark.usefixtures("without_igraph")
def test_main_that_breaks_does_not_keep_the_comparison_of_a_previous_run(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-07 O json antigo não fica ao lado das ligações novas."""
    # Arrange
    simi = _run(run_simi, monkeypatch, tmp_path)
    assert (simi / "simi_comparison.json").is_file()

    def broken_r(*_args: object) -> subprocess.CompletedProcess:
        raise OSError("falha inesperada")

    monkeypatch.setattr(run_simi, "run_rscript", broken_r)

    # Act
    with pytest.raises(OSError):
        run_simi.main()

    # Assert
    assert (simi / "simi_edges.csv").is_file()
    assert not (simi / "simi_comparison.json").exists()


def _manifest_warnings(prepared: Path) -> list[str]:
    """Campo ``avisos`` do manifesto_simi.json."""
    return json.loads((prepared / "simi" / "manifesto_simi.json").read_text(
        encoding="utf-8"))["avisos"]


# ------------------------------------------- pasta errada e rede sem ligação


def test_main_with_missing_prepared_folder_stops_with_error_code_2(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --prepared inexistente sai com ERRO: e não cria pasta."""
    # Arrange
    folder = tmp_path / "nao_existe"
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(folder)])

    # Act
    code = run_simi.main()

    # Assert
    assert code == 2
    assert capsys.readouterr().err.startswith("ERRO: ")
    assert not folder.exists()


def test_main_without_any_edge_warns_and_skips_r_and_communities(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-07 Rede sem ligação: aviso, sem R, sem comunidades, CSV só cabeçalho."""
    # Arrange: nenhuma forma coocorre com outra, e há uma árvore antiga do R
    pytest.importorskip("igraph")
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;comida;sonda\n1;1;0\n2;0;1\n", encoding="utf-8")
    (tmp_path / "simi").mkdir()
    (tmp_path / "simi" / "simi_edges_r.csv").write_text("velho", encoding="utf-8")
    calls: list[tuple[object, ...]] = []
    monkeypatch.setattr(run_simi, "run_rscript",
                        lambda *args: calls.append(args))
    titles: list[str] = []
    close = figuras.plt.close

    def keep_title(fig: object) -> None:
        titles.append(fig.get_supxlabel())  # type: ignore[attr-defined]
        close(fig)

    monkeypatch.setattr(figuras.plt, "close", keep_title)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path)])

    # Act
    code = run_simi.main()

    # Assert
    out = capsys.readouterr().out
    edges = pd.read_csv(tmp_path / "simi" / "simi_edges.csv", sep=";")
    assert code == 0
    assert calls == []
    assert ">>> AVISO: nenhum par de formas" in out
    assert "Comunidade" not in out
    assert list(edges.columns) == ["forma_i", "forma_j", "peso", "coocorrencia"]
    assert edges.empty
    assert not (tmp_path / "simi" / "simi_edges_r.csv").exists()
    assert any("nenhum par de formas" in aviso
               for aviso in _manifest_warnings(tmp_path))
    nodes = pd.read_csv(tmp_path / "simi" / "simi_nodes.csv", sep=";")
    assert nodes["comunidade"].isna().all()
    assert _read_comparison(tmp_path / "simi")["n_communities"] == 0
    assert "comunidade" not in (tmp_path / "simi" / "simi_graph.gexf").read_text(
        encoding="utf-8")
    assert len(titles) == 1
    assert titles[0].startswith("Árvore máxima, ")
    assert "Cor:" not in titles[0]


# ------------------------------------------- cores e espessura da figura


def _desenhar(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    comunidades: np.ndarray, **opcoes: object,
) -> dict:
    """Desenha uma cadeia de formas e devolve o que foi para a figura."""
    n = len(comunidades)
    pares = [(i, i + 1, float(i + 1)) for i in range(n - 1)]
    grafo = types.SimpleNamespace(
        forms=[f"f{i:02d}" for i in range(n)], grafo="arvore",
        index="cooccurrence")
    rede = nx.Graph()
    rede.add_nodes_from(range(n))
    rede.add_weighted_edges_from(pares)
    enviado: dict = {}
    monkeypatch.setattr(
        figuras, "figura_de_rede",
        lambda caminho, nos, ligacoes, **kw: enviado.update(
            nos=nos, ligacoes=ligacoes, **kw))
    run_simi.plot_graph(grafo, rede, {i: (i, 0) for i in range(n)}, [1] * n,
                        comunidades, tmp_path / "s.png", **opcoes)
    return enviado


@pytest.mark.parametrize("n_communities", [2, 7, 10])
def test_plot_graph_up_to_ten_communities_do_not_repeat_a_color(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    n_communities: int,
) -> None:
    """RN-07 Até 10 comunidades, uma cor para cada uma, e nenhuma em cinza."""
    # Act
    enviado = _desenhar(run_simi, monkeypatch, tmp_path, np.arange(n_communities))

    # Assert
    cores = {no.tinta for no in enviado["nos"]}
    assert len(cores) == n_communities
    assert cores <= set(figuras.CORES)
    assert enviado["nota"].endswith(
        "Cor: comunidade, o grupo de palavras mais ligadas entre si.")
    assert run_simi.gray_communities(np.arange(n_communities)) == 0


def test_plot_graph_above_ten_grays_out_the_smallest(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-07 Acima de 10, cor para as 10 maiores e um cinza só para o resto."""
    # Arrange: 15 comunidades; as 5 primeiras têm uma forma e as demais, duas
    communities = np.array([*range(15), *range(5, 15)])

    # Act
    enviado = _desenhar(run_simi, monkeypatch, tmp_path, communities)

    # Assert
    colors = [no.tinta for no in enviado["nos"]]
    assert len(set(colors[:5])) == 1
    assert len(set(colors[5:15])) == 10
    assert colors[0] not in colors[5:]
    assert colors[15:] == colors[5:15]
    assert run_simi.gray_communities(communities) == 5
    assert "as outras 5 em cinza" in enviado["nota"]


def test_main_with_more_than_ten_communities_warns(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-07 Com comunidade em cinza, o console e o manifesto avisam."""
    # Arrange: 22 formas na mesma UCE, cada uma na sua comunidade
    n_forms = 22
    _write_prepared_json(tmp_path)
    (tmp_path / "dtm.csv").write_text(
        "uce;" + ";".join(f"f{i:02d}" for i in range(n_forms)) + "\n1;"
        + ";".join("1" * n_forms) + "\n", encoding="utf-8")
    detection = similitude.CommunityDetection(
        np.arange(n_forms), "louvain", 20, 20, 0.5)
    monkeypatch.setattr(similitude, "detect_communities",
                        lambda n_nodes, edges, algorithm="louvain": detection)
    monkeypatch.setattr(run_simi, "run_rscript", _fake_run_rscript)
    monkeypatch.setattr(sys, "argv", ["run_simi.py", "--prepared", str(tmp_path)])

    # Act
    code = run_simi.main()

    # Assert
    lines = [line for line in capsys.readouterr().out.splitlines()
             if "em cinza" in line]
    assert code == 0
    assert len(lines) == 1
    assert lines[0].startswith(">>> AVISO: ")
    assert "22 comunidades" in lines[0]
    assert any("em cinza" in aviso for aviso in _manifest_warnings(tmp_path))


@pytest.mark.parametrize(
    ("n_communities", "expected"),
    [(11, "A outra está em cinza."), (13, "As outras 3 estão em cinza.")],
)
def test_gray_warning_agrees_with_the_number_of_communities(
    run_simi: types.ModuleType, capsys: pytest.CaptureFixture[str],
    n_communities: int, expected: str,
) -> None:
    """Uma comunidade em cinza pede o singular."""
    # Arrange
    warnings: list[str] = []

    # Act
    run_simi._avisar_cinza(warnings, np.arange(n_communities), "simi_graph.png")

    # Assert
    assert len(warnings) == 1
    assert expected in warnings[0]
    assert warnings[0] in capsys.readouterr().out


def test_plot_graph_sends_every_link_with_its_weight_and_the_searched_word(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-07 A espessura segue o peso, e a palavra da busca fica em destaque."""
    # Act
    enviado = _desenhar(run_simi, monkeypatch, tmp_path, np.zeros(3, dtype=int),
                        highlight="f01")

    # Assert
    assert enviado["ligacoes"] == [("f00", "f01", 1.0), ("f01", "f02", 2.0)]
    assert enviado["destaque"] == "f01"
    assert "coocorrência" in enviado["nota"]
    assert "Cor:" not in enviado["nota"]


def test_word_network_note_says_what_it_shows(
    run_simi: types.ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-20 A rede da palavra não é a árvore máxima, e a nota não diz que é."""
    # Act
    enviado = _desenhar(run_simi, monkeypatch, tmp_path, np.zeros(3, dtype=int),
                        highlight="f01")

    # Assert
    nota = enviado["nota"]
    assert nota.startswith('Ligações de "f01" com 2 palavras. As ligações entre elas '
                           "não aparecem.")
    assert "Árvore" not in nota
    assert "A palavra buscada está em preto" in nota
