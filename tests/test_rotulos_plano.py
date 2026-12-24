"""Testes do ``labiialex_pipeline.rotulos_plano``."""

from __future__ import annotations

from itertools import combinations

from labiialex_pipeline.rotulos_plano import Caixa, achar_lugar

AREA = Caixa(0, 0, 400, 400)


def test_achar_lugar_alone_stays_next_to_the_point() -> None:
    # Act
    caixa = achar_lugar((200, 200), (60, 10), [], AREA)

    # Assert
    assert caixa == Caixa(205, 195, 265, 205)


def test_achar_lugar_for_the_same_point_never_overlaps() -> None:
    # Arrange
    ocupadas: list[Caixa] = []

    # Act: 20 rótulos no mesmo ponto
    for _ in range(20):
        caixa = achar_lugar((200, 200), (60, 10), ocupadas, AREA)
        assert caixa is not None
        ocupadas.append(caixa)

    # Assert
    assert not any(a.cobre(b) for a, b in combinations(ocupadas, 2))


def test_achar_lugar_near_the_border_stays_inside() -> None:
    # Act
    caixa = achar_lugar((395, 398), (60, 10), [], AREA)

    # Assert
    assert caixa is not None
    assert caixa.dentro_de(AREA)


def test_achar_lugar_without_room_returns_none() -> None:
    assert achar_lugar((200, 200), (60, 10), [AREA], AREA) is None
    assert achar_lugar((200, 200), (500, 10), [], AREA) is None
