"""Figuras das análises de palavras do ``run_extras.py``.

São a árvore de palavras, as palavras típicas, as associações, os conceitos, as
sequências, os pares do PPMI e as expressões do YAKE. A escolha do que entra em
cada figura é função pura, separada do desenho, e o corte vai na nota da figura.

Cada ``figura_*`` apaga a figura anterior, desenha com os dados que vão para a
tabela da análise e devolve None. Quando não há o que desenhar, devolve o motivo,
sem palavra do corpus, para o ``>>> AVISO``.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.path import Path as Curva

from labiialex_pipeline import figuras
from labiialex_pipeline.figuras import Barra, No, encurtar, escrever_numero
from labiialex_pipeline.interpretacao.base import (
    CORTE_DO_P, CORTE_DO_P_POR_EXTENSO, juntar_ate)
from labiialex_pipeline.layout import force_atlas2

if TYPE_CHECKING:
    from matplotlib.axes import Axes

    from labiialex_pipeline.associacoes import Associacao
    from labiialex_pipeline.conceitos import RedeDeConceitos
    from labiialex_pipeline.extras import WordTreeNode
    from labiialex_pipeline.keyness import ResultadoDoKeyness
    from labiialex_pipeline.ppmi import ParDoPpmi

#: Contagem a partir da qual o ramo entra na figura da árvore.
CORTE_DOS_RAMOS = 2
#: Linhas de texto que cabem na altura da página, em cada lado da árvore.
LINHAS_DA_ARVORE = 46
#: Letras de cada palavra da árvore: o usual, o que mantém a segunda palavra de cada
#: ramo e o mínimo, se a largura faltar.
MAX_PALAVRA = 24
PALAVRA_CURTA = 16
MIN_PALAVRA = 10
#: Altura da linha da árvore, em pontos: a folgada e a menor que se lê.
ALTURAS_DA_LINHA = (17.0, 11.8)
#: Vão entre a palavra e o ramo seguinte, em pontos.
VAOS = (11.0, 78.0)
#: O primeiro vão é maior, porque os ramos se abrem mais ao sair do centro.
VAO_DO_CENTRO = 1.8
FOLGA_DO_TEXTO = 3.0
#: O que sobra de branco na largura da página, somados os dois lados.
MARGEM_DA_ARVORE = 14.0
#: Espessura da soma de todos os ramos de um lado, em pontos.
ESPESSURA_DA_RAIZ = 26.0
ESPESSURA_MINIMA = 0.8
#: Teto da espessura de uma ocorrência, para a contagem baixa não virar faixa.
ESPESSURA_DA_OCORRENCIA = 3.0
CORPOS_DO_RAMO = (7.0, 10.0)
CORPO_DA_RAIZ = 13.0
#: Quanto da cor do lado entra no ramo, para o texto ficar mais forte que ele.
FORCA_DO_RAMO = 0.5
#: Faixa do nome de cada lado, acima da árvore, em pontos.
FAIXA_DO_CABECALHO = 20.0
#: Altura da nota do rodapé, por linha, em pontos.
LINHA_DA_NOTA = 9.5

#: Lado da árvore -> sentido do desenho, cor e nome no cabeçalho.
LADOS = {"esquerda": (-1, figuras.COR_ABAIXO, "antes de"),
         "direita": (1, figuras.COR_ACIMA, "depois de")}

BARRAS_POR_SENTIDO = 15
#: Corte das barras de dois sentidos, o mesmo da interpretação.
SO_COM_P = f"p de até {CORTE_DO_P_POR_EXTENSO}"
SEQUENCIAS = 20
MINIMO_DA_SEQUENCIA = 2
CONCEITOS_NAS_BARRAS = 40
CONCEITOS_NA_REDE = 30
#: Até quantos pares o número de janelas é escrito na ligação.
PARES_COM_NUMERO = 15
PARES_DA_REDE = 60
PALAVRAS_DA_REDE = 45
SEMENTE = 42
#: Raio do nó e corpo do nome na rede com número, em pontos.
RAIO_DO_CONCEITO = 5.0
CORPO_DO_CONCEITO = 8.5
RAIO_DO_NUMERO = 7.0
#: Altura da rede, em polegadas: com poucos nós e com muitos.
ALTURAS_DA_REDE = (3.6, 6.6)
#: Menor escore do YAKE escrito com quatro casas.
ESCORE_COM_CASAS = 0.0001
#: Piso do escore, para o logaritmo existir.
ESCORE_MINIMO = 1e-12
SOBRESCRITOS = str.maketrans("-0123456789", "\u207b\u2070\u00b9\u00b2\u00b3\u2074"
                             "\u2075\u2076\u2077\u2078\u2079")
#: O que o valor quer dizer no keyness, com o nome da medida na frente.
SENTIDO_DO_SINAL = "quanto a frequência da palavra se afasta da esperada ao acaso"
NOME_DA_MEDIDA = {"lr": "G\u00b2", "chi2": "qui-quadrado"}


# árvore de palavras -------------------------------------------------------------------

@dataclass(frozen=True)
class Ramo:
    """Um ramo da figura.

    Attributes:
        palavras: palavras do ramo, da mais perto da busca para a mais longe. São
            mais de uma quando a seguinte tem a mesma contagem e não há outra.
        contagem: ocorrências do ramo.
        filhos: ramos seguintes que entram na figura.
        resto: quantos ramos seguintes ficam abaixo do corte.
    """

    palavras: tuple[str, ...]
    contagem: int
    filhos: tuple[Ramo, ...] = ()
    resto: int = 0

    @property
    def linhas(self) -> int:
        """Linhas de texto que o ramo ocupa na figura."""
        return max(1, sum(f.linhas for f in self.filhos) + bool(self.resto))


class Poda(NamedTuple):
    """Um lado da árvore pronto para o desenho."""

    raiz: Ramo
    #: ramos na figura e ramos que chegam ao corte
    na_figura: int
    no_corte: int
    #: palavras a partir da busca a que a figura vai
    profundidade: int


def podar(
    raiz: WordTreeNode, corte: int, profundidade: int,
    linhas: int = LINHAS_DA_ARVORE,
) -> Poda:
    """Escolhe os ramos de um lado da árvore que entram na figura.

    Args:
        raiz: árvore completa do lado.
        corte: contagem a partir da qual o ramo entra.
        profundidade: palavras a partir da busca.
        linhas: máximo de linhas de texto. Acima dele ficam os ramos de maior
            contagem e, no empate, os mais perto da busca.

    Returns:
        O lado podado. O ramo só entra junto com o anterior a ele.
    """
    candidatos: list[tuple[int, int, int]] = []

    def percorrer(no: WordTreeNode, nivel: int) -> None:
        for filho in no.children.values():
            if filho.count >= corte and nivel <= profundidade:
                candidatos.append((-filho.count, nivel, id(filho)))
                percorrer(filho, nivel + 1)

    percorrer(raiz, 1)
    # a ordenação é estável: no empate vale a ordem do corpus, nunca o id
    ordem = [chave for *_, chave in sorted(candidatos, key=lambda c: c[:2])]

    def montar(quantos: int) -> Ramo:
        return _montar_ramo(raiz, corte, set(ordem[:quantos]), na_raiz=True)

    cabem = bisect_right(range(len(ordem) + 1), linhas,
                         key=lambda quantos: montar(quantos).linhas) - 1
    cabem = max(cabem, 0)
    return Poda(montar(cabem), cabem, len(ordem), profundidade)


def _montar_ramo(
    no: WordTreeNode, corte: int, escolhidos: set[int], na_raiz: bool = False,
) -> Ramo:
    """Monta o ramo com os escolhidos, e junta a palavra que sempre vem depois."""
    seguintes = sorted(no.children.values(), key=lambda filho: -filho.count)
    filhos = tuple(_montar_ramo(filho, corte, escolhidos)
                   for filho in seguintes if id(filho) in escolhidos)
    if not na_raiz and len(filhos) == 1 and filhos[0].contagem == no.count:
        return replace(filhos[0], palavras=(no.word, *filhos[0].palavras))
    # sem ramo seguinte na figura, a contagem do próprio ramo já diz tudo
    resto = sum(filho.count < corte for filho in seguintes)
    return Ramo((no.word,), no.count, filhos, resto if filhos or na_raiz else 0)


def escrever_resto(quantos: int, corte: int) -> str:
    """Resumo dos ramos abaixo do corte, como "+ 6 caminhos vistos 1 vez"."""
    vistos = "caminho visto" if quantos == 1 else "caminhos vistos"
    vezes = "1 vez" if corte == 2 else f"menos de {corte} vezes"
    return f"+ {quantos} {vistos} {vezes}"


def figura_da_arvore(
    caminho: Path, arvores: Mapping[str, WordTreeNode], corte: int,
    profundidade: int,
) -> str | None:
    """Desenha a árvore de palavras, com a busca no centro.

    Args:
        caminho: arquivo PNG.
        arvores: árvore completa de cada lado, ``esquerda`` e ``direita``. Um
            lado só também vale.
        corte: contagem a partir da qual o ramo entra.
        profundidade: palavras a partir da busca, como na árvore completa.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    podas = {lado: podar(raiz, corte, profundidade)
             for lado, raiz in arvores.items()}
    if not any(poda.raiz.filhos for poda in podas.values()):
        return ("a árvore não tem figura: nenhum ramo tem "
                f"{_contar(corte, 'ocorrência', 'ocorrências')} ou mais.")
    with figuras.estilo():
        _desenhar_arvore(caminho, arvores, podas, corte, profundidade)
    return None


