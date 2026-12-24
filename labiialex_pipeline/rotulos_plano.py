"""Lugar dos rótulos num plano fatorial, sem um cobrir o outro.

Só geometria, em pixels: quem desenha mede o texto e converte as coordenadas. O
lugar de cada rótulo é o primeiro livre numa lista fixa de posições em volta do
ponto, da mais próxima à mais distante. A mesma entrada dá sempre o mesmo lugar.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from typing import NamedTuple

#: Distância entre o ponto e o rótulo mais próximo, em pixels.
FOLGA = 5.0
#: Linhas acima e abaixo do ponto em que um rótulo ainda é ligado a ele.
MAX_LINHAS = 9
#: Afastamentos laterais, em múltiplos da folga.
AFASTAMENTOS = (1.0, 5.0, 12.0, 22.0)
#: Peso do afastamento lateral na distância. O rótulo ao lado de outro fica com a
#: linha até o ponto por baixo do vizinho, então subir ou descer vem antes.
PESO_LATERAL = 3.0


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


def achar_lugar(
    ponto: tuple[float, float], tamanho: tuple[float, float],
    ocupadas: Sequence[Caixa], area: Caixa, folga: float = FOLGA,
) -> Caixa | None:
    """Acha o lugar livre mais próximo do ponto para um rótulo.

    Args:
        ponto: centro do ponto ou da estrela.
        tamanho: largura e altura do rótulo.
        ocupadas: caixas que o rótulo não pode cobrir.
        area: área do gráfico, de onde o rótulo não sai.
        folga: distância entre o ponto e o rótulo mais próximo.

    Returns:
        A caixa do rótulo, ou None quando nenhuma posição perto do ponto está
        livre.
    """
    for caixa in _candidatas(ponto, tamanho, folga):
        if caixa.dentro_de(area) and not any(caixa.cobre(o) for o in ocupadas):
            return caixa
    return None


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
