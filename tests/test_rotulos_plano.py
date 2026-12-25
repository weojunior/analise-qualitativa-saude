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


def test_achar_lugar_keeps_the_line_away_from_the_neighbour_point() -> None:
    """A linha que passa pelo ponto vizinho faria a palavra parecer dele."""
    # Arrange: os lados do ponto estão ocupados, e há um vizinho logo abaixo
    ponto, vizinho = (100.0, 100.0), (103.0, 82.0)
    area = Caixa(0, 0, 400, 400)
    lados = [Caixa(0, 91, 99, 109), Caixa(101, 91, 200, 109)]

    # Act
    livre = achar_lugar(ponto, (40, 10), lados, area)
    longe = achar_lugar(ponto, (40, 10), lados, area, evitar=[ponto, vizinho],
                        raio=12)

    # Assert
    assert livre is not None and longe is not None
    assert livre.y1 <= 100
    assert longe.y0 >= 100


def test_achar_lugar_accepts_a_line_near_a_point_when_nothing_else_is_free() -> None:
    """Sem lugar melhor, vale o primeiro livre, e a palavra não some."""
    # Arrange: um vizinho de cada lado, acima e abaixo
    ponto = (100.0, 100.0)
    vizinhos = [(100.0 + dx, 100.0 + dy) for dx in (-4, 4) for dy in (-18, 18)]
    area = Caixa(50, 60, 150, 140)
    lados = [Caixa(0, 91, 99, 109), Caixa(101, 91, 200, 109)]

    # Act
    caixa = achar_lugar(ponto, (40, 10), lados, area, evitar=vizinhos, raio=12)

    # Assert
    assert caixa == achar_lugar(ponto, (40, 10), lados, area)
    assert caixa is not None


def test_achar_lugar_changes_side_to_keep_off_a_line() -> None:
    """RF-06 A ligação que sai para a direita empurra o rótulo para a esquerda."""
    # Act
    caixa = achar_lugar((200, 200), (60, 10), [], AREA,
                        linhas=[((200, 200), (390, 200))])

    # Assert
    assert caixa == Caixa(135, 195, 195, 205)


def test_achar_lugar_crosses_the_line_when_the_way_out_is_far() -> None:
    """RF-06 O rótulo não vai para longe do ponto só para não cruzar uma linha."""
    # Arrange: linhas em toda volta do ponto
    linhas = [((0.0, float(y)), (400.0, float(y))) for y in range(100, 301, 5)]

    # Act
    caixa = achar_lugar((200, 200), (60, 10), [], AREA, linhas=linhas)

    # Assert
    assert caixa == Caixa(205, 195, 265, 205)


def test_achar_lugar_keeps_the_leader_off_another_label() -> None:
    """RF-06 A linha até o ponto não passa por baixo de outro rótulo."""
    # Arrange: os dois lados tomados, e um rótulo estreito acima, à direita
    ponto = (100.0, 100.0)
    ocupadas = [Caixa(105, 95, 200, 105), Caixa(20, 95, 95, 105),
                Caixa(101, 106, 112, 112)]

    # Act
    caixa = achar_lugar(ponto, (40, 10), ocupadas, AREA)

    # Assert
    assert caixa is not None
    fim = caixa.mais_perto_de(ponto)
    assert not any(o.corta(ponto, fim) for o in ocupadas)
