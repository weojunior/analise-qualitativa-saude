"""Lugar dos rótulos num plano fatorial, sem um cobrir o outro.

Só geometria, em pixels: quem desenha mede o texto e converte as coordenadas. O
lugar de cada rótulo é o primeiro livre numa lista fixa de posições em volta do
ponto, da mais próxima à mais distante. A mesma entrada dá sempre o mesmo lugar.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import NamedTuple

#: Distância entre o ponto e o rótulo mais próximo, em pixels.
FOLGA = 5.0
#: O rótulo mais longe que isto, em folgas, ganha uma linha até o ponto.
FATOR_DA_LINHA = 1.5
#: Linhas acima e abaixo do ponto em que um rótulo ainda é ligado a ele.
MAX_LINHAS = 9
#: Afastamentos laterais, em múltiplos da folga.
AFASTAMENTOS = (1.0, 5.0, 12.0, 22.0)
#: Peso do afastamento lateral na distância. O rótulo ao lado de outro fica com a
#: linha até o ponto por baixo do vizinho, então subir ou descer vem antes.
PESO_LATERAL = 3.0
#: Até quantas alturas do rótulo além do primeiro lugar livre ele se afasta para
#: não cruzar uma linha.
MAX_DESVIO = 3.0

Ponto = tuple[float, float]


class Caixa(NamedTuple):
    """Retângulo em pixels, com a origem embaixo à esquerda."""

    x0: float
    y0: float
    x1: float
    y1: float

    def cobre(self, outra: Caixa) -> bool:
        """Diz se as duas caixas têm área em comum."""
        return (self.x0 < outra.x1 and outra.x0 < self.x1
                and self.y0 < outra.y1 and outra.y0 < self.y1)

    def dentro_de(self, area: Caixa) -> bool:
        """Diz se a caixa inteira está na área."""
        return (self.x0 >= area.x0 and self.x1 <= area.x1
                and self.y0 >= area.y0 and self.y1 <= area.y1)

    def mais_perto_de(self, ponto: tuple[float, float]) -> tuple[float, float]:
        """Lugar da caixa mais perto do ponto, onde a linha de ligação termina."""
        return (min(max(ponto[0], self.x0), self.x1),
                min(max(ponto[1], self.y0), self.y1))

    def corta(self, a: Ponto, b: Ponto) -> bool:
        """Diz se o segmento de ``a`` a ``b`` passa por dentro da caixa."""
        entra, sai = 0.0, 1.0
        for inicio, fim, menor, maior in ((a[0], b[0], self.x0, self.x1),
                                          (a[1], b[1], self.y0, self.y1)):
            passo = fim - inicio
            if passo == 0:
                if not menor < inicio < maior:
                    return False
                continue
            perto, longe = sorted(((menor - inicio) / passo, (maior - inicio) / passo))
            entra, sai = max(entra, perto), min(sai, longe)
        return entra < sai


def achar_lugar(
    ponto: tuple[float, float], tamanho: tuple[float, float],
    ocupadas: Sequence[Caixa], area: Caixa, folga: float = FOLGA,
    evitar: Sequence[tuple[float, float]] = (), raio: float = 0.0,
    linhas: Sequence[tuple[Ponto, Ponto]] = (),
) -> Caixa | None:
    """Acha o lugar livre mais próximo do ponto para um rótulo.

    Vem antes o lugar cuja linha de ligação não passa perto de outro ponto,
    porque a palavra pareceria dele. Sem um assim, vale o primeiro livre. Entre
    esses, um vizinho próximo que não cruze linha nem rótulo passa na frente.

    Args:
        ponto: centro do ponto ou da estrela.
        tamanho: largura e altura do rótulo.
        ocupadas: caixas que o rótulo não pode cobrir.
        area: área do gráfico, de onde o rótulo não sai.
        folga: distância entre o ponto e o rótulo mais próximo.
        evitar: outros pontos do plano. Os que estão a menos de ``raio`` deste
            não contam, porque a linha sai de junto deles.
        raio: distância mínima entre a linha de ligação e um ponto de ``evitar``.
        linhas: segmentos do desenho que o rótulo evita cobrir, se der.

    Returns:
        A caixa do rótulo, ou None quando nenhuma posição perto do ponto está
        livre.
    """
    outros = [p for p in evitar if math.dist(p, ponto) >= raio]
    vizinhas = [o for o in ocupadas if o.mais_perto_de(ponto) != ponto]
    primeira = longe_dos_pontos = None
    for caixa in _candidatas(ponto, tamanho, folga):
        fim = caixa.mais_perto_de(ponto)
        if longe_dos_pontos and math.dist(fim, ponto) > limite:
            break
        if not caixa.dentro_de(area) or any(caixa.cobre(o) for o in ocupadas):
            continue
        ligada = tem_linha(ponto, caixa, folga)
        if not ligada or all(_distancia(p, ponto, fim) >= raio for p in outros):
            if not any(caixa.corta(a, b) for a, b in linhas) and not (
                    ligada and any(o.corta(ponto, fim) for o in vizinhas)):
                return caixa
            if longe_dos_pontos is None:
                longe_dos_pontos = caixa
                limite = math.dist(fim, ponto) + MAX_DESVIO * tamanho[1]
        primeira = primeira or caixa
    return longe_dos_pontos or primeira


def tem_linha(ponto: tuple[float, float], caixa: Caixa, folga: float) -> bool:
    """Diz se o rótulo está longe o bastante para ganhar a linha até o ponto."""
    return math.dist(caixa.mais_perto_de(ponto), ponto) > folga * FATOR_DA_LINHA


def _distancia(p: Ponto, a: Ponto, b: Ponto) -> float:
    """Distância do ponto ``p`` ao segmento de ``a`` a ``b``, de extremos distintos."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = min(max(t, 0.0), 1.0)
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _candidatas(
    ponto: tuple[float, float], tamanho: tuple[float, float], folga: float,
) -> Iterator[Caixa]:
    """Posições em volta do ponto, em colunas de cada lado, da mais próxima."""
    (x, y), (largura, altura) = ponto, tamanho
    posicoes = []
    for afastamento in AFASTAMENTOS:
        recuo = folga * afastamento
        for linha in range(-MAX_LINHAS, MAX_LINHAS + 1):
            distancia = PESO_LATERAL * recuo + abs(linha) * altura
            for lado in (0, 1):
                x0 = x + recuo if lado == 0 else x - recuo - largura
                posicoes.append((distancia, lado, abs(linha), linha, x0))
    for _, _, _, linha, x0 in sorted(posicoes):
        y0 = y - altura / 2 + linha * altura
        yield Caixa(x0, y0, x0 + largura, y0 + altura)
