"""Mapa das classes e dos grupos (AFC) e palavras de cada grupo."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .base import (
    ERROS_DE_DADO,
    MAX_ITENS,
    VARIAVEL_DO_IMPORTADOR,
    Contexto,
    Interpretacao,
    Linha,
    SemDado,
    achar_extremos,
    citar,
    citar_grupos,
    contar,
    contar_grupos,
    e_ausente,
    escrever_decimal,
    escrever_porcento,
    juntar,
    ler_inteiro,
    ler_real,
    ler_texto,
    montar,
    nomear_variavel,
)
from .grupos import avisar_grupo_de_um_documento, e_nome_de_documento

ARQUIVO_AFC = "afc_spec/afc_spec_comparison.json"
ARQUIVO_AFC_CLASSES = "afc_spec/afc_coords_classes.csv"
COLUNAS_DAS_ESPECIFICIDADES = ("form", "part", "score", "sign")

#: Escore a partir do qual a palavra entra na tabela, o do ``run_afc_spec.py``.
CORTE_DO_ESCORE = 2
#: Abaixo disto, menos da metade da variação do ponto aparece no mapa.
METADE = 0.5
MAX_VARIAVEIS = 3
MAX_GRUPOS = 4
#: Com mais grupos do que isto na frase, cada um cita uma palavra só.
MAX_GRUPOS_COM_LISTA = 2
#: Palavras por grupo quando sobra variável e a frase ganha a contagem delas.
MAX_PALAVRAS_COM_SOBRA = 2
#: Pontos com que os dois eixos somam 100% por construção.
PONTOS_SEM_SOBRA = 3


def _resumo_do_mapa(ctx: Contexto) -> str:
    inercia = [ler_real(p) for p in
               ctx.ler_objeto(ARQUIVO_AFC)["afc"]["inertia_pct_py"]]
    n_classes = len(ctx.ler_tabela(ARQUIVO_AFC_CLASSES))
    if n_classes == 2:
        return ("Com 2 classes há um eixo só, que resume 100% da diferença por "
                "construção, e não há mapa.")
    if n_classes == PONTOS_SEM_SOBRA:
        return ("Com 3 classes, o mapa resume 100% da diferença de vocabulário por "
                "construção, e isso não é um achado.")
    if len(inercia) < 2:
        raise SemDado("mapa sem dois eixos")
    return (f"Os dois primeiros eixos resumem {escrever_porcento(sum(inercia[:2]))} da "
            "diferença de vocabulário entre as classes.")


# palavras de cada grupo -----------------------------------------------------

def _trecho_do_arquivo(dados: Mapping[str, Any], variavel: str) -> str:
    """Trecho do nome dos arquivos da variável."""
    return str((dados.get("nomes_de_arquivo") or {}).get(variavel, variavel))


def _palavras_por_grupo(
    linhas: Sequence[Linha],
) -> list[tuple[str, list[tuple[float, str]]]]:
    """Escore e palavra acima do esperado, os grupos de maior escore primeiro."""
    formas: dict[str, list[tuple[float, str]]] = {}
    for linha in linhas:
        if linha["sign"] == "+" and not e_ausente(linha["part"]):
            formas.setdefault(ler_texto(linha["part"]), []).append(
                (ler_real(linha["score"]), linha["form"]))
    for pares in formas.values():
        pares.sort(key=lambda par: -par[0])
    return sorted(formas.items(), key=lambda grupo: -grupo[1][0][0])


def _palavras_da_variavel(
    ctx: Contexto, variavel: str, trecho: str, max_palavras: int,
) -> str:
    grupos = _palavras_por_grupo(ctx.ler_tabela(
        f"afc_spec/specificities_{trecho}.csv", *COLUNAS_DAS_ESPECIFICIDADES))
    nome = nomear_variavel(variavel)
    if not grupos:
        quem = ("documento" if variavel == VARIAVEL_DO_IMPORTADOR
                else f"grupo de {nome}")
        return f"Nenhum {quem} tem palavra acima do corte."
    citados = grupos[:MAX_GRUPOS]
    partes = []
    for grupo, pares in citados:
        escore = escrever_decimal(pares[0][0], 1)
        if len(citados) > MAX_GRUPOS_COM_LISTA:
            ate = "" if partes else "até "
            partes.append(f"{grupo} ({ate}{escore}, {citar(pares[0][1])})")
        else:
            palavras = juntar([citar(forma) for _, forma in pares[:max_palavras]])
            partes.append(f"{grupo}, até {escore} ({palavras})")
    if len(grupos) == 1:
        return (f"Por {nome}, só um grupo passa do corte de escore {CORTE_DO_ESCORE}: "
                f"{partes[0]}.")
    if len(grupos) > MAX_GRUPOS:
        partes.append(f"mais {contar(len(grupos) - MAX_GRUPOS, 'grupo')} na tabela")
    return (f"Por {nome}, passam do corte de escore {CORTE_DO_ESCORE}: "
            f"{juntar(partes)}.")


def _variaveis_analisadas(ctx: Contexto) -> dict[str, str]:
    """Variáveis com especificidades e o trecho do nome dos arquivos delas.

    A que repete o nome do documento fica fora, porque o grupo seria o documento.
    """
    dados = ctx.ler_objeto(ARQUIVO_AFC)
    return {variavel: _trecho_do_arquivo(dados, variavel)
            for variavel, resumo in dados["specificities"].items()
            if not (resumo or {}).get("pulada")
            and not e_nome_de_documento(ctx, variavel)}


def _especificidades(ctx: Contexto) -> list[str]:
    variaveis = _variaveis_analisadas(ctx)
    n_palavras = (MAX_PALAVRAS_COM_SOBRA if len(variaveis) > MAX_VARIAVEIS
                  else MAX_ITENS)
    frases = []
    for variavel, trecho in variaveis.items():
        try:
            frases.append(_palavras_da_variavel(ctx, variavel, trecho, n_palavras))
        except ERROS_DE_DADO:
            continue
    sobra = len(frases) - MAX_VARIAVEIS
    if sobra > 0:
        mais = contar(sobra, "variável", "variáveis")
        return [*frases[:MAX_VARIAVEIS - 1],
                f"{frases[MAX_VARIAVEIS - 1]} Há mais {mais} na tabela."]
    return frases


def _dizer_a_mais_forte(
    linhas: Sequence[Linha], sinal: str, comeco: str, variavel: str,
) -> str | None:
    """Diz a palavra de maior escore num dos sentidos, se não há empate."""
    pares = [((li["form"], ler_texto(li["part"])), abs(ler_real(li["score"])))
             for li in linhas if li["sign"] == sinal and not e_ausente(li["part"])]
    if not pares:
        return None
    achadas, escore = achar_extremos(pares)
    if len(achadas) > 1:
        return None
    forma, grupo = achadas[0]
    return (f"{comeco} é {citar(forma)}, n{citar_grupos([grupo], variavel)} (escore "
            f"{escrever_decimal(escore, 1)}).")


def _barras_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    """Frases da figura das especificidades de cada variável."""
    figuras = {}
    for variavel, trecho in _variaveis_analisadas(ctx).items():
        base = f"afc_spec/specificities_{trecho}"
        try:
            linhas = ctx.ler_tabela(f"{base}.csv", *COLUNAS_DAS_ESPECIFICIDADES)
            frases = [
                _dizer_a_mais_forte(linhas, "+", "A palavra mais específica", variavel),
                _dizer_a_mais_forte(linhas, "-", "A mais evitada", variavel)]
        except ERROS_DE_DADO:
            continue
        figuras[f"{base}.png"] = [frase for frase in frases if frase]
    return figuras


# mapas ----------------------------------------------------------------------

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


def _citar_pontos(ctx: Contexto, pontos: Sequence[str], variavel: str | None) -> str:
    if variavel is None:
        return ctx.citar_classes(
            [ler_inteiro(p.removeprefix("classe")) for p in pontos])
    return citar_grupos([ler_texto(p) for p in pontos], variavel)


def _dizer_eixo(
    ctx: Contexto, linhas: Sequence[Linha], eixo: int, percentual: float,
    variavel: str | None,
) -> str:
    """Diz quem mais pesa num eixo do mapa e de que lado está.

    Pesar é ter contribuição acima da média. O eixo é a direção de maior
    variação, e os dois lados dele não são o par mais distante.
    """
    direcao, lados = (("horizontal", ("à esquerda", "à direita")) if eixo == 1
                      else ("vertical", ("embaixo", "em cima")))
    por_lado = [(pontos, lado) for pontos, lado in
                zip(_lados_do_eixo(linhas, eixo), lados) if pontos]
    if not por_lado:
        raise SemDado("nenhum ponto acima da média")
    verbo = "pesa" if sum(len(pontos) for pontos, _ in por_lado) == 1 else "pesam"
    quem = ", e ".join(f"{_citar_pontos(ctx, pontos, variavel)}, {lado}"
                       for pontos, lado in por_lado)
    fim = ""
    if variavel is not None and eixo == 2 and len(linhas) == PONTOS_SEM_SOBRA:
        fim = ": com 3 grupos, os dois eixos somam 100% por construção"
    return (f"Na {direcao} ({escrever_porcento(percentual)} da diferença), {verbo} "
            f"mais {quem}{fim}.")


def _frases_do_mapa(
    ctx: Contexto, relativo: str, inercia: Sequence[Any], variavel: str | None,
) -> list[str]:
    linhas = ctx.ler_tabela(relativo)
    frases = []
    for eixo in (1, 2):
        try:
            frases.append(_dizer_eixo(
                ctx, linhas, eixo, ler_real(inercia[eixo - 1]), variavel))
        except ERROS_DE_DADO:
            continue
    return frases


def _mapa_das_classes(ctx: Contexto) -> dict[str, list[str]]:
    inercia = ctx.ler_objeto(ARQUIVO_AFC)["afc"]["inertia_pct_py"]
    if len(inercia) < 2:
        return {}
    return {"afc_spec/afc_plane.png":
            _frases_do_mapa(ctx, ARQUIVO_AFC_CLASSES, inercia, None)}


def _mapas_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    dados = ctx.ler_objeto(ARQUIVO_AFC)
    figuras = {}
    for variavel, resumo in dados["afc_por_variavel"].items():
        inercia = (resumo or {}).get("inertia_pct_py") or []
        if len(inercia) < 2 or e_nome_de_documento(ctx, variavel):
            continue
        base = f"afc_spec/afc_var_{_trecho_do_arquivo(dados, variavel)}"
        try:
            figuras[f"{base}_plane.png"] = _frases_do_mapa(
                ctx, f"{base}_coords_modalidades.csv", inercia, variavel)
        except ERROS_DE_DADO:
            continue
    return figuras


# cautelas -------------------------------------------------------------------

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
        return (f"{classes} está mal representada no mapa ({partes} da variação "
                "dela aparece), e a posição dela pode enganar.")
    return (f"{classes} estão mal representadas no mapa ({partes} da variação "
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
            partes.append(f"{ruins} dos {contar_grupos(len(linhas), variavel)}")
    if not partes:
        return None
    if total == 1:
        return (f"Nos mapas por variável, está mal representado {juntar(partes)}: a "
                "posição dele pode enganar.")
    return (f"Nos mapas por variável, estão mal representados {juntar(partes)}: a "
            "posição deles pode enganar.")


def _grupo_de_um_documento(ctx: Contexto) -> str | None:
    return avisar_grupo_de_um_documento(
        ctx, dict.fromkeys(_variaveis_analisadas(ctx)))


def interpretar_afc_spec(ctx: Contexto) -> Interpretacao:
    """Interpreta o mapa das classes e as palavras de cada grupo."""
    return montar(
        ctx, [_resumo_do_mapa, _especificidades],
        [_grupo_de_um_documento, _classe_mal_representada, _grupo_mal_representado],
        [_mapa_das_classes, _barras_por_variavel, _mapas_por_variavel])
