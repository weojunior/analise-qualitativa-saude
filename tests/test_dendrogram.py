# Requisitos: RN-03
"""Testes do dendrograma da CHD (labiialex_pipeline/dendrogram.py).

A figura é capturada trocando o ``plt.close`` do módulo, e o teste lê dela as
folhas (textos), as divisões (anotações do χ²) e o eixo vertical. Os testes
da árvore da seleção do IRaMuTeQ usam a ``select_classes`` sobre a matriz
sintética congelada em ``tests/fixtures/synth``.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import matplotlib.pyplot as plt
import numpy as np
import pytest
from matplotlib.figure import Figure
from matplotlib.text import Annotation, Text
from scipy import sparse

from labiialex_pipeline import dendrogram, reinert

#: Guarda o ``plt.close`` verdadeiro, para fechar as figuras capturadas.
_REAL_CLOSE = plt.close
#: Assinatura da PNG, para conferir que o arquivo gravado é uma imagem.
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
#: Folha: "Classe n", "(n=tamanho)" e as formas características.
LEAF_HEAD = re.compile(r"Classe (\d+)\n\(n=(\d+)\)")


@pytest.fixture
def figures(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[Figure]]:
    """Guarda as figuras que o ``render_dendrogram`` fecharia no fim."""
    caught: list[Figure] = []
    monkeypatch.setattr(dendrogram.plt, "close", caught.append)
    yield caught
    for fig in caught:
        _REAL_CLOSE(fig)


def _term(form: str, sign: str = "+") -> SimpleNamespace:
    """Forma característica mínima, com o que a folha lê."""
    return SimpleNamespace(form=form, sign=sign)


def _three_splits() -> SimpleNamespace:
    """Árvore de 3 divisões e 4 folhas, com χ² igual a 100 vezes a ordem.

    Raiz (ordem 1) divide em 1 e 2, o nó 1 (ordem 2) divide em 3 e 4, e o nó 2
    (ordem 3) divide em 5 e 6. As folhas 3 a 6 são as classes 1 a 4.
    """
    tree = [
        {"children": (1, 2), "order": 1, "chi2": 100.0},
        {"children": (3, 4), "order": 2, "chi2": 200.0},
        {"children": (5, 6), "order": 3, "chi2": 300.0},
        {"children": None, "label": 1, "size": 10},
        {"children": None, "label": 2, "size": 8},
        {"children": None, "label": 3, "size": 6},
        {"children": None, "label": 4, "size": 4},
    ]
    terms = {
        1: [_term("alfa"), _term("beta"), _term("gama", "-")],
        2: [_term("delta")],
        3: [],
        4: [_term("epsilon")],
    }
    return SimpleNamespace(tree=tree, characteristic_terms=terms)


def _leaf_texts(fig: Figure) -> list[str]:
    """Textos das folhas: os rótulos que não são anotação de χ²."""
    return [t.get_text() for t in fig.axes[0].texts if not isinstance(t, Annotation)]


def _annotations(fig: Figure) -> list[Annotation]:
    return [t for t in fig.axes[0].texts if isinstance(t, Annotation)]


def _synth_result(synth_dtm: tuple, n_classes: int) -> reinert.ChdResult:
    matrix, forms, uce_ids = synth_dtm
    return reinert.run_chd(
        sparse.csr_matrix(matrix), forms, uce_ids, n_classes=n_classes,
    )


# ----------------------------------------------------------------- folhas


@pytest.mark.parametrize("n_classes", [3, 5, 8])
def test_render_dendrogram_leaves_match_class_sizes(
    tmp_path: Path, figures: list[Figure], synth_dtm: tuple, n_classes: int,
) -> None:
    # Arrange
    result = _synth_result(synth_dtm, n_classes)

    # Act
    dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    heads = [LEAF_HEAD.match(text) for text in _leaf_texts(figures[0])]
    leaves = {int(m.group(1)): int(m.group(2)) for m in heads if m}
    assert len(heads) == n_classes
    assert leaves == result.class_sizes


def test_render_dendrogram_draws_one_chi2_annotation_per_split(
    tmp_path: Path, figures: list[Figure], synth_dtm: tuple,
) -> None:
    # Arrange
    result = _synth_result(synth_dtm, 5)

    # Act
    dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    texts = sorted(a.get_text() for a in _annotations(figures[0]))
    expected = sorted(
        f"χ²={node['chi2']:.0f}" for node in result.tree
        if node["children"] is not None
    )
    assert texts == expected


def test_render_dendrogram_leaf_label_has_size_and_characteristic_terms(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Act
    dendrogram.render_dendrogram(_three_splits(), tmp_path / "d.png", top_terms=5)

    # Assert
    texts = _leaf_texts(figures[0])
    assert "Classe 1\n(n=10)\nalfa\nbeta" in texts
    assert "Classe 2\n(n=8)\ndelta" in texts
    assert "Classe 3\n(n=6)" in texts


def test_render_dendrogram_leaf_label_skips_negative_terms(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Act
    dendrogram.render_dendrogram(_three_splits(), tmp_path / "d.png", top_terms=5)

    # Assert
    assert not any("gama" in text for text in _leaf_texts(figures[0]))


def test_render_dendrogram_leaf_label_keeps_only_top_terms(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Act
    dendrogram.render_dendrogram(_three_splits(), tmp_path / "d.png", top_terms=1)

    # Assert
    assert "Classe 1\n(n=10)\nalfa" in _leaf_texts(figures[0])


def test_render_dendrogram_returns_the_path_of_a_png_file(tmp_path: Path) -> None:
    # Arrange
    target = tmp_path / "saida" / "d.png"
    target.parent.mkdir()

    # Act
    written = dendrogram.render_dendrogram(_three_splits(), str(target))

    # Assert
    assert written == target
    assert target.read_bytes().startswith(PNG_SIGNATURE)


def test_render_dendrogram_uses_the_given_title(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Act
    dendrogram.render_dendrogram(
        _three_splits(), tmp_path / "d.png", title="Minha árvore",
    )

    # Assert
    assert figures[0].axes[0].get_title() == "Minha árvore"


# --------------------------------------------------------------- sem divisão


@pytest.mark.parametrize(
    "tree",
    [[], [{"children": None, "label": 1, "size": 3}]],
    ids=["arvore-vazia", "so-folha"],
)
def test_render_dendrogram_without_splits_raises_value_error(
    tmp_path: Path, tree: list[dict],
) -> None:
    # Arrange
    result = SimpleNamespace(tree=tree, characteristic_terms={})

    # Act
    with pytest.raises(ValueError, match="vazia ou sem divisões"):
        dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    assert not (tmp_path / "d.png").exists()


# ----------------------------------------------- árvore da seleção do IRaMuTeQ


def test_render_dendrogram_draws_the_tree_of_the_iramuteq_selection(
    tmp_path: Path, figures: list[Figure], synth_dtm: tuple,
) -> None:
    """RN-03 A árvore da seleção tem as folhas e as divisões das classes."""
    # Arrange
    matrix, forms, uce_ids = synth_dtm
    selection = reinert.select_classes(
        sparse.csr_matrix(matrix), forms, uce_ids, n_uce_total=matrix.shape[0],
    )
    result = selection.result

    # Act
    dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    heads = [LEAF_HEAD.match(text) for text in _leaf_texts(figures[0])]
    leaves = {int(m.group(1)): int(m.group(2)) for m in heads if m}
    assert leaves == result.class_sizes
    assert len(_annotations(figures[0])) == result.n_classes - 1


# ---------------------------------------------------------- eixo da divisão


def _tick_label_at(fig: Figure, height: float) -> str:
    """Rótulo da marca do eixo vertical que está na altura dada."""
    fig.canvas.draw()
    ax = fig.axes[0]
    ticks = [t for t in ax.get_yticks() if np.isclose(t, height)]
    assert len(ticks) == 1, f"sem marca na altura {height}"
    labels = {
        float(pos): label.get_text()
        for pos, label in zip(ax.get_yticks(), ax.get_yticklabels())
    }
    return labels[float(ticks[0])]


def test_render_dendrogram_axis_mark_of_each_split_is_its_order(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Arrange: o χ² de cada divisão é 100 vezes a ordem dela
    dendrogram.render_dendrogram(_three_splits(), tmp_path / "d.png")

    # Act
    found = {
        int(a.get_text().removeprefix("χ²=")) // 100:
        _tick_label_at(figures[0], a.xy[1])
        for a in _annotations(figures[0])
    }

    # Assert
    assert found == {1: "1", 2: "2", 3: "3"}


def test_render_dendrogram_puts_the_root_split_above_the_others(
    tmp_path: Path, figures: list[Figure],
) -> None:
    # Arrange
    dendrogram.render_dendrogram(_three_splits(), tmp_path / "d.png")
    ax = figures[0].axes[0]

    # Act: altura na tela, que vale com o eixo invertido ou não
    screen_height = {
        int(a.get_text().removeprefix("χ²=")) // 100:
        ax.transData.transform((0.0, a.xy[1]))[1]
        for a in _annotations(figures[0])
    }

    # Assert
    assert screen_height[1] > screen_height[2] > screen_height[3]


# ------------------------------------------------ forma longa na folha


@pytest.mark.parametrize(("form", "expected"), [
    ("nutrição", "nutrição"),
    ("terapia_nutricional_enteral", "terapia_nutricional_\nenteral"),
    ("x" * 45, "\n".join(["x" * 20, "x" * 20, "x" * 5])),
    ("a" * 19 + "_b", "a" * 19 + "_\nb"),
    ("_ctx", "_ctx"),
])
def test_wrap_form_breaks_only_the_long_form(form: str, expected: str) -> None:
    # Act
    wrapped = dendrogram.wrap_form(form)

    # Assert
    assert wrapped == expected
    assert wrapped.replace("\n", "") == form


def test_render_dendrogram_long_forms_do_not_touch_the_next_leaf(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-03 Expressões de 40 caracteres em folhas vizinhas ficam separadas."""
    # Arrange
    result = _three_splits()
    result.characteristic_terms = {
        c: [_term("acompanhamento_multiprofissional_ambulatorial")]
        for c in range(1, 5)}

    # Act
    dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    fig = figures[0]
    fig.canvas.draw()
    boxes = sorted((t.get_window_extent() for t in fig.axes[0].texts
                    if t.get_text().startswith("Classe")), key=lambda b: b.x0)
    assert len(boxes) == 4
    assert all(a.x1 < b.x0 for a, b in zip(boxes, boxes[1:]))


def test_render_dendrogram_writes_the_dollar_sign_as_text(
    tmp_path: Path, figures: list[Figure],
) -> None:
    """RN-03 Duas formas com cifrão na folha não viram fórmula."""
    # Arrange
    result = _three_splits()
    result.characteristic_terms = {
        c: [_term("r$_10"), _term("r$_20")] for c in range(1, 5)}

    # Act
    dendrogram.render_dendrogram(result, tmp_path / "d.png")

    # Assert
    leaves = [t for t in figures[0].axes[0].texts if t.get_text().startswith("Classe")]
    assert len(leaves) == 4
    assert not any(t.get_parse_math() for t in leaves)
