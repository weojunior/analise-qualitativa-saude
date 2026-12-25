"""Mapa de calor, nuvens, resumo e corpus colorido, que saem das classes."""

from __future__ import annotations

from collections import Counter

from .base import (
    MAX_FRASES,
    MAX_ITENS,
    Contexto,
    Interpretacao,
    SemDado,
    achar_extremos,
    citar,
    contar,
    dizer_alcance,
    dizer_primeiros,
    e_ausente,
    escrever_porcento,
    figura,
    juntar,
    ler_inteiro,
    ler_real,
    ler_texto,
    montar,
)
from .classes import (
    SEM_CLASSE,
    contar_documentos,
    contar_documentos_por_classe,
    ler_classe_e_documento,
)

ARQUIVO_DOS_TRECHOS = "uce_meta.csv"
ARQUIVO_MAPA_DE_CALOR = "extras/heatmap_forms_classes.csv"
ARQUIVO_NUVENS = "extras/nuvem_classes.csv"
MANIFESTO_NUVENS = "extras/manifesto_extras_nuvem_classes.json"
ARQUIVO_RESUMO = "extras/resumo_classes.csv"
TAMANHO_PELA_FREQUENCIA = "frequencia"

#: Classes por frase no resumo e no máximo de classes citadas nele.
CLASSES_POR_FRASE = 2
MAX_CLASSES_DO_RESUMO = 6


def _proporcoes_do_mapa(ctx: Contexto) -> dict[str, dict[int, float]]:
    """Proporção de trechos por palavra e classe do mapa de calor.

    A tabela é longa, uma linha por palavra e classe: ``forma;classe;proporcao``,
    com a proporção de 0 a 1.
    """
    mapa: dict[str, dict[int, float]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_MAPA_DE_CALOR):
        mapa.setdefault(ler_texto(linha["forma"]), {})[
            ler_inteiro(linha["classe"])] = ler_real(linha["proporcao"])
    if not mapa or min(len(classes) for classes in mapa.values()) < 2:
        raise SemDado("mapa de calor com menos de duas classes")
    return mapa


def _amplitudes(ctx: Contexto) -> list[tuple[str, float]]:
    return [(forma, max(valores.values()) - min(valores.values()))
            for forma, valores in _proporcoes_do_mapa(ctx).items()]


def _palavras_que_mudam(ctx: Contexto) -> str | None:
    pares = _amplitudes(ctx)
    if achar_extremos(pares)[1] == 0:
        return None
    return dizer_primeiros(
        "A palavra do mapa que mais muda de uma classe para outra",
        "As palavras do mapa que mais mudam de uma classe para outra", pares)


def _palavras_que_nao_mudam(ctx: Contexto) -> str | None:
    pares = _amplitudes(ctx)
    if len(pares) <= 2 * MAX_ITENS:
        return None
    return dizer_primeiros("A que menos muda", "As que menos mudam",
                           [(forma, -amplitude) for forma, amplitude in pares])


def _maior_mudanca(ctx: Contexto) -> str | None:
    palavras, maior = achar_extremos(_amplitudes(ctx))
    if maior == 0:
        return None
    valores = _proporcoes_do_mapa(ctx)[palavras[0]]
    altas, alta = achar_extremos(sorted(valores.items()))
    baixas, baixa = achar_extremos(sorted(valores.items()), menor=True)
    x, y = escrever_porcento(100 * alta), escrever_porcento(100 * baixa)
    return (f"{citar(palavras[0])} está em {x} dos trechos da "
            f"{ctx.citar_classe(altas[0])} e em {y} dos da "
            f"{ctx.citar_classe(baixas[0])}.")


def interpretar_heatmap(ctx: Contexto) -> Interpretacao:
    """Interpreta o mapa de calor das palavras por classe."""
    return montar(ctx, [_palavras_que_mudam, _palavras_que_nao_mudam], [],
                  [figura("extras/heatmap_forms_classes.png", _maior_mudanca)])


def _nuvens_por_classe(ctx: Contexto) -> dict[str, list[str]]:
    por_frequencia = (ctx.ler_parametro(MANIFESTO_NUVENS, "tamanho")
                      == TAMANHO_PELA_FREQUENCIA)
    classes: dict[int, list[tuple[str, float]]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_NUVENS):
        classes.setdefault(ler_inteiro(linha["classe"]), []).append(
            (linha["forma"], ler_real(linha["tamanho"])))
    figuras = {}
    for classe, pares in classes.items():
        nome = ctx.citar_classe(classe)
        comecos = (
            (f"Das palavras acima do esperado na {nome}, a mais frequente",
             f"Das palavras acima do esperado na {nome}, as mais frequentes")
            if por_frequencia
            else (f"A palavra mais acima do esperado na {nome}",
                  f"As palavras mais acima do esperado na {nome}"))
        figuras[f"extras/nuvem_classe_{classe}.png"] = [
            dizer_primeiros(*comecos, pares)]
    return figuras


