"""Similitude, tópicos, distância entre grupos e mapa temático."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from math import comb
from pathlib import PurePosixPath

from ..arquivos_de_variavel import PREFIXO_LDA, ler_variaveis, nomear_nas_emocoes

from .base import (
    ERROS_DE_DADO,
    MAX_FRASES,
    MAX_ITENS,
    Contexto,
    Interpretacao,
    Linha,
    SemDado,
    achar_extremos,
    achar_topicos_sem_uso,
    citar,
    citar_grupos,
    citar_termos,
    contar,
    dizer_o_primeiro_de_cada,
    dizer_primeiros,
    e_ausente,
    escrever_decimal,
    escrever_distancias,
    escrever_porcento,
    figura,
    juntar,
    juntar_ate,
    ler_inteiro,
    ler_real,
    ler_texto,
    montar,
    situar_na_mediana,
    tirar_acentos,
)
from .grupos import (
    achar_variavel_dos_grupos,
    avisar_grupo_de_um_documento,
    e_nome_de_documento,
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
ARQUIVO_DA_SEMELHANCA = "embeddings/topicos_embeddings_similaridade.csv"
ARQUIVO_DOS_TOPICOS = "embeddings/topicos_embeddings.csv"
ARQUIVO_DAS_CLASSES = "chd/chd_classes.csv"

#: Palavras citadas do maior grupo da rede.
MAX_PALAVRAS_DO_GRUPO = 5
#: Trecho do aviso de tamanho de grupo do ``run_labbe.py``.
MARCA_DO_AVISO_DE_TAMANHO = "Labbé e Labbé 2003"
#: Temas até os quais os quadrantes dizem pouco.
MAX_DE_POUCOS_TEMAS = 3
#: Maior distância de Jensen-Shannon com o logaritmo natural (ln 2).
MAIOR_DISTANCIA_ENTRE_TOPICOS = "0,69"
NIVEL_POR_DOCUMENTO = "uci"
#: Desenho padrão da similitude. O JSON só traz a chave ``grafo`` fora dele.
GRAFO_EM_ARVORE = "arvore"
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


def _dizer_pares(pares: Sequence[Par], distancia: str) -> str:
    """Diz "entre a e b (0,78)", ou "entre a e b e entre c e d (0,78 cada)"."""
    lista = juntar_ate([f"entre {a} e {b}" for a, b in pares])
    return f"{lista} ({distancia}{' cada' if len(pares) > 1 else ''})"


def _menor_e_maior(pares: Sequence[tuple[Par, float]]) -> str:
    """Diz o par de menor e o de maior distância, sem chamar nada de parecido.

    A menor de várias distâncias altas ainda é alta.
    """
    perto, menor = achar_extremos(pares, menor=True)
    longe, maior = achar_extremos(pares)
    a_menor, a_maior = escrever_distancias(menor, maior)
    if menor == maior:
        return f"Todos os pares têm a mesma distância, {a_menor}."
    if a_menor == a_maior:
        return f"As distâncias são quase iguais, em torno de {a_menor}."
    return (f"A menor distância é {_dizer_pares(perto, a_menor)}, e a maior, "
            f"{_dizer_pares(longe, a_maior)}.")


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


def _no_desenho(ctx: Contexto) -> str:
    """Começo da frase das ligações, que na árvore não são todas."""
    grafo = ctx.ler_objeto(ARQUIVO_SIMI).get("grafo", GRAFO_EM_ARVORE)
    if grafo != GRAFO_EM_ARVORE:
        return ""
    return "No desenho, que guarda só as ligações mais fortes, "


def _mais_ligadas(ctx: Contexto) -> str | None:
    graus = [(linha["forma"], ler_inteiro(linha["grau"]))
             for linha in ctx.ler_tabela(ARQUIVO_CENTRALIDADES)]
    primeiras, maior = achar_extremos(graus)
    if maior == 0:
        return None
    if len(primeiras) > 1:
        return (f"{_no_desenho(ctx)}as palavras com mais ligações, empatadas, são "
                f"{juntar_ate([citar(p) for p in primeiras])}, com "
                f"{int(maior)} cada uma.")
    seguintes = sorted(graus, key=lambda par: -par[1])[1:MAX_ITENS]
    frase = (f"{_no_desenho(ctx)}a palavra com mais ligações é {citar(primeiras[0])}, "
             f"com {int(maior)}")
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
    # o empate sai pela ordem da palavra, como no rótulo do mapa de tópicos
    formas = [(-ler_real(li["peso"]), li["forma"])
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
            f"{escrever_decimal(valor)}, em que 1 é igual. Quanto menor, menos firmes "
            "são as palavras de cada tópico.")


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
    busca = ctx.ler_objeto(ARQUIVO_LDA)["ktuning"]
    valores = [ler_inteiro(v) for v in busca["k_otimo_por_metrica"].values()]
    if len(valores) < 2:
        raise SemDado("uma medida só")
    if len(set(valores)) == 1:
        return f"Sozinhas, todas apontam {valores[0]}."
    maior, sugerido = (ler_inteiro(busca[c]) for c in ("k_max", "k_sugerido_combinado"))
    limite = (f". O {maior} é o maior número testado" if maior in valores
              and maior != sugerido else "")
    return (f"Sozinhas, elas apontam {juntar([str(v) for v in valores])}, ou seja, não "
            f"concordam{limite}.")


def _primeira_palavra_dos_topicos(ctx: Contexto) -> str:
    """Diz a palavra de maior peso de cada tópico."""
    primeiras = {ler_inteiro(li["topico"]): li["forma"]
                 for li in ctx.ler_tabela(ARQUIVO_LDA_TOPICOS)
                 if ler_inteiro(li["rank"]) == 1}
    for vazio in _achar_vazios(ctx):
        primeiras.pop(vazio, None)
    return dizer_o_primeiro_de_cada(
        "A palavra de maior peso",
        [(forma, f"no tópico {t}") for t, forma in sorted(primeiras.items())],
        "tópico")


def _achar_vazios(ctx: Contexto) -> set[int]:
    """Tópicos que a LDA não usou, ou nenhum se faltar a tabela das palavras."""
    try:
        return achar_topicos_sem_uso(ctx.ler_tabela(ARQUIVO_LDA_TOPICOS))
    except ERROS_DE_DADO:
        return set()


def _topicos_sem_uso(ctx: Contexto) -> str | None:
    """Diz que tópicos o modelo quase não usou."""
    vazios = [str(t) for t in sorted(_achar_vazios(ctx))]
    if not vazios:
        return None
    if len(vazios) == 1:
        return (f"O tópico {vazios[0]} ficou quase sem uso: nenhuma palavra dele chega "
                "a peso 1.")
    return (f"Os tópicos {juntar(vazios)} ficaram quase sem uso: nenhuma palavra deles "
            "chega a peso 1.")


def _dizer_topico_do_grupo(ctx: Contexto, relativo: str, variavel: str) -> str:
    """Diz o tópico de maior peso médio em cada grupo de uma variável."""
    pesos: dict[str, list[tuple[int, float]]] = {}
    for linha in ctx.ler_tabela(relativo, "grupo", "topico", "peso_medio"):
        pesos.setdefault(ler_texto(linha["grupo"]), []).append(
            (ler_inteiro(linha["topico"]), ler_real(linha["peso_medio"])))
    partes = []
    for grupo, pares in list(pesos.items())[:MAX_ITENS]:
        topicos, peso = achar_extremos(pares)
        partes.append(f"{juntar([f'o {t}' for t in topicos])} n"
                      f"{citar_grupos([grupo], variavel)} ({escrever_decimal(peso)})")
    sobra = len(pesos) - len(partes)
    mais = f" Há mais {contar(sobra, 'grupo')} na tabela." if sobra else ""
    return f"O tópico de maior peso médio é {juntar(partes)}.{mais}"


def _topicos_por_variavel(ctx: Contexto) -> dict[str, list[str]]:
    """Frase da figura do peso dos tópicos por grupo de cada variável."""
    figuras = {}
    for variavel, trecho in nomear_nas_emocoes(ler_variaveis(ctx.pasta) or []).items():
        if e_nome_de_documento(ctx, variavel):
            continue
        base = f"lda/{PREFIXO_LDA}{trecho}"
        try:
            figuras[f"{base}.png"] = [
                _dizer_topico_do_grupo(ctx, f"{base}.csv", variavel)]
        except ERROS_DE_DADO:
            continue
    return figuras


def interpretar_lda(ctx: Contexto) -> Interpretacao:
    """Interpreta os tópicos da LDA."""
    return montar(
        ctx, [_topico_mais_presente, _topico_menos_presente, _topicos_entre_sorteios],
        [], [figura("lda/lda_palavras.png", _primeira_palavra_dos_topicos,
                    _topicos_sem_uso),
             _topicos_por_variavel,
             figura("lda/lda_ktuning.png", _numero_sugerido, _medidas_sozinhas)])


# mapa entre tópicos ----------------------------------------------------------

def _tamanho_dos_topicos(ctx: Contexto) -> str:
    vazios = _achar_vazios(ctx)
    linhas = [li for li in ctx.ler_tabela(ARQUIVO_MAPA_TOPICOS)
              if ler_inteiro(li["topico"]) not in vazios]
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
    vazios = _achar_vazios(ctx)
    lidos = [(ler_inteiro(li["topico_a"]), ler_inteiro(li["topico_b"]),
              ler_real(li["js"])) for li in ctx.ler_tabela(ARQUIVO_DISTANCIAS)]
    pares = [((f"o {a}", f"o {b}"), js) for a, b, js in lidos
             if not vazios & {a, b}]
    if not pares:
        raise SemDado("menos de dois tópicos em uso")
    escala = ("A distância vai de 0, tópicos iguais, a "
              f"{MAIOR_DISTANCIA_ENTRE_TOPICOS}, nenhuma palavra em comum.")
    if len(pares) == 1:
        unica = escrever_distancias(pares[0][1])[0]
        quais = "os dois tópicos" if not vazios else juntar(list(pares[0][0]))
        return [f"A distância entre {quais} é {unica}.", escala]
    return [_menor_e_maior(pares), escala]


def interpretar_mapa_topicos(ctx: Contexto) -> Interpretacao:
    """Interpreta o tamanho dos tópicos e a distância entre eles."""
    return montar(ctx, [_tamanho_dos_topicos, _topicos_sem_uso], [],
                  [figura("extras/mapa_topicos.png", _distancia_entre_topicos)])


# Labbé ----------------------------------------------------------------------

def _distancias(ctx: Contexto) -> tuple[list[str], list[tuple[Par, float]]]:
    """Grupos e distância de cada par, da matriz simétrica."""
    linhas = ctx.ler_tabela(ARQUIVO_LABBE)
    grupos = [ler_texto(li[""]) for li in linhas]
    if (variavel := _variavel_do_labbe(ctx)) and e_nome_de_documento(ctx, variavel):
        raise SemDado("o grupo é o nome do documento")
    pares = [((a, b), ler_real(linhas[i][b]))
             for i, a in enumerate(grupos) for b in grupos[i + 1:]]
    if not pares:
        raise SemDado("menos de dois grupos")
    return grupos, pares


def _variavel_do_labbe(ctx: Contexto) -> str | None:
    """Variável dos grupos, do manifesto ou dos valores da tabela."""
    try:
        pedida = ctx.ler_parametro(MANIFESTO_LABBE, "by")
    except ERROS_DE_DADO:
        pedida = None
    if pedida:
        return str(pedida)
    grupos = [li[""] for li in ctx.ler_tabela(ARQUIVO_LABBE)]
    try:
        return achar_variavel_dos_grupos(ctx, grupos)
    except ERROS_DE_DADO:
        return None


def _nomear_sem_artigo(grupos: Sequence[str], variavel: str | None) -> str:
    """Diz "mae e pai", ou "idade 11" para o grupo que é só um número."""
    _, _, citados = citar_grupos(grupos, variavel).split(" ", 2)
    return citados.removeprefix("de ")


def _distancia_media_dos_grupos(ctx: Contexto) -> list[str]:
    grupos, pares = _distancias(ctx)
    variavel = _variavel_do_labbe(ctx)
    escala = "0 é o uso igual das mesmas palavras e 1 é nenhuma palavra em comum"
    if len(grupos) == 2:
        return [f"A distância entre o vocabulário d{citar_grupos(grupos, variavel)} é "
                f"{escrever_distancias(pares[0][1])[0]}, em que {escala}."]
    medias = [(g, sum(d for par, d in pares if g in par) / (len(grupos) - 1))
              for g in grupos]
    # empate é o que a pessoa vê igual nas duas casas
    vistas = [(g, escrever_distancias(m)[0]) for g, m in medias]
    textos = [texto for _, texto in vistas]
    menor, maior = min(textos), max(textos)
    if menor == maior:
        inicio = ("Nenhum grupo se afasta mais do que os outros: a distância média "
                  f"fica em torno de {maior}.")
    else:
        perto, longe = (_nomear_sem_artigo([g for g, t in vistas if t == extremo],
                                           variavel) for extremo in (menor, maior))
        inicio = (f"A distância média aos outros vai de {menor} ({perto}) a {maior} "
                  f"({longe}).")
    return [inicio, f"Na escala, {escala}."]


def _pares_extremos(ctx: Contexto) -> str | None:
    grupos, pares = _distancias(ctx)
    return None if len(grupos) == 2 else _menor_e_maior(pares)


def _primeira_juncao(ctx: Contexto) -> str | None:
    grupos, pares = _distancias(ctx)
    perto, _ = achar_extremos(pares, menor=True)
    if len(grupos) == 2 or len(perto) > 1:
        return None
    grupos_citados = citar_grupos(perto[0], _variavel_do_labbe(ctx))
    return (f"{grupos_citados} são os primeiros a se juntar, porque têm a menor "
            "distância.")


def _tamanho_fora_do_metodo(ctx: Contexto) -> str | None:
    avisos = ctx.ler_objeto(MANIFESTO_LABBE)["avisos"]
    if not any(MARCA_DO_AVISO_DE_TAMANHO in str(aviso) for aviso in avisos):
        return None
    return ("Há grupo fora do tamanho que o método pede, então leia as distâncias com "
            "cuidado.")


def _grupo_de_um_documento(ctx: Contexto) -> str | None:
    grupos, _ = _distancias(ctx)
    variavel = _variavel_do_labbe(ctx)
    if variavel is None:
        return None
    return avisar_grupo_de_um_documento(ctx, {variavel: grupos})


def interpretar_labbe(ctx: Contexto) -> Interpretacao:
    """Interpreta a distância de vocabulário entre os grupos."""
    return montar(
        ctx, [_distancia_media_dos_grupos],
        [_grupo_de_um_documento, _tamanho_fora_do_metodo],
        [figura("labbe/labbe_heatmap.png", _pares_extremos),
         figura("labbe/labbe_clusters.png", _primeira_juncao)])


# mapa temático ---------------------------------------------------------------

def _situar_temas(
    ctx: Contexto,
) -> tuple[list[Linha], list[int] | None, list[int] | None]:
    """Temas e o lado de cada um em relação às medianas dos dois eixos."""
    temas = ctx.ler_tabela(ARQUIVO_TEMAS)
    if not temas:
        raise SemDado("nenhum tema")
    centralidade, densidade = (
        situar_na_mediana([ler_real(li[medida]) for li in temas])
        for medida in ("centralidade", "densidade"))
    return temas, centralidade, densidade


def _temas_por_quadrante(ctx: Contexto) -> list[str]:
    linhas, centralidade, densidade = _situar_temas(ctx)
    if centralidade is None or densidade is None:
        if len(linhas) < 2:
            return ["Há um tema só, então o mapa não tem quadrantes."]
        iguais = [nome for nome, lados in (("centralidade", centralidade),
                                           ("densidade", densidade)) if lados is None]
        return [f"Todos os temas têm a mesma {' e a mesma '.join(iguais)}, então o "
                "mapa não os separa em quadrantes."]
    temas: dict[str, list[str]] = {}
    na_linha = []
    for linha, x, y in zip(linhas, centralidade, densidade):
        if x and y:
            temas.setdefault(tirar_acentos(ler_texto(linha["quadrante"])), []).append(
                citar(linha["rotulo"]))
        else:
            na_linha.append(citar(linha["rotulo"]))
    frases = [f"{leitura}: {juntar_ate(temas[quadrante])}."
              for quadrante, leitura in QUADRANTES if quadrante in temas]
    if na_linha:
        frases.append(f"Na linha da mediana, sem quadrante: {juntar_ate(na_linha)}.")
    # com os quatro quadrantes cheios, a quinta frase seria cortada
    return [*frases[:MAX_FRASES - 1], " ".join(frases[MAX_FRASES - 1:])]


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
    temas, centralidade, densidade = _situar_temas(ctx)
    n = len(temas)
    if centralidade is None or densidade is None or n > MAX_DE_POUCOS_TEMAS:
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
    inicio = (f"Os trechos foram agrupados em {contar(len(linhas), 'tópico')}, o "
              "número pedido, pela proximidade de sentido.")
    rotulos = [citar_termos(linhas[i]["rotulo"], "/") for i in maiores]
    if len(linhas) == 1:
        return inicio
    if len(maiores) == 1:
        return f"{inicio} O maior tem {parte} deles: {rotulos[0]}."
    lista = juntar_ate([f"o {ler_inteiro(linhas[i]['topico'])} ({rotulo})"
                        for i, rotulo in zip(maiores, rotulos)])
    return f"{inicio} Os maiores, empatados, têm {parte} deles cada um: {lista}."


def _rand_ajustado(pares: Sequence[tuple[int, int]]) -> float:
    """Rand ajustado (Hubert e Arabie) entre duas divisões dos mesmos trechos.

    Args:
        pares: o grupo de cada trecho em cada uma das divisões.

    Returns:
        O índice, em que 1 é a mesma divisão e 0 é o esperado ao acaso.
    """
    juntos = sum(comb(n, 2) for n in Counter(pares).values())
    de_a, de_b = (sum(comb(n, 2) for n in Counter(lado).values())
                  for lado in zip(*pares))
    esperado = de_a * de_b / comb(len(pares), 2)
    maximo = (de_a + de_b) / 2
    return 1.0 if maximo == esperado else (juntos - esperado) / (maximo - esperado)


def _comparacao_com_a_chd(ctx: Contexto) -> str:
    """Compara com a CHD que está na pasta, e não com o número gravado.

    O número do ``topicos_embeddings.json`` pode ser de uma CHD anterior.
    """
    classes = {li["uce_id"]: ler_inteiro(li["classe_py"]) for li in
               ctx.ler_tabela(ARQUIVO_DAS_CLASSES, "uce_id", "classe_py")}
    topicos = {li["uce_id"]: ler_inteiro(li["topico"]) for li in
               ctx.ler_tabela(ARQUIVO_DOS_TOPICOS, "uce_id", "topico")}
    if not topicos.keys() <= classes.keys():
        raise SemDado("trechos de outra preparação")
    pares = [(classes[u], t) for u, t in topicos.items() if classes[u] > 0]
    if len(pares) < 2:
        raise SemDado("menos de dois trechos classificados")
    rand = _rand_ajustado(pares)
    todos = len(pares) == len(topicos)
    if rand >= 1:
        base = "" if todos else " entre os trechos classificados"
        return f"A divisão é a mesma das classes da CHD{base} (Rand ajustado 1)."
    base = "" if todos else " nos trechos classificados"
    return (f"Comparado às classes da CHD{base}, o Rand ajustado foi "
            f"{escrever_decimal(rand)}, em que 1 é a mesma divisão e 0 é o "
            "esperado ao acaso.")


def _topicos_parecidos(ctx: Contexto) -> str | None:
    """Diz o par de tópicos mais parecido e o mais distante."""
    pares = [((ler_inteiro(li["topico_a"]), ler_inteiro(li["topico_b"])),
              ler_real(li["cosseno"])) for li in ctx.ler_tabela(
                  ARQUIVO_DA_SEMELHANCA, "topico_a", "topico_b", "cosseno")]
    perto, maior = achar_extremos(pares)
    longe, menor = achar_extremos(pares, menor=True)
    if len(perto) > 1:
        return None
    frase = (f"Os dois tópicos mais parecidos são o {perto[0][0]} e o {perto[0][1]} "
             f"(cosseno {escrever_decimal(maior)})")
    if len(longe) > 1 or longe == perto:
        return f"{frase}."
    return (f"{frase}, e os mais distantes, o {longe[0][0]} e o {longe[0][1]} "
            f"({escrever_decimal(menor)}).")


def interpretar_embeddings(ctx: Contexto) -> Interpretacao:
    """Interpreta os tópicos por embeddings."""
    return montar(
        ctx, [_topicos_por_sentido, _comparacao_com_a_chd], [],
        [figura("embeddings/topicos_embeddings_similaridade.png",
                _topicos_parecidos)])
