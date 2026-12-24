"""Similitude, tópicos, distância entre grupos e mapa temático."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from pathlib import PurePosixPath

from .base import (
    MAX_ITENS,
    Contexto,
    Interpretacao,
    SemDado,
    achar_extremos,
    citar,
    citar_grupos,
    citar_termos,
    contar,
    dizer_primeiros,
    e_ausente,
    escrever_decimal,
    escrever_porcento,
    figura,
    juntar,
    juntar_ate,
    ler_inteiro,
    ler_real,
    ler_texto,
    montar,
    tirar_acentos,
)

ARQUIVO_SIMI = "simi/simi_comparison.json"
ARQUIVO_NOS = "simi/simi_nodes.csv"
ARQUIVO_ARESTAS = "simi/simi_edges.csv"
ARQUIVO_CENTRALIDADES = "simi/simi_centralidades.csv"
ARQUIVO_LDA = "lda/lda_comparison.json"
ARQUIVO_LDA_TOPICOS = "lda/lda_topics_py.csv"
ARQUIVO_LDA_DOCUMENTOS = "lda/lda_doc_topics.csv"
ARQUIVO_MAPA_TOPICOS = "extras/mapa_topicos.csv"
ARQUIVO_DISTANCIAS = "extras/mapa_topicos_distancias.csv"
ARQUIVO_LABBE = "labbe/labbe_distance.csv"
MANIFESTO_LABBE = "labbe/manifesto_labbe.json"
ARQUIVO_TEMAS = "extras/mapa_tematico_comunidades.csv"
ARQUIVO_EMBEDDINGS = "embeddings/topicos_embeddings_rotulos.csv"
ARQUIVO_EMBEDDINGS_RESUMO = "embeddings/topicos_embeddings.json"

#: Palavras citadas do maior grupo da rede.
MAX_PALAVRAS_DO_GRUPO = 5
#: Trecho do aviso de tamanho de grupo do ``run_labbe.py``.
MARCA_DO_AVISO_DE_TAMANHO = "Labbé e Labbé 2003"
#: Temas até os quais os quadrantes dizem pouco.
MAX_DE_POUCOS_TEMAS = 3
#: Maior distância de Jensen-Shannon com o logaritmo natural (ln 2).
MAIOR_DISTANCIA_ENTRE_TOPICOS = "0,69"
NIVEL_POR_DOCUMENTO = "uci"
NUMEROS_POR_EXTENSO: dict[int, str] = {2: "duas", 3: "três", 4: "quatro"}
#: Leitura dos quadrantes, na ordem em que saem.
QUADRANTES: tuple[tuple[str, str], ...] = (
    ("motor", "Centrais e desenvolvidos"),
    ("basico", "Centrais e pouco desenvolvidos"),
    ("especializado", "Desenvolvidos e pouco ligados aos outros"),
    ("periferico", "Pouco desenvolvidos e pouco ligados aos outros"),
)

Par = tuple[str, str]


def _citar_par(par: Par) -> str:
    return f"{citar(par[0])} e {citar(par[1])}"


def _citar_pares(pares: Sequence[Par]) -> str:
    """Cita pares empatados como "a" com "b"."""
    return juntar_ate([f"{citar(a)} com {citar(b)}" for a, b in pares])


# similitude -----------------------------------------------------------------

def _ligadas(ctx: Contexto) -> set[str]:
    return {linha[lado] for linha in
            ctx.ler_tabela(ARQUIVO_ARESTAS, "forma_i", "forma_j")
            for lado in ("forma_i", "forma_j")}


def _grupos_da_rede(ctx: Contexto) -> list[list[tuple[str, int]]]:
    """Palavras ligadas e a frequência delas, por grupo de duas ou mais."""
    ligadas = _ligadas(ctx)
    grupos: dict[str, list[tuple[str, int]]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_NOS):
        if linha["forma"] in ligadas and not e_ausente(linha["comunidade"]):
            grupos.setdefault(linha["comunidade"], []).append(
                (linha["forma"], ler_inteiro(linha["frequencia"])))
    return [grupo for grupo in grupos.values() if len(grupo) > 1]


def _tamanho_da_rede(ctx: Contexto) -> str:
    ligadas = _ligadas(ctx)
    if not ligadas:
        return "Nenhuma ligação passou do corte, e a rede não forma grupos."
    frase = f"A rede liga {contar(len(ligadas), 'palavra')}"
    try:
        grupos = _grupos_da_rede(ctx)
    except (OSError, ValueError, KeyError, TypeError):
        grupos = []
    if not grupos:
        return f"{frase}."
    return f"{frase} e forma {contar(len(grupos), 'grupo')}."


def _mais_ligadas(ctx: Contexto) -> str | None:
    graus = [(linha["forma"], ler_inteiro(linha["grau"]))
             for linha in ctx.ler_tabela(ARQUIVO_CENTRALIDADES)]
    primeiras, maior = achar_extremos(graus)
    if maior == 0:
        return None
    if len(primeiras) > 1:
        return (f"As palavras com mais ligações, empatadas, são "
                f"{juntar_ate([citar(p) for p in primeiras])}, com "
                f"{int(maior)} cada uma.")
    seguintes = sorted(graus, key=lambda par: -par[1])[1:MAX_ITENS]
    frase = f"A palavra com mais ligações é {citar(primeiras[0])}, com {int(maior)}"
    if not seguintes:
        return f"{frase}."
    lista = juntar([f"{citar(p)} ({n})" for p, n in seguintes])
    return f"{frase}, seguida de {lista}."


def _ligacao_mais_forte(ctx: Contexto) -> str | None:
    linhas = ctx.ler_tabela(ARQUIVO_ARESTAS)
    if not linhas:
        return None
    por_janela = ctx.ler_objeto(ARQUIVO_SIMI).get("janela") is not None
    pesos = [((li["forma_i"], li["forma_j"]), ler_real(li["peso"])) for li in linhas]
    fortes, _ = achar_extremos(pesos)
    if len(fortes) > 1:
        return (f"As ligações mais fortes, empatadas, são {_citar_pares(fortes)}.")
    juntas = next(ler_inteiro(li["coocorrencia"]) for li in linhas
                  if (li["forma_i"], li["forma_j"]) == fortes[0])
    onde = (f"perto uma da outra {contar(juntas, 'vez', 'vezes')}" if por_janela
            else f"juntas em {contar(juntas, 'trecho')}")
    return f"A ligação mais forte é entre {_citar_par(fortes[0])}, {onde}."


def _maior_grupo(ctx: Contexto) -> str | None:
    grupos = _grupos_da_rede(ctx)
    if len(grupos) < 2:
        return None
    maiores, tamanho = achar_extremos([(i, len(g)) for i, g in enumerate(grupos)])
    if len(maiores) > 1:
        return (f"{contar(len(maiores), 'grupo')} empatam como os maiores, com "
                f"{int(tamanho)} palavras cada um.")
    palavras = sorted(grupos[maiores[0]], key=lambda par: -par[1])
    citadas = juntar([citar(p) for p, _ in palavras[:MAX_PALAVRAS_DO_GRUPO]])
    if len(palavras) <= MAX_PALAVRAS_DO_GRUPO:
        return f"O maior grupo reúne {citadas}."
    return (f"O maior grupo reúne {int(tamanho)} palavras. As mais frequentes são "
            f"{citadas}.")


def _ponte(ctx: Contexto) -> str | None:
    valores = [(li["forma"], ler_real(li["intermediacao"]))
               for li in ctx.ler_tabela(ARQUIVO_CENTRALIDADES)
               if not e_ausente(li["intermediacao"])]
    palavras, maior = achar_extremos(valores)
    if maior <= 0:
        return None
    if len(palavras) > 1:
        return ("As palavras que mais fazem ponte entre partes da rede, empatadas, são "
                f"{juntar_ate([citar(p) for p in palavras])}.")
    return ("A palavra que mais faz ponte entre partes da rede é "
            f"{citar(palavras[0])}.")


def _grupos_incertos(ctx: Contexto) -> str | None:
    dados = ctx.ler_objeto(ARQUIVO_SIMI)
    total = ler_inteiro(dados["community_restarts"])
    iguais = ler_inteiro(dados["community_restarts_best"])
    if not _ligadas(ctx) or total < 2 or iguais >= total:
        return None
    return (f"A divisão em grupos saiu igual em {iguais} de {total} tentativas. Quanto "
            "menos, mais incerto é o limite entre os grupos, e o número de grupos não "
            "é um achado.")


def _redes_de_uma_palavra(ctx: Contexto) -> dict[str, list[str]]:
    figuras = {}
    for caminho in sorted((ctx.pasta / "simi").glob("simi_palavra_*.json")):
        relativo = f"simi/{caminho.name}"
        try:
            dados = ctx.ler_objeto(relativo)
            palavra = citar(dados["forma"])
            vizinhos = [(v["forma"], ler_real(v["peso"])) for v in dados["vizinhos"]]
            frase = (f"Nenhuma palavra ficou ligada a {palavra}." if not vizinhos
                     else dizer_primeiros(
                         f"A palavra mais ligada a {palavra}",
                         f"As palavras mais ligadas a {palavra}", vizinhos))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        figuras[str(PurePosixPath(relativo).with_suffix(".png"))] = [frase]
    return figuras


def interpretar_simi(ctx: Contexto) -> Interpretacao:
    """Interpreta a rede de palavras."""
    return montar(
        ctx, [_tamanho_da_rede, _mais_ligadas, _ligacao_mais_forte],
        [_grupos_incertos],
        [figura("simi/simi_graph.png", _maior_grupo, _ponte), _redes_de_uma_palavra])


# LDA ------------------------------------------------------------------------

def _palavras_do_topico(ctx: Contexto, topico: int) -> str:
    formas = [(ler_inteiro(li["rank"]), li["forma"])
              for li in ctx.ler_tabela(ARQUIVO_LDA_TOPICOS)
              if ler_inteiro(li["topico"]) == topico]
    return juntar([citar(forma) for _, forma in sorted(formas)[:MAX_ITENS]])


def _contagem_dos_topicos(ctx: Contexto) -> tuple[list[tuple[int, int]], int, str]:
    """Trechos ou documentos em que cada tópico é o principal."""
    dados = ctx.ler_objeto(ARQUIVO_LDA)
    linhas = ctx.ler_tabela(ARQUIVO_LDA_DOCUMENTOS)
    contagem = Counter(ler_inteiro(li["topico_dominante"]) for li in linhas)
    if not contagem:
        raise SemDado("nenhum documento na LDA")
    topicos = [(t, contagem[t]) for t in range(1, ler_inteiro(dados["k"]) + 1)]
    unidade = "documentos" if dados["level"] == NIVEL_POR_DOCUMENTO else "trechos"
    return topicos, len(linhas), unidade


def _topico_mais_presente(ctx: Contexto) -> str:
    topicos, total, unidade = _contagem_dos_topicos(ctx)
    maiores, n = achar_extremos(topicos)
    parte = escrever_porcento(100 * n / total)
    if len(maiores) > 1:
        lista = juntar_ate([f"o {t} ({_palavras_do_topico(ctx, t)})" for t in maiores])
        return (f"Dos {len(topicos)} tópicos, os mais presentes, empatados, são os "
                f"principais em {parte} dos {unidade} cada um: {lista}.")
    return (f"Dos {len(topicos)} tópicos, o mais presente é o {maiores[0]}, principal "
            f"em {parte} dos {unidade}: {_palavras_do_topico(ctx, maiores[0])}.")


def _topico_menos_presente(ctx: Contexto) -> str | None:
    topicos, total, unidade = _contagem_dos_topicos(ctx)
    menores, n = achar_extremos(topicos, menor=True)
    if len(menores) == len(topicos):
        return None
    lista = juntar_ate([f"o {t}" for t in menores])
    if n == 0:
        singular = unidade.removesuffix("s")
        verbo = "não é o principal" if len(menores) == 1 else "não são os principais"
        quais = (f"o tópico {menores[0]}" if len(menores) == 1
                 else f"os tópicos {juntar_ate([str(t) for t in menores])}")
        return f"{quais} {verbo} em nenhum {singular}."
    parte = escrever_porcento(100 * n / total)
    if len(menores) > 1:
        return f"Os menos presentes são {lista}, empatados, com {parte} cada um."
    return (f"O menos presente é {lista}, com {parte}: "
            f"{_palavras_do_topico(ctx, menores[0])}.")


def _topicos_entre_sorteios(ctx: Contexto) -> str:
    valor = ler_real(ctx.ler_objeto(ARQUIVO_LDA)["topic_stability_jaccard"])
    return ("Entre sorteios, a semelhança das palavras de cada tópico foi de "
            f"{escrever_decimal(valor)}, em que 1 é igual e 0 é nenhuma em comum.")


def _numero_sugerido(ctx: Contexto) -> str:
    dados = ctx.ler_objeto(ARQUIVO_LDA)
    busca = dados["ktuning"]
    sugerido = ler_inteiro(busca["k_sugerido_combinado"])
    menor, maior = ler_inteiro(busca["k_min"]), ler_inteiro(busca["k_max"])
    n = len(busca["k_otimo_por_metrica"])
    frase = (f"As {NUMEROS_POR_EXTENSO[n]} medidas, juntas, sugerem "
             f"{contar(sugerido, 'tópico')}")
    if sugerido == maior:
        frase += ", o maior número testado, e o melhor pode estar acima dele"
    elif sugerido == menor and menor > 2:
        frase += ", o menor número testado, e o melhor pode estar abaixo dele"
    usado = ler_inteiro(dados["k"])
    return f"{frase}." + (f" Esta rodada usou {usado}." if usado != sugerido else "")


def _medidas_sozinhas(ctx: Contexto) -> str:
    busca = ctx.ler_objeto(ARQUIVO_LDA)["ktuning"]["k_otimo_por_metrica"]
    valores = [ler_inteiro(v) for v in busca.values()]
    if len(valores) < 2:
        raise SemDado("uma medida só")
    if len(set(valores)) == 1:
        return f"Sozinhas, todas apontam {valores[0]}."
    return (f"Sozinhas, elas apontam {juntar([str(v) for v in valores])}, ou seja, não "
            "concordam.")


def interpretar_lda(ctx: Contexto) -> Interpretacao:
    """Interpreta os tópicos da LDA."""
    return montar(
        ctx, [_topico_mais_presente, _topico_menos_presente, _topicos_entre_sorteios],
        [], [figura("lda/lda_ktuning.png", _numero_sugerido, _medidas_sozinhas)])


# mapa entre tópicos ----------------------------------------------------------

def _tamanho_dos_topicos(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(ARQUIVO_MAPA_TOPICOS)
    partes = [(ler_inteiro(li["topico"]), ler_real(li["proporcao"])) for li in linhas]
    rotulos = {ler_inteiro(li["topico"]): li["rotulo"] for li in linhas}
    if len(partes) < 2:
        raise SemDado("um tópico só")
    maiores, maior = achar_extremos(partes)
    menores, menor = achar_extremos(partes, menor=True)
    if maior == menor:
        return "Os tópicos têm todos o mesmo tamanho."
    if len(maiores) > 1 or len(menores) > 1:
        raise SemDado("empate entre tópicos")
    return (f"O maior tópico é o {maiores[0]}, com {escrever_porcento(100 * maior)} "
            f"das palavras analisadas: {citar_termos(rotulos[maiores[0]])}. "
            f"O menor é o {menores[0]}, com {escrever_porcento(100 * menor)}: "
            f"{citar_termos(rotulos[menores[0]])}.")


def _distancia_entre_topicos(ctx: Contexto) -> list[str]:
    pares = [(f"o {ler_inteiro(li['topico_a'])} e o {ler_inteiro(li['topico_b'])}",
              ler_real(li["js"])) for li in ctx.ler_tabela(ARQUIVO_DISTANCIAS)]
    perto, menor = achar_extremos(pares, menor=True)
    longe, maior = achar_extremos(pares)
    escala = ("A distância vai de 0, tópicos iguais, a "
              f"{MAIOR_DISTANCIA_ENTRE_TOPICOS}, nenhuma palavra em comum.")
    if len(pares) == 1:
        return [f"A distância entre os dois tópicos é {escrever_decimal(menor)}.",
                escala]
    if len(perto) > 1 or len(longe) > 1:
        raise SemDado("empate entre pares de tópicos")
    return [f"Os tópicos mais parecidos são {perto[0]} (distância "
            f"{escrever_decimal(menor)}). Os mais diferentes, {longe[0]} "
            f"({escrever_decimal(maior)}).", escala]


def interpretar_mapa_topicos(ctx: Contexto) -> Interpretacao:
    """Interpreta o tamanho dos tópicos e a distância entre eles."""
    return montar(ctx, [_tamanho_dos_topicos], [],
                  [figura("extras/mapa_topicos.png", _distancia_entre_topicos)])


# Labbé ----------------------------------------------------------------------

def _distancias(ctx: Contexto) -> tuple[list[str], list[tuple[Par, float]]]:
    """Grupos e distância de cada par, da matriz simétrica."""
    linhas = ctx.ler_tabela(ARQUIVO_LABBE)
    grupos = [ler_texto(li[""]) for li in linhas]
    pares = [((a, b), ler_real(linhas[i][b]))
             for i, a in enumerate(grupos) for b in grupos[i + 1:]]
    if not pares:
        raise SemDado("menos de dois grupos")
    return grupos, pares


def _grupo_mais_afastado(ctx: Contexto) -> list[str]:
    grupos, pares = _distancias(ctx)
    escala = "0 é o uso igual das mesmas palavras e 1 é nenhuma palavra em comum"
    if len(grupos) == 2:
        return ["A distância entre o vocabulário dos grupos "
                f"{grupos[0]} e {grupos[1]} é {escrever_decimal(pares[0][1])}, em "
                f"que {escala}."]
    medias = [(g, sum(d for par, d in pares if g in par) / (len(grupos) - 1))
              for g in grupos]
    longe, media = achar_extremos(medias)
    if len(longe) == len(grupos):
        inicio = "Nenhum grupo se afasta mais do que os outros."
    else:
        verbo = ("é o que mais se afasta" if len(longe) == 1
                 else "são os que mais se afastam")
        inicio = (f"{citar_grupos(longe)} {verbo} dos outros, com distância média de "
                  f"{escrever_decimal(media)}.")
    return [inicio, f"Na escala, {escala}."]


def _pares_extremos(ctx: Contexto) -> str | None:
    grupos, pares = _distancias(ctx)
    if len(grupos) == 2:
        return None
    perto, menor = achar_extremos(pares, menor=True)
    longe, maior = achar_extremos(pares)
    if menor == maior:
        return f"Todos os pares têm a mesma distância, {escrever_decimal(menor)}."
    a, b = (juntar_ate([f"{x} e {y}" if len(lista) == 1 else f"{x} com {y}"
                        for x, y in lista]) for lista in (perto, longe))
    return (f"Os vocabulários mais parecidos são os de {a} (distância "
            f"{escrever_decimal(menor)}). Os mais distantes são os de {b} "
            f"({escrever_decimal(maior)}).")


def _primeira_juncao(ctx: Contexto) -> str | None:
    grupos, pares = _distancias(ctx)
    perto, _ = achar_extremos(pares, menor=True)
    if len(grupos) == 2 or len(perto) > 1:
        return None
    return (f"{citar_grupos(perto[0])} são os primeiros a se juntar, porque têm a "
            "menor distância.")


def _tamanho_fora_do_metodo(ctx: Contexto) -> str | None:
    avisos = ctx.ler_objeto(MANIFESTO_LABBE)["avisos"]
    if not any(MARCA_DO_AVISO_DE_TAMANHO in str(aviso) for aviso in avisos):
        return None
    return ("Há grupo fora do tamanho que o método pede, então leia as distâncias com "
            "cuidado.")


def interpretar_labbe(ctx: Contexto) -> Interpretacao:
    """Interpreta a distância de vocabulário entre os grupos."""
    return montar(
        ctx, [_grupo_mais_afastado], [_tamanho_fora_do_metodo],
        [figura("labbe/labbe_heatmap.png", _pares_extremos),
         figura("labbe/labbe_clusters.png", _primeira_juncao)])


# mapa temático ---------------------------------------------------------------

def _temas_por_quadrante(ctx: Contexto) -> list[str]:
    temas: dict[str, list[str]] = {}
    for linha in ctx.ler_tabela(ARQUIVO_TEMAS):
        temas.setdefault(tirar_acentos(ler_texto(linha["quadrante"])), []).append(
            citar(linha["rotulo"]))
    return [f"{leitura}: {juntar_ate(temas[quadrante])}."
            for quadrante, leitura in QUADRANTES if quadrante in temas]


def _maior_tema(ctx: Contexto) -> str | None:
    temas = [(li["rotulo"], ler_inteiro(li["n_formas"]))
             for li in ctx.ler_tabela(ARQUIVO_TEMAS)]
    maiores, n = achar_extremos(temas)
    if len(temas) < 2:
        return None
    if len(maiores) > 1:
        return (f"Os temas com mais palavras, empatados, são "
                f"{juntar_ate([citar(t) for t in maiores])}, com {int(n)} cada um.")
    return f"O tema com mais palavras é {citar(maiores[0])}, com {int(n)}."


def _poucos_temas(ctx: Contexto) -> str | None:
    n = len(ctx.ler_tabela(ARQUIVO_TEMAS))
    if not 0 < n <= MAX_DE_POUCOS_TEMAS:
        return None
    return f"Com {contar(n, 'tema')}, os quadrantes dizem pouco."


def interpretar_mapa_tematico(ctx: Contexto) -> Interpretacao:
    """Interpreta os temas em cada quadrante."""
    return montar(ctx, [_temas_por_quadrante], [_poucos_temas],
                  [figura("extras/mapa_tematico.png", _maior_tema)])


# embeddings ------------------------------------------------------------------

def _topicos_por_sentido(ctx: Contexto) -> str:
    linhas = ctx.ler_tabela(ARQUIVO_EMBEDDINGS)
    tamanhos = [(i, ler_inteiro(li["n_uce"])) for i, li in enumerate(linhas)]
    maiores, n = achar_extremos(tamanhos)
    parte = escrever_porcento(100 * n / sum(t for _, t in tamanhos))
    inicio = (f"Os trechos se juntaram em {contar(len(linhas), 'tópico')}, pela "
              "proximidade de sentido.")
    rotulos = [citar_termos(linhas[i]["rotulo"], "/") for i in maiores]
    if len(linhas) == 1:
        return inicio
    if len(maiores) == 1:
        return f"{inicio} O maior tem {parte} deles: {rotulos[0]}."
    lista = juntar_ate([f"o {ler_inteiro(linhas[i]['topico'])} ({rotulo})"
                        for i, rotulo in zip(maiores, rotulos)])
    return f"{inicio} Os maiores, empatados, têm {parte} deles cada um: {lista}."


def _comparacao_com_a_chd(ctx: Contexto) -> str:
    rand = ler_real(ctx.ler_objeto(ARQUIVO_EMBEDDINGS_RESUMO)["rand_ajustado_chd"])
    if rand >= 1:
        return "A divisão é a mesma das classes da CHD (Rand ajustado 1)."
    return ("Comparado às classes da CHD, o Rand ajustado foi "
            f"{escrever_decimal(rand)}, em que 1 é a mesma divisão e 0 é o "
            "esperado ao acaso.")


def interpretar_embeddings(ctx: Contexto) -> Interpretacao:
    """Interpreta os tópicos por embeddings."""
    return montar(ctx, [_topicos_por_sentido, _comparacao_com_a_chd])
