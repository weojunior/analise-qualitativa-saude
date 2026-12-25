"""Gráficos das classes, dos grupos, dos tópicos e da busca no contexto.

Cada figura desenha o que a etapa já gravou em CSV, sem conta nova. A escolha e
a ordem do que entra ficam em funções puras (``escolher_*``), e o desenho segue o
padrão de ``figuras.py``. Corte de quantidade sai escrito na nota da figura.

As funções ``desenhar_*`` apagam a figura anterior antes de tudo. Sem o que
desenhar, elas não gravam nada e devolvem a frase do aviso.

O módulo não usa o pandas e roda sozinho, para o ambiente dos embeddings, que não
tem o matplotlib::

    python -m labiialex_pipeline.figuras_classes PASTA_DOS_EMBEDDINGS
"""

from __future__ import annotations

import csv
import math
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import patheffects
from matplotlib.ticker import FuncFormatter, MaxNLocator

from .figuras import (
    ALTURA_DA_BARRA, ALTURA_MAXIMA, COR_ABAIXO, COR_ACIMA, COR_PRINCIPAL, CORPO,
    CORPO_MENOR, GRADE, LARGURA_DA_PAGINA, LARGURA_MEDIA, TINTA,
    TINTA_SECUNDARIA, Barra, anotar, barra_de_cor, cor, desenhar_barras,
    desenhar_calor, encurtar, escrever_numero, estilo, figura_de_paineis, nova,
    quebrar_nome, salvar, usar_virgula)
from .interpretacao.base import achar_topicos_sem_uso

#: Nomes das figuras, na pasta de cada etapa.
FIGURA_DAS_PALAVRAS = "palavras_das_classes.png"
FIGURA_DOS_PARES = "estabilidade_pares.png"
FIGURA_DOS_TOPICOS = "lda_palavras.png"
FIGURA_DA_SEMELHANCA = "topicos_embeddings_similaridade.png"
TABELA_DA_SEMELHANCA = "topicos_embeddings_similaridade.csv"
TABELA_DOS_ROTULOS = "topicos_embeddings_rotulos.csv"

ACIMA, ABAIXO = "+", "-"
#: Painéis lado a lado e no total, para a letra não encolher.
COLUNAS_DE_PAINEIS = 3
MAX_PAINEIS = 15
#: Barras por painel, quando a altura da página deixa.
MAX_FORMAS = 10
MAX_FORMAS_COM_SENTIDO = 15
MIN_FORMAS = 4
#: Altura de um painel fora das barras, e a do eixo com a nota, em polegadas.
ALTURA_FORA_DAS_BARRAS = 0.70
ALTURA_DO_RODAPE = 0.95
#: Parte das barras de um painel que fica para as formas evitadas.
PARTE_DAS_EVITADAS = 1 / 3
#: Com barra nos dois sentidos, o painel é mais largo e cabem menos.
COLUNAS_COM_SENTIDO = 2
MAX_PAINEIS_COM_SENTIDO = 10
#: Letras por linha do nome do grupo no alto do painel, em até duas linhas, e a
#: altura que a segunda pede, em polegadas.
MAX_TITULO = 32
ALTURA_DA_SEGUNDA_LINHA = 0.15
#: Letras por linha do nome do grupo à esquerda, em até duas linhas.
MAX_NOME_DA_LINHA = 30
#: Letras do nome do documento, que fica numa linha só.
MAX_NOME_DO_DOCUMENTO = 45
#: Maior escore que a conta distingue de zero: -log10 de 1e-300.
TETO_DO_ESCORE = 300.0
#: Quanto a barra do escore no teto passa da maior das outras.
SOBRA_DO_TETO = 1.15
#: Largura média da letra do nome da forma e da do valor, em polegadas, e a do
#: espaço entre dois painéis. Dão a área que sobra para as barras.
LARGURA_DA_LETRA = 0.062
LARGURA_DO_ALGARISMO = 0.052
ESPACO_ENTRE_PAINEIS = 0.25
#: Linhas de uma tabela de grupos e de documentos que cabem na página.
MAX_GRUPOS = 25
MAX_DOCUMENTOS = 35
ALTURA_DA_LINHA = 0.22
ALTURA_DA_CELULA = 0.32
#: Letras do rótulo da linha no mapa de calor dos tópicos por sentido.
MAX_ROTULO_DO_TOPICO = 40
#: Tópicos no mapa de calor, e até quantos o número cabe na célula.
MAX_TOPICOS = 25
MAX_COLUNAS_COM_NUMERO = 16

SEM_PALAVRAS = (
    "nenhuma classe tem palavra acima do esperado. A figura das palavras de cada "
    "classe não foi gravada.")
SEM_PARES = (
    "a estabilidade não tem nenhum par de classes com proporção. A figura dos "
    "pares não foi gravada.")