def _desenhar_arvore(
    caminho: Path, arvores: Mapping[str, WordTreeNode], podas: dict[str, Poda],
    corte: int, profundidade: int,
) -> None:
    """Acerta a árvore à largura da página, desenha e grava."""
    busca = next(iter(arvores.values()))
    # folha provisória, só para medir o texto
    fig, ax = figuras.nova(figuras.LARGURA_DA_PAGINA, 1.0)
    caneta = _Caneta(ax, busca, corte)
    largura = figuras.LARGURA_MEDIA if len(podas) == 1 else figuras.LARGURA_DA_PAGINA
    while (vao := caneta.achar_vao(podas, largura)) is None:
        if largura < figuras.LARGURA_DA_PAGINA:
            largura = figuras.LARGURA_DA_PAGINA
            continue
        # a segunda palavra vale mais que o fim da palavra comprida
        piso = 2 if caneta.maximo > PALAVRA_CURTA else 1
        fundos = [lado for lado, poda in podas.items() if poda.profundidade > piso]
        if fundos:
            lado = max(fundos, key=lambda nome: caneta.alcancar(
                podas[nome], nome, VAOS[0]))
            podas[lado] = podar(arvores[lado], corte, podas[lado].profundidade - 1)
        else:
            caneta.maximo -= 1
    figuras.plt.close(fig)

    linhas = max(poda.raiz.linhas for poda in podas.values())
    folgada, justa = ALTURAS_DA_LINHA
    altura_da_linha = folgada - (folgada - justa) * min(1, linhas / LINHAS_DA_ARVORE)
    nota = _nota_da_arvore(podas, corte, profundidade)
    da_nota = LINHA_DA_NOTA * math.ceil(
        len(nota) / (largura * 72 / (figuras.CORPO_MENOR * 0.5))) + 12
    altura = max(linhas, 2) * altura_da_linha + FAIXA_DO_CABECALHO
    fig, ax = figuras.nova(largura, (altura + da_nota) / 72)
    ax.axis("off")
    figuras.anotar(fig, nota)
    figuras.parar_arranjo(fig)
    caixa = ax.get_window_extent()
    pontos = 72 / fig.dpi
    ax.set_xlim(0, caixa.width * pontos)
    ax.set_ylim(0, caixa.height * pontos)

    caneta = _Caneta(ax, busca, corte, caneta.maximo)
    meio = caneta.medir_centro() / 2
    alcances = {lado: caneta.alcancar(poda, lado, vao) for lado, poda in podas.items()}
    usado = sum(alcances.values()) + 2 * meio
    x = (caixa.width * pontos - usado) / 2 + alcances.get("esquerda", 0) + meio
    topo = caixa.height * pontos - FAIXA_DO_CABECALHO
    altura_da_linha = min(altura_da_linha, topo / max(linhas, 2))
    y = topo - max(linhas, 2) * altura_da_linha / 2
    ax.text(x, y, caneta.centro, ha="center", va="center_baseline",
            fontsize=CORPO_DA_RAIZ, fontweight="bold")
    unidade = caneta.achar_unidade(podas.values(), altura_da_linha)
    for lado, poda in podas.items():
        sentido, tinta, nome = LADOS[lado]
        ax.text(x + sentido * meio, topo + FAIXA_DO_CABECALHO / 2,
                f'{nome} "{encurtar(busca.word, caneta.maximo)}"', va="center",
                ha="left" if sentido > 0 else "right", fontsize=figuras.CORPO,
                color=figuras.TINTA_SECUNDARIA)
        caneta.desenhar(poda.raiz, x + sentido * meio, y, sentido, vao,
                        altura_da_linha, unidade, _clarear(tinta), VAO_DO_CENTRO)
    figuras.salvar(fig, caminho)


