"""Janela, emoções, sentimento e saturação."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from .base import (
    ERROS_DE_DADO,
    MAX_ITENS,
    Contexto,
    Interpretacao,
    Linha,
    SemDado,
    achar_extremos,
    citar,
    citar_grupos,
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
from .grupos import avisar_grupo_de_um_documento, e_nome_de_documento

ARQUIVO_JANELA = "janela/janela_termos.csv"
ARQUIVO_JANELA_RESUMO = "janela/janela_termos.json"
ARQUIVO_EMOCOES = "emotions/emotions.json"
ARQUIVO_EMOCOES_AUDITORIA = "emotions/emotions_auditoria_tokens.csv"
ARQUIVO_EMOCOES_GERAL = "emotions/emotions_overall.csv"
ARQUIVO_EMOCOES_POR_DOCUMENTO = "emotions/emotions_per_doc.csv"
MANIFESTO_SENTIMENTO = "sentiment/manifesto_sentiment.json"
ARQUIVO_AUDITORIA = "auditoria_preparo.json"
ARQUIVO_FORMAS = "forms.csv"
MANIFESTO_SATURACAO = "saturation/manifesto_saturation.json"
ARQUIVO_SATURACAO = "saturation/saturation_summary.json"
ARQUIVO_SATURACAO_PASSOS = "saturation/saturation_chronological.csv"

MODO_POR_DOCUMENTO = "por_uci"
#: Janelas que o documento precisa ter para o pico ter começo, meio e fim.
MIN_JANELAS = 3
TERCOS = ("começo", "meio", "fim")
MAX_TERMOS_DA_FIGURA = 2
#: As oito emoções do léxico NRC, sem os polos positivo e negativo.
EMOCOES = ("raiva", "antecipação", "nojo", "medo", "alegria", "tristeza", "surpresa",
           "confiança")
#: Valores da variável para os quais a comparação de emoções cabe numa frase.
MIN_VALORES, MAX_VALORES = 2, 6
#: Diferença, em décimos de palavra a cada cem e já arredondada, até a qual os
#: grupos quase não diferem.
DECIMOS_QUASE_IGUAIS = 1
SALDOS = ("positivo", "neutro", "negativo")
SENTIDO_DO_SALDO = {
    "positivo": "há mais palavras positivas do que negativas do léxico",
    "neutro": "as palavras positivas e as negativas do léxico empatam",
    "negativo": "há mais palavras negativas do que positivas do léxico"}
NIVEIS_DO_SENTIMENTO = {"uci": "documento", "uce": "trecho"}
SEM_VALOR = "(sem valor)"
#: A etapa só conta as palavras que passaram da frequência mínima no corpus.
VOCABULARIO = "o vocabulário da análise"
#: Critérios da saturação, na ordem da frase.
CRITERIOS: tuple[tuple[str, str], ...] = (
    ("vocabulario", VOCABULARIO), ("chd_estabilidade", "as classes"),
    ("formas_caracteristicas", "as palavras típicas"))
LIMIAR_DAS_NOVAS = "new_ratio"


# janela ----------------------------------------------------------------------

def _termos_da_janela(ctx: Contexto) -> list[str]:
    termos = [t["termo"] for t in ctx.ler_objeto(ARQUIVO_JANELA_RESUMO)["termos"]]
    if not termos:
        raise SemDado("nenhum termo")
    return termos


def _linhas_do_termo(ctx: Contexto, termo: str) -> list[Linha]:
    linhas = [li for li in ctx.ler_tabela(ARQUIVO_JANELA) if li["termo"] == termo]
    if not linhas:
        raise SemDado("termo sem janelas")
    return linhas


def _presenca_do_termo(ctx: Contexto, termo: str) -> str:
    dados = ctx.ler_objeto(ARQUIVO_JANELA_RESUMO)
    linhas = _linhas_do_termo(ctx, termo)
    contagens = [(li, ler_inteiro(li["contagem"])) for li in linhas]
    com_termo = [li for li, n in contagens if n > 0]
    if not com_termo:
        return f"{citar(termo)} não aparece em nenhuma janela."
    if dados["modo"] == MODO_POR_DOCUMENTO:
        presentes = len({li["uci_id"] for li in com_termo})
        onde = f"nas janelas de {dizer_alcance(presentes, ler_inteiro(dados['n_uci']))}"
    else:
        onde = (f"em {escrever_inteiro(len(com_termo))} das "
                f"{contar(len(linhas), 'janela')}")
    densas, maior = achar_extremos(contagens)
    tamanho = ler_inteiro(densas[0]["fim"]) - ler_inteiro(densas[0]["inicio"]) + 1
    return (f"{citar(termo)} aparece {onde}. A janela mais densa tem "
            f"{contar(int(maior), 'ocorrência')} em {tamanho} palavras analisadas.")


def _presenca_dos_termos(ctx: Contexto) -> list[str]:
    return [_presenca_do_termo(ctx, t) for t in _termos_da_janela(ctx)[:MAX_ITENS]]


def _terco_do_pico(contagens: Sequence[tuple[int, int]]) -> str | None:
    """Terço da sequência de janelas em que fica a de maior contagem.

    Args:
        contagens: número da janela e contagem do termo nela.

    Returns:
        "começo", "meio" ou "fim", ou None com menos de ``MIN_JANELAS`` janelas
        ou com picos empatados em terços diferentes.
    """
    ordenadas = [n for _, n in sorted(contagens)]
    if len(ordenadas) < MIN_JANELAS:
        return None
    ultima = len(ordenadas) - 1
    maior = max(ordenadas)
    # posição relativa de 0 a 1, em inteiros para o limite do terço ser exato
    tercos = {0 if 3 * i < ultima else 2 if 3 * i > 2 * ultima else 1
              for i, n in enumerate(ordenadas) if n == maior}
    return TERCOS[tercos.pop()] if len(tercos) == 1 else None


def _pico_no_corpus(ctx: Contexto, termo: str) -> str | None:
    """Lugar do pico na sequência única de janelas do modo global."""
    contagens = [(i, ler_inteiro(li["contagem"]))
                 for i, li in enumerate(_linhas_do_termo(ctx, termo), start=1)]
    densas, maior = achar_extremos(contagens)
    if maior == 0:
        return None
    total = contar(len(contagens), "janela")
    if len(densas) > 1:
        return (f"{citar(termo)} chega ao máximo em "
                f"{escrever_inteiro(len(densas))} das {total}.")
    return f"{citar(termo)} chega ao máximo na {densas[0]}ª das {total}."


def _pico_do_termo(ctx: Contexto, termo: str) -> str | None:
    if ctx.ler_objeto(ARQUIVO_JANELA_RESUMO)["modo"] != MODO_POR_DOCUMENTO:
        return _pico_no_corpus(ctx, termo)
    documentos: dict[str, list[tuple[int, int]]] = {}
    for linha in _linhas_do_termo(ctx, termo):
        documentos.setdefault(linha["uci_id"], []).append(
            (ler_inteiro(linha["janela"]), ler_inteiro(linha["contagem"])))
    com_termo = [c for c in documentos.values() if any(n > 0 for _, n in c)]
    tercos = Counter(_terco_do_pico(c) for c in com_termo)
    fora = tercos.pop(None, 0)
    if not tercos:
        return None
    janela = f"a janela com mais {citar(termo)} fica no"
    dentro = contar(len(com_termo) - fora, "documento")
    if len(tercos) == 1:
        frase = f"Em {dentro}, {janela} {next(iter(tercos))} do texto."
    else:
        lugares = juntar([f"no {t} em {tercos[t]}" for t in TERCOS if tercos[t]])
        frase = f"Em {dentro}, {janela.removesuffix(' no')} {lugares}."
    if fora:
        verbo = "Ficou de fora" if fora == 1 else "Ficaram de fora"
        frase += (f" {verbo} {contar(fora, 'documento')}, por empate ou por ter menos "
                  f"de {MIN_JANELAS} janelas.")
    return frase


def _picos(ctx: Contexto) -> list[str]:
    frases = [_pico_do_termo(ctx, t)
              for t in _termos_da_janela(ctx)[:MAX_TERMOS_DA_FIGURA]]
    return [frase for frase in frases if frase]


def _janelas_de_dois_documentos(ctx: Contexto) -> str | None:
    dados = ctx.ler_objeto(ARQUIVO_JANELA_RESUMO)
    n = ler_inteiro(dados["n_janelas_que_atravessam"])
    if dados["modo"] == MODO_POR_DOCUMENTO or n == 0:
        return None
    verbo = "junta" if n == 1 else "juntam"
    return (f"{contar(n, 'janela')} {verbo} o fim de um documento com o começo de "
            "outro, e o lugar do máximo depende da ordem dos arquivos.")


def interpretar_janela(ctx: Contexto) -> Interpretacao:
    """Interpreta a presença dos termos ao longo dos textos."""
    return montar(ctx, [_presenca_dos_termos], [_janelas_de_dois_documentos],
                  [figura("janela/janela_termos.png", _picos)])


# emoções ----------------------------------------------------------------------

def _palavras_com_emocao(ctx: Contexto, n_tokens: int) -> int | None:
    """Conta as palavras com alguma das oito emoções, sem as que só têm polo."""
    try:
        linhas = ctx.ler_tabela(ARQUIVO_EMOCOES_AUDITORIA, "sentimentos")
    except ERROS_DE_DADO:
        return None
    if len(linhas) != n_tokens:
        return None
    emocoes = set(EMOCOES)
    return sum(not emocoes.isdisjoint(li["sentimentos"].split("|")) for li in linhas)


def _cobertura_do_lexico(ctx: Contexto) -> str:
    contagem = ctx.ler_objeto(ARQUIVO_EMOCOES)["contagem"]
    total = ler_inteiro(contagem["n_tokens"])
    parte = escrever_porcento(100 * ler_inteiro(contagem["n_casados"]) / total)
    frase = f"{parte} das palavras do corpus estão no léxico"
    com_emocao = _palavras_com_emocao(ctx, total)
    if com_emocao is None:
        return f"{frase}, com emoção ou só com polo positivo ou negativo."
    return (f"{frase}, e {escrever_porcento(100 * com_emocao / total)} têm alguma "
            "emoção marcada.")


def _medias_das_emocoes(ctx: Contexto) -> list[tuple[str, float]]:
    medias = [(li[""], ler_real(li["media_corpus"]))
              for li in ctx.ler_tabela(ARQUIVO_EMOCOES_GERAL) if li[""] in EMOCOES]
    if len(medias) < 2:
        raise SemDado("emoções de menos")
    return medias


def _emocoes_mais_presentes(ctx: Contexto) -> str:
    medias = _medias_das_emocoes(ctx)
    mais, maior = achar_extremos(medias)
    menos, menor = achar_extremos(medias, menor=True)
    if maior == menor:
        raise SemDado("todas as emoções empatadas")
    ultima = f"{'a' if len(menos) == 1 else 'as'} com menos, {juntar_ate(menos)}"
    inicio = "As emoções com mais palavras contadas"
    if len(mais) > 1:
        return f"{inicio}, empatadas, são {juntar_ate(mais)}, e {ultima}."
    ordem = [e for e, _ in sorted(medias, key=lambda par: -par[1])[:MAX_ITENS]]
    return f"{inicio} são {juntar(ordem)}, e {ultima}."


def _media_por_documento(ctx: Contexto) -> str:
    medias = _medias_das_emocoes(ctx)
    mais, maior = achar_extremos(medias)
    menos, menor = achar_extremos(medias, menor=True)
    if maior == 0:
        raise SemDado("nenhuma palavra de emoção")
    fim = (f"nenhuma ligada a {menos[0]}" if menor == 0
           else f"{escrever_decimal(menor, 1)} ligadas a {menos[0]}")
    return (f"Em média, cada documento tem {escrever_decimal(maior, 1)} palavras "
            f"ligadas a {mais[0]} e {fim}.")


def _taxas_por_grupo(
    linhas: Sequence[Linha], variavel: str,
) -> dict[str, dict[str, float]]:
    """Palavras de cada emoção a cada cem do grupo, sem os documentos sem valor."""
    somas: dict[str, Counter[str]] = {}
    for linha in linhas:
        if e_ausente(linha[variavel]):
            continue
        grupo = somas.setdefault(ler_texto(linha[variavel]), Counter())
        for coluna in (*EMOCOES, "n_tokens"):
            grupo[coluna] += ler_inteiro(linha[coluna])
    return {grupo: {e: 100 * soma[e] / soma["n_tokens"] for e in EMOCOES}
            for grupo, soma in somas.items() if soma["n_tokens"]}


def _maior_diferenca(ctx: Contexto, variavel: str) -> str | None:
    taxas = _taxas_por_grupo(ctx.ler_tabela(ARQUIVO_EMOCOES_POR_DOCUMENTO), variavel)
    if not MIN_VALORES <= len(taxas) <= MAX_VALORES:
        return None
    por_emocao = {e: [taxa[e] for taxa in taxas.values()] for e in EMOCOES}
    diferencas = [(e, max(v) - min(v)) for e, v in por_emocao.items()]
    emocoes, maior = achar_extremos(diferencas)
    if maior == 0:
        return None
    emocao = emocoes[0]
    pares = [(grupo, t[emocao]) for grupo, t in taxas.items()]
    altos, alta = achar_extremos(pares)
    baixos, baixa = achar_extremos(pares, menor=True)
    if round(10 * alta) - round(10 * baixa) <= DECIMOS_QUASE_IGUAIS:
        return ("Descontado o tamanho dos textos, os grupos quase não diferem em "
                "nenhuma emoção.")
    x, y = escrever_decimal(alta, 1), escrever_decimal(baixa, 1)
    return (f"Descontado o tamanho dos textos, a maior diferença é em {emocao}: {x} a "
            f"cada cem palavras n{citar_grupos(altos, variavel)} e {y} "
            f"n{citar_grupos(baixos, variavel)}.")


def _variaveis_das_emocoes(ctx: Contexto) -> dict[str, str]:
    """Tabela de cada variável e o nome original dela, na primeira coluna."""
    variaveis = {}
    for caminho in sorted((ctx.pasta / "emotions").glob("emotions_by_*.csv")):
        relativo = f"emotions/{caminho.name}"
        try:
            variavel = next(iter(ctx.ler_tabela(relativo)[0]))
        except (*ERROS_DE_DADO, IndexError):
            continue
        if not e_nome_de_documento(ctx, variavel):
            variaveis[relativo] = variavel
    return variaveis


def _emocoes_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    figuras = {}
    for relativo, variavel in _variaveis_das_emocoes(ctx).items():
        try:
            frase = _maior_diferenca(ctx, variavel)
        except ERROS_DE_DADO:
            continue
        if frase:
            figuras[relativo.removesuffix(".csv") + ".png"] = [frase]
    return figuras


def _grupo_pequeno_nas_emocoes(ctx: Contexto) -> str | None:
    return avisar_grupo_de_um_documento(
        ctx, dict.fromkeys(_variaveis_das_emocoes(ctx).values()))


def _lexico_desigual(ctx: Contexto) -> str:
    _medias_das_emocoes(ctx)
    return ("O léxico tem mais palavras de umas emoções do que de outras, então "
            "compare grupos na mesma emoção, e não uma emoção com outra.")


def interpretar_emotions(ctx: Contexto) -> Interpretacao:
    """Interpreta a contagem de palavras do léxico de emoções."""
    return montar(
        ctx, [_cobertura_do_lexico, _emocoes_mais_presentes],
        [_lexico_desigual, _grupo_pequeno_nas_emocoes],
        [figura("emotions/emotions_overall.png", _media_por_documento),
         _emocoes_por_variavel])


# sentimento --------------------------------------------------------------------

def _nivel(ctx: Contexto) -> str:
    nivel = ctx.ler_parametro(MANIFESTO_SENTIMENTO, "level")
    if nivel in NIVEIS_DO_SENTIMENTO:
        return nivel
    for candidato in NIVEIS_DO_SENTIMENTO:
        if (ctx.pasta / f"sentiment/sentiment_{candidato}.csv").is_file():
            return candidato
    raise SemDado("sentimento sem tabela")


def _saldos(ctx: Contexto) -> tuple[Counter[str], str]:
    nivel = _nivel(ctx)
    saldos = Counter(ler_texto(li["rotulo"]) for li in
                     ctx.ler_tabela(f"sentiment/sentiment_{nivel}.csv"))
    if not saldos or set(saldos) - set(SALDOS):
        raise SemDado("rótulos de sentimento inesperados")
    return saldos, NIVEIS_DO_SENTIMENTO[nivel]


def _contagem_dos_saldos(ctx: Contexto) -> str:
    saldos, unidade = _saldos(ctx)
    presentes = [saldo for saldo in SALDOS if saldos[saldo]]
    ausentes = [saldo for saldo in SALDOS if not saldos[saldo]]
    total = sum(saldos.values())
    if len(presentes) == 1:
        onde = (f"No único {unidade}" if total == 1
                else f"Em todos os {contar(total, unidade)}")
        return f"{onde} {SENTIDO_DO_SALDO[presentes[0]]} (saldo {presentes[0]})."
    verbo = "tem" if saldos[presentes[0]] == 1 else "têm"
    partes = [f"{escrever_inteiro(saldos[saldo])} {f'{verbo} saldo ' if i == 0 else ''}"
              f"{saldo}" for i, saldo in enumerate(presentes)]
    fim = "".join(f", e nenhum, {saldo}" for saldo in ausentes)
    return ("Saldo é a conta das palavras positivas menos as negativas do léxico. De "
            f"{contar(total, unidade)}, {juntar(partes)}{fim}.")


def _sem_palavra_do_lexico(ctx: Contexto) -> str | None:
    nivel = _nivel(ctx)
    vazios = sum(ler_inteiro(li["n_pos"]) + ler_inteiro(li["n_neg"]) == 0
                 for li in ctx.ler_tabela(f"sentiment/sentiment_{nivel}.csv"))
    if not vazios:
        return None
    conta = "conta como neutro" if vazios == 1 else "contam como neutros"
    return (f"Em {contar(vazios, NIVEIS_DO_SENTIMENTO[nivel])}, nenhuma palavra do "
            f"léxico apareceu, e por isso {conta}.")


def _saldo_que_predomina(ctx: Contexto) -> str:
    saldos, unidade = _saldos(ctx)
    total = sum(saldos.values())
    saldo, n = max(saldos.items(), key=lambda par: par[1])
    if 2 * n > total:
        parte = escrever_porcento(100 * n / total)
        if parte == escrever_porcento(50):
            return (f"O saldo {saldo} passa pouco da metade: {escrever_inteiro(n)} de "
                    f"{contar(total, unidade)}.")
        return f"Predomina o saldo {saldo}, com {parte}."
    partes = [f"{s} {escrever_porcento(100 * saldos[s] / total)}" for s in SALDOS]
    return f"Nenhum saldo passa da metade: {juntar(partes)}."


def _figura_geral_do_sentimento(ctx: Contexto) -> dict[str, list[str]]:
    if len(+_saldos(ctx)[0]) == 1:
        return {}  # a frase do bloco já diz que todos têm o mesmo saldo
    return {f"sentiment/sentiment_{_nivel(ctx)}_geral.png": [_saldo_que_predomina(ctx)]}


def _dizer_tamanhos(tamanhos: Sequence[int], unidade: str) -> str:
    """Diz "2 trechos", "2 trechos cada" ou "de 2 a 9 trechos cada"."""
    menor, maior = min(tamanhos), max(tamanhos)
    if len(tamanhos) == 1:
        return contar(maior, unidade)
    if menor == maior:
        return f"{contar(maior, unidade)} cada"
    return f"de {escrever_inteiro(menor)} a {contar(maior, unidade)} cada"


def _saldo_entre_grupos(
    linhas: Sequence[Linha], saldo: str, unidade: str, variavel: str,
) -> str:
    """Diz em que grupo um saldo é menos e mais comum, com o tamanho dos dois."""
    totais: Counter[str] = Counter()
    for linha in linhas:
        totais[ler_texto(linha["valor"])] += ler_inteiro(linha["n"])
    pares = [(ler_texto(li["valor"]), ler_real(li["proporcao"])) for li in linhas
             if li["rotulo"] == saldo]
    if len(pares) < 2:
        raise SemDado("um grupo só")
    extremos = []
    for menor in (True, False):
        grupos, valor = achar_extremos(pares, menor=menor)
        tamanhos = _dizer_tamanhos([totais[g] for g in grupos], unidade)
        extremos.append((escrever_porcento(100 * valor),
                         f"n{citar_grupos(grupos, variavel)} ({tamanhos})"))
    (baixo, de), (alto, ate) = extremos
    if baixo == alto:
        iguais = len({valor for _, valor in pares}) == 1
        return (f"O saldo {saldo} fica em {'' if iguais else 'torno de '}{alto} em "
                "todos os grupos.")
    return f"O saldo {saldo} vai de {baixo} {de} a {alto} {ate}."


def _tabelas_por_variavel(ctx: Contexto) -> dict[str, str]:
    """Tabela do sentimento de cada variável e o nome original dela."""
    tabelas = {}
    pasta = ctx.pasta / "sentiment"
    for caminho in sorted(pasta.glob(f"sentiment_{_nivel(ctx)}_por_*.csv")):
        relativo = f"sentiment/{caminho.name}"
        try:
            variavel = ler_texto(ctx.ler_tabela(relativo)[0]["variavel"])
        except (*ERROS_DE_DADO, IndexError):
            continue
        if not e_nome_de_documento(ctx, variavel):
            tabelas[relativo] = variavel
    return tabelas


def _sentimento_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    figuras = {}
    unidade = NIVEIS_DO_SENTIMENTO[_nivel(ctx)]
    for relativo, variavel in _tabelas_por_variavel(ctx).items():
        try:
            linhas = [li for li in ctx.ler_tabela(relativo) if li["valor"] != SEM_VALOR]
            frases = [_saldo_entre_grupos(linhas, saldo, unidade, variavel)
                      for saldo in ("positivo", "negativo")]
        except ERROS_DE_DADO:
            continue
        figuras[relativo.removesuffix(".csv") + ".png"] = frases
    return figuras


def _grupo_pequeno_no_sentimento(ctx: Contexto) -> str | None:
    return avisar_grupo_de_um_documento(
        ctx, dict.fromkeys(_tabelas_por_variavel(ctx).values()))


def interpretar_sentiment(ctx: Contexto) -> Interpretacao:
    """Interpreta o saldo de palavras positivas e negativas."""
    return montar(ctx, [_contagem_dos_saldos, _sem_palavra_do_lexico],
                  [_grupo_pequeno_no_sentimento],
                  [_figura_geral_do_sentimento, _sentimento_por_variavel])


# saturação ----------------------------------------------------------------------

def _criterios(ctx: Contexto) -> tuple[dict[str, int | None], int | None, int]:
    """Grupo em que cada critério foi atingido, o combinado e o total de grupos."""
    dados = ctx.ler_objeto(ARQUIVO_SATURACAO)
    por_criterio = dados["saturacao_por_criterio"]
    atingidos = {chave: _ler_ou_nada(por_criterio[chave]) for chave, _ in CRITERIOS}
    return (atingidos, _ler_ou_nada(por_criterio["combinada"]),
            len(dados["ordem_dos_grupos"]))


def _ler_ou_nada(valor: Any) -> int | None:
    return None if valor is None else ler_inteiro(valor)


def _criterios_atingidos(ctx: Contexto) -> str | None:
    atingidos, _, total = _criterios(ctx)
    partes, faltam = [], []
    for chave, nome in CRITERIOS:
        if atingidos[chave] is None:
            faltam.append(nome)
        elif not partes:
            verbo = "se estabilizou" if chave == "vocabulario" else "se estabilizaram"
            grupos = contar(atingidos[chave], "grupo")
            partes.append(f"{nome} {verbo} depois de {grupos}")
        else:
            partes.append(f"{nome} depois de {atingidos[chave]}")
    if not partes:
        return (f"Com {contar(total, 'grupo')}, nenhum dos três critérios foi "
                f"atingido: nem {VOCABULARIO}, nem as classes, nem as palavras "
                "típicas se estabilizaram.")
    frase = f"{juntar(partes)}."
    if faltam:
        verbo = "não se estabilizou" if faltam == [VOCABULARIO] else (
            "não se estabilizaram")
        frase += f" Com {total} grupos, {juntar(faltam)} {verbo}."
    return frase


def _os_tres_juntos(ctx: Contexto) -> str | None:
    _, combinada, total = _criterios(ctx)
    if combinada is None:
        return None
    frase = (f"Os três critérios valem juntos a partir de {combinada} dos {total} "
             "grupos.")
    if combinada == total:
        frase += " Isso ocorreu no último grupo, sem passo seguinte que confirme."
    return frase


def _novas_por_passo(ctx: Contexto) -> list[tuple[int, float]]:
    passos = [(ler_inteiro(li["k"]), ler_real(li[LIMIAR_DAS_NOVAS]))
              for li in ctx.ler_tabela(ARQUIVO_SATURACAO_PASSOS)
              if not e_ausente(li[LIMIAR_DAS_NOVAS])]
    if not passos:
        raise SemDado("nenhum passo com palavras novas")
    return sorted(passos)


def _ainda_entram_palavras(ctx: Contexto) -> str | None:
    atingidos, _, total = _criterios(ctx)
    ultimo, novas = _novas_por_passo(ctx)[-1]
    limiar = ler_real(ctx.ler_objeto(ARQUIVO_SATURACAO)["limiares"][LIMIAR_DAS_NOVAS])
    if atingidos["vocabulario"] is not None or ultimo != total or novas < limiar:
        return None
    return (f"O último grupo ainda trouxe {escrever_porcento(100 * novas)} do "
            f"vocabulário da análise, e o critério é menos de "
            f"{escrever_porcento(100 * limiar)}. Mais grupos ainda podem trazer "
            "palavras novas.")


def _saturacao_dos_temas(ctx: Contexto) -> str:
    dados: Mapping[str, Any] = ctx.ler_objeto(ARQUIVO_SATURACAO)
    frase = "A saturação medida aqui é a do vocabulário da análise, e não a dos temas"
    declarada = _ler_ou_nada(dados.get("saturacao_tematica_declarada"))
    if declarada is None:
        return f"{frase}."
    return f"{frase}, que você declarou em {contar(declarada, 'grupo')}."


def _corte_da_saturacao(ctx: Contexto) -> int | None:
    """Mínimo de trechos da palavra na saturação, ou nada sem o manifesto.

    A saturação tem o próprio corte, e soma a matriz de presença: ele conta
    trechos, e não vezes.
    """
    corte = ctx.ler_parametro(MANIFESTO_SATURACAO, "min_freq")
    return None if corte is None else ler_inteiro(corte)


def _palavras_raras(ctx: Contexto) -> str | None:
    """Cautela: a palavra que falta saturar é a rara, que os cortes tiraram.

    Saem as que a preparação cortou e as que a saturação corta depois.
    """
    ctx.ler_objeto(ARQUIVO_SATURACAO)
    frase = "As palavras raras não entram nesta conta"
    try:
        corte = _corte_da_saturacao(ctx)
        n = ler_inteiro(ctx.ler_objeto(ARQUIVO_AUDITORIA)
                        ["abaixo_do_min_freq"]["formas"])
        n += sum(ler_inteiro(li["n_uce"]) < corte
                 for li in ctx.ler_tabela(ARQUIVO_FORMAS, "n_uce"))
    except ERROS_DE_DADO:
        return f"{frase}."
    if not n:
        return None
    verbo = "ficou" if n == 1 else "ficaram"
    return f"{frase}: {contar(n, 'palavra')} {verbo} abaixo do corte."


def _dizer_palavras_da_conta(ctx: Contexto) -> str:
    """Diz que palavras a curva conta, pelo corte da saturação.

    Com o corte da preparação maior, ela já tirou palavras que passariam do
    corte da saturação, e a frase fala só das palavras da análise.
    """
    corte = _corte_da_saturacao(ctx)
    if corte is None:
        return "que entram nesta conta"
    if corte <= 1:
        return "da análise"
    try:
        da_preparacao = ler_inteiro(
            ctx.ler_objeto(ARQUIVO_AUDITORIA)["abaixo_do_min_freq"]["min_freq"])
    except ERROS_DE_DADO:
        da_preparacao = corte
    quais = "" if da_preparacao <= corte else "da análise "
    return f"{quais}que estão em {contar(corte, 'trecho')} ou mais"


def _curva_das_novas(ctx: Contexto) -> str | None:
    passos = _novas_por_passo(ctx)
    if len(passos) < 2:
        return None
    if all(novas == 0 for _, novas in passos):
        return (f"Entre as palavras {_dizer_palavras_da_conta(ctx)}, nenhuma nova "
                "entrou depois do 1º grupo.")
    (k_a, a), (k_b, b) = passos[0], passos[-1]
    return (f"O {k_a}º grupo trouxe {escrever_porcento(100 * a)} do vocabulário "
            f"da análise reunido até ali, e o {k_b}º, {escrever_porcento(100 * b)}.")


def interpretar_saturation(ctx: Contexto) -> Interpretacao:
    """Interpreta a estabilização do vocabulário por grupo acrescentado."""
    return montar(
        ctx, [_criterios_atingidos, _os_tres_juntos, _ainda_entram_palavras,
              _saturacao_dos_temas],
        [_palavras_raras],
        [figura("saturation/saturation_curve.png", _curva_das_novas)])
