"""Cores das figuras: a original, as prontas e a que a pessoa escolheu.

A escolha mora num arquivo ``cores.json``, que o pipeline acha pela variável
``LABIIALEX_CORES``. Sem ela valem as cores originais, e a figura sai igual, byte
a byte. O arquivo tem 10 cores das classes e dos grupos (``classes``), a das
barras simples e das curvas (``principal``) e as dos dois sentidos (``acima`` e
``abaixo`` do esperado)::

    {"classes": ["#2a78c8", ...], "principal": "#2a78c8",
     "acima": "#2a78c8", "abaixo": "#e07b16"}

O módulo só usa a biblioteca padrão, porque a interface também o importa, sem
esperar o matplotlib.
"""

from __future__ import annotations

import json
import math
import os
import re
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import combinations, pairwise
from pathlib import Path
from typing import Any, NamedTuple

from .errors import CoresError

ENV = "LABIIALEX_CORES"
QUANTAS_CLASSES = 10
#: Tinta do texto da figura. A linha e o texto de cor clara demais saem nela.
TINTA = "#1f2328"
#: Cinza do que fica sem grupo, como a palavra sem classe na nuvem colorida.
NEUTRO = "#9aa1a8"
#: Texto sobre a palavra marcada, na tela e no corpus colorido.
TEXTO_DA_MARCA = "#12161a"
CHAVE_DO_MANIFESTO = "cores"

_COR = re.compile(r"#[0-9a-fA-F]{6}", re.ASCII)
_BRANCO = "#ffffff"
_PRETO = "#000000"

#: Contraste com o branco abaixo do qual a área ganha contorno escuro. O cinza
#: claro das figuras (1,58) fica de fora, para a figura original não mudar.
CONTRASTE_DA_AREA = 1.5
#: Contraste com o branco abaixo do qual texto, linha e ponto não se leem.
CONTRASTE_DO_TRACO = 2.0

#: Paradas do mapa de calor da cor original, desenhadas à mão.
INTENSIDADE_ORIGINAL = ("#f4f8fc", "#bcd6ef", "#6ea8dc", "#2a78c8", "#123f73")
#: Claridade (L* de 0 a 100) das mesmas paradas, para as outras cores.
CLARIDADES_DA_INTENSIDADE = (97.0, 84.0, 66.0, 49.0, 26.0)
#: Faixa de claridade dos tons da tela. O piso deixa o texto da marca legível, e
#: a cor mais clara segue mais clara que as outras.
FAIXA_DOS_TONS = {"claro": (62.0, 90.0), "escuro": (57.0, 80.0)}

#: Diferença (OKLab vezes 100) abaixo da qual duas cores parecem a mesma. As
#: originais ficam acima das três.
DIFERENCA_ENTRE_CLASSES = 6.0
DIFERENCA_COM_DALTONISMO = 8.0
DIFERENCA_DOS_SENTIDOS = 12.0

Trio = tuple[float, float, float]
#: Como cada tipo de daltonismo vê a cor: matrizes de Machado, Oliveira e
#: Fernandes (2009), severidade 1, sobre o RGB linear.
DALTONISMOS: dict[str, tuple[Trio, Trio, Trio]] = {
    "protanopia": ((0.152286, 1.052583, -0.204868),
                   (0.114503, 0.786281, 0.099216),
                   (-0.003882, -0.048116, 1.051998)),
    "deuteranopia": ((0.367322, 0.860646, -0.227968),
                     (0.280085, 0.672501, 0.047413),
                     (-0.011820, 0.042940, 0.968881)),
    "tritanopia": ((1.255528, -0.076749, -0.178779),
                   (-0.078411, 0.930809, 0.147602),
                   (0.004733, 0.691367, 0.303900)),
}

MSG_ILEGIVEL = "o arquivo não pode ser lido"
MSG_AVISO = (">>> AVISO: as cores escolhidas ficaram de fora, e as figuras saem nas "
             "cores originais. {motivo} ({caminho})")


@dataclass(frozen=True)
class Escolha:
    """As cores de todas as figuras, em hexadecimal minúsculo."""

    classes: tuple[str, ...]
    principal: str
    acima: str
    abaixo: str

    def para_json(self) -> dict[str, Any]:
        """Conteúdo do ``cores.json``."""
        return {**asdict(self), "classes": list(self.classes)}


class Paleta(NamedTuple):
    """Uma paleta pronta, como a tela a mostra."""

    id: str
    nome: str
    descricao: str
    escolha: Escolha