class _Caneta:
    """Mede e desenha os ramos, em pontos tipográficos."""

    def __init__(
        self, ax: Axes, busca: WordTreeNode, corte: int, maximo: int = MAX_PALAVRA,
    ) -> None:
        self.ax, self.busca, self.corte = ax, busca, corte
        self.total = max(busca.count, 1)
        #: letras de cada palavra
        self.maximo = maximo
        self.medidas: dict[tuple[str, float, bool], float] = {}

    @property
    def centro(self) -> str:
        """Texto da busca, com a contagem."""
        return f"{encurtar(self.busca.word, self.maximo)} ({self.busca.count})"

    def medir_centro(self) -> float:
        """Largura do texto da busca."""
        return self.medir(self.centro, CORPO_DA_RAIZ, negrito=True)

    def alcancar(self, poda: Poda, lado: str, vao: float) -> float:
        """Largura de um lado da árvore, com o vão dado."""
        return self.alcance(poda.raiz, vao, LADOS[lado][0], VAO_DO_CENTRO)

    def medir(self, texto: str, corpo: float, negrito: bool = False) -> float:
        """Largura do texto."""
        chave = (texto, corpo, negrito)
        if chave not in self.medidas:
            artista = self.ax.text(0, 0, texto, fontsize=corpo,
                                   fontweight="bold" if negrito else "normal")
            self.medidas[chave] = (
                artista.get_window_extent().width * 72 / self.ax.figure.dpi)
            artista.remove()
        return self.medidas[chave]

    def corpo(self, contagem: int) -> float:
        """Tamanho da letra do ramo, pela contagem."""
        menor, maior = CORPOS_DO_RAMO
        return menor + (maior - menor) * math.sqrt(contagem / self.total)

    def escrever(self, ramo: Ramo, sentido: int) -> str:
        """Texto do ramo, na ordem de leitura da fala."""
        palavras = [encurtar(p, self.maximo) for p in ramo.palavras[::sentido]]
        return f"{' '.join(palavras)} ({ramo.contagem})"

    def alcance(
        self, ramo: Ramo, vao: float, sentido: int, no_centro: float = 1.0,
    ) -> float:
        """Largura do que vem depois do ramo, com o vão dado."""
        largo, vao = vao, vao * no_centro
        larguras = [vao + self.medir(self.escrever(f, sentido), self.corpo(f.contagem))
                    + 2 * FOLGA_DO_TEXTO + self.alcance(f, largo, sentido)
                    for f in ramo.filhos]
        if ramo.resto:
            larguras.append(vao + FOLGA_DO_TEXTO + self.medir(
                escrever_resto(ramo.resto, self.corte), figuras.CORPO_MENOR))
        return max(larguras, default=0.0)

    def achar_vao(self, podas: Mapping[str, Poda], largura: float) -> float | None:
        """Maior vão entre ramos que cabe na largura da figura, em polegadas.

        Returns:
            O vão, em pontos, ou None se nem o menor cabe.
        """
        livre = largura * 72 - MARGEM_DA_ARVORE - self.medir_centro()
        vaos = np.arange(VAOS[0], VAOS[1] + 1)
        cabem = bisect_right(vaos, livre, key=lambda vao: sum(
            self.alcancar(poda, lado, vao) for lado, poda in podas.items()))
        if not cabem and self.maximo > MIN_PALAVRA:
            return None
        return float(vaos[max(cabem, 1) - 1])

    def achar_unidade(self, podas: Any, altura_da_linha: float) -> float:
        """Espessura de uma ocorrência, sem o ramo passar da faixa dele."""
        unidade = min(ESPESSURA_DA_RAIZ / self.total, ESPESSURA_DA_OCORRENCIA)

        def percorrer(ramo: Ramo) -> None:
            nonlocal unidade
            for filho in ramo.filhos:
                unidade = min(unidade, 0.7 * altura_da_linha * filho.linhas
                              / filho.contagem)
                percorrer(filho)

        for poda in podas:
            percorrer(poda.raiz)
        return unidade

    def desenhar(
        self, ramo: Ramo, x: float, y: float, sentido: int, vao: float,
        altura_da_linha: float, unidade: float, tinta: Any,
        no_centro: float = 1.0,
    ) -> None:
        """Desenha o que vem depois do ramo, a partir da borda dele."""
        topo = y + ramo.linhas * altura_da_linha / 2
        saida = y + unidade * sum(f.contagem for f in ramo.filhos) / 2
        lado = "left" if sentido > 0 else "right"
        x += sentido * FOLGA_DO_TEXTO
        fim = x + sentido * vao * no_centro
        no_texto = fim + sentido * FOLGA_DO_TEXTO
        for filho in ramo.filhos:
            faixa = filho.linhas * altura_da_linha
            centro, grossura = topo - faixa / 2, unidade * filho.contagem
            self.curva(x, saida - grossura / 2, fim, centro,
                       max(grossura, ESPESSURA_MINIMA), tinta)
            texto, corpo = self.escrever(filho, sentido), self.corpo(filho.contagem)
            self.ax.text(no_texto, centro, texto, ha=lado, va="center_baseline",
                         fontsize=corpo)
            self.desenhar(filho, no_texto + sentido * self.medir(texto, corpo),
                          centro, sentido, vao, altura_da_linha, unidade, tinta)
            topo -= faixa
            saida -= grossura
        if ramo.resto:
            centro = topo - altura_da_linha / 2
            self.curva(x, saida, fim, centro, ESPESSURA_MINIMA, figuras.LINHA)
            self.ax.text(no_texto, centro, escrever_resto(ramo.resto, self.corte),
                         ha=lado, va="center_baseline", fontstyle="italic",
                         fontsize=figuras.CORPO_MENOR,
                         color=figuras.TINTA_SECUNDARIA)

    def curva(
        self, x0: float, y0: float, x1: float, y1: float, grossura: float,
        tinta: Any,
    ) -> None:
        """Liga dois pontos com uma curva que sai e chega na horizontal.

        O traço grosso numa curva fechada passa das pontas dela e viraria farpa.
        O recorte no vão deixa as duas pontas retas.
        """
        meio = (x0 + x1) / 2
        traco = self.ax.add_patch(PathPatch(
            Curva([(x0, y0), (meio, y0), (meio, y1), (x1, y1)],
                  [Curva.MOVETO, Curva.CURVE4, Curva.CURVE4, Curva.CURVE4]),
            fc="none", ec=tinta, lw=grossura, capstyle="butt", zorder=0))
        baixo, alto = sorted((y0, y1))
        traco.set_clip_path(Rectangle(
            (min(x0, x1), baixo - grossura), abs(x1 - x0), alto - baixo + 2 * grossura,
            transform=self.ax.transData))


