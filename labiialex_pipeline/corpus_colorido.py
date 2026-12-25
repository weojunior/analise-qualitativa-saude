"""Corpus colorido por classe da CHD, em HTML autocontido.

Definição própria do projeto. O ``make_colored_corpus`` do IRaMuTeQ 0.8a7
(``corpus.py``) pinta cada UCE com a cor da classe e repete a linha de
variáveis ao mudar de UCI, sem escapar o texto. O ``colored_corpus.py`` do
labiia_lex 1.20.1 agrupa por UCI e põe o selo "Classe N", mas a paleta de 8
cores com ``class_id % 8`` dá à classe 8 a cor de "Sem classe". Aqui a ideia
é reescrita: uma seção por UCI, um selo em texto em cada UCE (a cor nunca é o
único sinal), paleta própria de 10 cores claras com contraste de pelo menos
4,5:1 contra o texto preto, e duas categorias à parte, "Sem classe" (classe 0)
e "Fora da matriz" (UCE ausente do ``chd_classes.csv``). Todo texto do corpus
e das variáveis passa por ``html.escape`` com ``quote=True``.

O HTML traz o texto do corpus inteiro. Fica na pasta de saída, fora do Git.
"""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from . import cores

#: Fundo das classes 1 a 10. A classe 11 volta à primeira cor, e o selo
#: distingue. Tons claros da tab20, todos com contraste de pelo menos 4,5:1
#: contra preto (fórmula de luminância relativa da WCAG 2.x, conferida em teste).
PALETA_DAS_CLASSES: tuple[str, ...] = (
    "#aec7e8", "#ffbb78", "#98df8a", "#ff9896", "#c5b0d5",
    "#c49c94", "#f7b6d2", "#dbdb8d", "#9edae5", "#ffe680",
)
#: Fundo da UCE na classe 0, fora da classificação da CHD.
COR_SEM_CLASSE: str = "#e0e0e0"
#: Fundo da UCE ausente do ``chd_classes.csv``, com borda tracejada.
COR_FORA_DA_MATRIZ: str = "#ffffff"
#: Classe das UCEs que saíram da classificação da CHD.
CLASSE_SEM_CLASSE: int = 0

#: Selos em texto de cada UCE.
SELO_DA_CLASSE: str = "Classe {classe}"
SELO_SEM_CLASSE: str = "Sem classe"
SELO_FORA_DA_MATRIZ: str = "Fora da matriz"
#: Classes CSS das categorias à parte e prefixo das classes da CHD.
CSS_SEM_CLASSE: str = "sem-classe"
CSS_FORA_DA_MATRIZ: str = "fora-da-matriz"
CSS_DA_CLASSE: str = "classe-{indice}"

#: Textos fixos do arquivo.
TITULO: str = "Corpus colorido por classe da CHD"
AVISO_DO_CORPUS: str = (
    "Aviso: este arquivo contém o texto do corpus. Não o versione no Git nem o "
    "compartilhe. Ele fica na pasta de saída da análise."
)
NOTA_DA_COR: str = (
    "Cada UCE traz o selo da classe em texto. A cor de fundo repete a "
    "informação do selo, e a partir da classe 11 as cores se repetem."
)
SEM_ROTULO: str = "sem rótulo sugerido"
DESCRICAO_SEM_CLASSE: str = "UCE que saiu da classificação da CHD (classe 0)"
DESCRICAO_FORA_DA_MATRIZ: str = (
    "UCE sem forma retida, ausente da matriz e do chd_classes.csv"
)
CABECALHO_DA_LEGENDA: tuple[str, ...] = ("Selo", "Rótulo sugerido", "UCEs")
SEPARADOR_DE_VARIAVEIS: str = "; "

