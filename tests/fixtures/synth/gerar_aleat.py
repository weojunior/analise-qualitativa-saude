"""Gera a matriz aleatória ``aleat_dtm.csv`` dos testes da CHD (sem dado real).

A matriz é binária, UCE x forma, com temas plantados: cada tema tem formas
próprias, mais frequentes nas UCEs dele, e há formas comuns a todos. A semente
fixa reproduz o arquivo byte a byte.

Uso, a partir da raiz do repositório:
    python3 tests/fixtures/synth/gerar_aleat.py tests/fixtures/synth/aleat_dtm.csv
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

#: Semente que gerou o arquivo versionado.
SEED = 2037
#: Faixas sorteadas: número de temas, UCEs por tema e formas.
THEMES_RANGE = (2, 5)
UCES_PER_THEME_RANGE = (8, 22)
FORMS_RANGE = (25, 50)
#: Fração de formas comuns a todos os temas.
COMMON_SHARE_RANGE = (0.15, 0.4)
#: Probabilidade de presença: forma de outro tema, do próprio tema e comum.
P_OTHER_RANGE = (0.01, 0.06)
P_THEME_RANGE = (0.15, 0.4)
P_COMMON_RANGE = (0.05, 0.2)
#: Como o run_prepare, descarta forma e UCE com menos de duas ocorrências.
MIN_OCCURRENCES = 2


def generate(seed: int) -> pd.DataFrame:
    """Sorteia a matriz binária com temas plantados.

    Args:
        seed: semente do gerador do numpy.

    Returns:
        A matriz com uma linha por UCE (``u000``...) e uma coluna por forma
        (``f00``...).
    """
    rng = np.random.default_rng(seed)
    n_themes = int(rng.integers(*THEMES_RANGE))
    sizes = rng.integers(*UCES_PER_THEME_RANGE, size=n_themes).tolist()
    n_forms = int(rng.integers(*FORMS_RANGE))
    n_common = int(n_forms * rng.uniform(*COMMON_SHARE_RANGE))
    theme_of = rng.integers(0, n_themes, size=n_forms - n_common)
    p_other = rng.uniform(*P_OTHER_RANGE)
    p_theme = rng.uniform(*P_THEME_RANGE)
    p_common = rng.uniform(*P_COMMON_RANGE)
    rows = []
    for theme, size in enumerate(sizes):
        for _ in range(size):
            prob = np.empty(n_forms)
            prob[:n_common] = p_common
            prob[n_common:] = np.where(theme_of == theme, p_theme, p_other)
            rows.append((rng.random(n_forms) < prob).astype(int))
    matrix = np.array(rows)
    matrix = matrix[:, matrix.sum(axis=0) >= MIN_OCCURRENCES]
    matrix = matrix[matrix.sum(axis=1) >= MIN_OCCURRENCES]
    uce_ids = [f"u{i:03d}" for i in range(matrix.shape[0])]
    forms = [f"f{j:02d}" for j in range(matrix.shape[1])]
    return pd.DataFrame(matrix, index=pd.Index(uce_ids, name="uce_id"), columns=forms)


if __name__ == "__main__":
    generate(SEED).to_csv(Path(sys.argv[1]), sep=";")