def _clarear(tinta: str) -> tuple[float, ...]:
    """Mistura a cor com o branco."""
    return tuple(1 - FORCA_DO_RAMO * (1 - canal) for canal in to_rgb(tinta))


def _nota_da_arvore(podas: Mapping[str, Poda], corte: int, pedida: int) -> str:
    """Corte, profundidade e o que ficou fora por espaço."""
    frases = [f"Ramos com {_contar(corte, 'ocorrência', 'ocorrências')} ou mais, "
              f"{_escrever_profundidade(podas)}. A espessura segue a contagem, "
              "entre parênteses."]
    if any(len(r.palavras) > 1 for p in podas.values() for r in _listar(p.raiz)):
        frases.append("Palavras escritas juntas têm a mesma contagem.")
    if any(poda.profundidade < pedida for poda in podas.values()):
        frases.append("As palavras mais longe não couberam na página.")
    fora = sum(poda.no_corte - poda.na_figura for poda in podas.values())
    if fora:
        frases.append("Por espaço, a figura traz os ramos mais frequentes e deixa "
                      f"{_contar(fora, 'outro', 'outros')} fora.")
    return " ".join(frases)


def _escrever_profundidade(podas: Mapping[str, Poda]) -> str:
    """Até que palavra a figura vai, de cada lado."""
    niveis = {lado: poda.profundidade for lado, poda in podas.items()}
    if len(set(niveis.values())) > 1:
        return (f"até a {niveis['esquerda']}ª palavra antes e a "
                f"{niveis['direita']}ª depois")
    nivel = next(iter(niveis.values()))
    return f"até a {nivel}ª palavra" + (" de cada lado" if len(niveis) > 1 else "")