SEM_ESPECIFICIDADES = (
    "nenhuma palavra passa do corte nas especificidades de {variavel}. A figura "
    "dessa variável não foi gravada.")
SEM_TOPICOS = "a LDA não tem palavras por tópico. A figura não foi gravada."
SEM_TOPICO_EM_USO = (
    "nenhum tópico da LDA tem palavra que chegue a uma ocorrência. A figura não foi "
    "gravada.")
SEM_SEMELHANCA = (
    "não há par de tópicos para comparar. A figura da semelhança entre os "
    "tópicos não foi gravada.")

Linha = Mapping[str, Any]


# comum ------------------------------------------------------------------------

def contar_formas_por_painel(
    paineis: int, maximo: int = MAX_FORMAS, colunas: int = COLUNAS_DE_PAINEIS,
) -> int:
    """Diz quantas barras cabem em cada painel sem a figura passar da página.

    Args:
        paineis: quantos painéis a figura tem.
        maximo: quantas barras bastam para a leitura.
        colunas: painéis lado a lado.

    Returns:
        De ``MIN_FORMAS`` a ``maximo``.
    """
    linhas = max(1, math.ceil(paineis / colunas))
    altura = (ALTURA_MAXIMA - ALTURA_DO_RODAPE) / linhas - ALTURA_FORA_DAS_BARRAS
    return min(maximo, max(MIN_FORMAS, int(altura / ALTURA_DA_BARRA)))


def abreviar_nomes(nomes: Sequence[str], maximo: int) -> list[str]:
    """Encurta os nomes sem deixar dois iguais.

    Args:
        nomes: nomes diferentes entre si.
        maximo: letras de cada um.

    Returns:
        Os nomes, na ordem. Os que ficariam iguais perdem o meio em vez do fim,
        que é onde costuma estar a diferença, e em último caso ganham um número.
    """
    curtos = [encurtar(nome, maximo) for nome in nomes]
    metade = maximo // 2
    sem_meio = [curto if curtos.count(curto) == 1 else
                f"{nome[:maximo - metade - 1].rstrip()}\u2026{nome[-metade:].lstrip()}"
                for nome, curto in zip(nomes, curtos)]
    return [curto if sem_meio.count(curto) == 1 else f"{curto} ({i})"
            for i, curto in enumerate(sem_meio, start=1)]


def escrever_em_duas_linhas(nomes: Sequence[str], largura: int) -> list[str]:
    """Quebra os nomes em até duas linhas sem deixar dois iguais.

    Args:
        nomes: nomes diferentes entre si.
        largura: letras de cada linha.

    Returns:
        Os nomes, na ordem. Os que ficariam iguais em duas linhas saem numa só, por
        ``abreviar_nomes``.
    """
    em_duas = [quebrar_nome(nome, largura) for nome in nomes]
    return [nome if em_duas.count(nome) == 1 else curto
            for nome, curto in zip(em_duas, abreviar_nomes(nomes, largura))]


def _contar(numero: int, singular: str, plural: str) -> str:
    return f"{numero} {singular if numero == 1 else plural}"


def _dizer_corte(mostrados: int, total: int, quais: str) -> str:
    """Frase do corte, ou nada quando a figura mostra tudo."""
    if mostrados >= total:
        return ""
    return f" A figura mostra {mostrados} de {total} {quais}."


# palavras das classes -----------------------------------------------------------

def escolher_palavras_das_classes(
    linhas: Sequence[Linha],
) -> dict[int, list[Barra]]:
    """Escolhe as formas de maior qui-quadrado de cada classe.

    Args:
        linhas: linhas do ``characteristic_terms.csv``.

    Returns:
        Por classe, as barras da maior para a menor. A classe sem forma de sinal
        ``+`` não entra.
    """
    por_classe: dict[int, list[Barra]] = {}
    for linha in linhas:
        if linha["sinal"] == ACIMA:
            valor = float(linha["qui2"])
            por_classe.setdefault(int(linha["classe"]), []).append(Barra(
                str(linha["forma"]), valor,
                f"{escrever_numero(valor)} ({linha['n_classe']})"))
    classes = sorted(por_classe)[:MAX_PAINEIS]
    quantas = contar_formas_por_painel(len(classes))
    return {classe: sorted(por_classe[classe], key=lambda b: -b.valor)[:quantas]
            for classe in classes}


