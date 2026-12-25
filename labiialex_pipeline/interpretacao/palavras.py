"""Buscas, frequências, sequências e associações entre palavras."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from statistics import median_low
from typing import Any

from .base import (
    CORTE_DO_P,
    CORTE_DO_P_POR_EXTENSO,
    ERROS_DE_DADO,
    MAX_ITENS,
    PALAVRAS_DE_UM_TRECHO,
    Contexto,
    Interpretacao,
    Linha,
    SemDado,
    achar_extremos,
    citar,
    citar_grupos,
    contar,
    dizer_alcance,
    dizer_primeiros,
    escrever_decimal,
    escrever_inteiro,
    escrever_porcento,
    figura,
    juntar,
    juntar_ate,
    ler_inteiro,
    ler_real,
    ler_texto,
    montar,
)
from .grupos import avisar_grupo_de_um_documento
from ..nuvem_classes import achar_classe_tipica

ARQUIVO_PREPARADO = "prepared.json"
ARQUIVO_FORMAS = "forms.csv"
ARQUIVO_DO_PERFIL = "chd/characteristic_terms.csv"
#: Palavras mais usadas de que a nuvem colorida diz a classe.
MAIS_USADAS = 20
ARQUIVO_DOS_TEXTOS = "uce_texts.csv"
ARQUIVO_YAKE = "extras/yake_keyphrases.csv"
ARQUIVO_EXPRESSOES = "extras/expressoes_candidatas.csv"
ARQUIVO_PPMI = "extras/ppmi_pares.csv"
ARQUIVO_CONCEITOS = "extras/conceitos_frequencia.csv"
ARQUIVO_PARES_DE_CONCEITOS = "extras/conceitos_arestas.csv"
FIGURA_YAKE = "extras/yake_keyphrases.png"
FIGURA_PPMI = "extras/ppmi_pares.png"
FIGURA_CONCEITOS = "extras/conceitos_frequencia.png"
FIGURA_DA_REDE_DE_CONCEITOS = "extras/conceitos_rede.png"

#: Documentos a partir dos quais "veio de um só" quer dizer alguma coisa.
MIN_DOCUMENTOS = 3
#: Vezes a partir das quais a sequência entra na conta das que se repetem.
VEZES_QUE_REPETEM = 3
#: Vezes a partir das quais a palavra ao lado da buscada se repete.
VEZES_DO_RAMO = 2
#: Contagem que não sustenta interpretação de uma sequência.
CONTAGEM_BAIXA = 2
#: Proporção de trechos a partir da qual a palavra pouco separa assuntos.
METADE = 0.5
#: Palavras de menor associação citadas.
MAX_AFASTADAS = 2
MODO_REGEX = "regex"
SEQUENCIA_FORA_DA_FALA = (
    'A conta pula palavras como "e" e "de" e usa a forma de dicionário, então a '
    "sequência pode não estar assim na fala.")
#: Nome do arquivo por tamanho da sequência, como no ``run_extras.py``.
NOME_DO_NGRAMA: dict[int, str] = {2: "bigramas", 3: "trigramas"}
NOME_DO_INDICE: dict[str, str] = {
    "frequencia": "pela frequência", "pmi": "pelo PMI", "g2": "pelo G2"}
LADO_ALVO, LADO_REFERENCIA = "alvo", "referencia"
ESQUERDA, DIREITA = "left", "right"
_FILHO_DA_RAIZ = re.compile(r"^  (\S.*) \((\d+)\)$")
_RAIZ_DA_ARVORE = re.compile(r"^\[(.+)\] \((\d+)\)$")
_PALAVRA = re.compile(r"[^\W_]+(?:-[^\W_]+)*")

#: Primeiros ramos da árvore e a contagem de cada um, por lado.
Ramos = dict[str, list[tuple[str, float]]]


def _pares(linhas: Sequence[Linha], coluna: str, valor: str) -> list[tuple[str, float]]:
    return [(linha[coluna], ler_real(linha[valor])) for linha in linhas]


def _ler_variante(ctx: Contexto) -> str:
    if not ctx.variante:
        raise SemDado("sem variante")
    return ctx.variante


def _numero_da_variante(ctx: Contexto) -> int:
    """Lê o tamanho da sequência em "ngrams_n2"."""
    return ler_inteiro(_ler_variante(ctx).rpartition("_n")[2])


# KWIC -----------------------------------------------------------------------

def _busca(ctx: Contexto) -> tuple[str, Counter[str], int]:
    """Consulta, ocorrências por documento e número de documentos do corpus."""
    variante = _ler_variante(ctx)
    manifesto = f"kwic/manifesto_kwic_{variante}.json"
    consulta = ler_texto(ctx.ler_parametro(manifesto, "query"))
    artigo = ("pelo padrão" if ctx.ler_parametro(manifesto, "mode") == MODO_REGEX
              else "por")
    ocorrencias = Counter(ler_texto(linha["uci_id"]) for linha in
                          ctx.ler_tabela(f"kwic/kwic_{variante}.csv", "uci_id"))
    documentos = ler_inteiro(ctx.ler_objeto(ARQUIVO_PREPARADO)["n_uci"])
    return f'{artigo} "{consulta}"', ocorrencias, documentos


def _ocorrencias(ctx: Contexto) -> list[str]:
    consulta, por_documento, documentos = _busca(ctx)
    total = sum(por_documento.values())
    if total == 0:
        return [f"A busca {consulta} não achou nenhuma ocorrência. Confira a grafia e "
                "o acento."]
    frases = [f"A busca {consulta} achou "
              f"{contar(total, 'ocorrência')}, em "
              f"{dizer_alcance(len(por_documento), documentos)}."]
    if len(por_documento) > 1:
        maior = max(por_documento.values())
        frases.append("Nenhum documento tem mais de uma." if maior == 1 else
                      f"O documento com mais ocorrências tem "
                      f"{escrever_inteiro(maior)} delas.")
    return frases


def _busca_num_documento(ctx: Contexto) -> str | None:
    _, por_documento, documentos = _busca(ctx)
    total = sum(por_documento.values())
    if documentos < MIN_DOCUMENTOS or total < 2:
        return None
    if 2 * max(por_documento.values()) <= total:
        return None
    return ("Mais da metade das ocorrências vem de um documento só: o uso pode ser "
            "próprio dele.")


def _concentracao(ctx: Contexto) -> str | None:
    """Diz em quantos documentos cabe metade das ocorrências."""
    _, por_documento, _ = _busca(ctx)
    total, soma = sum(por_documento.values()), 0
    if len(por_documento) < MIN_DOCUMENTOS:
        return None
    for quantos, (_, vezes) in enumerate(por_documento.most_common(), start=1):
        soma += vezes
        if 2 * soma >= total:
            break
    quem = ("um documento só" if quantos == 1
            else f"{quantos} dos {escrever_inteiro(len(por_documento))} documentos")
    return f"Metade das ocorrências ou mais vem de {quem} da figura."


def interpretar_kwic(ctx: Contexto) -> Interpretacao:
    """Interpreta uma busca de palavra em contexto."""
    return montar(ctx, [_ocorrencias], [_busca_num_documento],
                  [figura(f"kwic/kwic_{ctx.variante}.png", _concentracao)])


# nuvem do corpus --------------------------------------------------------------

def _mais_usadas(ctx: Contexto) -> str:
    formas = _pares(ctx.ler_tabela(ARQUIVO_FORMAS), "forme", "frequencia")
    primeiras, vezes = achar_extremos(formas)
    if len(primeiras) > 1:
        return (f"As palavras mais usadas, empatadas, são "
                f"{juntar_ate([citar(p) for p in primeiras])}, com "
                f"{contar(int(vezes), 'vez', 'vezes')} cada uma.")
    ordem = sorted(formas, key=lambda par: -par[1])[:MAX_ITENS]
    partes = [f"{citar(forma)} ({escrever_inteiro(int(n))}"
              f"{' vezes' if i == 0 else ''})" for i, (forma, n) in enumerate(ordem)]
    return f"As palavras mais usadas são {juntar(partes)}."


def _alcance_da_mais_usada(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(ARQUIVO_FORMAS)
    primeiras, _ = achar_extremos(_pares(linhas, "forme", "frequencia"))
    trechos = next(ler_inteiro(li["n_uce"]) for li in linhas
                   if li["forme"] == primeiras[0])
    proporcao = trechos / ler_inteiro(ctx.ler_objeto(ARQUIVO_PREPARADO)["n_uce_total"])
    parte = escrever_porcento(100 * proporcao)
    frase = f"{citar(primeiras[0])} está em {parte} dos trechos."
    if proporcao > METADE:
        frase += (" Palavra presente em mais da metade dos trechos ajuda pouco a "
                  "separar assuntos.")
    return frase


def interpretar_wordcloud(ctx: Contexto) -> Interpretacao:
    """Interpreta a nuvem do corpus inteiro."""
    return montar(ctx, [_mais_usadas], [],
                  [figura("extras/wordcloud.png", _alcance_da_mais_usada)])


def _classes_das_mais_usadas(ctx: Contexto) -> str:
    tipica = achar_classe_tipica(
        (ler_inteiro(li["classe"]), li["forma"], ler_real(li["qui2"]), li["sinal"])
        for li in ctx.ler_tabela(ARQUIVO_DO_PERFIL))
    pares = _pares(ctx.ler_tabela(ARQUIVO_FORMAS), "forme", "frequencia")
    mais = [forma for forma, _ in sorted(pares, key=lambda p: -p[1])[:MAIS_USADAS]]
    contagem = Counter(tipica[forma] for forma in mais if forma in tipica)
    sem = len(mais) - contagem.total()
    maiores = sorted(contagem.items(), key=lambda par: (-par[1], par[0]))[:MAX_ITENS]
    partes = [f"{contar(n, 'é mais típica', 'são mais típicas')} da "
              f"{ctx.citar_classe(classe)}" for classe, n in maiores]
    if sem or not partes:
        partes.append(contar(sem, "não é típica", "não são típicas")
                      + " de nenhuma classe")
    return f"Das {len(mais)} palavras mais usadas, {juntar(partes)}."


def interpretar_wordcloud_classes(ctx: Contexto) -> Interpretacao:
    """Interpreta a nuvem do corpus pintada pelas classes."""
    return montar(ctx, [_mais_usadas], [], [
        figura("extras/wordcloud_classes.png", _classes_das_mais_usadas)])


# sequências --------------------------------------------------------------------

def _nome_do_ngrama(n: int) -> str:
    return NOME_DO_NGRAMA.get(n, f"{n}-gramas")


def _ngramas(ctx: Contexto) -> tuple[int, list[tuple[str, float]]]:
    n = _numero_da_variante(ctx)
    return n, _pares(ctx.ler_tabela(f"extras/{_nome_do_ngrama(n)}.csv"), "ngrama",
                     "frequencia")


def _sequencia_mais_repetida(ctx: Contexto) -> str | None:
    n, pares = _ngramas(ctx)
    primeiras, vezes = achar_extremos(pares)
    if vezes == 1:
        return "Nenhuma sequência se repete: cada uma aparece 1 vez."
    if vezes < VEZES_QUE_REPETEM:
        return None
    quantas = contar(int(vezes), "vez", "vezes")
    if n >= PALAVRAS_DE_UM_TRECHO:
        return f"A sequência mais repetida aparece {quantas}."
    if len(primeiras) > 1:
        lista = juntar_ate([citar(p) for p in primeiras])
        return (f"As sequências mais repetidas, empatadas, são {lista}, com {quantas} "
                "cada uma.")
    frase = f"A sequência mais repetida é {citar(primeiras[0])}, com {quantas}"
    ordem = sorted(pares, key=lambda par: -par[1])[1:MAX_ITENS]
    outras = [citar(p) for p, vezes in ordem if vezes >= VEZES_QUE_REPETEM]
    return f"{frase}, seguida de {juntar(outras)}." if outras else f"{frase}."


def _sequencias_repetidas(ctx: Contexto) -> str | None:
    _, pares = _ngramas(ctx)
    repetidas = sum(vezes >= VEZES_QUE_REPETEM for _, vezes in pares)
    if repetidas == len(pares):
        return None
    if repetidas == 0:
        if achar_extremos(pares)[1] == 1:
            return None
        return f"Nenhuma sequência aparece {VEZES_QUE_REPETEM} vezes ou mais."
    verbo = "aparece" if repetidas == 1 else "aparecem"
    return (f"Das {escrever_inteiro(len(pares))} sequências da lista, "
            f"{escrever_inteiro(repetidas)} {verbo} {VEZES_QUE_REPETEM} vezes ou mais.")


def _sequencia_rara(ctx: Contexto) -> str | None:
    _, pares = _ngramas(ctx)
    if achar_extremos(pares)[1] > CONTAGEM_BAIXA:
        return None
    return "Contagem tão baixa não sustenta interpretação."


def _sequencia_fora_da_fala(ctx: Contexto) -> str | None:
    return None if _numero_da_variante(ctx) < 2 else SEQUENCIA_FORA_DA_FALA


def _metade_das_sequencias(ctx: Contexto) -> str:
    _, pares = _ngramas(ctx)
    contagens = [int(vezes) for _, vezes in pares]
    if len(contagens) == 1:
        return "A tabela tem uma sequência só."
    quantas = escrever_inteiro(len(contagens))
    if len(set(contagens)) == 1:
        return (f"As {quantas} sequências da tabela aparecem "
                f"{contar(contagens[0], 'vez', 'vezes')} cada uma.")
    meio = median_low(contagens)
    ate = "1 vez" if meio == 1 else f"{escrever_inteiro(meio)} vezes ou menos"
    return f"Pelo menos metade das {quantas} sequências da tabela aparece {ate}."


def _figura_das_sequencias(ctx: Contexto) -> dict[str, list[str]]:
    nome = _nome_do_ngrama(_numero_da_variante(ctx))
    return figura(f"extras/{nome}.png", _metade_das_sequencias)(ctx)


def interpretar_ngrams(ctx: Contexto) -> Interpretacao:
    """Interpreta a lista de sequências de palavras."""
    return montar(ctx, [_sequencia_mais_repetida, _sequencias_repetidas],
                  [_sequencia_rara, _sequencia_fora_da_fala],
                  [_figura_das_sequencias])


def _pode_ter_nome(_: Contexto) -> str:
    return ("A lista pode trazer nome de pessoa que escapou da anonimização, então "
            "confira antes de publicar.")


def _contar_na_fala(ctx: Contexto, expressoes: Sequence[str]) -> dict[str, int]:
    """Conta as vezes de cada expressão no texto dos trechos."""
    textos = [" ".join(_PALAVRA.findall(linha["texto"].lower()))
              for linha in ctx.ler_tabela(ARQUIVO_DOS_TEXTOS, "texto")]
    vezes = {}
    for expressao in expressoes:
        procurada = " ".join(_PALAVRA.findall(expressao.lower()))
        if procurada:
            padrao = re.compile(rf"(?<!\S){re.escape(procurada)}(?!\S)")
            vezes[expressao] = sum(len(padrao.findall(texto)) for texto in textos)
    return vezes


def _expressoes_do_yake(ctx: Contexto) -> str:
    # no YAKE a pontuação menor é a melhor
    pares = [(expressao, -valor) for expressao, valor in
             _pares(ctx.ler_tabela(ARQUIVO_YAKE), "expressao", "score_yake")]
    vezes = _contar_na_fala(ctx, [expressao for expressao, _ in pares])
    citaveis = [par for par in pares if vezes.get(par[0], 0) >= VEZES_QUE_REPETEM]
    if not citaveis:
        return f"Nenhuma expressão da lista aparece {VEZES_QUE_REPETEM} vezes ou mais."
    return dizer_primeiros(
        f"Entre as que aparecem {VEZES_QUE_REPETEM} vezes ou mais, a mais bem colocada "
        "pelo YAKE",
        f"Entre as que aparecem {VEZES_QUE_REPETEM} vezes ou mais, as mais bem "
        "colocadas pelo YAKE", citaveis)


def _expressoes_de_uma_palavra(ctx: Contexto) -> str:
    expressoes = [ler_texto(linha["expressao"]) for linha in
                  ctx.ler_tabela(ARQUIVO_YAKE, "expressao")]
    if not expressoes:
        raise SemDado("sem expressões")
    simples = sum(len(expressao.split()) == 1 for expressao in expressoes)
    if simples == len(expressoes):
        return "Todas as expressões da lista têm uma palavra só."
    if simples == 0:
        return "Todas as expressões da lista têm mais de uma palavra."
    verbo = "tem" if simples == 1 else "têm"
    return (f"Das {escrever_inteiro(len(expressoes))} expressões da lista, "
            f"{escrever_inteiro(simples)} {verbo} uma palavra só.")


def interpretar_yake(ctx: Contexto) -> Interpretacao:
    """Interpreta as expressões do YAKE."""
    return montar(ctx, [_expressoes_do_yake], [_pode_ter_nome],
                  [figura(FIGURA_YAKE, _expressoes_de_uma_palavra)])


def _expressao_mais_frequente(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(ARQUIVO_EXPRESSOES, "expressao", "frequencia")
    if not linhas:
        return "Nenhuma sequência passou dos cortes para virar candidata."
    pares = _pares(linhas, "expressao", "frequencia")
    primeiras, vezes = achar_extremos(pares)
    if vezes < VEZES_QUE_REPETEM:
        return f"Nenhuma candidata aparece {VEZES_QUE_REPETEM} vezes ou mais."
    quantas = contar(int(vezes), "vez", "vezes")
    if len(primeiras) > 1:
        lista = juntar_ate([citar(p) for p in primeiras])
        return (f"As candidatas mais frequentes, empatadas, são {lista}, com {quantas} "
                "cada uma.")
    trechos = next(ler_inteiro(li["n_uce"]) for li in linhas
                   if li["expressao"] == primeiras[0])
    return (f"A candidata mais frequente é {citar(primeiras[0])}, com {quantas} em "
            f"{contar(trechos, 'trecho')}.")


def _expressao_mais_presa(ctx: Contexto) -> str | None:
    """Diz a de maior PMI entre as de duas palavras.

    O PMI de três palavras é maior por construção, e os dois não se comparam.
    """
    linhas = [li for li in ctx.ler_tabela(ARQUIVO_EXPRESSOES, "n", "pmi")
              if ler_inteiro(li["n"]) == 2
              and ler_inteiro(li["frequencia"]) >= VEZES_QUE_REPETEM]
    if not linhas:
        return None
    primeiras, pmi = achar_extremos(_pares(linhas, "expressao", "pmi"))
    if len(primeiras) > 1:
        lista = juntar_ate([citar(p) for p in primeiras])
        return (f"Entre as de duas palavras, as mais presas, empatadas, são {lista}. "
                "Se alguma for um termo só no seu estudo, ponha na lista de "
                "expressões e prepare de novo.")
    vezes = next(ler_inteiro(li["frequencia"]) for li in linhas
                 if li["expressao"] == primeiras[0])
    return (f"Entre as de duas palavras, a mais presa é {citar(primeiras[0])} (PMI "
            f"{escrever_decimal(pmi, 1)}), com {contar(vezes, 'vez', 'vezes')}. Se for "
            "um termo só no seu estudo, ponha na lista de expressões e prepare de "
            "novo.")


def interpretar_expressoes(ctx: Contexto) -> Interpretacao:
    """Interpreta as candidatas a expressão composta."""
    return montar(ctx, [_expressao_mais_frequente, _expressao_mais_presa],
                  [_pode_ter_nome])


# árvore de palavras -------------------------------------------------------------

def _ler_arvore_em_texto(texto: str, direcao: str) -> Ramos:
    """Lê os primeiros ramos de cada lado do ``.txt`` da árvore."""
    lados: Ramos = {}
    lado = ESQUERDA if direcao == ESQUERDA else DIREITA
    for linha in texto.splitlines():
        if linha.startswith("== "):
            lado = ESQUERDA if linha.startswith("== esquerda") else DIREITA
        elif _RAIZ_DA_ARVORE.match(linha):
            lados.setdefault(lado, [])
        elif ramo := _FILHO_DA_RAIZ.match(linha):
            lados.setdefault(lado, []).append((ramo[1], float(ramo[2])))
    return lados


def _ler_arvore(ctx: Contexto) -> tuple[str, Ramos]:
    """Consulta e primeiros ramos de cada lado, do CSV ou do ``.txt``."""
    variante = _ler_variante(ctx)
    direcao = variante.rpartition("_")[2]
    texto_da_arvore = f"extras/{variante}"
    try:
        lados: Ramos = {ESQUERDA: [], DIREITA: []}
        consulta = ""
        for linha in ctx.ler_tabela(f"{texto_da_arvore}.csv"):
            if ler_inteiro(linha["profundidade"]) == 1:
                lado = ESQUERDA if linha["lado"] == "esquerda" else DIREITA
                lados[lado].append((linha["filho"], ler_real(linha["contagem"])))
                consulta = linha["pai"]
        if consulta:
            return consulta, lados
    except (OSError, ValueError, KeyError, TypeError):
        pass  # sem o CSV, ou com ele ilegível, vale o .txt
    texto = (ctx.pasta / f"{texto_da_arvore}.txt").read_text(encoding="utf-8")
    raiz = next(m[1] for linha in texto.splitlines()
                if (m := _RAIZ_DA_ARVORE.match(linha)))
    return raiz, _ler_arvore_em_texto(texto, direcao)


def _vezes_da_consulta(ctx: Contexto) -> int | None:
    """Ocorrências da palavra buscada, que só o ``.txt`` da árvore traz."""
    caminho = ctx.pasta / f"extras/{_ler_variante(ctx)}.txt"
    try:
        linhas = caminho.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError):
        return None
    return next((int(m[2]) for linha in linhas
                 if (m := _RAIZ_DA_ARVORE.match(linha))), None)


def _ramo_mais_comum(ctx: Contexto, lado: str) -> str | None:
    try:
        consulta, lados = _ler_arvore(ctx)
    except StopIteration as erro:
        raise SemDado("árvore sem raiz") from erro
    if lado not in lados:
        return None
    onde = "Depois" if lado == DIREITA else "Antes"
    ramos = lados[lado]
    if not ramos or max(n for _, n in ramos) < VEZES_DO_RAMO:
        return f"Nenhuma palavra se repete {onde.lower()} de {citar(consulta)}."
    primeiras, n = achar_extremos(ramos)
    total = _vezes_da_consulta(ctx)
    quantas = escrever_inteiro(int(n))
    if total is not None and total >= n:
        quantas += f" das {escrever_inteiro(total)}"
    if len(primeiras) > 1:
        lista = juntar_ate([citar(p) for p in primeiras])
        return (f"{onde} de {citar(consulta)} vêm mais, empatadas, {lista} "
                f"({quantas} vezes cada uma).")
    return (f"{onde} de {citar(consulta)} vem mais {citar(primeiras[0])} "
            f"({quantas} vezes).")


def _palavras_em_volta(ctx: Contexto, lado: str) -> str | None:
    """Diz quantas palavras diferentes vêm do lado e quantas se repetem."""
    try:
        consulta, lados = _ler_arvore(ctx)
    except StopIteration as erro:
        raise SemDado("árvore sem raiz") from erro
    ramos = lados.get(lado)
    if not ramos:
        return None
    onde = "Depois" if lado == DIREITA else "Antes"
    if len(ramos) == 1:
        return f"{onde} de {citar(consulta)} vem uma palavra só."
    repetidas = sum(vezes >= VEZES_DO_RAMO for _, vezes in ramos)
    quais = {0: "nenhuma se repete", 1: "1 delas se repete"}.get(
        repetidas, f"{escrever_inteiro(repetidas)} delas se repetem")
    return (f"{onde} de {citar(consulta)} vêm {escrever_inteiro(len(ramos))} palavras "
            f"diferentes, e {quais}.")


def interpretar_wordtree(ctx: Contexto) -> Interpretacao:
    """Interpreta a árvore de palavras."""
    return montar(
        ctx, [lambda c: _ramo_mais_comum(c, DIREITA),
              lambda c: _ramo_mais_comum(c, ESQUERDA)], (),
        [figura(f"extras/{ctx.variante}.png",
                lambda c: _palavras_em_volta(c, DIREITA),
                lambda c: _palavras_em_volta(c, ESQUERDA))])


# associações ---------------------------------------------------------------------

def _passa_do_corte(linha: Linha) -> bool:
    return ler_real(linha["p_valor"]) <= CORTE_DO_P


def _associacoes(ctx: Contexto, sinal: str) -> tuple[list[Linha], str]:
    """Linhas de um sinal que passam do corte, e a palavra em foco."""
    linhas = ctx.ler_tabela(f"extras/{_ler_variante(ctx)}.csv")
    if not linhas:
        raise SemDado("sem associações")
    return ([li for li in linhas if li["sinal"] == sinal and _passa_do_corte(li)],
            citar(linhas[0]["foco"]))


def _mais_associadas(ctx: Contexto) -> str:
    linhas, foco = _associacoes(ctx, "+")
    if not linhas:
        return (f"Nenhuma palavra acompanha {foco} acima do corte de "
                f"{CORTE_DO_P_POR_EXTENSO}.")
    return dizer_primeiros(f"A palavra mais associada a {foco}",
                           f"As palavras mais associadas a {foco}",
                           _pares(linhas, "colocado", "g2"))


def _trechos_da_associada(ctx: Contexto) -> str:
    linhas, foco = _associacoes(ctx, "+")
    primeira = max(linhas, key=lambda li: ler_real(li["g2"]))
    juntas, total = ler_inteiro(primeira["conjunto"]), ler_inteiro(primeira["n_foco"])
    return (f"{citar(primeira['colocado'])} está em {escrever_inteiro(juntas)} dos "
            f"{contar(total, 'trecho')} com {foco}.")


def _menos_associadas(ctx: Contexto) -> str | None:
    linhas, foco = _associacoes(ctx, "-")
    if not linhas:
        return None
    ordem = sorted(_pares(linhas, "colocado", "g2"), key=lambda par: -abs(par[1]))
    lista = juntar([citar(p) for p, _ in ordem[:MAX_AFASTADAS]])
    # o G2 negativo mede a distância do esperado: a palavra frequente pode ficar
    # abaixo dele e ainda assim aparecer em muitos trechos com a do foco
    verbo = "Aparece" if len(ordem) == 1 else "Aparecem"
    return f"{verbo} com {foco} menos do que o esperado, entre outras, {lista}."


def _contar_ou_nenhuma(linhas: Sequence[Linha]) -> str:
    return escrever_inteiro(len(linhas)) if linhas else "nenhuma"


def _contar_palavras(linhas: Sequence[Linha]) -> str:
    return contar(len(linhas), "palavra") if linhas else "nenhuma palavra"


def _contar_os_dois_sinais(ctx: Contexto) -> str | None:
    atraidas, foco = _associacoes(ctx, "+")
    afastadas, _ = _associacoes(ctx, "-")
    if not atraidas and not afastadas:
        return None
    return (f"{foco} atrai {_contar_palavras(atraidas)} e afasta "
            f"{_contar_ou_nenhuma(afastadas)}, com o corte de "
            f"{CORTE_DO_P_POR_EXTENSO}.")


def interpretar_associacoes(ctx: Contexto) -> Interpretacao:
    """Interpreta as palavras associadas à palavra em foco."""
    return montar(ctx, [_mais_associadas, _trechos_da_associada, _menos_associadas],
                  (), [figura(f"extras/{ctx.variante}.png", _contar_os_dois_sinais)])


def _sequencia_mais_forte(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(f"extras/{_ler_variante(ctx)}.csv", "ngrama", "valor")
    if not linhas:
        return "Nenhuma sequência passou dos cortes, e a rede ficou vazia."
    citaveis = [li for li in linhas
                if ler_inteiro(li["frequencia"]) >= VEZES_QUE_REPETEM]
    if not citaveis:
        return f"Nenhuma sequência da rede aparece {VEZES_QUE_REPETEM} vezes ou mais."
    medida = NOME_DO_INDICE[linhas[0]["indice"]]
    fortes, _ = achar_extremos(_pares(citaveis, "ngrama", "valor"))
    todas, _ = achar_extremos(_pares(linhas, "ngrama", "valor"))
    entre = "" if todas == fortes else (
        f"Entre as que aparecem {VEZES_QUE_REPETEM} vezes ou mais, ")
    if len(fortes) > 1:
        return (f"{entre}as sequências mais fortes {medida}, empatadas, são "
                f"{juntar_ate([citar(p) for p in fortes])}.")
    vezes = next(ler_inteiro(li["frequencia"]) for li in citaveis
                 if li["ngrama"] == fortes[0])
    return (f"{entre}a sequência mais forte {medida} é {citar(fortes[0])}, com "
            f"{contar(vezes, 'vez', 'vezes')}.")


def _palavra_em_mais_sequencias(ctx: Contexto) -> str | None:
    contagem: Counter[str] = Counter()
    for linha in ctx.ler_tabela(f"extras/{_ler_variante(ctx)}.csv"):
        contagem.update(dict.fromkeys(ler_texto(linha["ngrama"]).split(), 1))
    palavras, n = achar_extremos(list(contagem.items()))
    if n < 2:
        return None
    if len(palavras) > MAX_ITENS:
        return (f"Nenhuma palavra concentra a rede: {len(palavras)} delas entram em "
                f"{int(n)} sequências cada uma.")
    if len(palavras) > 1:
        return (f"As palavras que entram em mais sequências, empatadas, são "
                f"{juntar_ate([citar(p) for p in palavras])}, com {int(n)} cada uma.")
    return ("A palavra que entra em mais sequências da rede é "
            f"{citar(palavras[0])}, com {int(n)}.")


def interpretar_ngram_net(ctx: Contexto) -> Interpretacao:
    """Interpreta a rede de sequências."""
    return montar(
        ctx, [_sequencia_mais_forte], [lambda _: SEQUENCIA_FORA_DA_FALA],
        [figura(f"extras/{ctx.variante}.png", _palavra_em_mais_sequencias)])


def _par_que_mais_se_atrai(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(ARQUIVO_PPMI, "forma_a", "ppmi")
    if not linhas:
        return "Nenhum par de palavras se atrai mais do que o esperado."
    fortes, _ = achar_extremos(
        [((li["forma_a"], li["forma_b"]), ler_real(li["ppmi"])) for li in linhas])
    if len(fortes) > 1:
        pares = juntar_ate([f"{citar(a)} com {citar(b)}" for a, b in fortes])
        return f"Os pares que mais se atraem, empatados, são {pares}."
    a, b = fortes[0]
    juntos = next(ler_inteiro(li["coocorrencia"]) for li in linhas
                  if (li["forma_a"], li["forma_b"]) == (a, b))
    return (f"O par que mais se atrai é {citar(a)} e {citar(b)}, juntos em "
            f"{contar(juntos, 'trecho')}.")


def _contar_ligacoes(pares: Iterable[tuple[str, str]]) -> tuple[list[str], int]:
    """Acha os nomes em mais pares e em quantos pares eles entram."""
    contagem = Counter(nome for par in pares for nome in par)
    nomes, n = achar_extremos(list(contagem.items()))
    return nomes, int(n)


def _palavra_em_mais_pares(ctx: Contexto) -> str:
    palavras, n = _contar_ligacoes(
        (li["forma_a"], li["forma_b"])
        for li in ctx.ler_tabela(ARQUIVO_PPMI, "forma_a", "forma_b"))
    if n == 1:
        return "Nenhuma palavra da tabela entra em mais de um par."
    if len(palavras) > MAX_ITENS:
        return (f"Nenhuma palavra concentra os pares da tabela: {len(palavras)} delas "
                f"entram em {n} cada uma.")
    if len(palavras) > 1:
        return ("As palavras em mais pares da tabela, empatadas, são "
                f"{juntar_ate([citar(p) for p in palavras])}, com {n} cada uma.")
    return f"A palavra em mais pares da tabela é {citar(palavras[0])}, com {n}."


def interpretar_ppmi(ctx: Contexto) -> Interpretacao:
    """Interpreta os pares de palavras que mais se atraem."""
    return montar(ctx, [_par_que_mais_se_atrai], (),
                  [figura(FIGURA_PPMI, _palavra_em_mais_pares)])


# conceitos -------------------------------------------------------------------------

def _presenca_dos_conceitos(ctx: Contexto) -> list[str]:
    linhas = ctx.ler_tabela(ARQUIVO_CONCEITOS)
    trechos = {li["conceito"]: ler_inteiro(li["n_uce"]) for li in linhas}
    todos = [(li["conceito"], ler_inteiro(li["ocorrencias"])) for li in linhas]
    presentes = [(c, n) for c, n in todos if n > 0]
    ausentes = [citar(c) for c, n in todos if n == 0]
    frases = []
    if presentes:
        mais, n_mais = achar_extremos(presentes)
        menos, n_menos = achar_extremos(presentes, menor=True)
        if len(mais) > 1:
            frases.append(f"Os conceitos mais presentes, empatados, são "
                          f"{juntar_ate([citar(c) for c in mais])}, com "
                          f"{contar(int(n_mais), 'ocorrência')} cada um.")
        else:
            frases.append(f"O conceito mais presente é {citar(mais[0])}, com "
                          f"{contar(int(n_mais), 'ocorrência')} em "
                          f"{contar(trechos[mais[0]], 'trecho')}.")
        if n_menos < n_mais and len(menos) == 1:
            frases.append(f"O menos presente é {citar(menos[0])}, com "
                          f"{escrever_inteiro(int(n_menos))} em "
                          f"{contar(trechos[menos[0]], 'trecho')}.")
        elif n_menos < n_mais:
            frases.append(f"Os menos presentes, empatados, são "
                          f"{juntar_ate([citar(c) for c in menos])}, com "
                          f"{escrever_inteiro(int(n_menos))} cada um.")
    if ausentes:
        verbo = "Não apareceu" if len(ausentes) == 1 else "Não apareceram"
        frases.append(f"{verbo} no corpus: {juntar_ate(ausentes)}.")
    return frases


def _par_de_conceitos(ctx: Contexto) -> str | None:
    if len(ctx.ler_tabela(ARQUIVO_CONCEITOS)) < 2:
        return None
    linhas = ctx.ler_tabela(ARQUIVO_PARES_DE_CONCEITOS, "conceito_a", "janelas")
    if not linhas:
        return "Nenhum par de conceitos apareceu junto na mesma janela."
    pares, n = achar_extremos(
        [((li["conceito_a"], li["conceito_b"]), ler_inteiro(li["janelas"]))
         for li in linhas])
    janelas = contar(int(n), "janela")
    if len(pares) > 1:
        lista = juntar_ate([f"{citar(a)} com {citar(b)}" for a, b in pares])
        return (f"Os pares mais frequentes, empatados, são {lista}, em {janelas} cada "
                "um.")
    a, b = pares[0]
    return f"O par que mais aparece junto é {citar(a)} e {citar(b)}, em {janelas}."


def _peso_do_primeiro_conceito(ctx: Contexto) -> str:
    pares = _pares(ctx.ler_tabela(ARQUIVO_CONCEITOS, "conceito", "ocorrencias"),
                   "conceito", "ocorrencias")
    mais, n = achar_extremos(pares)
    soma = sum(vezes for _, vezes in pares)
    if soma == 0:
        raise SemDado("nenhum conceito no corpus")
    if len(mais) > 1 or n == soma:
        return f"As ocorrências dos conceitos somam {escrever_inteiro(int(soma))}."
    return (f"Das {escrever_inteiro(int(soma))} ocorrências somadas, {citar(mais[0])} "
            f"tem {escrever_inteiro(int(n))}, ou {escrever_porcento(100 * n / soma)}.")


def _conceito_mais_ligado(ctx: Contexto) -> str:
    pares = [(li["conceito_a"], li["conceito_b"]) for li in ctx.ler_tabela(
        ARQUIVO_PARES_DE_CONCEITOS, "conceito_a", "conceito_b")]
    conceitos, n = _contar_ligacoes(pares)
    if len(conceitos) == len({nome for par in pares for nome in par}):
        return ("Cada conceito da rede aparece junto de "
                f"{contar(n, 'outro')}.")
    if len(conceitos) > 1:
        return ("Os conceitos juntos de mais outros, empatados, são "
                f"{juntar_ate([citar(c) for c in conceitos])}, com {n} cada um.")
    return f"O conceito junto de mais outros é {citar(conceitos[0])}, com {n}."


def interpretar_conceitos(ctx: Contexto) -> Interpretacao:
    """Interpreta os conceitos definidos pela pessoa."""
    return montar(ctx, [_presenca_dos_conceitos, _par_de_conceitos], (), [
        figura(FIGURA_CONCEITOS, _peso_do_primeiro_conceito),
        figura(FIGURA_DA_REDE_DE_CONCEITOS, _conceito_mais_ligado)])


# keyness ----------------------------------------------------------------------------

def _lado_do_keyness(ctx: Contexto, lado: str) -> list[Linha]:
    """Linhas de um lado que passam do corte."""
    linhas = ctx.ler_tabela(f"extras/{_ler_variante(ctx)}.csv", "forma", "lado")
    return [li for li in linhas if li["lado"] == lado and _passa_do_corte(li)]


def _parametro_do_keyness(ctx: Contexto, nome: str) -> Any:
    return ctx.ler_parametro(
        f"extras/manifesto_extras_{_ler_variante(ctx)}.json", nome)


def _alvo_do_keyness(ctx: Contexto) -> str:
    """Diz "da classe 2", "do grupo familia" ou "do grupo de idade 11"."""
    classe = _parametro_do_keyness(ctx, "classe")
    if classe is not None:
        return f"da {ctx.citar_classe(ler_inteiro(classe))}"
    valor = ler_texto(_parametro_do_keyness(ctx, "valor"))
    try:
        variavel = ler_texto(_parametro_do_keyness(ctx, "variavel"))
    except ERROS_DE_DADO:
        variavel = None
    return f"d{citar_grupos([valor], variavel)}"


def _tipicas_do_alvo(ctx: Contexto) -> str:
    alvo = _alvo_do_keyness(ctx)
    linhas = _lado_do_keyness(ctx, LADO_ALVO)
    if not linhas:
        return f"Nenhuma palavra {alvo} passa do corte de {CORTE_DO_P_POR_EXTENSO}."
    return dizer_primeiros(f"A palavra mais típica {alvo}",
                           f"As palavras mais típicas {alvo}",
                           _pares(linhas, "forma", "estatistica"))


def _por_mil(por_milhao: float) -> str:
    taxa = por_milhao / 1000
    if 0 < taxa < 0.1:
        return "menos de 0,1"
    return escrever_decimal(taxa, 1 if taxa < 10 else 0)


def _taxa_da_tipica(ctx: Contexto) -> str:
    linhas = _lado_do_keyness(ctx, LADO_ALVO)
    primeira = max(linhas, key=lambda li: ler_real(li["estatistica"]))
    alvo, resto = (ler_real(primeira[f"por_milhao_{lado}"])
                   for lado in (LADO_ALVO, LADO_REFERENCIA))
    onde = "na classe" if _alvo_do_keyness(ctx).startswith("da ") else "no grupo"
    fim = "nenhuma no resto" if resto == 0 else f"{_por_mil(resto)} no resto"
    vezes = "vez" if _por_mil(alvo) == "1" else "vezes"
    return (f"A cada mil palavras analisadas, {citar(primeira['forma'])} aparece "
            f"{_por_mil(alvo)} {vezes} {onde} e {fim}.")


def _tipicas_do_resto(ctx: Contexto) -> str | None:
    linhas = _lado_do_keyness(ctx, LADO_REFERENCIA)
    if not linhas:
        return None
    # do lado da referência a estatística é negativa, e a menor é a mais típica
    pares = [(forma, -valor)
             for forma, valor in _pares(linhas, "forma", "estatistica")]
    return dizer_primeiros("No resto, a mais típica", "No resto, as mais típicas",
                           pares)


def _alvo_e_classe(ctx: Contexto) -> str | None:
    if _parametro_do_keyness(ctx, "classe") is None:
        return None
    return "A classe já foi montada pelo vocabulário, então valor alto era esperado."


def _alvo_de_um_documento(ctx: Contexto) -> str | None:
    if _parametro_do_keyness(ctx, "classe") is not None:
        return None
    return avisar_grupo_de_um_documento(
        ctx, {ler_texto(_parametro_do_keyness(ctx, "variavel")):
              [ler_texto(_parametro_do_keyness(ctx, "valor"))]})


def _contar_os_dois_lados(ctx: Contexto) -> str | None:
    alvo = _lado_do_keyness(ctx, LADO_ALVO)
    resto = _lado_do_keyness(ctx, LADO_REFERENCIA)
    if not alvo and not resto:
        return None
    tipicas = (contar(len(alvo), "palavra típica", "palavras típicas") if alvo
               else "nenhuma palavra típica")
    return (f"Há {tipicas} {_alvo_do_keyness(ctx)} e {_contar_ou_nenhuma(resto)} do "
            f"resto, com o corte de {CORTE_DO_P_POR_EXTENSO}.")


def interpretar_keyness(ctx: Contexto) -> Interpretacao:
    """Interpreta as palavras típicas de uma classe ou de um grupo."""
    return montar(ctx, [_tipicas_do_alvo, _taxa_da_tipica, _tipicas_do_resto],
                  [_alvo_e_classe, _alvo_de_um_documento],
                  [figura(f"extras/{ctx.variante}.png", _contar_os_dois_lados)])