def _listar(ramo: Ramo) -> list[Ramo]:
    return [r for filho in ramo.filhos for r in (filho, *_listar(filho))]


def _contar(quantos: int, singular: str, plural: str) -> str:
    return f"{quantos} {singular if quantos == 1 else plural}"


# barras -------------------------------------------------------------------------------

def barras_do_keyness(
    resultado: ResultadoDoKeyness, maximo: int = BARRAS_POR_SENTIDO,
) -> tuple[list[Barra], list[Barra]]:
    """Palavras mais típicas do alvo e do resto.

    Args:
        resultado: saída do keyness.
        maximo: palavras de cada lado.

    Returns:
        As barras do alvo, da maior para a menor, e as do resto, da mais longe
        do zero para a mais perto.
    """
    def montar(formas: Sequence[Any]) -> list[Barra]:
        return [Barra(f.forma, f.estatistica, f"{escrever_numero(f.estatistica)} "
                      f"({f.n_alvo} / {f.n_referencia})") for f in formas[:maximo]]

    formas = [f for f in resultado.formas if f.p_valor <= CORTE_DO_P]
    return (montar([f for f in formas if f.estatistica > 0]),
            montar([f for f in reversed(formas) if f.estatistica < 0]))


def figura_do_keyness(
    caminho: Path, resultado: ResultadoDoKeyness, medida: str, alvo: str,
) -> str | None:
    """Desenha as palavras típicas do alvo à direita e as do resto à esquerda.

    Args:
        caminho: arquivo PNG.
        resultado: saída do keyness.
        medida: ``lr`` ou ``chi2``.
        alvo: nome do alvo com a preposição, como "da classe 2".

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    acima, abaixo = barras_do_keyness(resultado)
    if not acima and not abaixo:
        return f"o keyness não tem figura: nenhuma palavra tem {SO_COM_P}."
    figuras.figura_de_dois_sentidos(
        caminho, acima, abaixo, f"{NOME_DA_MEDIDA[medida]} com sinal",
        (f"típicas {alvo}", "típicas do resto"),
        f"{NOME_DA_MEDIDA[medida]}: {SENTIDO_DO_SINAL}, negativo quando ela é mais "
        f"usada no resto. Até {BARRAS_POR_SENTIDO} palavras de cada lado, com "
        f"{SO_COM_P}. Entre parênteses, as ocorrências no alvo e no resto.")
    return None


def barras_das_associacoes(
    lista: Sequence[Associacao], maximo: int = BARRAS_POR_SENTIDO,
) -> tuple[list[Barra], list[Barra]]:
    """Palavras que mais acompanham o termo e as que mais o evitam.

    Args:
        lista: associações do termo, com o G² sem sinal.
        maximo: palavras de cada lado.

    Returns:
        As barras das atraídas e as das afastadas, estas com o G² negativo,
        cada lista do maior G² para o menor.
    """
    def montar(sinal: str, fator: int) -> list[Barra]:
        do_lado = sorted((a for a in lista if a.sinal == sinal
                          and a.p_valor <= CORTE_DO_P), key=lambda a: -a.g2)
        return [Barra(a.colocado, fator * a.g2,
                      f"{escrever_numero(fator * a.g2)} ({a.conjunto} / "
                      f"{escrever_numero(a.esperado)})") for a in do_lado[:maximo]]

    return montar("+", 1), montar("-", -1)


def figura_das_associacoes(
    caminho: Path, lista: Sequence[Associacao], foco: str,
) -> str | None:
    """Desenha as palavras atraídas à direita e as afastadas à esquerda.

    Args:
        caminho: arquivo PNG.
        lista: associações do termo.
        foco: o termo.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    acima, abaixo = barras_das_associacoes(lista)
    if not acima and not abaixo:
        return (f"o {caminho.stem}.csv não tem figura: nenhuma palavra tem "
                f"{SO_COM_P}.")
    figuras.figura_de_dois_sentidos(
        caminho, acima, abaixo, "G\u00b2 com sinal",
        (f'mais juntas de "{encurtar(foco, MAX_PALAVRA)}" que o esperado',
         "menos juntas"),
        "G\u00b2: quanto o número de trechos com as duas se afasta do esperado ao "
        f"acaso. Até {BARRAS_POR_SENTIDO} palavras de cada lado, com {SO_COM_P}. "
        "Entre parênteses, os trechos com as duas palavras e os esperados.")
    return None