def desenhar_palavras_das_classes(
    caminho: Path, linhas: Sequence[Linha], n_classes: int,
) -> str | None:
    """Grava um painel por classe, com as formas de maior qui-quadrado.

    O nome que a pessoa dá à classe vem depois desta etapa, então o painel diz
    "Classe k", na cor que a classe tem nas outras figuras.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        linhas: linhas do ``characteristic_terms.csv``.
        n_classes: classes da CHD, que dão a cor de cada uma.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    caminho.unlink(missing_ok=True)
    escolhidas = escolher_palavras_das_classes(linhas)
    if not escolhidas:
        return SEM_PALAVRAS
    quantas = contar_formas_por_painel(len(escolhidas))
    nota = (f"Só palavras mais presentes na classe que o esperado, até {quantas} por "
            "classe. O qui-quadrado mede quanto a presença se afasta do esperado. "
            "Entre parênteses, os trechos da classe com a palavra.")
    com_forma = {int(linha["classe"]) for linha in linhas if linha["sinal"] == ACIMA}
    sem_forma = [str(c) for c in range(1, n_classes + 1) if c not in com_forma]
    if sem_forma:
        nota += f" Sem palavra acima do esperado: classe {', '.join(sem_forma)}."
    nota += _dizer_corte(len(escolhidas), len(com_forma), "classes, as primeiras")
    figura_de_paineis(
        caminho, {f"Classe {c}": barras for c, barras in escolhidas.items()},
        "qui-quadrado da palavra na classe", nota,
        cores={f"Classe {c}": cor(c - 1, n_classes) for c in escolhidas})
    return None


# estabilidade por par -----------------------------------------------------------

def montar_pares(
    pares: Mapping[tuple[int, int], float | None],
) -> tuple[list[int], np.ndarray]:
    """Põe a proporção de cada par na metade de baixo de uma matriz.

    Args:
        pares: proporção de cada par de classes, a própria classe incluída.

    Returns:
        As classes e a matriz, com ``nan`` no que falta e na metade de cima.
    """
    classes = sorted({classe for par in pares for classe in par})
    lugar = {classe: i for i, classe in enumerate(classes)}
    matriz = np.full((len(classes), len(classes)), np.nan)
    for (a, b), valor in pares.items():
        if valor is not None:
            i, j = sorted((lugar[a], lugar[b]))
            matriz[j, i] = valor
    return classes, matriz


def desenhar_pares(
    caminho: Path, pares: Mapping[tuple[int, int], float | None], n_rodadas: int,
) -> str | None:
    """Grava o mapa de calor da estabilidade por par de classes.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        pares: o que o ``estabilidade_pares.csv`` guarda.
        n_rodadas: repetições com parte dos trechos.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    caminho.unlink(missing_ok=True)
    classes, matriz = montar_pares(pares)
    if not np.isfinite(matriz).any():
        return SEM_PARES
    nota = (
        f"Em {n_rodadas} repetições com parte dos trechos, proporção média das vezes "
        "em que dois trechos ficaram juntos, contadas só as repetições em que os "
        "dois foram classificados. Na diagonal, os dois são da mesma classe, e "
        "perto de 1 ela se repete. Fora dela, são de classes diferentes, e perto de "
        "0 as duas não se misturam.")
    if any(valor is None for valor in pares.values()):
        nota += " Célula vazia: nenhum par de trechos comparado."
    lado = len(classes) * ALTURA_DA_CELULA + 0.5
    with estilo():
        fig, ax = nova(LARGURA_MEDIA, max(1.6, lado) + 0.8)
        # o número da classe basta na coluna, e o nome inteiro fica na linha
        imagem = desenhar_calor(ax, matriz, [f"Classe {c}" for c in classes],
                                [str(c) for c in classes], maximo=1.0)
        ax.set_xlabel("classe")
        barra_de_cor(fig, imagem, ax, "proporção")
        anotar(fig, nota)
        salvar(fig, caminho)
    return None


# especificidades ----------------------------------------------------------------

def _passa_do_teto(linha: Linha) -> bool:
    """Diz se o escore é infinito ou maior do que a conta distingue."""
    escore = float(linha["score"])
    return not math.isfinite(escore) or escore >= TETO_DO_ESCORE


def _montar_barra_do_escore(linha: Linha, teto: float) -> Barra:
    """Barra com sinal. A do escore que passa do teto vai até ``teto``."""
    if _passa_do_teto(linha):
        valor, numero = teto, f"\u2265 {TETO_DO_ESCORE:.0f}"
    else:
        valor = float(linha["score"])
        numero = escrever_numero(valor)
    return Barra(str(linha["form"]), -valor if linha["sign"] == ABAIXO else valor,
                 f"{numero} ({linha['observed']})")


