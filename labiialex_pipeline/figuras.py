"""Padrão das figuras do programa: tamanho, letra, cor e os desenhos comuns.

Toda figura sai na largura de uma coluna ou de uma página de revista, a 600 dpi,
em fundo branco. O título fica na legenda do artigo, não dentro da figura. O que
muda a leitura (corte, medida, limite do método) vai na nota do rodapé.

A cor diz só uma coisa por figura: o grupo (``cor``), a intensidade
(``MAPA_DE_INTENSIDADE``) ou o sentido (``COR_ACIMA`` e ``COR_ABAIXO``). Nada
depende só da cor: a figura traz o nome ou o número ao lado.
"""

from __future__ import annotations

import math
import textwrap
from collections import Counter
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

import matplotlib

matplotlib.use("Agg")
# o texto do corpus entre dois cifrões não é fórmula
matplotlib.rcParams["text.parse_math"] = False
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager, patheffects  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, to_hex, to_rgb  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402
from matplotlib.transforms import ScaledTranslation  # noqa: E402

from labiialex_pipeline import cores as escolhidas  # noqa: E402
from labiialex_pipeline.interpretacao.base import arredondar  # noqa: E402
from labiialex_pipeline.rotulos_plano import (  # noqa: E402
    Caixa, achar_lugar, tem_linha)

if TYPE_CHECKING:
    from collections.abc import Iterator

    from matplotlib.axes import Axes
    from matplotlib.figure import Figure
    from matplotlib.text import Text

#: Larguras usuais de revista, em polegadas: uma coluna e meia e a página.
LARGURA_MEDIA = 5.5
LARGURA_DA_PAGINA = 7.2
#: Altura máxima, para a figura caber na página com a legenda.
ALTURA_MAXIMA = 9.0
DPI = 600
#: Letra sem serifa. Vale a primeira instalada, e a última vem com o matplotlib.
FONTES = ("Arial", "Helvetica", "Liberation Sans", "DejaVu Sans")
CORPO = 8.0
CORPO_MENOR = 7.0
#: Menor letra das figuras, no tamanho impresso.
CORPO_MINIMO = 6.0
#: Parte da largura da figura que uma linha da nota ocupa, no máximo.
LARGURA_DA_NOTA = 0.93

TINTA = "#1f2328"
TINTA_SECUNDARIA = "#5b636b"
LINHA = "#c9ced3"
GRADE = "#e6e9ec"
NEUTRO = escolhidas.NEUTRO
#: As cores da pessoa (``LABIIALEX_CORES``) ou as originais, lidas uma vez.
_ESCOLHA = escolhidas.escolha()
#: Uma cor por grupo, na ordem. As originais são os matizes das classes na tela,
#: escurecidos para o papel, e cada vizinha se distingue nos três daltonismos.
CORES = _ESCOLHA.classes
COR_PRINCIPAL = _ESCOLHA.principal
COR_ACIMA = _ESCOLHA.acima
COR_ABAIXO = _ESCOLHA.abaixo
#: Cor de linha, ponto e letra: a principal, ou a tinta quando ela é clara demais.
COR_DA_LINHA = escolhidas.escolher_tinta(COR_PRINCIPAL)
#: Espessura, em pontos, do contorno escuro da área quase branca.
CONTORNO_DA_AREA = 0.6
#: A palavra buscada na rede, fora da paleta dos grupos.
COR_DO_DESTAQUE = TINTA
MAPA_DE_INTENSIDADE = LinearSegmentedColormap.from_list(
    "aqs", list(escolhidas.fazer_intensidade(COR_PRINCIPAL)))
#: Luminância abaixo da qual o número sobre a célula sai em branco.
LUMINANCIA_DO_BRANCO = 0.52

ALTURA_DA_BARRA = 0.19
ESPESSURA_DA_BARRA = 0.66
MAX_ROTULO = 34
FOLGA_DO_VALOR = 3
#: Menor número de letras da linha da nota.
MENOR_LINHA_DA_NOTA = 20
#: Palavras que a última linha da nota tem, no mínimo.
PALAVRAS_NO_FIM = 3
#: Letras que a última linha da nota tem, no mínimo. "2 e 3." é sobra.
LETRAS_NO_FIM = 12
MARGEM_DO_VALOR = 0.16
#: Letras por linha de um nome comprido na legenda, e quantas cabem lado a lado.
LETRAS_DA_LEGENDA = 68
#: Altura de cada linha a mais da legenda, em polegadas.
ALTURA_DA_LEGENDA = 0.17
#: Até quantas casas a mais o número ganha para não virar 1 sem ser.
MAX_CASAS_A_MAIS = 3
#: Escala de cor: altura da figura fora do mapa e a de cada marca, em polegadas, e
#: até que altura do mapa ela ocupa o mapa inteiro.
FORA_DO_MAPA = 0.9
ALTURA_DA_MARCA = 0.18
MAPA_BAIXO = 1.6

