"""Regra da UCE sem valor numa variável do corpus (RN-05 e RN-13).

Usada pela AFC e pelas especificidades (``run_afc_spec.py``) e pela saturação
(``run_saturation.py``), para que as duas etapas contem a mesma UCE como sem
valor. Conta como sem valor o NaN (documento sem a variável, ou texto que o
``read_csv`` do pandas lê como NA por padrão), o texto vazio e o texto só com
espaço. O valor que fica não é aparado.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def uces_com_valor(column: pd.Series) -> tuple[np.ndarray, list[str]]:
    """Separa as UCEs com valor numa variável das UCEs sem valor.

    Conta como sem valor o NaN (documento sem a variável), o texto vazio e o
    texto só com espaço. O valor que fica não é aparado.

    Args:
        column: valor da variável em cada UCE, na ordem das linhas da ``dtm``.

    Returns:
        A máscara das UCEs com valor e o valor de cada uma delas, como texto.
    """
    values = column.tolist()
    mask = np.array([not _sem_valor(v) for v in values], dtype=bool)
    labels = [str(v) for v, keep in zip(values, mask) if keep]
    return mask, labels


def _sem_valor(value: object) -> bool:
    """Diz se o valor de uma UCE conta como ausente."""
    if isinstance(value, str):
        return value.strip() == ""
    return bool(pd.isna(value))


def contar_uces_sem_valor(meta: pd.DataFrame, variables: list[str]) -> dict[str, int]:
    """Conta, por variável, as UCEs que ficam fora por não ter valor.

    Args:
        meta: uma coluna por variável, com as UCEs na ordem das linhas da ``dtm``.
        variables: variáveis a analisar.

    Returns:
        O número de UCEs sem valor de cada variável, zero incluído.
    """
    return {var: int((~uces_com_valor(meta[var])[0]).sum()) for var in variables}