def escolher_especificidades(linhas: Sequence[Linha]) -> dict[str, list[Barra]]:
    """Escolhe, por grupo, as formas mais específicas e as evitadas.

    O lugar que um dos sentidos não usa passa para o outro.

    Args:
        linhas: linhas do CSV das especificidades.

    Returns:
        Por grupo, as barras ``+`` da maior para a menor e, embaixo, as ``-``,
        com a mais evitada na ponta. Com grupos demais, ficam os de maior escore.
    """
    teto = SOBRA_DO_TETO * max(
        (float(li["score"]) for li in linhas if not _passa_do_teto(li)),
        default=TETO_DO_ESCORE)
    grupos: dict[str, list[Barra]] = {}
    for linha in linhas:
        grupos.setdefault(str(linha["part"]), []).append(
            _montar_barra_do_escore(linha, teto))
    maiores = sorted(
        grupos, key=lambda g: -max(abs(b.valor) for b in grupos[g])
    )[:MAX_PAINEIS_COM_SENTIDO]
    quantas = contar_formas_por_painel(
        len(maiores), MAX_FORMAS_COM_SENTIDO, COLUNAS_COM_SENTIDO)
    escolhidos = {}
    for grupo in (g for g in grupos if g in maiores):
        barras = sorted(grupos[grupo], key=lambda b: -abs(b.valor))
        acima = [b for b in barras if b.valor > 0]
        abaixo = [b for b in barras if b.valor < 0]
        para_baixo = min(len(abaixo), max(
            int(quantas * PARTE_DAS_EVITADAS), quantas - len(acima)))
        escolhidos[grupo] = [*acima[:quantas - para_baixo],
                             *reversed(abaixo[:para_baixo])]
    return escolhidos


def desenhar_especificidades(
    caminho: Path, variavel: str, linhas: Sequence[Linha],
) -> str | None:
    """Grava um painel por grupo da variável, com as formas dos dois sentidos.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        variavel: nome da variável, para o aviso.
        linhas: linhas do CSV das especificidades.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    caminho.unlink(missing_ok=True)
    grupos = escolher_especificidades(linhas)
    if not grupos:
        return SEM_ESPECIFICIDADES.format(variavel=variavel)
    nota = (
        "O escore mostra como é pequena a chance de uma diferença assim ou maior, se "
        "a palavra se distribuísse ao acaso entre os grupos. Escore 2 é uma chance "
        "em 100, e 3, uma em 1.000. Só entram escores a partir de 2. Até "
        f"{max(map(len, grupos.values()))} palavras por grupo. Entre parênteses, os "
        "trechos do grupo com a palavra.")
    if any(_passa_do_teto(linha) for linha in linhas):
        nota += (f" A conta não distingue escore acima de {TETO_DO_ESCORE:.0f}, e a "
                 "barra dele vai até o fim da escala, sem proporção com as outras.")
    nota += _dizer_corte(len(grupos), len({str(li["part"]) for li in linhas}),
                         "grupos, os de maior escore")
    _figura_dos_dois_sentidos(caminho, grupos, nota)
    return None


def _limites_dos_dois_sentidos(
    barras: Sequence[Barra], largura: float,
) -> tuple[float, float]:
    """Limites do eixo com lugar para o número na ponta das barras.

    Args:
        barras: barras de todos os painéis.
        largura: largura da área das barras, em polegadas.

    Returns:
        O limite da esquerda e o da direita, iguais para todos os painéis.
    """
    lados = [[b for b in barras if b.valor < 0], [b for b in barras if b.valor > 0]]
    pontas = [max((abs(b.valor) for b in lado), default=0.0) for lado in lados]
    letras = [LARGURA_DO_ALGARISMO * (max(len(b.texto) for b in lado) + 1)
              if lado else 0.0 for lado in lados]
    escala = sum(pontas) / (largura - sum(letras))
    esquerda, direita = (ponta + escala * letra for ponta, letra in zip(pontas, letras))
    return -esquerda, direita


def _figura_dos_dois_sentidos(
    caminho: Path, grupos: Mapping[str, Sequence[Barra]], nota: str,
) -> None:
    """Painéis com a mesma escala, para a direita e para a esquerda."""
    colunas = min(COLUNAS_COM_SENTIDO, len(grupos))
    linhas = math.ceil(len(grupos) / colunas)
    maiores = max(len(barras) for barras in grupos.values())
    todas = [barra for barras in grupos.values() for barra in barras]
    largura = LARGURA_DA_PAGINA if colunas > 1 else LARGURA_MEDIA
    nome_mais_longo = max(len(encurtar(barra.rotulo)) for barra in todas)
    limites = _limites_dos_dois_sentidos(
        todas, largura / colunas - ESPACO_ENTRE_PAINEIS
        - LARGURA_DA_LETRA * nome_mais_longo)
    titulos = escrever_em_duas_linhas(list(grupos), MAX_TITULO)
    altura = linhas * (maiores * ALTURA_DA_BARRA + ALTURA_FORA_DAS_BARRAS
                       + ALTURA_DA_SEGUNDA_LINHA * any("\n" in t for t in titulos))
    sentidos = ((COR_ACIMA, "mais usadas que o esperado", 1),
                (COR_ABAIXO, "menos usadas que o esperado", -1))
    presentes = [(tinta, texto) for tinta, texto, lado in sentidos
                 if any(lado * barra.valor > 0 for barra in todas)]
    with estilo():
        fig, eixos = nova(
            largura, altura + ALTURA_DO_RODAPE, nrows=linhas, ncols=colunas,
            squeeze=False)
        for ax, titulo, barras in zip(eixos.flat, titulos, grupos.values()):
            desenhar_barras(
                ax, barras, [COR_ABAIXO if b.valor < 0 else COR_ACIMA for b in barras])
            # a mesma escala em todos, para as barras se compararem
            ax.set_xlim(limites)
            # o escore não tem sinal: o lado da barra é que diz o sentido
            ax.xaxis.set_major_formatter(
                FuncFormatter(lambda v, _: f"{abs(v):g}".replace(".", ",")))
            ax.set_ylim(maiores - 0.4, -0.6)
            ax.set_title(titulo)
        for ax in eixos.flat[len(grupos):]:
            ax.set_visible(False)
        fig.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c, _ in presentes],
                   [texto for _, texto in presentes], loc="outside upper left",
                   ncols=2, handlelength=1.0)
        anotar(fig, nota)
        salvar(fig, caminho)


# tópicos da LDA -----------------------------------------------------------------

def escolher_palavras_dos_topicos(linhas: Sequence[Linha]) -> dict[int, list[Barra]]:
    """Escolhe as palavras de maior peso de cada tópico.

    Args:
        linhas: linhas do ``lda_topics_py.csv``.

    Returns:
        Por tópico, as barras na ordem do posto. O tópico sem uso fica sem nenhuma,
        porque as palavras dele são só o desempate.
    """
    vazios = achar_topicos_sem_uso(linhas)
    por_topico: dict[int, list[Linha]] = {}
    for linha in linhas:
        por_topico.setdefault(int(linha["topico"]), []).append(linha)
    topicos = sorted(por_topico)[:MAX_PAINEIS]
    quantas = contar_formas_por_painel(len(topicos))
    return {topico: [
        Barra(str(li["forma"]), float(li["peso"]), escrever_numero(float(li["peso"])))
        for li in sorted(por_topico[topico], key=lambda li: int(li["rank"]))[:quantas]
        if topico not in vazios]
        for topico in topicos}


def desenhar_palavras_dos_topicos(
    caminho: Path, linhas: Sequence[Linha],
) -> str | None:
    """Grava um painel por tópico da LDA, com as palavras de maior peso.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        linhas: linhas do ``lda_topics_py.csv``.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    caminho.unlink(missing_ok=True)
    topicos = escolher_palavras_dos_topicos(linhas)
    if not topicos:
        return SEM_TOPICOS
    if not any(topicos.values()):
        return SEM_TOPICO_EM_USO
    total = max(int(linha["topico"]) for linha in linhas)
    nota = (
        "O peso é quantas vezes o modelo pôs a palavra no tópico, mais um valor fixo "
        "e pequeno. A mesma palavra pode pesar em mais de um tópico. Até "
        f"{max(map(len, topicos.values()))} palavras por tópico.")
    nota += _dizer_corte(len(topicos), total, "tópicos, os primeiros")
    if not all(topicos.values()):
        nota += " Sem uso: nenhuma palavra chega a uma ocorrência no tópico."
    titulos = {t: f"Tópico {t}" if barras else f"Tópico {t} (sem uso)"
               for t, barras in topicos.items()}
    figura_de_paineis(
        caminho, {titulos[t]: barras for t, barras in topicos.items()},
        "peso da palavra no tópico", nota,
        cores={titulos[t]: cor(t - 1, total) for t in topicos})
    return None