def _montar(classes: str, principal: str, acima: str, abaixo: str) -> Escolha:
    return Escolha(tuple(f"#{cor}" for cor in classes.split()),
                   f"#{principal}", f"#{acima}", f"#{abaixo}")


#: Azul e laranja nos dois sentidos. As classes são os matizes da tela,
#: escurecidos para o papel.
ORIGINAL = _montar(
    "2a78c8 e07b16 0e9f86 c9313f 7a55d6 a8612a d45aa6 8b9612 1793b0 c99a12",
    "2a78c8", "2a78c8", "e07b16")

PALETAS: tuple[Paleta, ...] = (
    Paleta("originais", "Azul e laranja",
           "As cores originais do programa.", ORIGINAL),
    Paleta("daltonismo", "Para daltonismo",
           "Oito cores de Okabe e Ito, feitas para quem tem daltonismo, e mais "
           "duas para as classes 9 e 10.",
           _montar("0072b2 e69f00 009e73 d55e00 56b4e9 cc79a7 000000 f0e442 "
                   "7a4b9c 5a3a22", "0072b2", "0072b2", "d55e00")),
    Paleta("sobria", "Sóbria",
           "Tons fechados, de pouco brilho.",
           _montar("34566f c08f4a 5f7d6a 8a4248 7f93b0 6d5a3f b193a9 3f6f70 "
                   "c07a58 5d5578", "34566f", "34566f", "b87350")),
    Paleta("preto_branco_cinza", "Preto, branco e cinza",
           "Para revista que não imprime em cor. O branco sai com contorno "
           "escuro. Com mais de 4 ou 5 classes, o nome ao lado diz mais que o tom.",
           _montar("000000 6e6e6e c6c6c6 ffffff 3c3c3c 8e8e8e 262626 ababab "
                   "595959 e2e2e2", "404040", "262626", "8e8e8e")),
    Paleta("viva", "Viva",
           "Cores fortes, para apresentação e pôster.",
           _montar("0057ff ff7a00 007a4d d6003a 7a1fff b8a000 ff4fb0 1f5d00 "
                   "ff8f6b 0095b3", "0057ff", "0057ff", "ff5a00")),
    Paleta("vinho_verde", "Vinho e verde",
           "Vinho para mais que o esperado e verde para menos.",
           _montar("8a1c43 2a8f7f d08a2e 3d4f8f a3b04a 6b3a6e e0745a 2f6b3c "
                   "b08bbf 7a5c2e", "8a1c43", "8a1c43", "2a8f7f")),
)


# ------------------------------------------------------------- leitura da escolha


def conferir(dados: Any) -> Escolha:
    """Confere uma escolha de cores que veio de fora.

    Args:
        dados: o conteúdo do ``cores.json`` ou o corpo do pedido da tela.

    Returns:
        A escolha, com as cores em minúsculas.

    Raises:
        CoresError: se falta ou sobra uma chave, se as classes não são 10 ou se
            uma cor não é ``#`` com 6 dígitos hexadecimais.
    """
    chaves = {"classes", "principal", "acima", "abaixo"}
    if not isinstance(dados, dict) or set(dados) != chaves:
        raise CoresError("A escolha de cores precisa ter: classes, principal, "
                         "acima e abaixo, e nada além.")
    classes = dados["classes"]
    if not isinstance(classes, list) or len(classes) != QUANTAS_CLASSES:
        raise CoresError(f"As classes precisam de {QUANTAS_CLASSES} cores.")
    return Escolha(
        tuple(_conferir_cor(cor, f"classe {i}") for i, cor in enumerate(classes, 1)),
        *(_conferir_cor(dados[c], c) for c in ("principal", "acima", "abaixo")))


def _conferir_cor(cor: Any, onde: str) -> str:
    if not isinstance(cor, str) or not _COR.fullmatch(cor):
        raise CoresError(
            f"A cor de {onde} precisa ser # e 6 dígitos, como #2a78c8.")
    return cor.lower()


def ler_arquivo(caminho: str | Path) -> Escolha:
    """Lê um ``cores.json``.

    Args:
        caminho: o arquivo.

    Returns:
        A escolha gravada.

    Raises:
        CoresError: se ele não existe, não é JSON em UTF-8 ou traz cor inválida.
    """
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as erro:
        raise CoresError(f"Motivo: {MSG_ILEGIVEL}.") from erro
    return conferir(dados)


