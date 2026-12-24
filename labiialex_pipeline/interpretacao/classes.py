"""Preparação, classes (CHD), mapa das classes (AFC) e teste do número delas."""

from __future__ import annotations

import csv
from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from .base import (
    MAX_ITENS,
    Contexto,
    Interpretacao,
    Linha,
    SemDado,
    achar_extremos,
    citar,
    citar_grupos,
    citar_termos,
    contar,
    dizer_alcance,
    e_ausente,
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

ARQUIVO_DIAGNOSTICO = "prepared_diagnostics.json"
ARQUIVO_AUDITORIA = "auditoria_preparo.json"
ARQUIVO_COMPARACAO = "chd/comparison.json"
ARQUIVO_CLASSES = "chd/chd_classes.csv"
ARQUIVO_ROTULOS = "chd/rotulos_classes.csv"
ARQUIVO_DIVISOES = "chd/divisoes.csv"
ARQUIVO_PARES = "chd/estabilidade_pares.csv"
MANIFESTO_CHD = "chd/manifesto_chd.json"
ARQUIVO_AFC = "afc_spec/afc_spec_comparison.json"
ARQUIVO_AFC_CLASSES = "afc_spec/afc_coords_classes.csv"

#: Modo em que o número de classes sai da seleção, e não do pedido.
MODO_DO_ALGORITMO = "iramuteq"
#: Classe da UCE que ficou fora da classificação.
SEM_CLASSE = 0
#: Mínimo de trechos por classe do ``run_chd.py`` quando o manifesto não traz.
MINIMO_PADRAO_DA_CLASSE = 5
#: A classe é pequena abaixo deste múltiplo do mínimo, a regra do ``run_chd.py``.
MULTIPLO_DA_CLASSE_PEQUENA = 2
#: Documentos a partir dos quais "veio de um só" quer dizer alguma coisa.
MIN_DOCUMENTOS = 3
#: Corte da qualidade no mapa e da proporção de vezes na estabilidade.
METADE = 0.5
MAX_VARIAVEIS = 3
COLUNAS_DAS_ESPECIFICIDADES = ("form", "part", "score", "sign")
MAX_GRUPOS = 4

#: O que tirou a palavra da análise, na chave do ``auditoria_preparo.json``.
MOTIVOS_EM_PORTUGUES: dict[str, str] = {
    "anon": "ser marca de anonimização",
    "tamanho_minimo": "ser curta demais",
    "stopword": "estar na lista de palavras ignoradas",
    "adverbio": "ser advérbio",
    "desconhecida": "não estar no dicionário",
    "suplementar": "ser palavra gramatical, como artigo ou preposição",
}


# preparação -----------------------------------------------------------------

def _tamanho_do_corpus(ctx: Contexto) -> str:
    dados = ctx.ler_objeto(ARQUIVO_DIAGNOSTICO)
    documentos, trechos = ler_inteiro(dados["n_uci"]), ler_inteiro(dados["n_uce"])
    dividido = "dividido" if documentos == 1 else "divididos"
    return (f"O corpus tem {contar(documentos, 'documento')}, {dividido} em "
            f"{contar(trechos, 'trecho')}.")


def _palavras_na_analise(ctx: Contexto) -> str:
    dados = ctx.ler_objeto(ARQUIVO_AUDITORIA)
    total = ler_inteiro(dados["tokens"]["total"])
    raras = dados["abaixo_do_min_freq"]
    n_raras = ler_inteiro(raras["ocorrencias"])
    dentro = ler_inteiro(dados["tokens"]["ativos"]) - n_raras
    proporcao = 100 * dentro / total
    if 0 < proporcao < 1:
        frase = "De cada 100 palavras do texto, menos de 1 entra na análise."
    else:
        cem = int(proporcao + 0.5)
        verbo = "entra" if cem == 1 else "entram"
        frase = f"De cada 100 palavras do texto, {cem} {verbo} na análise."
    saidas = [(MOTIVOS_EM_PORTUGUES[motivo], ler_inteiro(conta["ocorrencias"]))
              for motivo, conta in dados["motivos"].items()
              if motivo in MOTIVOS_EM_PORTUGUES]
    minimo = contar(ler_inteiro(raras["min_freq"]), "vez", "vezes")
    saidas.append((f"aparecer menos de {minimo} no corpus", n_raras))
    motivos, maior = achar_extremos(saidas)
    if maior == 0 or len(motivos) > 1:
        return frase
    fora = escrever_porcento(100 * maior / (total - dentro))
    return (f"{frase} Entre as que ficam de fora, o motivo mais comum é "
            f"{motivos[0]} ({fora} delas).")


def _palavras_por_trecho(ctx: Contexto) -> str:
    mediana = ler_real(
        ctx.ler_objeto(ARQUIVO_DIAGNOSTICO)["mediana_formas_retidas_por_uce"])
    nome = "palavra diferente" if mediana == 1 else "palavras diferentes"
    return (f"Na mediana, cada trecho guarda {escrever_decimal(mediana, 1)} {nome} "
            "da análise, e quanto menos, mais difícil separar classes.")


def _tamanho_dos_trechos(ctx: Contexto) -> str:
    tamanhos = ctx.ler_objeto(ARQUIVO_DIAGNOSTICO)["uce_tokens"]
    mediana = escrever_decimal(ler_real(tamanhos["mediana"]), 1)
    return (f"Metade dos trechos tem até {mediana} palavras. O menor tem "
            f"{escrever_inteiro(ler_inteiro(tamanhos['min']))} e o maior, "
            f"{escrever_inteiro(ler_inteiro(tamanhos['max']))}.")


def _trechos_vazios(ctx: Contexto) -> str | None:
    dados = ctx.ler_objeto(ARQUIVO_DIAGNOSTICO)
    total = ler_inteiro(dados["n_uce"])
    vazios = total - ler_inteiro(dados["uces_nao_vazias"])
    if vazios <= 0:
        return None
    verbo, entra = ("ficou", "entra") if vazios == 1 else ("ficaram", "entram")
    return (f"{contar(vazios, 'trecho')} ({escrever_porcento(100 * vazios / total)}) "
            f"{verbo} sem nenhuma palavra da análise e não {entra} nas classes.")


def interpretar_preparacao(ctx: Contexto) -> Interpretacao:
    """Interpreta a preparação do corpus."""
    return montar(
        ctx, [_tamanho_do_corpus, _palavras_na_analise, _palavras_por_trecho],
        [_trechos_vazios], [figura("uce_sizes.png", _tamanho_dos_trechos)])


# CHD ------------------------------------------------------------------------

def ler_tamanhos(comparacao: Mapping[str, Any]) -> dict[int, int]:
    """Lê o tamanho de cada classe do ``comparison.json``, sem a classe 0."""
    tamanhos = {ler_inteiro(classe): ler_inteiro(n) for classe, n in
                comparacao["python"]["class_sizes"].items()}
    tamanhos.pop(SEM_CLASSE, None)
    if not tamanhos:
        raise SemDado("nenhuma classe")
    return dict(sorted(tamanhos.items()))


def _tamanhos(ctx: Contexto) -> dict[int, int]:
    return ler_tamanhos(ctx.ler_objeto(ARQUIVO_COMPARACAO))


def _divisao(ctx: Contexto) -> str:
    comparacao = ctx.ler_objeto(ARQUIVO_COMPARACAO)
    tamanhos = ler_tamanhos(comparacao)
    selecao = comparacao.get("selecao") or {}
    pedido = selecao.get("n_classes_pedido")
    if len(tamanhos) == 1:
        frase = "O corpus não se dividiu: todos os trechos ficaram numa classe só."
        if pedido == 1:
            return frase
        return (f"{frase} Isso acontece quando há poucas palavras por trecho ou "
                "quando o vocabulário dos trechos é muito parecido.")
    dentro, total = sum(tamanhos.values()), ler_inteiro(comparacao["n_uce"])
    trechos = (f"Os {contar(total, 'trecho')} foram divididos" if dentro == total else
               f"Dos {contar(total, 'trecho')}, {escrever_inteiro(dentro)} foram "
               "divididos")
    classes = contar(len(tamanhos), "classe")
    if selecao.get("modo") == MODO_DO_ALGORITMO:
        return f"{trechos} pelo vocabulário, e o algoritmo ficou com {classes}."
    if pedido is None:
        return f"{trechos} em {classes}, pelo vocabulário."
    if pedido == len(tamanhos):
        return f"{trechos} em {classes}, o número pedido."
    return (f"{trechos} em {classes}, e não nas {ler_inteiro(pedido)} pedidas, porque "
            "as outras não puderam ser divididas.")


def _termos_da_classe(ctx: Contexto, classe: int) -> str:
    """Diz "em torno de" e três termos, ou nada sem os rótulos."""
    try:
        termos = {ler_inteiro(linha["classe"]): linha["termos"]
                  for linha in ctx.ler_tabela(ARQUIVO_ROTULOS)}
        return f", em torno de {citar_termos(termos[classe])}"
    except (OSError, ValueError, KeyError, TypeError, csv.Error):
        return ""


def _dizer_extremo(
    ctx: Contexto, classes: list[int], parte: str, singular: str, plural: str,
) -> str:
    """Diz as classes de um extremo, com o percentual e as palavras da única."""
    if len(classes) == 1:
        return (f"{singular} {ctx.citar_classes(classes)} ({parte})"
                f"{_termos_da_classe(ctx, classes[0])}")
    return f"{plural} {ctx.citar_classes(classes)} ({parte} cada)"


def _maior_e_menor(ctx: Contexto) -> str | None:
    tamanhos = _tamanhos(ctx)
    if len(tamanhos) == 1:
        return None
    total = sum(tamanhos.values())
    maiores, maior = achar_extremos(list(tamanhos.items()))
    menores, menor = achar_extremos(list(tamanhos.items()), menor=True)
    if maior == menor:
        trechos = contar(int(maior), "trecho")
        return f"As classes têm o mesmo tamanho: {trechos} cada uma."
    # o percentual é dos classificados, e a frase diz isso quando sobra trecho
    todos = total == ler_inteiro(ctx.ler_objeto(ARQUIVO_COMPARACAO)["n_uce"])
    de_que = "dos trechos" if todos else "dos trechos classificados"
    parte, sobra = (escrever_porcento(100 * n / total) for n in (maior, menor))
    inicio = _dizer_extremo(ctx, maiores, f"{parte} {de_que}", "A maior é",
                            "As maiores, empatadas, são")
    fim = _dizer_extremo(ctx, menores, sobra, "a menor,",
                         "as menores, empatadas,")
    return f"{inicio}, e {fim}."


def _estabilidade(ctx: Contexto) -> str | None:
    if len(_tamanhos(ctx)) == 1:
        return None
    medida = ctx.ler_objeto(ARQUIVO_COMPARACAO)["stability"]
    dentro = escrever_porcento(100 * ler_real(medida["within_class_coassoc"]))
    entre = escrever_porcento(100 * ler_real(medida["between_class_coassoc"]))
    repeticoes = contar(ler_inteiro(medida["n_runs"]), "repetição", "repetições")
    return (f"Em {repeticoes} com parte dos trechos, os da mesma classe caíram juntos "
            f"em {dentro} das vezes, em média, e os de classes diferentes, em {entre}.")


def _ler_pares(ctx: Contexto) -> dict[tuple[int, int], float]:
    """Proporção das vezes em que trechos de cada par de classes caíram juntos."""
    return {(ler_inteiro(li["classe_a"]), ler_inteiro(li["classe_b"])):
            ler_real(li["proporcao"]) for li in
            ctx.ler_tabela(ARQUIVO_PARES, "classe_a", "classe_b", "proporcao")
            if not e_ausente(li["proporcao"])}


def _ponto_fraco(ctx: Contexto) -> str | None:
    """Diz que classes a média da estabilidade esconde.

    São as que se misturam em mais da metade das vezes e as que se repetem em
    menos da metade.
    """
    if len(_tamanhos(ctx)) == 1 or not ctx.ler_objeto(ARQUIVO_COMPARACAO)["stability"]:
        return None
    try:
        pares = _ler_pares(ctx)
    except OSError:
        return ("É uma média de todas as classes, e uma delas pode se repetir menos do "
                "que as outras.")
    juntas = sorted((p for p in pares.items() if p[0][0] != p[0][1] and p[1] > METADE),
                    key=lambda par: -par[1])
    soltas = [(a, v) for (a, b), v in pares.items() if a == b and v < METADE]
    partes = []
    if juntas:
        (classes, valor), *outros = juntas
        frase = (f"trechos d{ctx.citar_classes(sorted(classes))} caíram juntos em "
                 f"{escrever_porcento(100 * valor)} das vezes")
        if outros:
            frase += f" (e há mais {contar(len(outros), 'par')} assim)"
        partes.append(frase)
    if soltas:
        classe, valor = min(soltas, key=lambda par: par[1])
        frase = (f"{'os' if juntas else 'trechos'} da {ctx.citar_classe(classe)} só "
                 f"ficaram juntos em {escrever_porcento(100 * valor)}")
        if len(soltas) > 1:
            frase += f" (e há mais {contar(len(soltas) - 1, 'classe')} assim)"
        partes.append(frase)
    if not partes:
        return None
    fim = ("a separação entre elas se repete pouco" if not soltas
           else "essa parte da divisão se repete pouco")
    return f"{', e '.join(partes)}: {fim}."


def ler_classe_e_documento(ctx: Contexto) -> list[tuple[int, str]]:
    """Classe e documento de cada trecho, com a classe 0."""
    return [(ler_inteiro(linha["classe_py"]), ler_texto(linha["uci_id"]))
            for linha in ctx.ler_tabela(ARQUIVO_CLASSES)]


def contar_documentos_por_classe(ctx: Contexto) -> tuple[dict[int, int], int]:
    """Número de documentos em que cada classe aparece, e o de documentos."""
    pares = ler_classe_e_documento(ctx)
    por_classe: dict[int, set[str]] = {}
    for classe, documento in pares:
        if classe != SEM_CLASSE:
            por_classe.setdefault(classe, set()).add(documento)
    if not por_classe:
        raise SemDado("nenhum trecho classificado")
    return ({c: len(d) for c, d in sorted(por_classe.items())},
            len({documento for _, documento in pares}))


def _espalhamento(ctx: Contexto) -> str | None:
    espalhadas, total = contar_documentos_por_classe(ctx)
    if len(espalhadas) == 1 or total == 1:
        return None
    menos, n = achar_extremos(list(espalhadas.items()), menor=True)
    if n == total:
        return f"Todas as classes aparecem em {dizer_alcance(total, total)}."
    if len(menos) == len(espalhadas):
        return f"Cada classe aparece em {int(n)} dos {total} documentos."
    if len(menos) == 1:
        return (f"A classe menos espalhada é {ctx.citar_classes(menos)}, que aparece "
                f"em {dizer_alcance(int(n), total)}.")
    return (f"As classes menos espalhadas são {ctx.citar_classes(menos)}, com "
            f"{int(n)} dos {total} documentos cada uma.")


def _classe_de_um_documento(ctx: Contexto) -> str | None:
    pares = ler_classe_e_documento(ctx)
    if len({documento for _, documento in pares}) < MIN_DOCUMENTOS:
        return None
    contagem = Counter(pares)
    totais = Counter(classe for classe, _ in pares)
    presas = sorted({c for (c, _), n in contagem.items()
                     if c != SEM_CLASSE and 2 * n > totais[c]})
    if not presas or len(totais.keys() - {SEM_CLASSE}) == 1:
        return None
    if len(presas) == 1:
        classe = ctx.citar_classe(presas[0])
        return (f"Mais da metade dos trechos da {classe} vem de um documento só: ela "
                "pode refletir esse documento, e não um tema.")
    return (f"Mais da metade dos trechos vem de um documento só em cada uma destas "
            f"classes: {ctx.citar_classes(presas).removeprefix('as classes ')}. Elas "
            "podem refletir o documento, e não um tema.")


def _classe_pequena(ctx: Contexto) -> str | None:
    minimo = ler_inteiro(ctx.ler_parametro(
        MANIFESTO_CHD, "min_class_size", MINIMO_PADRAO_DA_CLASSE))
    corte = MULTIPLO_DA_CLASSE_PEQUENA * minimo
    tamanhos = _tamanhos(ctx)
    pequenas = [classe for classe, n in tamanhos.items() if n < corte]
    if not pequenas or len(tamanhos) == 1:
        return None
    if len(pequenas) == 1:
        n_trechos = contar(tamanhos[pequenas[0]], "trecho")
        return (f"A {ctx.citar_classe(pequenas[0])} tem só {n_trechos}: leia todos "
                "antes de dar nome a ela.")
    return (f"{ctx.citar_classes(pequenas)} têm menos de {corte} trechos cada uma: "
            "leia todos antes de dar nome a elas.")


def _trechos_fora(ctx: Contexto) -> str | None:
    selecao = ctx.ler_objeto(ARQUIVO_COMPARACAO)["selecao"]
    total = ler_inteiro(selecao["n_uce_total"])
    fora = total - ler_inteiro(selecao["classificadas"])
    if fora <= 0:
        return None
    verbo = "ficou" if fora == 1 else "ficaram"
    return (f"{contar(fora, 'trecho')} ({escrever_porcento(100 * fora / total)}) "
            f"{verbo} fora das classes.")


def _sem_estabilidade(ctx: Contexto) -> str | None:
    comparacao = ctx.ler_objeto(ARQUIVO_COMPARACAO)
    if len(ler_tamanhos(comparacao)) == 1 or comparacao.get("stability"):
        return None
    return ("A estabilidade das classes não foi medida nesta rodada, então não se "
            "sabe se a divisão se repete.")


def _diferenca_do_r(ctx: Contexto) -> str | None:
    rand = ler_real(ctx.ler_objeto(ARQUIVO_COMPARACAO)["r_reference"]
                    ["adjusted_rand_index_vs_python"])
    if rand >= 1:
        return None
    return ("O cálculo do IRaMuTeQ em R não deu a mesma divisão: o Rand ajustado foi "
            f"{escrever_decimal(rand)}, em que 1 é a mesma divisão e 0 é o acaso.")


def _ler_divisoes(ctx: Contexto) -> list[tuple[int, list[int], list[int]]]:
    divisoes = []
    for linha in ctx.ler_tabela(ARQUIVO_DIVISOES):
        lados = [[ler_inteiro(c) for c in ler_texto(linha[lado]).split()]
                 for lado in ("lado_a", "lado_b")]
        divisoes.append((ler_inteiro(linha["ordem"]), lados[0], lados[1]))
    if not divisoes:
        raise SemDado("nenhuma divisão")
    return sorted(divisoes)


def _primeira_divisao(ctx: Contexto) -> str:
    _, *lados = _ler_divisoes(ctx)[0]
    menor, maior = sorted(lados, key=len)
    return (f"A primeira divisão separou {ctx.citar_classes(menor)} "
            f"d{ctx.citar_classes(maior)}.")


def _ultimo_par(ctx: Contexto) -> str | None:
    divisoes = _ler_divisoes(ctx)
    pares = [d for d in divisoes if len(d[1]) == len(d[2]) == 1]
    if len(divisoes) == 1:
        return None
    ordem, lado_a, lado_b = pares[-1]
    return (f"{ctx.citar_classes(sorted([*lado_a, *lado_b]))} ficaram juntas até a "
            f"{ordem}ª divisão: compare as palavras das duas antes de dar nome a elas.")


def interpretar_chd(ctx: Contexto) -> Interpretacao:
    """Interpreta a divisão em classes."""
    return montar(
        ctx, [_divisao, _maior_e_menor, _estabilidade, _ponto_fraco, _espalhamento],
        [_classe_de_um_documento, _classe_pequena, _trechos_fora, _sem_estabilidade,
         _diferenca_do_r],
        [figura("chd/dendrogram.png", _primeira_divisao, _ultimo_par)])


# AFC e especificidades ------------------------------------------------------

def _resumo_do_mapa(ctx: Contexto) -> str:
    inercia = [ler_real(p) for p in
               ctx.ler_objeto(ARQUIVO_AFC)["afc"]["inertia_pct_py"]]
    n_classes = len(ctx.ler_tabela(ARQUIVO_AFC_CLASSES))
    if n_classes == 2:
        return ("Com 2 classes há um eixo só, que resume 100% da diferença por "
                "construção, e não há mapa.")
    if n_classes == 3:
        return ("Com 3 classes, o mapa resume 100% da diferença de vocabulário por "
                "construção, e isso não é um achado.")
    if len(inercia) < 2:
        raise SemDado("mapa sem dois eixos")
    return (f"Os dois primeiros eixos resumem {escrever_porcento(sum(inercia[:2]))} da "
            "diferença de vocabulário entre as classes.")


def _trecho_do_arquivo(dados: Mapping[str, Any], variavel: str) -> str:
    """Trecho do nome dos arquivos da variável."""
    return str((dados.get("nomes_de_arquivo") or {}).get(variavel, variavel))


def _nome_da_variavel(variavel: str) -> str:
    return ler_texto(variavel).replace("_", " ")


def _palavras_por_grupo(linhas: Sequence[Linha]) -> list[tuple[str, list[str]]]:
    """Palavras acima do esperado de cada grupo, os de maior escore primeiro."""
    formas: dict[str, list[tuple[float, str]]] = {}
    for linha in linhas:
        if linha["sign"] == "+" and not e_ausente(linha["part"]):
            formas.setdefault(ler_texto(linha["part"]), []).append(
                (ler_real(linha["score"]), linha["form"]))
    ordem = sorted(formas, key=lambda g: -max(e for e, _ in formas[g]))
    return [(grupo, [forma for _, forma in
                     sorted(formas[grupo], key=lambda par: -par[0])[:MAX_ITENS]])
            for grupo in ordem]


def _palavras_da_variavel(ctx: Contexto, variavel: str, trecho: str) -> str:
    linhas = ctx.ler_tabela(f"afc_spec/specificities_{trecho}.csv",
                            *COLUNAS_DAS_ESPECIFICIDADES)
    nome = _nome_da_variavel(variavel)
    grupos = _palavras_por_grupo(linhas)
    if not grupos:
        return f"Nenhum grupo de {nome} tem palavra acima do corte."
    if len(grupos) == 1:
        grupo, formas = grupos[0]
        return (f"Por {nome}, só o grupo {grupo} tem palavras acima do corte: "
                f"{juntar([citar(f) for f in formas])}.")
    partes = [f"{grupo} ({juntar([citar(f) for f in formas])})"
              for grupo, formas in grupos[:MAX_GRUPOS]]
    frase = f"Por {nome}, usam mais do que o esperado: {juntar(partes)}."
    sobra = len(grupos) - MAX_GRUPOS
    if sobra > 0:
        frase += f" Há mais {contar(sobra, 'grupo')} na tabela."
    return frase


def _especificidades(ctx: Contexto) -> list[str]:
    dados = ctx.ler_objeto(ARQUIVO_AFC)
    frases = []
    for variavel, resumo in dados["specificities"].items():
        if (resumo or {}).get("pulada"):
            continue
        try:
            frases.append(_palavras_da_variavel(
                ctx, variavel, _trecho_do_arquivo(dados, variavel)))
        except (OSError, ValueError, KeyError, TypeError, csv.Error):
            continue
    return frases[:MAX_VARIAVEIS]


def _lados_do_eixo(
    linhas: Sequence[Linha], eixo: int,
) -> tuple[list[str], list[str]]:
    """Pontos com contribuição acima da média no eixo, por lado.

    A média da contribuição é 1 dividido pelo número de pontos, porque a coluna
    ``ctr`` soma 1 no eixo.
    """
    media = 1 / len(linhas)
    negativo, positivo = [], []
    for linha in linhas:
        coordenada = ler_real(linha[f"eixo{eixo}"])
        if ler_real(linha[f"ctr{eixo}"]) > media and coordenada != 0:
            (negativo if coordenada < 0 else positivo).append(linha[""])
    return negativo, positivo


def _citar_pontos(ctx: Contexto, pontos: Sequence[str], classes: bool) -> str:
    if classes:
        return ctx.citar_classes(
            [ler_inteiro(p.removeprefix("classe")) for p in pontos])
    return citar_grupos([ler_texto(p) for p in pontos])


def _dizer_eixo(
    ctx: Contexto, linhas: Sequence[Linha], eixo: int, percentual: float,
    classes: bool,
) -> str:
    """Diz quem fica em cada lado de um eixo do mapa."""
    negativo, positivo = _lados_do_eixo(linhas, eixo)
    direcao, lado_n, lado_p = (
        ("horizontal", "à esquerda", "à direita") if eixo == 1
        else ("vertical", "embaixo", "em cima"))
    inicio = f"Na {direcao} ({escrever_porcento(percentual)} da diferença),"
    if negativo and positivo:
        a, b = (_citar_pontos(ctx, p, classes) for p in (negativo, positivo))
        verbo = "fica" if len(negativo) == 1 else "ficam"
        fim = ": é a maior oposição de vocabulário." if eixo == 1 else "."
        return f"{inicio} {a} {verbo} {lado_n} e {b}, {lado_p}{fim}"
    lado, pontos = (lado_n, negativo) if negativo else (lado_p, positivo)
    if not pontos:
        raise SemDado("nenhum ponto acima da média")
    quem = _citar_pontos(ctx, pontos, classes)
    verbo = "se separa" if len(pontos) == 1 else "se separam"
    resto = "das demais" if classes else "dos demais"
    return f"{inicio} {quem} {verbo} {resto}, {lado}."


def _frases_do_mapa(
    ctx: Contexto, relativo: str, inercia: Sequence[Any], classes: bool,
) -> list[str]:
    linhas = ctx.ler_tabela(relativo)
    frases = []
    for eixo in (1, 2):
        try:
            frases.append(_dizer_eixo(
                ctx, linhas, eixo, ler_real(inercia[eixo - 1]), classes))
        except (ValueError, KeyError, IndexError, TypeError):
            continue
    return frases


def _mapa_das_classes(ctx: Contexto) -> dict[str, list[str]]:
    inercia = ctx.ler_objeto(ARQUIVO_AFC)["afc"]["inertia_pct_py"]
    if len(inercia) < 2:
        return {}
    return {"afc_spec/afc_plane.png":
            _frases_do_mapa(ctx, ARQUIVO_AFC_CLASSES, inercia, True)}


def _mapas_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    dados = ctx.ler_objeto(ARQUIVO_AFC)
    figuras = {}
    for variavel, resumo in dados["afc_por_variavel"].items():
        inercia = (resumo or {}).get("inertia_pct_py") or []
        if len(inercia) < 2:
            continue
        base = f"afc_spec/afc_var_{_trecho_do_arquivo(dados, variavel)}"
        try:
            figuras[f"{base}_plane.png"] = _frases_do_mapa(
                ctx, f"{base}_coords_modalidades.csv", inercia, False)
        except (OSError, ValueError, csv.Error):
            continue
    return figuras


def _classe_mal_representada(ctx: Contexto) -> str | None:
    if len(ctx.ler_objeto(ARQUIVO_AFC)["afc"]["inertia_pct_py"]) < 2:
        return None
    ruins = [(ler_inteiro(linha[""].removeprefix("classe")),
              ler_real(linha["qualidade_2d"]))
             for linha in ctx.ler_tabela(ARQUIVO_AFC_CLASSES)
             if ler_real(linha["qualidade_2d"]) < METADE]
    if not ruins:
        return None
    partes = juntar([escrever_porcento(100 * q) for _, q in ruins])
    classes = ctx.citar_classes([c for c, _ in ruins])
    if len(ruins) == 1:
        return (f"{classes} está mal representada no mapa (só {partes} da variação "
                "dela aparece), e a posição dela pode enganar.")
    return (f"{classes} estão mal representadas no mapa (só {partes} da variação "
            "delas aparece), e a posição delas pode enganar.")


def _grupo_mal_representado(ctx: Contexto) -> str | None:
    dados = ctx.ler_objeto(ARQUIVO_AFC)
    partes, total = [], 0
    for variavel, resumo in dados["afc_por_variavel"].items():
        if len((resumo or {}).get("inertia_pct_py") or []) < 2:
            continue
        linhas = ctx.ler_tabela(
            f"afc_spec/afc_var_{_trecho_do_arquivo(dados, variavel)}"
            "_coords_modalidades.csv")
        ruins = sum(ler_real(li["qualidade_2d"]) < METADE for li in linhas)
        if ruins:
            total += ruins
            partes.append(f"{ruins} dos {len(linhas)} grupos de "
                          f"{_nome_da_variavel(variavel)}")
    if not partes:
        return None
    if total == 1:
        return (f"Nos mapas por variável, está mal representado {juntar(partes)}: a "
                "posição dele pode enganar.")
    return (f"Nos mapas por variável, estão mal representados {juntar(partes)}: a "
            "posição deles pode enganar.")


def interpretar_afc_spec(ctx: Contexto) -> Interpretacao:
    """Interpreta o mapa das classes e as palavras de cada grupo."""
    return montar(
        ctx, [_resumo_do_mapa, _especificidades],
        [_classe_mal_representada, _grupo_mal_representado],
        [_mapa_das_classes, _mapas_por_variavel])


# teste de número de classes --------------------------------------------------

def frases_do_teste(linhas: Sequence[Mapping[str, Any]]) -> tuple[str, ...]:
    """Compara os números de classes testados, sem indicar qual escolher.

    Args:
        linhas: um item por número testado, com ``k``, ``n_classes``,
            ``menor_classe``, ``estabilidade`` e ``desatualizado``.

    Returns:
        As frases que os números permitem.
    """
    valores: list[tuple[int, float]] = []
    menores: dict[int, int] = {}
    obtidas: dict[int, int] = {}
    frases: list[str] = []
    for linha in linhas:
        try:
            if linha.get("desatualizado"):
                continue
            k = ler_inteiro(linha["k"])
            if linha.get("n_classes") is not None:
                obtidas[k] = ler_inteiro(linha["n_classes"])
            valores.append((k, ler_real(linha["estabilidade"])))
            menores[k] = ler_inteiro(linha["menor_classe"])
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    if not valores:
        return ()
    # empate é o que a pessoa vê igual, e não a igualdade na última casa
    vistos = [(k, float(escrever_decimal(v).replace(",", "."))) for k, v in valores]
    melhores, _ = achar_extremos(vistos)
    maior = escrever_decimal(max(v for _, v in valores))
    if len(valores) == 1:
        frases.append(f"Com {contar(melhores[0], 'classe')}, a estabilidade foi "
                      f"{maior}, em que 1 é a mais firme.")
    elif len(melhores) == 1:
        frases.append(f"A maior estabilidade foi com {contar(melhores[0], 'classe')} "
                      f"({maior}, em que 1 é a mais firme).")
    else:
        frases.append(f"A maior estabilidade ({maior}, em que 1 é a mais firme) "
                      f"empatou entre {juntar([str(k) for k in melhores])} classes.")
    com_menor = [k for k in melhores[:MAX_ITENS] if k in menores]
    if len(com_menor) == 1:
        frases.append(f"Com {com_menor[0]}, a menor classe tem "
                      f"{contar(menores[com_menor[0]], 'trecho')}.")
    elif com_menor:
        partes = [f"{contar(menores[k], 'trecho')} com {k}" for k in com_menor]
        frases.append(f"A menor classe tem {juntar(partes)}.")
    faltou = [f"com {k} pedidas, {'saiu' if n == 1 else 'saíram'} {n}"
              for k, n in obtidas.items() if n != k]
    if faltou:
        frases.append(f"O corpus não chegou ao número pedido em todos os testes: "
                      f"{juntar_ate(faltou)}.")
    return tuple(frases)