def calcular_media_por_grupo(
    pesos: np.ndarray, grupos: Sequence[str | None],
) -> list[tuple[str, int, np.ndarray]]:
    """Calcula o peso médio de cada tópico em cada grupo.

    Args:
        pesos: um documento por linha e um tópico por coluna.
        grupos: grupo de cada documento, ou None sem valor na variável.

    Returns:
        Por grupo, em ordem alfabética, o nome, os documentos e as médias.
    """
    nomes = sorted({grupo for grupo in grupos if grupo is not None})
    saida = []
    for nome in nomes:
        dele = pesos[[grupo == nome for grupo in grupos]]
        saida.append((nome, len(dele), dele.mean(axis=0)))
    return saida


def desenhar_topicos_por_grupo(
    caminho: Path, medias: Sequence[tuple[str, int, np.ndarray]], unidade: str,
    sem_valor: int = 0,
) -> None:
    """Grava o mapa de calor do peso médio dos tópicos em cada grupo.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        medias: ``calcular_media_por_grupo``, com pelo menos um grupo.
        unidade: o que o n conta, no plural.
        sem_valor: quantos ficaram fora por não ter valor na variável.
    """
    caminho.unlink(missing_ok=True)
    maiores = sorted(medias, key=lambda m: -m[1])[:MAX_GRUPOS]
    nomes = {nome for nome, _, _ in maiores}
    mostrados = [media for media in medias if media[0] in nomes]
    inteira = np.array([pesos for _, _, pesos in mostrados])
    matriz = inteira[:, :MAX_TOPICOS]
    n_topicos = matriz.shape[1]
    nota = ("Peso médio de cada tópico no grupo. Os pesos de um grupo somam 1. O n é "
            f"o número de {unidade}.")
    if sem_valor:
        nota += f" Fora da conta, sem valor na variável: {sem_valor}."
    nota += _dizer_corte(len(mostrados), len(medias), "grupos, os maiores")
    nota += _dizer_corte(n_topicos, inteira.shape[1], "tópicos, os primeiros")
    curtos = escrever_em_duas_linhas(
        [nome for nome, _, _ in mostrados], MAX_NOME_DA_LINHA)
    with estilo():
        fig, ax = nova(
            LARGURA_MEDIA if n_topicos <= COLUNAS_DE_PAINEIS * 2
            else LARGURA_DA_PAGINA,
            max(1.0, len(mostrados) * ALTURA_DA_CELULA) + 1.2)
        imagem = desenhar_calor(
            ax, matriz, curtos,
            [str(t) for t in range(1, n_topicos + 1)], maximo=1.0,
            escrever=n_topicos <= MAX_COLUNAS_COM_NUMERO)
        ax.set_yticks(ax.get_yticks(), [
            f"{nome} (n = {n})" for nome, (_, n, _) in zip(curtos, mostrados)])
        ax.set_xlabel("tópico")
        barra_de_cor(fig, imagem, ax, "peso médio")
        anotar(fig, nota)
        salvar(fig, caminho)