#: Raio do nó da rede, em pontos tipográficos, do menos ao mais frequente.
RAIOS_DO_NO = (2.5, 8.0)
CORPOS_DO_NO = (6.5, 9.5)
ESPESSURAS_DA_LIGACAO = (0.5, 3.0)
MARGEM_DA_REDE = 0.08
RAIO_DO_LACO = 5.0
#: A partir desta espessura, em pontos, o nome não cobre o começo da ligação.
LIGACAO_GROSSA = 2.0
#: Tamanho da ponta da seta, em pontos.
PONTA_DA_SETA = 7.0
#: Nomes escritos na rede, no máximo. Com mais nós que isto, o nó também diminui.
NOMES_NA_REDE = 80
#: Contorno branco da letra, para a ligação não riscar o nome.
CONTORNO_DA_LETRA = 2.0
#: Grupos na figura, no máximo. Acima disso o nome não cabe na linha.
MAX_GRUPOS = 30
#: Menor distância entre dois nomes na ponta das linhas, em pontos.
ENTRE_PONTAS = CORPO + 1.5
#: Aviso, na nota da rede, das palavras cujo nome não coube.
NOTA_SEM_NOME = "{n} sem o nome escrito, por falta de espaço."
#: Critério dos nomes, quando a rede tem palavras demais.
NOTA_DOS_NOMES = "Nome só nas {n} palavras de maior tamanho."


class Barra(NamedTuple):
    """Uma barra: o rótulo, o valor e o texto escrito na ponta."""

    rotulo: str
    valor: float
    texto: str


class No(NamedTuple):
    """Um nó da rede: o nome, o lugar, o peso que dá o tamanho e a cor."""

    nome: str
    x: float
    y: float
    peso: float
    tinta: str = COR_PRINCIPAL


def _fonte_instalada() -> list[str]:
    instaladas = {fonte.name for fonte in font_manager.fontManager.ttflist}
    return [nome for nome in FONTES if nome in instaladas]


@contextmanager
def estilo() -> Iterator[None]:
    """Aplica o padrão só dentro do bloco, sem mudar o resto do processo."""
    with plt.rc_context({
        "font.family": _fonte_instalada(), "font.size": CORPO,
        "text.color": TINTA, "text.parse_math": False,
        "axes.edgecolor": LINHA, "axes.labelcolor": TINTA,
        "axes.labelsize": CORPO, "axes.titlesize": CORPO + 1,
        "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.linewidth": 0.8, "axes.axisbelow": True,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.prop_cycle": plt.cycler(color=[cor_do_traco(c) for c in CORES]),
        "axes.unicode_minus": True, "axes.formatter.use_locale": False,
        "grid.color": GRADE, "grid.linewidth": 0.7,
        "xtick.color": TINTA_SECUNDARIA, "ytick.color": TINTA_SECUNDARIA,
        "xtick.labelcolor": TINTA, "ytick.labelcolor": TINTA,
        "xtick.labelsize": CORPO, "ytick.labelsize": CORPO,
        "xtick.major.width": 0.8, "ytick.major.width": 0.8,
        "legend.frameon": False, "legend.fontsize": CORPO,
        "legend.title_fontsize": CORPO, "lines.linewidth": 1.6,
        "lines.markersize": 4.5, "figure.dpi": DPI, "savefig.dpi": DPI,
        "figure.facecolor": "white", "savefig.facecolor": "white",
    }):
        yield


def caminho_da_fonte() -> str:
    """Arquivo da letra das figuras, para quem desenha sem o matplotlib."""
    return font_manager.findfont(_fonte_instalada()[0])


def escurecer(tinta: str, fracao: float) -> str:
    """Mistura a cor com o preto. ``fracao`` 0 é a cor e 1 é o preto."""
    return to_hex(np.array(to_rgb(tinta)) * (1 - fracao))


def cor_do_traco(tinta: str) -> str:
    """Cor de texto, linha ou ponto: a própria, ou ``TINTA`` se é clara demais."""
    return escolhidas.escolher_tinta(tinta)


def contorno(tintas: str | Sequence[str]) -> dict[str, Any]:
    """Contorno escuro e fino da área que some no papel branco.

    Args:
        tintas: uma cor para todas as áreas ou uma por área.

    Returns:
        Os argumentos do desenho. Vazio quando nenhuma cor precisa.
    """
    tintas = [tintas] if isinstance(tintas, str) else tintas
    pedem = [escolhidas.pedir_contorno(tinta) for tinta in tintas]
    if not any(pedem):
        return {}
    return {"edgecolor": TINTA,
            "linewidth": [CONTORNO_DA_AREA if pede else 0.0 for pede in pedem]}


def borda(tintas: str | Sequence[str]) -> str | list[str]:
    """Borda do nó ou da fatia: branca, ou escura na cor quase branca."""
    if isinstance(tintas, str):
        return TINTA if escolhidas.pedir_contorno(tintas) else "white"
    pedem = [escolhidas.pedir_contorno(tinta) for tinta in tintas]
    return [TINTA if p else "white" for p in pedem] if any(pedem) else "white"