def escolher_sequencias(
    linhas: Sequence[tuple[str, int]], maximo: int = SEQUENCIAS,
) -> tuple[list[tuple[str, int]], int]:
    """Sequências da figura, na ordem da tabela.

    Args:
        linhas: sequência e contagem, da maior para a menor.
        maximo: quantas entram.

    Returns:
        As sequências e quantas com a contagem da última ficaram fora.
    """
    repetidas = [linha for linha in linhas if linha[1] >= MINIMO_DA_SEQUENCIA]
    dentro = repetidas[:maximo]
    return dentro, sum(n == dentro[-1][1] for _, n in repetidas[maximo:])


def figura_das_sequencias(
    caminho: Path, linhas: Sequence[tuple[str, int]],
) -> str | None:
    """Desenha as sequências de palavras mais frequentes.

    Args:
        caminho: arquivo PNG.
        linhas: linhas da tabela, com a sequência e a contagem.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    dentro, empatadas = escolher_sequencias(linhas)
    if not dentro:
        return ("as sequências não têm figura: nenhuma aparece "
                f"{MINIMO_DA_SEQUENCIA} vezes ou mais.")
    nota = (f"Até {SEQUENCIAS} sequências, com {MINIMO_DA_SEQUENCIA} ocorrências ou "
            "mais. A conta pula as palavras fora da análise.")
    if empatadas:
        nota += (" Por espaço, " + ("outra ficou" if empatadas == 1
                                    else f"outras {empatadas} ficaram")
                 + f" fora, também com {dentro[-1][1]}.")
    figuras.figura_de_barras(
        caminho, [Barra(texto, vezes, str(vezes)) for texto, vezes in dentro],
        "ocorrências", nota)
    return None


def escrever_escore(escore: float) -> str:
    """Escore do YAKE com quatro casas ou, se menor, em potência de dez."""
    if escore >= ESCORE_COM_CASAS or escore <= 0:
        return escrever_numero(escore, 4)
    mantissa, expoente = f"{escore:.1e}".split("e")
    return (f"{mantissa.replace('.', ',')} \u00d7 10"
            f"{str(int(expoente)).translate(SOBRESCRITOS)}")


def barras_do_yake(expressoes: Sequence[tuple[str, float]]) -> list[Barra]:
    """Barras do YAKE em \u2212log10 do escore, da mais relevante para a menos.

    Args:
        expressoes: expressão e escore, em que o menor é o mais relevante.

    Returns:
        Uma barra por expressão, com o escore original na ponta. O escore acima
        de 1 dá barra negativa.
    """
    return [Barra(texto, 0.0 - math.log10(max(escore, ESCORE_MINIMO)),
                  escrever_escore(escore))
            for texto, escore in sorted(expressoes, key=lambda e: e[1])]


def figura_do_yake(
    caminho: Path, expressoes: Sequence[tuple[str, float]],
) -> str | None:
    """Desenha as expressões-chave, com a barra maior na mais relevante.

    Args:
        caminho: arquivo PNG.
        expressoes: expressão e escore.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    barras = barras_do_yake(expressoes)
    if not barras:
        return "o YAKE não tem figura: nenhuma expressão foi achada."
    nota = f"As {len(barras)} expressões de menor escore. " if len(barras) > 1 else ""
    nota += ("Na ponta, o escore do YAKE, em que o menor é o mais relevante. A barra é "
             "\u2212log10 do escore, para a maior ser a mais relevante.")
    if any(barra.valor < 0 for barra in barras):
        nota += " Escore acima de 1 vai para a esquerda."
    figuras.figura_de_barras(caminho, barras,
                             "relevância (\u2212log10 do escore)", nota)
    return None