# palavra no contexto ------------------------------------------------------------

def situar_ocorrencias(
    posicoes: Mapping[str, Sequence[int]], tamanhos: Mapping[str, int],
) -> dict[str, list[float]]:
    """Leva a posição de cada ocorrência a 0 a 100% do documento dela.

    Args:
        posicoes: por documento, a posição de cada ocorrência, contada de 0.
        tamanhos: palavras de cada documento, na ordem do corpus.

    Returns:
        Por documento com ocorrência, na ordem do corpus, a posição do meio da
        palavra. Com documentos demais, ficam os de mais ocorrências.
    """
    com = [doc for doc in tamanhos if posicoes.get(doc)]
    maiores = set(sorted(com, key=lambda d: -len(posicoes[d]))[:MAX_DOCUMENTOS])
    return {doc: [min(100.0, 100 * (p + 0.5) / tamanhos[doc]) for p in posicoes[doc]]
            for doc in com if doc in maiores}


def desenhar_ocorrencias(
    caminho: Path, posicoes: Mapping[str, Sequence[int]], tamanhos: Mapping[str, int],
) -> bool:
    """Grava a faixa de cada documento, com um traço por ocorrência.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        posicoes: por documento, a posição de cada ocorrência, contada de 0.
        tamanhos: palavras de cada documento, na ordem do corpus.

    Returns:
        False sem nenhuma ocorrência, que a etapa já avisa.
    """
    caminho.unlink(missing_ok=True)
    faixas = situar_ocorrencias(posicoes, tamanhos)
    if not faixas:
        return False
    com = sum(1 for doc in tamanhos if posicoes.get(doc))
    nota = ("Cada linha é um documento inteiro, do começo (0%) ao fim (100%), "
            "qualquer que seja o tamanho dele. Cada traço é uma ocorrência. À "
            "direita, as ocorrências do documento.")
    if com < len(tamanhos):
        nota += " " + _contar(
            len(tamanhos) - com, "documento não tem", "documentos não têm"
        ) + " ocorrência e não aparece" + ("m" if len(tamanhos) - com > 1 else "") + "."
    nota += _dizer_corte(len(faixas), com,
                         "documentos com ocorrência, os que têm mais")
    with estilo():
        fig, ax = nova(LARGURA_DA_PAGINA, len(faixas) * ALTURA_DA_LINHA + 1.25)
        ax.hlines(range(len(faixas)), 0, 100, color=GRADE, lw=5)
        for y, lugares in enumerate(faixas.values()):
            ax.vlines(lugares, y - 0.32, y + 0.32, color=COR_PRINCIPAL, lw=0.9)
            ax.annotate(str(len(lugares)), (1, y), xycoords=("axes fraction", "data"),
                        xytext=(6, 0), textcoords="offset points", va="center",
                        fontsize=CORPO, color=TINTA)
        ax.annotate("ocorrências", (1, 1), xycoords="axes fraction", xytext=(6, 2),
                    textcoords="offset points", ha="right", va="bottom",
                    fontsize=CORPO_MENOR, color=TINTA_SECUNDARIA)
        ax.set_xlim(0, 100)
        ax.set_ylim(len(faixas) - 0.4, -0.6)
        ax.set_yticks(range(len(faixas)), abreviar_nomes(
            list(faixas), MAX_NOME_DO_DOCUMENTO))
        ax.set_xticks(range(0, 101, 25), [f"{p}%" for p in range(0, 101, 25)])
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        ax.set_xlabel("posição no documento")
        anotar(fig, nota)
        salvar(fig, caminho)
    return True


