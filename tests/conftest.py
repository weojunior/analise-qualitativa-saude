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


def _read_dtm(name: str) -> tuple[np.ndarray, list[str], list[str]]:
    """Lê uma matriz UCE x forma (coluna ``uce_id`` e uma coluna por forma)."""
    frame = _read_csv(name, dtype=str)
    matrix = frame.iloc[:, 1:].to_numpy(dtype=int)
    return matrix, list(frame.columns[1:]), frame["uce_id"].tolist()


@pytest.fixture(scope="session")
def synth_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz UCE x forma do corpus sintético.

    Returns:
        A matriz binária (60 UCEs x 50 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("dtm.csv")


@pytest.fixture(scope="session")
def aleat_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz aleatória com temas plantados, gerada por ``gerar_aleat.py``.

    Returns:
        A matriz binária (59 UCEs x 47 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("aleat_dtm.csv")


@pytest.fixture(scope="session")
def aleat_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R da matriz aleatória para 2 a 6 classes.

    As classes vêm numeradas como no ``chd_reference.R``, com 0 para a UCE que
    ficou sem forma e saiu da classificação.
    """
    return _read_csv("aleat_chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def p35_dtm() -> tuple[np.ndarray, list[str], list[str]]:
    """Matriz pequena com empate exato de qui-quadrado no ``find.max``.

    Returns:
        A matriz binária (22 UCEs x 43 formas), as formas e os IDs das UCEs.
    """
    return _read_dtm("p35_dtm.csv")


@pytest.fixture(scope="session")
def p35_r_partitions() -> pd.DataFrame:
    """Partições do CHD.R da matriz p35 para 2 a 6 classes, numeradas como no
    ``chd_reference.R``."""
    return _read_csv("p35_chd_r_partitions.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def synth_r_selection() -> pd.DataFrame:
    """Seleção de classes do IRaMuTeQ no CHD.R sobre a matriz do corpus sintético.

    Saída do ``chd_reference.R`` com ``nbcl_p1`` 10 e ``mincl`` 6, classes
    numeradas por tamanho e 0 para a UCE que saiu da classificação.
    """
    return _read_csv("chd_r_selecao.csv", dtype={"uce_id": str})


@pytest.fixture(scope="session")
def aleat_r_selection() -> pd.DataFrame:
    """Seleção de classes do IRaMuTeQ no CHD.R sobre a matriz aleatória.

    Saída do ``chd_reference.R`` com ``nbcl_p1`` 10 e ``mincl`` 6, classes
    numeradas por tamanho e 0 para a UCE que saiu da classificação.
    """
    return _read_csv("aleat_chd_r_selecao.csv", dtype={"uce_id": str})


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
