"""Configuração do pytest: põe a raiz do repositório no caminho de importação.

O pacote labiialex_pipeline e os scripts run_*.py ficam na raiz do repositório.
Aqui também ficam as fixtures dos insumos sintéticos congelados em
``tests/fixtures/synth``, usados pelos testes da CHD, da AFC e das
especificidades.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

#: Insumos sintéticos congelados e saídas do R (origem no README da pasta).
SYNTH_DIR = Path(__file__).resolve().parent / "fixtures" / "synth"


def _read_csv(name: str, **kwargs: object) -> pd.DataFrame:
    """Lê um CSV da pasta de insumos sintéticos (separador ``;``, UTF-8)."""
    return pd.read_csv(SYNTH_DIR / name, sep=";", encoding="utf-8", **kwargs)


@pytest.fixture(scope="session")
def synth_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz UCE x forma do corpus sintético.

    Returns:
        A matriz binária (60 UCEs x 50 formas), as formas e os IDs das UCEs.
    """
    frame = _read_csv("dtm.csv", dtype=str)
    matrix = frame.iloc[:, 1:].to_numpy(dtype=int)
    return matrix, list(frame.columns[1:]), frame["uce_id"].tolist()


@pytest.fixture(scope="session")
def synth_meta() -> pd.DataFrame:
    """Metadados das UCEs do corpus sintético: entrevista (UCI) e tema."""
    return _read_csv("uce_meta.csv", dtype=str)


@pytest.fixture(scope="session")
def synth_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R para 2 a 6 classes, colunas ``k2`` a ``k6``."""
    return _read_csv("chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def synth_table() -> Callable[[str], tuple[np.ndarray, list[str], list[str]]]:
    """Leitor das tabelas de contingência entregues ao R.

    Returns:
        Função que recebe o nome do arquivo e devolve a tabela, as formas
        (linhas) e as partes (colunas).
    """

    def _read(name: str) -> tuple[np.ndarray, list[str], list[str]]:
        frame = _read_csv(name, index_col=0)
        return frame.to_numpy(dtype=float), list(frame.index), list(frame.columns)

    return _read


@pytest.fixture(scope="session")
def synth_r_output() -> Callable[[str], pd.DataFrame]:
    """Leitor das saídas do R (ca e textometry) gravadas na pasta."""
    return _read_csv