# tópicos por sentido ------------------------------------------------------------

def montar_semelhanca(
    pares: Sequence[Linha], rotulos: Sequence[Linha],
) -> tuple[list[str], np.ndarray]:
    """Põe o cosseno de cada par de tópicos na metade de baixo de uma matriz.

    Args:
        pares: linhas do ``topicos_embeddings_similaridade.csv``.
        rotulos: linhas do ``topicos_embeddings_rotulos.csv``.

    Returns:
        O nome de cada tópico, com o número na frente, e a matriz.
    """
    nomes = {int(linha["topico"]): str(linha["rotulo"] or "").strip()
             for linha in rotulos}
    topicos = sorted({int(par[c]) for par in pares for c in ("topico_a", "topico_b")})
    lugar = {topico: i for i, topico in enumerate(topicos)}
    matriz = np.full((len(topicos), len(topicos)), np.nan)
    for par in pares:
        i, j = sorted((lugar[int(par["topico_a"])], lugar[int(par["topico_b"])]))
        matriz[j, i] = float(par["cosseno"])
    return [f"{t}. {nomes[t]}" if nomes.get(t) else f"Tópico {t}"
            for t in topicos], matriz


def desenhar_semelhanca(
    caminho: Path, pares: Sequence[Linha], rotulos: Sequence[Linha],
) -> str | None:
    """Grava o mapa de calor da semelhança entre os tópicos por sentido.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        pares: linhas do ``topicos_embeddings_similaridade.csv``.
        rotulos: linhas do ``topicos_embeddings_rotulos.csv``.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    caminho.unlink(missing_ok=True)
    nomes, matriz = montar_semelhanca(pares, rotulos)
    if not np.isfinite(matriz).any():
        return SEM_SEMELHANCA
    total = len(nomes)
    nomes, matriz = nomes[:MAX_TOPICOS], matriz[:MAX_TOPICOS, :MAX_TOPICOS]
    # o primeiro tópico não tem linha embaixo da diagonal, nem o último coluna
    matriz = matriz[1:, :-1]
    numeros = [str(i) for i in range(1, len(nomes))]
    with estilo():
        largura = LARGURA_DA_PAGINA if len(matriz) > 2 else LARGURA_MEDIA
        fig, ax = nova(largura, max(0.6, len(matriz) * ALTURA_DA_CELULA) + 1.1)
        imagem = desenhar_calor(
            ax, matriz, [""] * len(matriz), numeros,
            minimo=min(0.0, float(np.nanmin(matriz))), maximo=1.0,
            escrever=len(matriz) <= MAX_COLUNAS_COM_NUMERO)
        ax.set_yticks(ax.get_yticks(), [
            encurtar(nome, MAX_ROTULO_DO_TOPICO) for nome in nomes[1:]])
        ax.set_xlabel("tópico")
        barra_de_cor(fig, imagem, ax, "cosseno")
        anotar(fig, (
            "Cosseno entre os centros dos tópicos, medida de semelhança. Perto de "
            "1, os trechos dos dois têm sentido parecido. As palavras são as do "
            "rótulo sugerido. Tópico só "
            f"com coluna: {encurtar(nomes[0], MAX_ROTULO_DO_TOPICO)}."
            + _dizer_corte(len(nomes), total, "tópicos, os primeiros")))
        salvar(fig, caminho)
    return None


def _ler_linhas(caminho: Path) -> list[dict[str, str]]:
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.DictReader(arquivo, delimiter=";"))


def desenhar_pasta_dos_embeddings(pasta: Path) -> str | None:
    """Grava a figura da semelhança a partir dos CSV da etapa.

    Args:
        pasta: pasta ``embeddings`` da rodada.

    Returns:
        O aviso de que não há o que desenhar, ou None.
    """
    return desenhar_semelhanca(
        pasta / FIGURA_DA_SEMELHANCA, _ler_linhas(pasta / TABELA_DA_SEMELHANCA),
        _ler_linhas(pasta / TABELA_DOS_ROTULOS))


# teste do número de classes -----------------------------------------------------

#: Medida do teste, título do painel, casas decimais e se vai de 0 a 1.
MEDIDAS_DO_TESTE: tuple[tuple[str, str, int, bool], ...] = (
    ("estabilidade", "Estabilidade", 2, True),
    ("rand", "Concordância com o R", 2, True),
    ("menor_classe", "Trechos na menor classe", 0, False),
    ("percentual_classificado", "Trechos classificados (%)", 0, False),
)
ALTURA_DO_TESTE = 4.4
#: Parte da escala em que não cabe um número embaixo do ponto.
PERTO_DO_EIXO = 0.15
#: Contorno que separa o número da linha que passa por ele.
CONTORNO = [patheffects.withStroke(linewidth=2.5, foreground="white")]
FOLGA_DA_ESCALA = 1.22


def escolher_medidas_do_teste(
    valores: Sequence[Linha],
) -> tuple[list[Linha], dict[str, list[tuple[int, float]]]]:
    """Separa os testes que se comparam e as medidas que eles têm.

    Args:
        valores: um item por número de classes testado.

    Returns:
        Os testes da preparação atual e, por medida que pelo menos um deles tem,
        o número de classes pedido e o valor.
    """
    atuais = [v for v in valores if not v.get("desatualizado")]
    medidas = {}
    for nome, *_ in MEDIDAS_DO_TESTE:
        pontos = [(int(v["k"]), float(v[nome])) for v in atuais
                  if v.get(nome) is not None]
        if pontos:
            medidas[nome] = pontos
    return atuais, medidas


def _e_vale(valores: Sequence[float], i: int) -> bool:
    """Diz se a linha só sobe a partir do ponto, e o número cabe embaixo dele."""
    vizinhos = [*valores[max(i - 1, 0):i], *valores[i + 1:i + 2]]
    return (bool(vizinhos) and min(vizinhos) >= valores[i]
            and max(vizinhos) > valores[i])


def desenhar_teste_de_classes(caminho: Path, valores: Sequence[Linha]) -> bool:
    """Grava as medidas de cada número de classes testado, lado a lado.

    Args:
        caminho: arquivo PNG. O anterior é apagado.
        valores: um item por número testado, com ``k``, ``n_classes`` e as
            medidas. A medida que falta interrompe a linha.

    Returns:
        False quando não há medida da preparação atual.
    """
    caminho.unlink(missing_ok=True)
    atuais, medidas = escolher_medidas_do_teste(valores)
    if not medidas:
        return False
    nota = ("Estabilidade e concordância com o R: perto de 1 é melhor. A "
            "estabilidade mede quanto a divisão se repete com parte dos trechos.")
    if any(len(pontos) < len(atuais) for pontos in medidas.values()):
        nota += " Linha interrompida: medida que falta naquele número de classes."
    formaram = [f"{v['k']} (formou {v['n_classes']})" for v in atuais
                if v.get("n_classes") not in (None, v["k"])]
    if formaram:
        nota += f" Pedidas e não formadas: {', '.join(formaram)}."
    if len(atuais) < len(valores):
        nota += (" Fora da figura, por ser de antes da última preparação: "
                 + ", ".join(str(v["k"]) for v in valores if v.get("desatualizado"))
                 + ".")
    testados = [int(v["k"]) for v in atuais]
    colunas = min(2, len(medidas))
    linhas = math.ceil(len(medidas) / colunas)
    with estilo():
        fig, eixos = nova(LARGURA_DA_PAGINA, ALTURA_DO_TESTE * linhas / 2 + 0.3,
                          nrows=linhas, ncols=colunas, squeeze=False)
        presentes = [m for m in MEDIDAS_DO_TESTE if m[0] in medidas]
        for ax, (nome, titulo, casas, ate_um) in zip(eixos.flat, presentes):
            pontos = medidas[nome]
            ax.plot(testados, [dict(pontos).get(k, math.nan) for k in testados],
                    "o-", color=COR_PRINCIPAL, clip_on=False)
            maior = 1.0 if ate_um else max(max(v for _, v in pontos), 1.0)
            for i, (k, valor) in enumerate(pontos):
                # colado no eixo, o número cairia sobre os valores dele
                embaixo = (valor > maior * PERTO_DO_EIXO
                           and _e_vale([v for _, v in pontos], i))
                ax.annotate(escrever_numero(valor, casas), (k, valor),
                            xytext=(0, -6 if embaixo else 6),
                            textcoords="offset points", ha="center",
                            va="top" if embaixo else "bottom",
                            fontsize=CORPO_MENOR, color=TINTA, path_effects=CONTORNO)
            ax.set_ylim(min(0.0, min(v for _, v in pontos)), maior * FOLGA_DA_ESCALA)
            ax.set_xlim(min(testados) - 0.5, max(testados) + 0.5)
            ax.set_xticks(testados)
            ax.yaxis.set_major_locator(
                MaxNLocator(5, integer=not ate_um))
            usar_virgula(ax.yaxis)
            ax.grid(axis="y")
            ax.set_title(titulo)
            ax.set_xlabel("classes pedidas")
        for ax in eixos.flat[len(presentes):]:
            ax.set_visible(False)
        anotar(fig, nota)
        salvar(fig, caminho)
    return True


if __name__ == "__main__":
    if frase := desenhar_pasta_dos_embeddings(Path(sys.argv[1])):
        print(frase)