@lru_cache(maxsize=1)
def escolha() -> Escolha:
    """Cores em uso neste processo, lidas uma vez.

    O arquivo ausente ou inválido não para a análise: sai um aviso no console e
    valem as cores originais.

    Returns:
        A escolha do arquivo em ``LABIIALEX_CORES``, ou a original.
    """
    caminho = os.environ.get(ENV)
    if not caminho:
        return ORIGINAL
    try:
        return ler_arquivo(Path(caminho).expanduser())
    except CoresError as erro:
        print(MSG_AVISO.format(motivo=erro, caminho=caminho))
        return ORIGINAL


def para_o_manifesto() -> dict[str, Any]:
    """Chave ``cores`` do manifesto da etapa que desenhou.

    Returns:
        As cores usadas. Fica vazio com as originais e na etapa que não desenha,
        que nunca chama ``escolha``.
    """
    if not escolha.cache_info().currsize or escolha() == ORIGINAL:
        return {}
    return {CHAVE_DO_MANIFESTO: escolha().para_json()}


# ------------------------------------------------------------------ contas de cor


def _separar(cor: str) -> Trio:
    """Componentes de 0 a 1."""
    return tuple(int(cor[i:i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore


def _escrever(trio: Sequence[float]) -> str:
    return "#" + "".join(f"{round(min(max(v, 0), 1) * 255):02x}" for v in trio)


def _linearizar(cor: str) -> Trio:
    return tuple(  # type: ignore[return-value]
        v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        for v in _separar(cor))


def medir_luminancia(cor: str) -> float:
    """Luminância relativa da WCAG, de 0 (preto) a 1 (branco)."""
    return sum(p * v for p, v in zip((0.2126, 0.7152, 0.0722), _linearizar(cor)))


def medir_contraste(uma: str, outra: str) -> float:
    """Contraste da WCAG entre duas cores, de 1 a 21."""
    clara, escura = sorted(map(medir_luminancia, (uma, outra)), reverse=True)
    return (clara + 0.05) / (escura + 0.05)


def medir_claridade(cor: str) -> float:
    """Claridade L* da CIE, de 0 a 100."""
    y = medir_luminancia(cor)
    return 116 * y ** (1 / 3) - 16 if y > 216 / 24389 else y * 24389 / 27


def misturar(uma: str, outra: str, fracao: float) -> str:
    """Mistura duas cores. ``fracao`` 0 é a primeira e 1 é a segunda."""
    return _escrever([a + (b - a) * fracao
                      for a, b in zip(_separar(uma), _separar(outra))])


def fazer_tom(cor: str, claridade: float) -> str:
    """Clareia ou escurece a cor até a claridade pedida, no mesmo matiz.

    Args:
        cor: cor de partida.
        claridade: L* de 0 a 100.

    Returns:
        A mistura com o branco ou com o preto que tem essa claridade.
    """
    ponta = _BRANCO if claridade > medir_claridade(cor) else _PRETO
    menor, maior = 0.0, 1.0
    for _ in range(12):
        meio = (menor + maior) / 2
        falta = claridade - medir_claridade(misturar(cor, ponta, meio))
        if (falta > 0) == (ponta == _BRANCO):
            menor = meio
        else:
            maior = meio
    return misturar(cor, ponta, (menor + maior) / 2)


def fazer_intensidade(principal: str) -> tuple[str, ...]:
    """Cores do mapa de calor, do quase branco à cor escurecida.

    Args:
        principal: cor principal da escolha.

    Returns:
        Cinco paradas, da menor à maior intensidade.
    """
    if principal == ORIGINAL.principal:
        return INTENSIDADE_ORIGINAL
    return tuple(fazer_tom(principal, c) for c in CLARIDADES_DA_INTENSIDADE)


def fazer_tons(da_vez: Escolha) -> dict[str, list[str]]:
    """Tons claros das classes, para marcar texto na tela e no corpus colorido.

    A claridade da cor entra na do tom, para dois cinzas seguirem diferentes.

    Args:
        da_vez: escolha de cores.

    Returns:
        ``claro`` e ``escuro``, um tom por classe em cada tema.
    """
    return {tema: [fazer_tom(cor, menor + (maior - menor)
                             * medir_claridade(cor) / 100)
                   for cor in da_vez.classes]
            for tema, (menor, maior) in FAIXA_DOS_TONS.items()}


def pedir_contorno(cor: str) -> bool:
    """Diz se a área nesta cor some no papel branco e precisa de contorno."""
    return medir_contraste(cor, _BRANCO) < CONTRASTE_DA_AREA


def escolher_tinta(cor: str) -> str:
    """Cor do texto, da linha e do ponto: a própria, ou a tinta escura.

    Args:
        cor: cor escolhida.

    Returns:
        A cor, ou ``TINTA`` quando ela não se lê no papel branco.
    """
    return TINTA if medir_contraste(cor, _BRANCO) < CONTRASTE_DO_TRACO else cor


def _para_oklab(linear: Sequence[float]) -> Trio:
    r, g, b = (min(max(v, 0.0), 1.0) for v in linear)
    longo = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    medio = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    curto = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (
        0.2104542553 * longo + 0.7936177850 * medio - 0.0040720468 * curto,
        1.9779984951 * longo - 2.4285922050 * medio + 0.4505937099 * curto,
        0.0259040371 * longo + 0.7827717662 * medio - 0.8086757660 * curto)


def medir_diferenca(uma: str, outra: str, daltonismo: str | None = None) -> float:
    """Diferença entre duas cores, como o olho a vê.

    Args:
        uma: primeira cor.
        outra: segunda cor.
        daltonismo: uma chave de ``DALTONISMOS``, ou None para a visão comum.

    Returns:
        A distância no OKLab vezes 100. Preto e branco distam 100.
    """
    vistas = []
    for cor in (uma, outra):
        linear: Sequence[float] = _linearizar(cor)
        if daltonismo:
            linear = [sum(p * v for p, v in zip(linha, linear))
                      for linha in DALTONISMOS[daltonismo]]
        vistas.append(_para_oklab(linear))
    return 100 * math.dist(*vistas)


# ------------------------------------------------------------------------ avisos


def listar_avisos(da_vez: Escolha) -> list[str]:
    """Avisos sobre a escolha, em linguagem simples. Nenhum impede o uso.

    Args:
        da_vez: escolha de cores.

    Returns:
        Uma frase por problema, vazia quando não há.
    """
    numeradas = list(enumerate(da_vez.classes, 1))
    iguais = _achar_pares(
        combinations(numeradas, 2),
        lambda a, b: medir_diferenca(a, b) < DIFERENCA_ENTRE_CLASSES)
    confusas = [par for par in _achar_pares(
        pairwise(numeradas),
        lambda a, b: _ver_com_daltonismo(a, b) < DIFERENCA_COM_DALTONISMO)
        if par not in iguais]
    avisos = []
    if iguais:
        avisos.append(f"Classes com cores muito parecidas: {', '.join(iguais)}.")
    if confusas:
        avisos.append("Classes vizinhas que parecem a mesma cor para quem tem "
                      f"daltonismo: {', '.join(confusas)}.")
    if min(medir_diferenca(da_vez.acima, da_vez.abaixo),
           _ver_com_daltonismo(da_vez.acima, da_vez.abaixo)) < DIFERENCA_DOS_SENTIDOS:
        avisos.append("As cores de mais e de menos que o esperado são parecidas, "
                      "inclusive para quem tem daltonismo. Os dois lados se confundem.")
    neutras = [str(i) for i, cor in numeradas
               if medir_diferenca(cor, NEUTRO) < DIFERENCA_ENTRE_CLASSES]
    if neutras:
        avisos.append("Cor parecida com o cinza das palavras sem classe, na nuvem nas "
                      f"cores das classes: {', '.join(neutras)}.")
    claras = [f"classe {i}" for i, cor in numeradas if _e_clara(cor)] + [
        nome for nome, cor in (("cor principal", da_vez.principal),
                               ("mais que o esperado", da_vez.acima),
                               ("menos que o esperado", da_vez.abaixo))
        if _e_clara(cor)]
    if claras:
        avisos.append(
            f"Cor clara demais no papel branco: {', '.join(claras)}. O texto e a "
            "linha saem em tinta escura. A área quase branca e a letra da nuvem "
            "ganham contorno.")
    return avisos


def _e_clara(cor: str) -> bool:
    return escolher_tinta(cor) != cor


def _ver_com_daltonismo(uma: str, outra: str) -> float:
    """Menor diferença entre os três tipos de daltonismo."""
    return min(medir_diferenca(uma, outra, tipo) for tipo in DALTONISMOS)


def _achar_pares(
    pares: Any, parecem: Callable[[str, str], bool],
) -> list[str]:
    """Pares de classes que parecem a mesma, escritos como "1 e 2"."""
    return [f"{i} e {j}" for (i, uma), (j, outra) in pares if parecem(uma, outra)]