# redes --------------------------------------------------------------------------------

def figura_da_frequencia_dos_conceitos(
    caminho: Path, rede: RedeDeConceitos, sem_palavra: Sequence[str] = (),
) -> str | None:
    """Desenha quantas vezes cada conceito aparece.

    Args:
        caminho: arquivo PNG.
        rede: saída da análise de conceitos.
        sem_palavra: conceitos que ficaram fora por não ter palavra na matriz.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    ordem = sorted(rede.frequencias, key=lambda f: (-f.ocorrencias, f.conceito))
    if not any(f.ocorrencias for f in ordem):
        return ("a frequência dos conceitos não tem figura: nenhum aparece no "
                "corpus.")
    nota = "Entre parênteses, os trechos com o conceito."
    if len(ordem) > CONCEITOS_NAS_BARRAS:
        nota += (f" A figura traz os {CONCEITOS_NAS_BARRAS} mais frequentes dos "
                 f"{len(ordem)} conceitos.")
    if sem_palavra:
        nota += (" Sem palavra entre as analisadas, fora da figura: "
                 f"{juntar_ate([encurtar(nome) for nome in sem_palavra])}.")
    figuras.figura_de_barras(
        caminho, [Barra(f.conceito, f.ocorrencias, f"{f.ocorrencias} ({f.n_uce})")
                  for f in ordem[:CONCEITOS_NAS_BARRAS]], "ocorrências", nota)
    return None


def figura_da_rede_dos_conceitos(
    caminho: Path, rede: RedeDeConceitos, janela: int,
) -> str | None:
    """Desenha a rede dos conceitos que dividem a mesma janela.

    Args:
        caminho: arquivo PNG.
        rede: saída da análise de conceitos.
        janela: palavras da janela.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    pares = sorted(((a.conceito_a, a.conceito_b, a.janelas) for a in rede.arestas),
                   key=lambda par: (-par[2], par[0], par[1]))
    if not pares:
        return ("a rede dos conceitos não tem figura: nenhum par dividiu uma "
                "janela.")
    ocorrencias = {f.conceito: f.ocorrencias for f in rede.frequencias}

    def anotar(dentro: Sequence[tuple[str, str, float]]) -> str:
        numero = (", escrito na linha" if len(dentro) <= PARES_COM_NUMERO
                  else f", de {dentro[-1][2]} a {dentro[0][2]}")
        nota = (f"A ligação une conceitos na mesma janela de {janela} palavras "
                f"analisadas, e a espessura segue o número de janelas{numero}. "
                "Entre parênteses, as ocorrências do conceito.")
        if len(dentro) < len(pares):
            nota += (f" A figura traz os {len(dentro)} pares mais frequentes de "
                     f"{len(pares)}.")
        return nota

    _figura_dos_pares(
        caminho, pares[:PARES_DA_REDE], CONCEITOS_NA_REDE, ocorrencias,
        lambda nome: f"{encurtar(nome)} ({ocorrencias[nome]})", anotar,
        com_numero=True)
    return None


def figura_do_ppmi(caminho: Path, pares: Sequence[ParDoPpmi]) -> str | None:
    """Desenha a rede dos pares de palavras que mais se atraem.

    Args:
        caminho: arquivo PNG.
        pares: pares da tabela, do maior PPMI para o menor.

    Returns:
        None, ou o motivo de não haver figura.
    """
    caminho.unlink(missing_ok=True)
    if not pares:
        return "o PPMI não tem figura: nenhum par passou do corte."
    valores = [(par.forma_a, par.forma_b, par.ppmi) for par in pares]

    def anotar(dentro: Sequence[tuple[str, str, float]]) -> str:
        return (f"Os {len(dentro)} pares de maior PPMI, dos {len(pares)} da tabela. "
                "PPMI: quanto o par aparece a mais do que o acaso daria. Um a mais é "
                "o dobro de vezes. "
                f"A espessura segue o PPMI, de {escrever_numero(dentro[-1][2], 2)} a "
                f"{escrever_numero(dentro[0][2], 2)}. O tamanho do ponto segue o "
                "número de pares da palavra na figura.")

    _figura_dos_pares(caminho, valores[:PARES_DA_REDE], PALAVRAS_DA_REDE, None,
                      encurtar, anotar)
    return None


def cortar_pares(
    pares: Sequence[tuple[str, str, float]], maximo_de_nos: int,
) -> list[tuple[str, str, float]]:
    """Primeiros pares que somam no máximo o número dado de nomes.

    Args:
        pares: pares na ordem de importância.
        maximo_de_nos: quantos nomes cabem na rede.

    Returns:
        O começo da lista, até o par que passaria do máximo.
    """
    nomes: set[str] = set()
    for quantos, (a, b, _) in enumerate(pares):
        nomes |= {a, b}
        if len(nomes) > maximo_de_nos:
            return list(pares[:quantos])
    return list(pares)