def marca_da_legenda(tinta: str) -> Any:
    """Quadrado da legenda, com contorno se a cor é quase branca."""
    if escolhidas.pedir_contorno(tinta):
        return plt.Rectangle((0, 0), 1, 1, facecolor=tinta, edgecolor=TINTA,
                             linewidth=CONTORNO_DA_AREA)
    return plt.Rectangle((0, 0), 1, 1, color=tinta)


def letra_sobre(fundo: str) -> str:
    """Cor da letra escrita sobre a área: branca ou escura, a de maior contraste."""
    contrastes = {letra: escolhidas.medir_contraste(fundo, tinta)
                  for letra, tinta in (("white", "#ffffff"), (TINTA, TINTA))}
    return max(contrastes, key=contrastes.get)


def cortar_grupos(tamanhos: Mapping[str, int]) -> tuple[list[str], str]:
    """Escolhe os grupos que cabem na figura.

    Args:
        tamanhos: grupos na ordem da figura, com o número de documentos.

    Returns:
        Os ``MAX_GRUPOS`` maiores, sem mudar a ordem (no empate, os primeiros),
        e a frase da nota, vazia quando todos couberam.
    """
    if len(tamanhos) <= MAX_GRUPOS:
        return list(tamanhos), ""
    maiores = set(sorted(tamanhos, key=lambda g: -tamanhos[g])[:MAX_GRUPOS])
    return ([g for g in tamanhos if g in maiores],
            f" {MAX_GRUPOS} de {len(tamanhos)} grupos, os maiores.")


def contar(quantos: int, singular: str, plural: str) -> str:
    """Número com o nome no singular ou no plural."""
    return f"{quantos} {singular if quantos == 1 else plural}"


def cor(indice: int, total: int | None = None) -> str:
    """Cor do grupo de posição ``indice``, a partir de 0.

    Args:
        indice: posição do grupo. A cor não muda quando outro grupo sai.
        total: quantos grupos a figura tem. Acima da paleta, todos ficam na cor
            principal, porque cor repetida pareceria o mesmo grupo.

    Returns:
        A cor em hexadecimal.
    """
    if total is not None and total > len(CORES):
        return COR_PRINCIPAL
    return CORES[indice % len(CORES)]


def cores_dos_grupos(grupos: Sequence[int]) -> list[str]:
    """Cor de cada elemento pelo grupo, sem repetir cor entre grupos.

    Args:
        grupos: grupo de cada elemento, numerado de 0 em diante.

    Returns:
        Uma cor por elemento. Com mais grupos que cores, os maiores têm cor (no
        empate, o de menor número) e os demais ficam em cinza.
    """
    if max(grupos, default=0) < len(CORES):
        return [CORES[grupo] for grupo in grupos]
    tamanhos = Counter(grupos)
    maiores = sorted(tamanhos, key=lambda g: (-tamanhos[g], g))[:len(CORES)]
    de = dict(zip(maiores, CORES))
    return [de.get(grupo, NEUTRO) for grupo in grupos]


def escrever_numero(valor: float, casas: int = 1) -> str:
    """Número com vírgula decimal e sinal de menos tipográfico.

    O arredondamento é o do texto da interpretação, com o meio para longe do
    zero. O valor menor que 1 que viraria "1,00" ganha casas.

    Args:
        valor: número.
        casas: casas decimais.

    Returns:
        O número em português.
    """
    if not math.isfinite(valor):
        return str(valor)
    texto = f"{arredondar(valor, casas):.{casas}f}"
    if casas and abs(valor) < 1 == abs(float(texto)):
        for precisao in range(casas + 1, casas + MAX_CASAS_A_MAIS + 1):
            if abs(redondo := arredondar(valor, precisao)) != 1:
                texto = f"{redondo:.{precisao}f}"
                break
    if float(texto) == 0:
        texto = texto.lstrip("-")
    return texto.replace("-", "\u2212").replace(".", ",")


def usar_virgula(eixo: Any) -> None:
    """Escreve as marcas do eixo com vírgula decimal."""
    base = eixo.get_major_formatter()

    def formatar(valor: float, posicao: int | None = None) -> str:
        base.set_locs(eixo.get_majorticklocs())
        return base(valor, posicao).replace(".", ",")

    eixo.set_major_formatter(FuncFormatter(formatar))


