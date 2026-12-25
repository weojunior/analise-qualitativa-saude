"""Testes de caracterização do diagnóstico da preparação (diagnostics.py).

As UCEs são montadas à mão. O teste de coerência confere que o diagnóstico
conta as mesmas UCEs e formas que o ``build_dtm`` retém.

O caso marcado com ``xfail`` estrito descreve o comportamento desejado para o
defeito achado em 16/10/2026. A correção remove a marca.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from labiialex_pipeline import figuras
from labiialex_pipeline.corpus import Uce, Uci
from labiialex_pipeline.diagnostics import (
    corpus_diagnostics,
    plot_uce_sizes,
    suggest_parameters,
)
from labiialex_pipeline.matrix import build_dtm

#: Mensagem quando nenhum limiar dispara.
ADEQUATE_NOTE = "Parâmetros parecem adequados para este corpus."


def _uce(uci_id: str, index: int, tokens: int, lemmas: list[str]) -> Uce:
    """UCE com ``tokens`` tokens e os lemas ativos dados."""
    return Uce(uci_id, index, "", ["t"] * tokens, list(lemmas))


@pytest.fixture
def sample() -> tuple[list[Uci], list[Uce]]:
    """Dois documentos, quatro UCEs, uma delas sem forma retida."""
    ucis = [Uci("a", {}, ""), Uci("b", {}, "")]
    uces = [
        _uce("a", 0, 10, ["dor", "dor", "febre"]),
        _uce("a", 1, 6, ["dor", "sono"]),
        _uce("a", 2, 2, ["raro"]),
        _uce("b", 0, 4, []),
    ]
    return ucis, uces


# ------------------------------------------------------- corpus_diagnostics


def test_corpus_diagnostics_reports_counts(sample: tuple[list[Uci], list[Uce]]) -> None:
    # Act
    diag = corpus_diagnostics(*sample, min_freq=2)

    # Assert
    assert diag == {
        "n_uci": 2,
        "n_uce": 4,
        "uce_tokens": {"min": 2, "mediana": 5.0, "media": 5.5, "max": 10},
        "tokens_totais": 22,
        "tokens_ativos": 6,
        "proporcao_ativos": 0.273,
        "vocabulario_ativo": 4,
        "hapax": 3,
        "hapax_pct": 75.0,
        "formas_retidas_min_freq": 1,
        "uces_nao_vazias": 2,
        "uces_retidas_pct": 50.0,
        "mediana_formas_retidas_por_uce": 1.0,
        "uci_com_uma_uce": 1,
        "top_formas": [("dor", 3), ("febre", 1), ("sono", 1), ("raro", 1)],
    }


def test_corpus_diagnostics_without_uces_reports_zeros() -> None:
    # Act
    diag = corpus_diagnostics([], [], min_freq=3)

    # Assert
    assert diag["uce_tokens"] == {"min": 0, "mediana": 0.0, "media": 0.0, "max": 0}
    assert (diag["n_uce"], diag["proporcao_ativos"], diag["uces_retidas_pct"]) == (
        0, 0.0, 0.0,
    )
    assert diag["mediana_formas_retidas_por_uce"] == 0.0


def test_corpus_diagnostics_median_counts_distinct_forms_of_retained_uces(
    sample: tuple[list[Uci], list[Uce]],
) -> None:
    # Act: com min_freq 1, a UCE de "b" continua sem forma e fica de fora
    diag = corpus_diagnostics(*sample, min_freq=1)

    # Assert: "dor" repetida conta uma vez, então as UCEs levam 2, 2 e 1
    assert diag["mediana_formas_retidas_por_uce"] == 2.0


def test_corpus_diagnostics_matches_build_dtm() -> None:
    # Arrange
    uces = [
        _uce("a", i, 5, lemmas)
        for i, lemmas in enumerate(
            [["dor", "febre"], ["dor"], ["raro"], ["febre", "dor"], [], ["sono"],
             ["febre"]]
        )
    ]

    # Act
    diag = corpus_diagnostics([Uci("a", {}, "")], uces, min_freq=2)
    dtm = build_dtm(uces, min_freq=2)

    # Assert
    assert diag["uces_nao_vazias"] == dtm.shape[0]
    assert diag["formas_retidas_min_freq"] == dtm.shape[1]
    assert diag["mediana_formas_retidas_por_uce"] == float(
        np.median(np.asarray(dtm.matrix.sum(axis=1)).ravel())
    )


def test_corpus_diagnostics_counts_document_without_uce() -> None:
    # Arrange: "b" ficou sem UCE (texto vazio ou só tabela no .docx)
    ucis = [Uci("a", {}, ""), Uci("b", {}, ""), Uci("c", {}, "")]
    uces = [_uce("a", 0, 5, ["dor"])] + [_uce("c", i, 5, ["dor"]) for i in range(3)]

    # Act
    diag = corpus_diagnostics(ucis, uces, min_freq=1)

    # Assert
    assert diag["uci_com_uma_uce"] == 2


# --------------------------------------------------------- suggest_parameters


def _diag(**overrides: object) -> dict:
    """Diagnóstico de um corpus adequado, com os campos trocados."""
    diag = {
        "n_uce": 300,
        "n_uci": 8,
        "uce_tokens": {"mediana": 40.0},
        "uces_retidas_pct": 95.0,
        "hapax_pct": 40.0,
        "formas_retidas_min_freq": 200,
        "uci_com_uma_uce": 0,
    }
    diag.update(overrides)
    return diag


def test_suggest_parameters_adequate_corpus() -> None:
    # Act / Assert
    assert suggest_parameters(_diag()) == [ADEQUATE_NOTE]


@pytest.mark.parametrize(
    ("overrides", "fragment"),
    [
        ({"n_uce": 29}, "Poucas UCEs (<30)"),
        ({"uce_tokens": {"mediana": 7.5}}, "mediana <8 tokens"),
        ({"uces_retidas_pct": 79.9}, "Só 79.9% das UCEs"),
        ({"hapax_pct": 60.1}, "60.1% do vocabulário é hapax"),
        ({"formas_retidas_min_freq": 19}, "Menos de 20 formas"),
        ({"uci_com_uma_uce": 5}, "Mais da metade dos documentos"),
    ],
    ids=["poucas-uces", "uce-curta", "uces-retidas", "hapax", "poucas-formas",
         "documentos-curtos"],
)
def test_suggest_parameters_flags_each_threshold(
    overrides: dict, fragment: str
) -> None:
    # Act
    notes = suggest_parameters(_diag(**overrides))

    # Assert: uma nota só, com o número em ponto decimal
    assert len(notes) == 1
    assert fragment in notes[0]


@pytest.mark.parametrize(
    "overrides",
    [
        {"n_uce": 30},
        {"uce_tokens": {"mediana": 8.0}},
        {"uces_retidas_pct": 80.0},
        {"hapax_pct": 60.0},
        {"formas_retidas_min_freq": 20},
        {"uci_com_uma_uce": 4},
    ],
)
def test_suggest_parameters_thresholds_are_strict(overrides: dict) -> None:
    # Act / Assert
    assert suggest_parameters(_diag(**overrides)) == [ADEQUATE_NOTE]


# ------------------------------------------------------------ plot_uce_sizes


def test_plot_uce_sizes_writes_png(
    tmp_path: Path, sample: tuple[list[Uci], list[Uce]]
) -> None:
    # Act
    plot_uce_sizes(sample[1], tmp_path / "uce_sizes.png")

    # Assert
    assert (tmp_path / "uce_sizes.png").read_bytes().startswith(b"\x89PNG")


@pytest.mark.parametrize("sizes", [[], [12], [10, 12, 12, 13], list(range(5, 400, 3))])
def test_plot_uce_sizes_names_the_median_and_counts_every_uce(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sizes: list[int],
) -> None:
    # Arrange
    kept: list = []
    close = figuras.plt.close
    monkeypatch.setattr(figuras.plt, "close", kept.append)

    # Act
    plot_uce_sizes([_uce("a", i, n, []) for i, n in enumerate(sizes)],
                   tmp_path / "u.png")

    # Assert
    ax = kept[0].axes[0]
    label, heights = ax.texts[0].get_text(), [b.get_height() for b in ax.patches]
    close(kept[0])
    assert label == "mediana = " + f"{np.median(sizes or [0]):g}".replace(".", ",")
    assert sum(heights) == max(len(sizes), 1)
    assert len(heights) <= 40