_CSS = """
body { font-family: sans-serif; color: #000000; background: #ffffff;
       max-width: 60em; margin: 1em auto; padding: 0 1em; line-height: 1.5; }
.aviso { border: 2px solid #000000; padding: 0.5em; font-weight: bold; }
table.legenda { border-collapse: collapse; margin-bottom: 1em; }
table.legenda th, table.legenda td { border: 1px solid #555555;
       padding: 0.2em 0.5em; text-align: left; }
section.uci { border-top: 1px solid #555555; margin-top: 1em; }
.uce { margin: 0.4em 0; padding: 0.3em 0.5em; border: 1px solid transparent; }
.selo { font-weight: bold; margin-right: 0.5em; }
.uce-id { font-family: monospace; font-size: 0.85em; margin-right: 0.5em; }
"""


@dataclass(frozen=True)
class UceDoCorpus:
    """Uma UCE da preparação, com o texto e as variáveis da UCI.

    Attributes:
        uce_id: identificador da UCE.
        uci_id: identificador da UCI.
        texto: texto da UCE, como no ``uce_texts.csv``.
        variaveis: pares (nome, valor) da UCI, na ordem do ``uce_meta.csv``.
    """

    uce_id: str
    uci_id: str
    texto: str
    variaveis: tuple[tuple[str, str], ...] = ()


def classe_css(classe: int | None) -> str:
    """Nome da classe CSS do fundo da UCE.

    Args:
        classe: classe da CHD, 0 para "Sem classe" ou None para a UCE fora da
            matriz.

    Returns:
        ``fora-da-matriz``, ``sem-classe`` ou ``classe-K``, com K de 1 a 10;
        a classe 11 volta a ``classe-1``.
    """
    if classe is None:
        return CSS_FORA_DA_MATRIZ
    if classe == CLASSE_SEM_CLASSE:
        return CSS_SEM_CLASSE
    return CSS_DA_CLASSE.format(indice=(classe - 1) % len(PALETA_DAS_CLASSES) + 1)


def selo(classe: int | None) -> str:
    """Selo em texto da UCE.

    Args:
        classe: classe da CHD, 0 ou None (fora da matriz).

    Returns:
        ``Classe N``, ``Sem classe`` ou ``Fora da matriz``.
    """
    if classe is None:
        return SELO_FORA_DA_MATRIZ
    if classe == CLASSE_SEM_CLASSE:
        return SELO_SEM_CLASSE
    return SELO_DA_CLASSE.format(classe=classe)


def contar_por_selo(
    uces: Sequence[UceDoCorpus], classes: Mapping[str, int],
) -> Counter[int | None]:
    """Conta as UCEs de cada classe, da classe 0 e fora da matriz.

    Args:
        uces: UCEs do corpus.
        classes: classe de cada UCE da matriz.

    Returns:
        Contagem por classe, com 0 para "Sem classe" e None para "Fora da
        matriz".
    """
    return Counter(classes.get(uce.uce_id) for uce in uces)


def montar_corpus_colorido(
    uces: Sequence[UceDoCorpus],
    classes: Mapping[str, int],
    rotulos: Mapping[int, str],
) -> str:
    """Monta o HTML do corpus colorido por classe.

    Função pura: não lê nem grava arquivo e não usa data, então a mesma
    entrada dá a mesma string.

    Args:
        uces: UCEs do corpus, na ordem do ``uce_meta.csv``. As UCEs de uma
            UCI ficam juntas, e a seção da UCI usa as variáveis da primeira.
        classes: classe de cada UCE da matriz, 0 para a que saiu da
            classificação. UCE ausente entra como "Fora da matriz".
        rotulos: rótulo sugerido de cada classe; classe sem rótulo ou com
            rótulo vazio aparece como ``SEM_ROTULO``.

    Returns:
        O documento HTML, com CSS embutido, sem JavaScript e sem recurso
        externo, terminado em quebra de linha.
    """
    contagem = contar_por_selo(uces, classes)
    partes = [
        "<!DOCTYPE html>",
        '<html lang="pt-BR">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{_esc(TITULO)}</title>",
        f"<style>{_css()}</style>",
        "</head>",
        "<body>",
        f"<h1>{_esc(TITULO)}</h1>",
        f'<p class="aviso">{_esc(AVISO_DO_CORPUS)}</p>',
        *_legenda(contagem, rotulos),
        *_secoes(uces, classes),
        "</body>",
        "</html>",
    ]
    return "\n".join(partes) + "\n"


