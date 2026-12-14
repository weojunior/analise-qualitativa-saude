# Requisitos: RNF-01
"""Testes do layout.py: o ForceAtlas2 converge e não depende do último bit.

Com passo fixo, o laço antigo ficava num vai e vem sem fim nas árvores de
coocorrência (pesos de 12 a 37 no corpus sintético), e uma diferença de 1e-15
na posição inicial mudava o desenho inteiro. A rotação do desenho todo em torno
do centro é livre (as forças não mudam), e a normalização pela maior coordenada
transforma esse giro numa diferença de escala. Por isso a comparação entre
rodadas alinha giro, espelho e escala antes de medir.
"""

from __future__ import annotations

import numpy as np
import pytest

from labiialex_pipeline import layout, similitude

#: Diferença de posição tolerada entre rodadas, na escala do desenho ([-1, 1]).
SAME_DRAWING = 1e-6
#: Perturbação da posição inicial, da ordem do arredondamento do float64.
TINY = 1e-15


def _heavy_tree(n_nodes: int = 60) -> list[tuple[int, int, float]]:
    """Árvore aleatória com pesos de 1 a 29, como as coocorrências."""
    rng = np.random.RandomState(7)
    return [(i, int(rng.randint(0, i)), float(rng.randint(1, 30)))
            for i in range(1, n_nodes)]


def _synth_tree(dtm: np.ndarray) -> list[tuple[int, int, float]]:
    """Árvore máxima de coocorrência do corpus sintético (50 formas)."""
    cooc, frequency = similitude.cooccurrence_matrix(dtm)
    sim = similitude.association_matrix(cooc, frequency, dtm.shape[0])
    return similitude.maximum_spanning_tree(sim)


def _aligned_max_distance(a: np.ndarray, b: np.ndarray) -> float:
    """Maior distância de um nó entre rodadas, com giro, espelho e escala alinhados.

    Args:
        a: posições da primeira rodada (n x 2).
        b: posições da segunda rodada (n x 2).

    Returns:
        A maior distância depois da rotação ortogonal e da escala que melhor
        levam a em b (Procrustes).
    """
    a0 = a - a.mean(axis=0)
    b0 = b - b.mean(axis=0)
    u, s, vt = np.linalg.svd(a0.T @ b0)
    scale = s.sum() / np.sum(a0 ** 2)
    return float(np.sqrt(((scale * a0 @ (u @ vt) - b0) ** 2).sum(axis=1)).max())


class _PerturbedRandomState(np.random.RandomState):
    """RandomState que soma TINY à primeira coordenada sorteada."""

    def rand(self, *shape: int) -> np.ndarray:
        values = super().rand(*shape)
        values[0, 0] += TINY
        return values


def test_force_atlas2_converges_on_tree_with_heavy_edges() -> None:
    # Arrange
    edges = _heavy_tree()

    # Act
    result = layout.force_atlas2(60, edges)

    # Assert
    assert result.converged
    assert result.iterations < layout.MAX_ITERATIONS


def test_force_atlas2_keeps_drawing_after_tiny_change_of_start(
    synth_dtm: tuple[np.ndarray, list[str], list[str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    dtm, forms, _ = synth_dtm
    edges = _synth_tree(dtm)
    reference = layout.force_atlas2(len(forms), edges).positions
    monkeypatch.setattr(np.random, "RandomState", _PerturbedRandomState)

    # Act
    perturbed = layout.force_atlas2(len(forms), edges).positions

    # Assert
    assert _aligned_max_distance(reference, perturbed) < SAME_DRAWING


def test_force_atlas2_reports_not_converged_at_iteration_cap() -> None:
    # Act
    result = layout.force_atlas2(60, _heavy_tree(), max_iterations=10)

    # Assert
    assert result.iterations == 10
    assert not result.converged


def test_force_atlas2_fits_positions_in_unit_square() -> None:
    # Act
    positions = layout.force_atlas2(60, _heavy_tree()).positions

    # Assert
    assert positions.shape == (60, 2)
    assert np.abs(positions).max() == pytest.approx(1.0)


def test_force_atlas2_repeats_bytes_on_second_call() -> None:
    """RNF-01 Duas chamadas com a mesma entrada dão posições idênticas."""
    # Act
    first = layout.force_atlas2(60, _heavy_tree()).positions
    second = layout.force_atlas2(60, _heavy_tree()).positions

    # Assert
    assert first.tobytes() == second.tobytes()


def test_force_atlas2_converges_without_edges() -> None:
    # Act
    result = layout.force_atlas2(3, [])

    # Assert
    assert result.converged
    assert np.isfinite(result.positions).all()


@pytest.mark.parametrize("n_nodes", [1, 2], ids=["um-no", "dois-nos-sem-aresta"])
def test_force_atlas2_converges_with_one_or_two_nodes_and_no_edges(
    n_nodes: int,
) -> None:
    # Act
    result = layout.force_atlas2(n_nodes, [])

    # Assert
    assert result.positions.shape == (n_nodes, 2)
    assert np.isfinite(result.positions).all()
    assert result.converged
    assert np.abs(result.positions).max() <= 1.0 + 1e-12


@pytest.mark.xfail(
    strict=True, raises=ValueError,
    reason="D19: o grafo sem nós levanta ValueError do numpy (max de vazio)",
)
def test_force_atlas2_without_nodes_returns_empty_positions(
    recwarn: pytest.WarningsRecorder,
) -> None:
    # Act
    result = layout.force_atlas2(0, [])

    # Assert
    assert result.positions.shape == (0, 2)
    assert [w for w in recwarn if issubclass(w.category, RuntimeWarning)] == []