def _figura_dos_pares(
    caminho: Path, pares: Sequence[tuple[str, str, float]], maximo_de_nos: int,
    pesos: Mapping[str, float] | None, nomear: Callable[[str], str],
    anotar: Callable[[Sequence[tuple[str, str, float]]], str],
    com_numero: bool = False,
) -> None:
    """Desenha a rede dos pares, com menos pares se algum nome não couber.

    Args:
        caminho: arquivo PNG.
        pares: pares na ordem de importância, com o valor.
        maximo_de_nos: quantos nomes entram.
        pesos: tamanho de cada nome. Sem ele, o número de pares do nome.
        nomear: rótulo de cada nome.
        anotar: nota da figura, com os pares que entraram.
        com_numero: se o valor vai na ligação, quando são poucas.
    """
    dentro = cortar_pares(pares, maximo_de_nos)
    while True:
        graus = Counter(nome for a, b, _ in dentro for nome in (a, b))
        nomes = sorted(graus)
        posicao = {nome: i for i, nome in enumerate(nomes)}
        lugares = force_atlas2(
            len(nomes), [(posicao[a], posicao[b], 1.0) for a, b, _ in dentro],
            seed=SEMENTE).positions
        # rótulo repetido depois do corte do nome longo não junta dois nós
        rotulos = _rotular(nomes, nomear)
        nos = [No(rotulos[nome], *lugares[i], (pesos or graus)[nome])
               for i, nome in enumerate(nomes)]
        menor, maior = ALTURAS_DA_REDE
        ligacoes = [(rotulos[a], rotulos[b], valor) for a, b, valor in dentro]
        altura = menor + (maior - menor) * min(1, len(nomes) / maximo_de_nos)
        desenhar = (_desenhar_rede_com_numeros
                    if com_numero and len(dentro) <= PARES_COM_NUMERO
                    else figuras.figura_de_rede)
        fora = desenhar(caminho, nos, ligacoes, anotar(dentro), altura=altura)
        if not fora or len(dentro) == 1:
            return
        dentro = dentro[:max(1, len(dentro) * 9 // 10)]


def _desenhar_rede_com_numeros(
    caminho: Path, nos: Sequence[No], ligacoes: Sequence[tuple[str, str, float]],
    nota: str, altura: float,
) -> list[str]:
    """Grava a rede com o valor escrito no meio de cada ligação.

    Args:
        caminho: arquivo PNG.
        nos: nós com o lugar já calculado.
        ligacoes: pares de nomes com o valor.
        nota: texto do rodapé.
        altura: altura da figura, em polegadas.

    Returns:
        Os nomes que não couberam.
    """
    lugar = {no.nome: np.array([no.x, no.y]) for no in nos}
    meios = [(lugar[a] + lugar[b]) / 2 for a, b, _ in ligacoes]
    menor, maior = figuras.ESPESSURAS_DA_LIGACAO
    teto = max(valor for *_, valor in ligacoes)
    with figuras.estilo():
        fig, ax = figuras.nova(figuras.LARGURA_DA_PAGINA, altura)
        ax.axis("off")
        for a, b, valor in ligacoes:
            ax.plot(*zip(lugar[a], lugar[b]), color=figuras.LINHA, zorder=1,
                    lw=max(menor, maior * valor / teto), solid_capstyle="round")
        ax.scatter([no.x for no in nos], [no.y for no in nos], zorder=3,
                   s=(2 * RAIO_DO_CONCEITO) ** 2, c=[no.tinta for no in nos],
                   edgecolors="white", linewidths=0.8)
        ax.margins(figuras.MARGEM_DA_REDE)
        figuras.anotar(fig, nota)
        figuras.parar_arranjo(fig)
        # o meio da ligação entra como ponto ocupado, e nenhum nome cobre o número
        couberam = figuras.por_rotulos(
            ax, list(lugar), np.array([*lugar.values(), *meios]),
            [RAIO_DO_CONCEITO] * len(nos) + [RAIO_DO_NUMERO] * len(meios),
            [CORPO_DO_CONCEITO] * len(nos),
            linhas=[(lugar[a], lugar[b]) for a, b, _ in ligacoes])
        for (x, y), (*_, valor) in zip(meios, ligacoes):
            ax.text(x, y, str(valor), ha="center", va="center", zorder=2,
                    fontsize=figuras.CORPO_MENOR, color=figuras.TINTA_SECUNDARIA,
                    bbox={"fc": "white", "ec": "none", "pad": 1.2})
        figuras.salvar(fig, caminho)
    return [nome for nome, coube in zip(lugar, couberam) if not coube]


def _rotular(nomes: Sequence[str], nomear: Callable[[str], str]) -> dict[str, str]:
    """Rótulo de cada nome, com um número quando dois cortes dão o mesmo."""
    vistos: Counter[str] = Counter()
    rotulos = {}
    for nome in nomes:
        rotulo = nomear(nome)
        vistos[rotulo] += 1
        rotulos[nome] = (rotulo if vistos[rotulo] == 1
                         else f"{rotulo} [{vistos[rotulo]}]")
    return rotulos