def encurtar(texto: str, maximo: int = MAX_ROTULO) -> str:
    """Corta o rótulo longo no espaço anterior e põe reticências."""
    if len(texto) <= maximo:
        return texto
    corte = texto[: maximo - 1]
    inteiro = corte if texto[maximo - 1] == " " else corte.rsplit(" ", 1)[0]
    return (inteiro if len(inteiro) > maximo // 2 else corte).rstrip() + "\u2026"


def quebrar_nome(nome: str, largura: int = MAX_ROTULO) -> str:
    """Escreve o nome em até duas linhas e só corta o que não cabe nelas."""
    return "\n".join(textwrap.wrap(nome, largura, max_lines=2, placeholder="\u2026"))


def nova(
    largura: float = LARGURA_DA_PAGINA, altura: float = 4.0, **opcoes: Any,
) -> tuple[Figure, Any]:
    """Abre a figura no tamanho dado, com o arranjo automático ligado."""
    return plt.subplots(
        figsize=(largura, min(altura, ALTURA_MAXIMA)),
        layout="constrained", **opcoes)


def anotar(fig: Figure, nota: str | None) -> Text | None:
    """Escreve a nota no rodapé, à esquerda, na largura da figura."""
    if not nota:
        return None
    rodape = fig.supxlabel(nota, x=0.01, ha="left", fontsize=CORPO_MENOR,
                           color=TINTA_SECUNDARIA)
    rodape.set_text(quebrar_nota(fig, nota))
    return rodape


def quebrar_nota(fig: Figure, nota: str) -> str:
    """Quebra a nota em linhas da largura da figura, medida na letra em uso."""
    medida = fig.text(0, 0, nota, fontsize=CORPO_MENOR)
    ocupa = medida.get_window_extent().width / (fig.bbox.width * LARGURA_DA_NOTA)
    medida.remove()
    if ocupa <= 1:
        return nota
    largura = max(MENOR_LINHA_DA_NOTA, int(len(nota) / ocupa))
    linhas = textwrap.wrap(nota, largura)
    for menor in range(largura - 1, MENOR_LINHA_DA_NOTA - 1, -1):
        if len(linhas) < 2 or (len(linhas[-1].split()) >= PALAVRAS_NO_FIM
                               and len(linhas[-1]) >= LETRAS_NO_FIM):
            break
        linhas = textwrap.wrap(nota, menor)
    return "\n".join(linhas)


def salvar(fig: Figure, caminho: Path) -> None:
    """Grava a figura e a fecha.

    Args:
        fig: figura pronta.
        caminho: arquivo PNG.
    """
    try:
        fig.savefig(caminho, dpi=DPI, facecolor="white")
    finally:
        plt.close(fig)


def desenhar_barras(
    ax: Axes, barras: Sequence[Barra], cores: str | Sequence[str] = COR_PRINCIPAL,
    limite: float | None = None,
) -> None:
    """Barras deitadas, a primeira no alto, com o valor escrito na ponta.

    Args:
        ax: eixos do desenho.
        barras: barras na ordem de leitura. Valor negativo vai para a esquerda.
        cores: uma cor para todas ou uma por barra.
        limite: maior valor absoluto da escala. Sem ele, o das barras. Serve para
            painéis com a mesma escala.
    """
    valores = [barra.valor for barra in barras]
    posicoes = range(len(barras))
    ax.barh(posicoes, valores, height=ESPESSURA_DA_BARRA, color=cores,
            **contorno(cores))
    maior = limite or max((abs(v) for v in valores), default=0) or 1.0
    for y, barra in zip(posicoes, barras):
        lado = -1 if barra.valor < 0 else 1
        ax.annotate(barra.texto, (barra.valor, y), xytext=(lado * FOLGA_DO_VALOR, 0),
                    textcoords="offset points", va="center",
                    ha="right" if lado < 0 else "left", fontsize=CORPO_MENOR,
                    color=TINTA_SECUNDARIA)
    maior_texto = max((len(barra.texto) for barra in barras), default=0)
    margem = maior * (MARGEM_DO_VALOR + 0.012 * maior_texto)
    ax.set_xlim(-(maior + margem) if any(v < 0 for v in valores) else 0,
                maior + margem if any(v >= 0 for v in valores) else 0)
    ax.set_ylim(len(barras) - 0.4, -0.6)
    ax.set_yticks(list(posicoes), [encurtar(b.rotulo) for b in barras])
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    ax.axvline(0, color=NEUTRO, lw=0.8)
    ax.locator_params(axis="x", nbins=5)
    usar_virgula(ax.xaxis)


def _altura_das_barras(quantas: int) -> float:
    return quantas * ALTURA_DA_BARRA + 0.25


def figura_de_barras(
    caminho: Path, barras: Sequence[Barra], eixo: str, nota: str | None = None,
    cores: str | Sequence[str] = COR_PRINCIPAL, largura: float = LARGURA_MEDIA,
) -> None:
    """Grava uma figura com um conjunto de barras deitadas.

    Args:
        caminho: arquivo PNG.
        barras: barras na ordem de leitura.
        eixo: nome da medida, com a unidade.
        nota: texto do rodapé.
        cores: uma cor para todas ou uma por barra.
        largura: largura da figura, em polegadas.
    """
    with estilo():
        fig, ax = nova(largura, _altura_das_barras(len(barras)) + 0.7)
        desenhar_barras(ax, barras, cores)
        ax.set_xlabel(eixo)
        anotar(fig, nota)
        salvar(fig, caminho)


def figura_de_dois_sentidos(
    caminho: Path, acima: Sequence[Barra], abaixo: Sequence[Barra], eixo: str,
    nomes: tuple[str, str], nota: str | None = None,
) -> None:
    """Grava as barras acima do esperado à direita e as abaixo à esquerda.

    Args:
        caminho: arquivo PNG.
        acima: barras de valor positivo, da maior para a menor.
        abaixo: barras de valor negativo, da mais longe do zero para a mais perto.
        eixo: nome da medida.
        nomes: o que quer dizer cada sentido, acima e abaixo.
        nota: texto do rodapé.
    """
    barras = [*acima, *reversed(abaixo)]
    cores = [COR_ACIMA] * len(acima) + [COR_ABAIXO] * len(abaixo)
    textos = [quebrar_nome(nome, LETRAS_DA_LEGENDA)
              for nome, lado in zip(nomes, (acima, abaixo)) if lado]
    lado_a_lado = sum(map(len, textos)) <= LETRAS_DA_LEGENDA
    linhas = 1 if lado_a_lado else sum(t.count("\n") + 1 for t in textos)
    with estilo():
        fig, ax = nova(LARGURA_MEDIA, _altura_das_barras(len(barras)) + 1.0
                       + (linhas - 1) * ALTURA_DA_LEGENDA)
        desenhar_barras(ax, barras, cores)
        ax.set_xlabel(eixo)
        marcas = [marca_da_legenda(c)
                  for c, lado in ((COR_ACIMA, acima), (COR_ABAIXO, abaixo)) if lado]
        fig.legend(marcas, textos, loc="outside upper left",
                   ncols=2 if lado_a_lado else 1, handlelength=1.0)
        anotar(fig, nota)
        salvar(fig, caminho)


def figura_de_paineis(
    caminho: Path, paineis: Mapping[str, Sequence[Barra]], eixo: str,
    nota: str | None = None, colunas: int = 3,
    cores: Mapping[str, str] | None = None, mesma_escala: bool = True,
) -> None:
    """Grava um painel de barras por grupo, com o nome do grupo no alto.

    Args:
        caminho: arquivo PNG.
        paineis: barras de cada grupo, na ordem de leitura. O grupo sem barras fica
            só com o nome.
        eixo: nome da medida, comum aos painéis.
        nota: texto do rodapé.
        colunas: máximo de painéis por linha.
        cores: cor de cada grupo. Sem ela, a da posição.
        mesma_escala: se os painéis se comparam entre si.
    """
    total = len(paineis)
    colunas = min(colunas, total)
    linhas = math.ceil(total / colunas)
    maiores = max(len(barras) for barras in paineis.values())
    limite = max((abs(b.valor) for bs in paineis.values() for b in bs), default=0)
    with estilo():
        fig, eixos = nova(
            LARGURA_DA_PAGINA if colunas > 1 else LARGURA_MEDIA,
            linhas * (_altura_das_barras(maiores) + 0.45) + 0.4,
            nrows=linhas, ncols=colunas, squeeze=False)
        for posicao, (ax, nome) in enumerate(zip(eixos.flat, paineis)):
            if not paineis[nome]:
                ax.set_title(encurtar(nome))
                ax.set_axis_off()
                continue
            tinta = cores[nome] if cores else cor(posicao, total)
            desenhar_barras(ax, paineis[nome], tinta,
                            limite if mesma_escala else None)
            ax.set_ylim(maiores - 0.4, -0.6)
            ax.set_title(encurtar(nome))
        for ax in eixos.flat[total:]:
            ax.set_visible(False)
        fig.supxlabel(eixo, fontsize=CORPO) if not nota else anotar(
            fig, f"Barras: {eixo}. {nota}")
        salvar(fig, caminho)


def desenhar_calor(
    ax: Axes, matriz: np.ndarray, linhas: Sequence[str], colunas: Sequence[str],
    casas: int = 2, minimo: float = 0.0, maximo: float | None = None,
    escrever: bool = True,
) -> Any:
    """Mapa de calor com um fio branco entre as células e o número em cada uma.

    Args:
        ax: eixos do desenho.
        matriz: valores. ``nan`` fica em branco.
        linhas: nomes das linhas.
        colunas: nomes das colunas.
        casas: casas decimais do número escrito.
        minimo: valor da cor mais clara.
        maximo: valor da cor mais escura. Sem ele, o maior da matriz.
        escrever: se o número entra na célula.

    Returns:
        A imagem, para a barra de cor.
    """
    matriz = np.asarray(matriz, dtype=float)
    if maximo is None:
        maximo = float(np.nanmax(matriz)) if np.isfinite(matriz).any() else 1.0
    imagem = ax.pcolormesh(matriz, cmap=MAPA_DE_INTENSIDADE, vmin=minimo,
                           vmax=maximo if maximo > minimo else minimo + 1,
                           edgecolors="white", linewidth=1.2)
    ax.invert_yaxis()
    ax.set_xticks(np.arange(len(colunas)) + 0.5, [encurtar(c) for c in colunas])
    ax.set_yticks(np.arange(len(linhas)) + 0.5, [encurtar(r) for r in linhas])
    ax.tick_params(length=0)
    for lado in ax.spines.values():
        lado.set_visible(False)
    if escrever:
        for (i, j), valor in np.ndenumerate(matriz):
            if np.isfinite(valor):
                ax.text(j + 0.5, i + 0.5, escrever_numero(valor, casas),
                        ha="center", va="center", fontsize=CORPO_MENOR,
                        color=_letra_da_celula(imagem.cmap(imagem.norm(valor))))
    return imagem


def _letra_da_celula(fundo: Any) -> str:
    """Cor do número sobre a célula do mapa de calor.

    O corte fixo foi acertado no azul original. As outras cores têm outra
    luminância no meio do mapa, e vale a letra de maior contraste.
    """
    if COR_PRINCIPAL != escolhidas.ORIGINAL.principal:
        return letra_sobre(to_hex(fundo))
    claro = float(np.dot(to_rgb(fundo), (0.2126, 0.7152, 0.0722)))
    return "white" if claro < LUMINANCIA_DO_BRANCO else TINTA


def encolher_nomes(nomes: Sequence[Text], espaco: float) -> None:
    """Põe os nomes do eixo no corpo que o espaço permite.

    Abaixo de ``CORPO_MINIMO`` os nomes se cobririam, e fica um a cada tantos.

    Args:
        nomes: rótulos do eixo, na ordem.
        espaco: distância entre dois rótulos vizinhos, em pontos tipográficos.
    """
    corpo = min(CORPO, max(espaco * 0.9, CORPO_MINIMO))
    passo = max(1, math.ceil(CORPO_MINIMO / max(espaco, 0.1)))
    for posicao, nome in enumerate(nomes):
        nome.set_fontsize(corpo)
        nome.set_visible(posicao % passo == 0)


def barra_de_cor(fig: Figure, imagem: Any, ax: Axes, nome: str) -> None:
    """Põe a escala de cor à direita, fina e sem moldura."""
    mapa = fig.get_figheight() - FORA_DO_MAPA
    encolhe = 0.6 if mapa > MAPA_BAIXO else 1.0
    escala = fig.colorbar(imagem, ax=ax, shrink=encolhe, aspect=22 * encolhe,
                          pad=0.02)
    escala.outline.set_visible(False)
    escala.set_label(nome)
    escala.ax.tick_params(length=0)
    escala.locator = MaxNLocator(
        min(5, max(1, int(mapa * encolhe / ALTURA_DA_MARCA) - 1)))
    escala.update_ticks()
    usar_virgula(escala.ax.yaxis)


def por_rotulos(
    ax: Axes, textos: Sequence[str], pontos: np.ndarray, raios: Sequence[float],
    corpos: Sequence[float], negrito: Sequence[bool] | None = None,
    tintas: Sequence[str] | None = None, reservadas: Sequence[Caixa] = (),
    linhas: Sequence[tuple[np.ndarray, np.ndarray]] = (),
) -> list[bool]:
    """Escreve cada rótulo ao lado do seu ponto, sem cobrir ponto nem rótulo.

    Os eixos já precisam estar com os limites finais e o arranjo parado. A ordem
    das listas é a prioridade.

    Args:
        ax: eixos do desenho.
        textos: rótulos.
        pontos: uma linha por rótulo, nas coordenadas dos eixos.
        raios: raio do marcador de cada ponto, em pontos tipográficos.
        corpos: tamanho da letra de cada rótulo.
        negrito: quais rótulos saem em negrito.
        tintas: cor de cada rótulo.
        reservadas: caixas em pixels que nenhum rótulo cobre.
        linhas: ligações do desenho, nas coordenadas dos eixos. O rótulo muda de
            lado para não ficar sobre elas, se houver lugar por perto.

    Returns:
        Quais rótulos couberam.
    """
    escala = ax.figure.dpi / 72
    riscos = [tuple(map(tuple, ax.transData.transform(linha))) for linha in linhas]
    centros = [tuple(p) for p in ax.transData.transform(np.asarray(pontos))]
    ocupadas = [Caixa(x - r * escala, y - r * escala, x + r * escala, y + r * escala)
                for (x, y), r in zip(centros, raios)] + list(reservadas)
    area = Caixa(*ax.bbox.extents)
    para_os_dados = ax.transData.inverted().transform
    folga_do_texto = 1.2 * escala
    postos = []
    for i, texto in enumerate(textos):
        artista = ax.text(
            0, 0, texto, transform=None, ha="left", va="bottom",
            fontsize=corpos[i], zorder=6, color=tintas[i] if tintas else TINTA,
            fontweight="bold" if negrito and negrito[i] else "normal")
        artista.set_path_effects([patheffects.withStroke(
            linewidth=CONTORNO_DA_LETRA, foreground="white")])
        caixa = artista.get_window_extent()
        folga = (raios[i] + 1.5) * escala
        lugar = achar_lugar(
            centros[i], (caixa.width + folga_do_texto, caixa.height + folga_do_texto),
            ocupadas, area, folga, evitar=centros, raio=2 * escala, linhas=riscos)
        postos.append(lugar is not None)
        if lugar is None:
            artista.remove()
            continue
        artista.set_transform(ax.transData)
        artista.set_position(para_os_dados(
            (lugar.x0 + folga_do_texto / 2, lugar.y0 + folga_do_texto / 2)))
        if tem_linha(centros[i], lugar, folga):
            fim = para_os_dados(lugar.mais_perto_de(centros[i]))
            inicio = para_os_dados(_borda(centros[i], lugar, raios[i] * escala))
            ax.plot([inicio[0], fim[0]], [inicio[1], fim[1]], color=NEUTRO, lw=0.5,
                    zorder=1)
            riscos.append((centros[i], lugar.mais_perto_de(centros[i])))
        ocupadas.append(lugar)
    return postos


def _borda(
    centro: tuple[float, float], lugar: Caixa, raio: float,
) -> tuple[float, float]:
    """Ponto da borda do marcador de onde sai a linha até o rótulo."""
    x, y = lugar.mais_perto_de(centro)
    dx, dy = x - centro[0], y - centro[1]
    parte = min(raio / (math.hypot(dx, dy) or 1.0), 1.0)
    return centro[0] + dx * parte, centro[1] + dy * parte


def escrever_nas_pontas(
    ax: Axes, x: float, pontas: Sequence[tuple[float, str, str]],
) -> None:
    """Escreve o nome de cada linha à direita da ponta, sem um cobrir o outro.

    Os eixos já precisam estar com os limites finais e o arranjo parado.

    Args:
        ax: eixos do desenho.
        x: posição da ponta das linhas.
        pontas: altura da ponta, nome e cor de cada linha.
    """
    escala = ax.figure.dpi / 72
    ordem = sorted(pontas, key=lambda ponta: ponta[0])
    alturas = [ax.transData.transform((x, y))[1] / escala for y, _, _ in ordem]
    postas: list[float] = []
    for altura in alturas:
        postas.append(max(altura, postas[-1] + ENTRE_PONTAS) if postas else altura)
    # centra a pilha nas pontas, sem passar do alto do gráfico
    sobra = max((sum(postas) - sum(alturas)) / max(len(postas), 1),
                max(postas, default=0) - ax.bbox.y1 / escala + ENTRE_PONTAS / 2)
    for altura, posta, (y, nome, tinta) in zip(alturas, postas, ordem):
        ax.annotate(nome, (x, y), xytext=(6, posta - sobra - altura),
                    textcoords="offset points", va="center", ha="left",
                    color=tinta, annotation_clip=False)


def parar_arranjo(fig: Figure) -> None:
    """Faz o arranjo automático uma vez e o desliga, para medir os rótulos."""
    fig.canvas.draw()
    fig.set_layout_engine("none")


def _entre(valores: Sequence[float], faixa: tuple[float, float]) -> np.ndarray:
    """Leva os valores à faixa, pela raiz, para a área seguir o valor."""
    raizes = np.sqrt(np.maximum(np.asarray(valores, dtype=float), 0))
    if not len(raizes):
        return raizes
    menor, maior = raizes.min(), raizes.max()
    if maior == menor:
        return np.full(len(raizes), sum(faixa) / 2)
    return faixa[0] + (raizes - menor) / (maior - menor) * (faixa[1] - faixa[0])


def figura_de_rede(
    caminho: Path, nos: Sequence[No], ligacoes: Sequence[tuple[str, str, float]],
    nota: str | None = None, dirigida: bool = False, destaque: str | None = None,
    altura: float = 6.2,
) -> list[str]:
    """Grava uma rede de palavras com o nome ao lado de cada nó.

    A área do nó segue o peso, e a espessura da ligação, o valor dela. Com mais de
    ``NOMES_NA_REDE`` nós, só os de maior peso levam o nome.

    Args:
        caminho: arquivo PNG.
        nos: nós com o lugar já calculado.
        ligacoes: pares de nomes com o valor.
        nota: texto do rodapé.
        dirigida: se a ligação leva seta, do primeiro ao segundo.
        destaque: a palavra da busca, em negrito, com cor própria e sem ficar
            pequena quando é rara.
        altura: altura da figura, em polegadas.

    Returns:
        Os nomes que não saíram na figura.
    """
    ordem = sorted(nos, key=lambda no: (no.nome != destaque, -no.peso, no.nome))
    pontos = np.array([(no.x, no.y) for no in ordem], dtype=float).reshape(-1, 2)
    lugar = {no.nome: ponto for no, ponto in zip(ordem, pontos)}
    pesos = [no.peso for no in ordem]
    menor, maior = RAIOS_DO_NO
    maior *= min(1.0, (NOMES_NA_REDE / max(len(ordem), 1)) ** 0.5)
    raios = _entre(pesos, (menor, maior))
    corpos = _entre(pesos, CORPOS_DO_NO)
    tintas = [no.tinta for no in ordem]
    if ordem and ordem[0].nome == destaque:
        raios[0] = max(raios[0], sum(RAIOS_DO_NO) / 2)
        corpos[0] = CORPOS_DO_NO[1]
        tintas[0] = COR_DO_DESTAQUE
    raio_de = {no.nome: raio for no, raio in zip(ordem, raios)}
    larguras = _entre([peso for _, _, peso in ligacoes], ESPESSURAS_DA_LIGACAO)
    with estilo():
        fig, ax = nova(LARGURA_DA_PAGINA, altura)
        ax.axis("off")
        for (origem, destino, _), espessura in zip(ligacoes, larguras):
            _ligar(ax, lugar, raio_de, origem, destino, espessura, dirigida)
        ax.scatter(pontos[:, 0], pontos[:, 1], s=(2 * raios) ** 2,
                   c=tintas, edgecolors=borda(tintas),
                   linewidths=0.8, zorder=3)
        ax.margins(MARGEM_DA_REDE)
        cortada = nota and len(ordem) > NOMES_NA_REDE
        if cortada:
            nota = f"{nota} {NOTA_DOS_NOMES.format(n=NOMES_NA_REDE)}"
        rodape = anotar(fig, nota)
        parar_arranjo(fig)
        pontas = [_caixa_da_ponta(ax, lugar[longe], lugar[perto], raio_de[perto])
                  for (o, d, _), espessura in zip(ligacoes, larguras) if o != d
                  for longe, perto in ((o, d), (d, o))
                  if espessura >= LIGACAO_GROSSA or (dirigida and perto == d)]
        couberam = por_rotulos(
            ax, [no.nome for no in ordem[:NOMES_NA_REDE]], pontos, raios, corpos,
            negrito=[no.nome == destaque for no in ordem], reservadas=pontas,
            linhas=[(lugar[o], lugar[d]) for o, d, _ in ligacoes if o != d])
        couberam += [False] * (len(ordem) - len(couberam))
        if rodape and not all(couberam):
            sem_nome = NOTA_SEM_NOME.format(n=couberam.count(False))
            rodape.set_text(f"{rodape.get_text()}\n{sem_nome}")
        salvar(fig, caminho)
    return [no.nome for no, coube in zip(ordem, couberam) if not coube]


def _caixa_da_ponta(
    ax: Axes, origem: np.ndarray, destino: np.ndarray, raio: float,
) -> Caixa:
    """Começo da ligação, em pixels, colado ao nó: o nome não pode cobrir."""
    escala = ax.figure.dpi / 72
    inicio, fim = ax.transData.transform([origem, destino])
    distancia = float(np.hypot(*(fim - inicio))) or 1.0
    centro = fim + (inicio - fim) / distancia * (raio + PONTA_DA_SETA / 2) * escala
    lado = PONTA_DA_SETA / 2 * escala
    return Caixa(centro[0] - lado, centro[1] - lado, centro[0] + lado, centro[1] + lado)


def _ligar(
    ax: Axes, lugar: Mapping[str, np.ndarray], raios: Mapping[str, float],
    origem: str, destino: str, espessura: float, dirigida: bool,
) -> None:
    """Desenha a ligação entre dois nós, ou o laço do nó com ele mesmo."""
    if origem == destino:
        raio = raios[origem]
        acima = ScaledTranslation(0, (raio + RAIO_DO_LACO) / 72,
                                  ax.figure.dpi_scale_trans)
        ax.plot(*lugar[origem], marker="o", ms=2 * RAIO_DO_LACO, mfc="none",
                mec=NEUTRO, mew=espessura, zorder=1,
                transform=ax.transData + acima)
        return
    if not dirigida:
        (x0, y0), (x1, y1) = lugar[origem], lugar[destino]
        ax.plot([x0, x1], [y0, y1], color=LINHA, lw=espessura, zorder=1,
                solid_capstyle="round")
        return
    ax.annotate(
        "", xy=lugar[destino], xytext=lugar[origem], zorder=1,
        arrowprops={"arrowstyle": "-|>", "color": NEUTRO, "lw": espessura,
                    "shrinkA": raios[origem] + 1, "shrinkB": raios[destino] + 1,
                    "mutation_scale": PONTA_DA_SETA + espessura,
                    "connectionstyle": "arc3,rad=0.08"})