def interpretar_nuvem_classes(ctx: Contexto) -> Interpretacao:
    """Interpreta a nuvem de cada classe, uma frase por figura."""
    return montar(ctx, figuras=[_nuvens_por_classe])


def _resumo_por_classe(ctx: Contexto) -> list[str]:
    contagens: dict[int, Counter[str]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_RESUMO):
        if e_ausente(linha["termos_casados"]):
            continue
        termos = [t.strip() for t in linha["termos_casados"].split(",") if t.strip()]
        contagens.setdefault(ler_inteiro(linha["classe"]), Counter()).update(
            dict.fromkeys(termos, 1))
    citadas = []
    for classe, contagem in sorted(contagens.items())[:MAX_CLASSES_DO_RESUMO]:
        palavras = [citar(t) for t, _ in contagem.most_common(MAX_ITENS)]
        citadas.append((ctx.citar_classe(classe), juntar(palavras)))
    frases = []
    for i in range(0, len(citadas), CLASSES_POR_FRASE):
        partes = [f"{'As frases' if j == 0 else 'As'} da {classe} juntam {palavras}."
                  for j, (classe, palavras)
                  in enumerate(citadas[i:i + CLASSES_POR_FRASE])]
        frases.append(" ".join(partes))
    sobra = len(contagens) - MAX_CLASSES_DO_RESUMO
    if sobra > 0:
        frases.append(f"Há mais {contar(sobra, 'classe')} no arquivo.")
    return frases[:MAX_FRASES]


def interpretar_resumo(ctx: Contexto) -> Interpretacao:
    """Interpreta as frases escolhidas de cada classe."""
    return montar(ctx, [_resumo_por_classe])


def _documentos_de_uma_classe(ctx: Contexto) -> str:
    pares = ler_classe_e_documento(ctx)
    # a tabela das classes não tem o trecho sem palavra da análise
    totais = Counter(ler_texto(li["uci_id"]) for li in
                     ctx.ler_tabela(ARQUIVO_DOS_TRECHOS, "uci_id"))
    if not totais or Counter(documento for _, documento in pares) - totais:
        raise SemDado("trechos de outra preparação")
    presos = {documento for (classe, documento), n in Counter(pares).items()
              if classe != SEM_CLASSE and 2 * n > totais[documento]}
    total = contar_documentos(ctx)
    if not presos:
        return "Nenhum documento tem mais da metade dos trechos numa classe só."
    if total == 1:
        return "Uma classe sozinha tem mais da metade dos trechos do documento."
    if len(presos) == total:
        return ("Em todos os documentos, uma classe sozinha tem mais da metade dos "
                "trechos.")
    return (f"Em {len(presos)} dos {total} documentos, uma classe sozinha tem mais da "
            "metade dos trechos.")


def _mais_e_menos_espalhada(ctx: Contexto) -> str | None:
    espalhadas, total = contar_documentos_por_classe(ctx)
    if len(espalhadas) == 1:
        return None
    mais, n_mais = achar_extremos(list(espalhadas.items()))
    menos, n_menos = achar_extremos(list(espalhadas.items()), menor=True)
    if n_mais == n_menos:
        if n_mais == total:
            return f"Todas as classes aparecem em {dizer_alcance(total, total)}."
        return f"Cada classe aparece em {dizer_alcance(int(n_mais), total)}."
    inicio = ("A classe mais espalhada é" if len(mais) == 1
              else "As classes mais espalhadas são")
    meio = "a menos espalhada," if len(menos) == 1 else "as menos espalhadas,"
    return (f"{inicio} {ctx.citar_classes(mais)}, em "
            f"{dizer_alcance(int(n_mais), total)}, e {meio} "
            f"{ctx.citar_classes(menos)}, em {int(n_menos)}.")


def interpretar_corpus_colorido(ctx: Contexto) -> Interpretacao:
    """Interpreta a distribuição das classes nos documentos."""
    return montar(ctx, [_documentos_de_uma_classe, _mais_e_menos_espalhada])
