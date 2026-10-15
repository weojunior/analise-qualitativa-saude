"""Testes do run_saturation.py: Rand ajustado da CHD entre passos."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("sklearn")

import run_saturation  # noqa: E402

#: Seis UCEs com a mesma partição nos dois passos.
SAME_PARTITION = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 1, "u5": 2}


def test_chd_ari_ignores_uces_in_class_zero() -> None:
    # Arrange: u6 sai da classificação no passo anterior e u7 no atual.
    previous = {**SAME_PARTITION, "u6": 0, "u7": 2}
    current = {**SAME_PARTITION, "u6": 1, "u7": 0}

    # Act
    ari = run_saturation._chd_ari(previous, current)

    # Assert
    assert ari == 1.0


def test_chd_ari_with_fewer_than_five_classified_uces_returns_nan() -> None:
    # Arrange: cinco UCEs em comum, mas só quatro classificadas nos dois passos.
    previous = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 0}
    current = {"u0": 1, "u1": 1, "u2": 2, "u3": 2, "u4": 1}

    # Act
    ari = run_saturation._chd_ari(previous, current)

    # Assert
    assert math.isnan(ari)
