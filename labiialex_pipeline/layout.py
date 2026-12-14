"""Layout ForceAtlas2 (o algoritmo de disposição de grafos do Gephi).

Implementação compacta para grafos pequenos/médios (sem Barnes-Hut): repulsão
entre todos os pares, atração ao longo das arestas e gravidade ao centro.

A gravidade tem a forma da gravidade forte do ForceAtlas2: a força sobre cada
nó é proporcional à distância dele ao centro (``gravity * massa * posição``, com
massa = grau + 1, como no Gephi), e não constante como na gravidade comum. Ela
puxa mais os nós distantes.

O passo de cada nó segue a velocidade adaptativa do ForceAtlas2 original
(Jacomy M, Venturini T, Heymann S, Bastian M. PLoS ONE. 2014;9(6):e98679,
doi:10.1371/journal.pone.0098679), na forma do goAlgo() do ForceAtlas2.java
do Gephi: a velocidade global cai quando os nós oscilam e cada nó anda menos
quanto mais oscila. O laço para quando o maior deslocamento fica abaixo de
CONVERGENCE_TOLERANCE. Com o passo fixo de antes, o desenho nunca parava e
mudava inteiro com uma diferença de 1e-15 na posição inicial.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

#: Teto de iterações; com até 100 formas a convergência veio antes de 21 000.
MAX_ITERATIONS = 50_000
#: Maior deslocamento de um nó numa iteração, como fração da maior coordenada,
#: abaixo do qual o layout está parado (1e-6 numa tela de 500 unidades).
CONVERGENCE_TOLERANCE = 2e-9
#: Constantes do goAlgo() do Gephi.
JITTER_TOLERANCE = 1.0
INITIAL_SPEED = 1.0
INITIAL_SPEED_EFFICIENCY = 1.0
MIN_SPEED_EFFICIENCY = 0.05
MAX_JITTER = 10.0
JITTER_PER_SQRT_NODE = 0.05
ERRATIC_SWING_RATIO = 2.0
SPEED_CEILING = 1000.0
MAX_RISE = 0.5
#: Evita divisão por zero na distância e no tamanho do desenho.
EPSILON = 1e-9


@dataclass(frozen=True)
class LayoutResult:
    """Posições do ForceAtlas2 e o registro da convergência."""

    positions: np.ndarray    # n_nodes x 2, maior coordenada absoluta = 1
    iterations: int          # iterações feitas
    converged: bool          # False quando parou no teto de iterações


def force_atlas2(
    n_nodes: int,
    edges: list[tuple[int, int, float]],
    max_iterations: int = MAX_ITERATIONS,
    gravity: float = 1.0,
    scaling: float = 2.0,
    seed: int = 42,
) -> LayoutResult:
    """Calcula posições 2D por ForceAtlas2 até o desenho parar.

    Args:
        n_nodes: número de nós.
        edges: arestas (i, j, peso).
        max_iterations: teto de iterações.
        gravity: coeficiente da gravidade forte ao centro (força proporcional
            à distância do nó ao centro).
        scaling: coeficiente da repulsão.
        seed: semente das posições iniciais.

    Returns:
        As posições normalizadas, as iterações feitas e se o layout convergiu.
        Sem nós, posições vazias (forma ``(0, 2)``), nenhuma iteração e o
        layout dado como convergido, porque não há o que mover.
    """
    if n_nodes == 0:
        return LayoutResult(positions=np.zeros((0, 2)), iterations=0,
                            converged=True)
    rng = np.random.RandomState(seed)
    pos = rng.rand(n_nodes, 2) * 2.0 - 1.0
    degree = np.ones(n_nodes)                  # massa do Gephi: grau + 1
    for i, j, _ in edges:
        degree[i] += 1
        degree[j] += 1
    sources = np.array([i for i, _, _ in edges], dtype=int)
    targets = np.array([j for _, j, _ in edges], dtype=int)
    weights = np.array([w for _, _, w in edges], dtype=float)

    old_forces = np.zeros_like(pos)
    speed, efficiency = INITIAL_SPEED, INITIAL_SPEED_EFFICIENCY
    converged = False
    iterations = 0
    while iterations < max_iterations:
        forces = _forces(pos, degree, sources, targets, weights, gravity, scaling)
        swinging = np.sqrt(np.sum((old_forces - forces) ** 2, axis=1))
        traction = 0.5 * np.sqrt(np.sum((old_forces + forces) ** 2, axis=1))
        speed, efficiency = _adjust_speed(
            speed, efficiency, float(np.sum(degree * swinging)),
            float(np.sum(degree * traction)), n_nodes)
        factor = speed / (1.0 + np.sqrt(speed * degree * swinging))
        move = forces * factor[:, None]
        pos += move
        old_forces = forces
        iterations += 1
        largest_move = np.sqrt(np.sum(move ** 2, axis=1)).max(initial=0.0)
        if largest_move < CONVERGENCE_TOLERANCE * (np.abs(pos).max() + EPSILON):
            converged = True
            break

    # normaliza para caber em [-1, 1]
    span = np.abs(pos).max() + EPSILON
    return LayoutResult(positions=pos / span, iterations=iterations,
                        converged=converged)


def _forces(
    pos: np.ndarray,
    degree: np.ndarray,
    sources: np.ndarray,
    targets: np.ndarray,
    weights: np.ndarray,
    gravity: float,
    scaling: float,
) -> np.ndarray:
    """Soma das forças em cada nó (n_nodes x 2)."""
    # repulsão (todos os pares): proporcional a (deg_i+1)(deg_j+1)/dist
    delta = pos[:, None, :] - pos[None, :, :]
    dist2 = np.sum(delta ** 2, axis=2) + EPSILON
    np.fill_diagonal(dist2, np.inf)
    coeff = scaling * np.outer(degree, degree)
    forces = ((coeff / dist2)[:, :, None] * delta).sum(axis=1)

    # atração ao longo das arestas (linear, ponderada)
    pull = weights[:, None] * (pos[sources] - pos[targets])
    np.add.at(forces, sources, -pull)
    np.add.at(forces, targets, pull)

    # gravidade ao centro
    forces -= gravity * degree[:, None] * pos
    return forces


def _adjust_speed(
    speed: float,
    efficiency: float,
    total_swinging: float,
    total_traction: float,
    n_nodes: int,
) -> tuple[float, float]:
    """Ajusta a velocidade global como no goAlgo() do Gephi.

    Args:
        speed: velocidade global da iteração anterior.
        efficiency: eficiência da velocidade da iteração anterior.
        total_swinging: oscilação somada dos nós, pesada pela massa.
        total_traction: tração efetiva somada dos nós, pesada pela massa.
        n_nodes: número de nós.

    Returns:
        A nova velocidade global e a nova eficiência.
    """
    estimated_jitter = JITTER_PER_SQRT_NODE * np.sqrt(n_nodes)
    jitter = JITTER_TOLERANCE * max(
        np.sqrt(estimated_jitter),
        min(MAX_JITTER, estimated_jitter * total_traction / n_nodes ** 2))
    if total_traction > 0 and total_swinging / total_traction > ERRATIC_SWING_RATIO:
        if efficiency > MIN_SPEED_EFFICIENCY:
            efficiency *= 0.5
        jitter = max(jitter, JITTER_TOLERANCE)
    target = (jitter * efficiency * total_traction / total_swinging
              if total_swinging > 0 else np.inf)
    if total_swinging > jitter * total_traction:
        if efficiency > MIN_SPEED_EFFICIENCY:
            efficiency *= 0.7
    elif speed < SPEED_CEILING:
        efficiency *= 1.3
    # a velocidade sobe no máximo MAX_RISE por iteração
    return speed + min(target - speed, MAX_RISE * speed), efficiency