def _esc(texto: str) -> str:
    """Escapa texto e atributo, aspas inclusive."""
    return html.escape(texto, quote=True)


def _escolher_fundos() -> Sequence[str]:
    """Fundos das classes: os originais, ou os tons claros da cor escolhida."""
    escolha = cores.escolha()
    if escolha.classes == cores.ORIGINAL.classes:
        return PALETA_DAS_CLASSES
    return cores.fazer_tons(escolha)["claro"]


def _css() -> str:
    """CSS fixo mais uma regra de fundo por cor da paleta e por categoria."""
    regras = [_CSS.strip()]
    for indice, cor in enumerate(_escolher_fundos(), start=1):
        regras.append(f".{CSS_DA_CLASSE.format(indice=indice)} "
                      f"{{ background: {cor}; }}")
    regras.append(f".{CSS_SEM_CLASSE} {{ background: {COR_SEM_CLASSE}; }}")
    regras.append(f".{CSS_FORA_DA_MATRIZ} {{ background: {COR_FORA_DA_MATRIZ}; "
                  "border: 2px dashed #000000; }")
    return "\n" + "\n".join(regras) + "\n"


def _legenda(contagem: Counter[int | None], rotulos: Mapping[int, str]) -> list[str]:
    """Tabela da legenda: cada classe, a classe 0 e a UCE fora da matriz."""
    classes = sorted({c for c in contagem if c is not None and c > 0} | {
        c for c in rotulos if c > 0})
    linhas = [
        "<h2>Legenda</h2>",
        f"<p>{_esc(NOTA_DA_COR)}</p>",
        '<table class="legenda">',
        "<tr>" + "".join(f"<th>{_esc(c)}</th>" for c in CABECALHO_DA_LEGENDA)
        + "</tr>",
    ]
    itens: list[tuple[int | None, str]] = [
        (c, rotulos.get(c) or SEM_ROTULO) for c in classes]
    itens += [(CLASSE_SEM_CLASSE, DESCRICAO_SEM_CLASSE),
              (None, DESCRICAO_FORA_DA_MATRIZ)]
    for classe, descricao in itens:
        linhas.append(
            f'<tr><td><span class="selo {classe_css(classe)}">'
            f"{_esc(selo(classe))}</span></td><td>{_esc(descricao)}</td>"
            f"<td>{contagem.get(classe, 0)}</td></tr>")
    linhas.append("</table>")
    return linhas


def _secoes(uces: Sequence[UceDoCorpus], classes: Mapping[str, int]) -> list[str]:
    """Uma seção por UCI, com as UCEs na ordem recebida."""
    linhas: list[str] = []
    uci_atual: str | None = None
    for uce in uces:
        if uce.uci_id != uci_atual:
            if uci_atual is not None:
                linhas.append("</section>")
            uci_atual = uce.uci_id
            variaveis = SEPARADOR_DE_VARIAVEIS.join(
                f"{nome}: {valor}" for nome, valor in uce.variaveis)
            linhas += [
                '<section class="uci">',
                f'<h2 class="uci-id">{_esc(uce.uci_id)}</h2>',
                f'<p class="variaveis">{_esc(variaveis)}</p>',
            ]
        classe = classes.get(uce.uce_id)
        linhas.append(
            f'<div class="uce {classe_css(classe)}" data-uce="{_esc(uce.uce_id)}">'
            f'<span class="selo">{_esc(selo(classe))}</span>'
            f'<span class="uce-id">{_esc(uce.uce_id)}</span>'
            f'<span class="texto">{_esc(uce.texto)}</span></div>')
    if uci_atual is not None:
        linhas.append("</section>")
    return linhas
