# Requisitos: RF-05, RN-52
"""Testes da interpretação breve.

Os números esperados saem de contas feitas à mão sobre as tabelas pequenas
escritas aqui. A conta de cada um fica no comentário ao lado da tabela.
"""

from __future__ import annotations

import ast
import json
import random
import re
import sys
from collections.abc import Callable, Mapping
from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import pytest

from labiialex_pipeline.interpretacao import (
    AVISO_DA_INTERPRETACAO,
    SEM_INTERPRETACAO,
    Interpretacao,
    interpretar,
    interpretar_teste_de_classes,
)
from labiialex_pipeline.interpretacao import base as nucleo
from labiialex_pipeline.manifesto import ETAPA_PREPARACAO, PASTA_DA_ETAPA

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DO_PACOTE = RAIZ / "labiialex_pipeline" / "interpretacao"

#: Regras 1, 2 e 5 do texto.
PROIBIDAS = ("comprova", "demonstra", "revela", "evidencia", "significativ")
SEM_VALOR = re.compile(r"\b(nan|None|null|inf)\b")
LEXICO_DESIGUAL = (
    "O léxico tem mais palavras de umas emoções do que de outras, então compare grupos "
    "na mesma emoção, e não uma emoção com outra.")
FORA_DA_FALA = (
    'A conta pula palavras como "e" e "de" e usa a forma de dicionário, então a '
    "sequência pode não estar assim na fala.")
PODE_TER_NOME = (
    "A lista pode trazer nome de pessoa que escapou da anonimização, então confira "
    "antes de publicar.")
MAX_PALAVRAS_DA_FRASE = 32

#: Análise do catálogo -> etapa e variante com que a interpretação é pedida.
ETAPA_DO_COMANDO: dict[str, tuple[str, str | None]] = {
    "prepare": (ETAPA_PREPARACAO, None), "chd": ("chd", None),
    "afc_spec": ("afc_spec", None), "simi": ("simi", None), "lda": ("lda", None),
    "labbe": ("labbe", None), "kwic": ("kwic", "fome_lemma"),
    "wordcloud": ("extras", "wordcloud"), "ngrams": ("extras", "ngrams_n2"),
    "yake": ("extras", "yake_n3"), "expressoes": ("extras", "expressoes_candidatas"),
    "wordtree": ("extras", "wordtree_fome_both"),
    "associacoes": ("extras", "associacoes_fome"),
    "ngram_net": ("extras", "ngram_net_n2_frequencia"),
    "ppmi": ("extras", "ppmi_pares"), "janela": ("janela", None),
    "conceitos": ("extras", "conceitos"), "heatmap": ("extras", "heatmap"),
    "nuvem_classes": ("extras", "nuvem_classes"), "resumo": ("extras", "resumo"),
    "corpus_colorido": ("extras", "corpus_colorido"),
    "mapa_topicos": ("extras", "mapa_topicos"), "embeddings": ("embeddings", None),
    "mapa_tematico": ("extras", "mapa_tematico"),
    "keyness": ("extras", "keyness_classe_2"), "emotions": ("emotions", None),
    "sentiment": ("sentiment", None), "saturation": ("saturation", None),
}


def _gravar(pasta: Path, relativo: str, conteudo: str | Mapping[str, Any]) -> None:
    """Grava uma tabela ou um JSON na pasta de saída do teste."""
    destino = pasta / relativo
    destino.parent.mkdir(parents=True, exist_ok=True)
    texto = (conteudo if isinstance(conteudo, str)
             else json.dumps(conteudo, ensure_ascii=False))
    destino.write_text(texto, encoding="utf-8")


def _linhas(*linhas: str) -> str:
    return "\n".join(linhas) + "\n"


def _atualizar(pasta: Path, relativo: str, **campos: Any) -> None:
    """Troca campos de um JSON já gravado."""
    dados = json.loads((pasta / relativo).read_text(encoding="utf-8"))
    _gravar(pasta, relativo, dados | campos)


def _chd(contagens: Mapping[tuple[int, str], int]) -> str:
    """Escreve o ``chd_classes.csv`` com n trechos por classe e documento."""
    corpo = [f"{doc}__{classe}_{i};{doc};{classe}"
             for (classe, doc), n in contagens.items() for i in range(n)]
    return _linhas("uce_id;uci_id;classe_py", *corpo)


def _ler_classes(pasta: Path) -> list[tuple[str, int]]:
    """Trecho e classe de cada linha do ``chd_classes.csv`` da pasta."""
    linhas = (pasta / "chd/chd_classes.csv").read_text(encoding="utf-8").split()[1:]
    return [(li.split(";")[0], int(li.split(";")[2])) for li in linhas]


def _comparacao(tamanhos: Mapping[int, int], **campos: Any) -> dict[str, Any]:
    total = sum(tamanhos.values())
    return {
        "n_uce": total,
        "python": {"n_classes": len(tamanhos),
                   "class_sizes": {str(c): n for c, n in tamanhos.items()}},
        "selecao": {"n_classes_pedido": 4, "n_uce_total": total,
                    "classificadas": total},
        "stability": {"n_runs": 8, "within_class_coassoc": 0.8,
                      "between_class_coassoc": 0.05, "stability": 0.75},
        "r_reference": {"adjusted_rand_index_vs_python": 1.0}} | campos


@pytest.fixture()
def rodada(tmp_path: Path) -> Path:
    """Pasta de saída com uma tabela pequena de cada análise."""
    p = tmp_path
    # 200 palavras, 90 ativas, 10 raras: entram 80, ou 40 de cada 100.
    # Saem 120: 60 suplementares são 50% delas.
    _gravar(p, "prepared_diagnostics.json", {
        "n_uci": 4, "n_uce": 40, "uces_nao_vazias": 38,
        "uce_tokens": {"min": 9, "mediana": 36.5, "media": 35.0, "max": 49},
        "mediana_formas_retidas_por_uce": 12.0})
    _gravar(p, "auditoria_preparo.json", {
        "tokens": {"total": 200, "ativos": 90},
        "motivos": {"stopword": {"ocorrencias": 50, "formas": 5},
                    "suplementar": {"ocorrencias": 60, "formas": 9}},
        "abaixo_do_min_freq": {"min_freq": 3, "formas": 4, "ocorrencias": 10}})
    _gravar(p, "prepared.json", {"n_uci": 4, "n_uce_total": 40})
    # dois documentos em cada grupo: nenhum grupo pequeno demais. De d1 a d4, os
    # trechos são os 40 das classes.
    _gravar(p, "uce_meta.csv", _linhas(
        "uce_id;uci_id;papel;turno;n_tokens;n_active",
        *[f"{d}_{i};{d};{papel};{turno};9;4" for d, papel, turno, n in (
            ("d1", "mae", "dia", 15), ("d2", "mae", "noite", 11),
            ("d3", "pai", "dia", 7), ("d4", "pai", "noite", 7),
            ("d5", "médico", "dia", 1), ("d6", "médico", "noite", 1))
          for i in range(n)]))
    _gravar(p, "forms.csv", _linhas(
        "forme;frequencia;n_uce", "fome;1200;24", "prato;30;10", "febre;30;8",
        "casa;5;5"))

    # 40 trechos: 16 (40%), 12, 8 e 4 (10%). Documentos por classe: 4, 3, 2 e 1.
    _gravar(p, "chd/comparison.json", _comparacao({1: 16, 2: 12, 3: 8, 4: 4}))
    _gravar(p, "chd/chd_classes.csv", _chd({
        (1, "d1"): 7, (1, "d2"): 3, (1, "d3"): 3, (1, "d4"): 3,
        (2, "d1"): 4, (2, "d2"): 4, (2, "d3"): 4,
        (3, "d1"): 4, (3, "d2"): 4, (4, "d4"): 4}))
    _gravar(p, "chd/rotulos_classes.csv", _linhas(
        "classe;n_uce;rotulo;termos", "1;16;x;fome, prato, sal, sopa",
        "2;12;x;febre, dor", "3;8;x;casa, irmão", "4;4;x;fé, bem_estar, amor"))
    _gravar(p, "chd/manifesto_chd.json", {"parametros": {"min_class_size": 5}})
    # a média dos pares: nenhuma classe se repete em menos da metade das vezes
    _gravar(p, "chd/estabilidade_pares.csv", _linhas(
        "classe_a;classe_b;proporcao", "1;1;0.7", "1;2;0.05", "2;2;0.9"))
    _gravar(p, "chd/characteristic_terms.csv", _linhas(
        "classe;rank;forma;qui2;sinal;n_classe;n_total", "1;1;fome;20.5;+;12;24",
        "1;2;sal;9.0;+;7;8", "1;3;febre;30.0;-;0;8", "2;1;dor;12.0;+;8;9",
        "3;1;casa;8.0;+;5;5", "4;1;fé;7.0;+;3;4"))
    _gravar(p, "chd/divisoes.csv", _linhas(
        "ordem;qui2;lado_a;lado_b;n_a;n_b", "1;90.0;1 3;2 4;24;16",
        "2;50.0;1;3;16;8", "3;30.0;2;4;12;4"))

    # Eixo 1: média da contribuição 1/4 = 0,25. Passam a 1 (esquerda) e a 4.
    # Eixo 2: só a classe 2 passa, com coordenada negativa.
    _gravar(p, "afc_spec/afc_spec_comparison.json", {
        "afc": {"inertia_pct_py": [40.0, 31.4, 28.6]},
        "specificities": {"papel": {"n_compared": 9}, "turno": {"n_compared": 9},
                          "sexo": {"pulada": True, "motivo": "um valor"}},
        "afc_por_variavel": {"papel": {"inertia_pct_py": [60.0, 40.0]},
                             "sexo": {"pulada": True, "motivo": "2 valores"}},
        "nomes_de_arquivo": {"papel": "papel_2"}})
    _gravar(p, "afc_spec/afc_coords_classes.csv", _linhas(
        ";eixo1;eixo2;eixo3;ctr1;ctr2;ctr3;qualidade_2d",
        "classe1;-0.9;0.1;0;0.45;0.1;0.2;0.9", "classe2;0.1;-0.8;0;0.05;0.7;0.2;0.8",
        "classe3;0.1;0.1;0;0.05;0.1;0.4;0.3", "classe4;0.9;0.1;0;0.45;0.1;0.2;0.7"))
    _gravar(p, "afc_spec/afc_var_papel_2_coords_modalidades.csv", _linhas(
        ";eixo1;eixo2;ctr1;ctr2;qualidade_2d", "mae;-0.5;-0.4;0.3;0.4;0.9",
        "pai;-0.5;0.5;0.2;0.5;0.4", "médico;0.8;0.1;0.5;0.1;0.9"))
    _gravar(p, "afc_spec/specificities_papel_2.csv", _linhas(
        "form;part;score;sign;observed;expected", "fome;mae;5.0;+;9;4",
        "prato;mae;4.0;+;8;4", "sal;mae;3.0;+;7;4", "sopa;mae;2.5;+;6;4",
        "exame;médico;7.0;+;9;2", "fé;pai;-3.0;-;1;5"))
    _gravar(p, "afc_spec/specificities_turno.csv",
            "form;part;score;sign;observed;expected\n")

    _gravar(p, "uce_texts.csv", _linhas(
        "uce_id;texto", "a;fome sal dor. Prato frio.", "b;fome sal prato frio",
        "c;fome sal prato frio dor"))

    # Ligadas: fome, prato, sal, dor e febre. Grupos: 3 e 2 palavras.
    _gravar(p, "simi/simi_comparison.json", {
        "community_restarts": 20, "community_restarts_best": 7})
    _gravar(p, "simi/simi_nodes.csv", _linhas(
        "forma;frequencia;comunidade", "sal;8;0", "fome;24;0", "prato;10;0",
        "dor;9;1", "febre;8;1", "casa;5;2"))
    _gravar(p, "simi/simi_edges.csv", _linhas(
        "forma_i;forma_j;peso;coocorrencia", "fome;prato;9.0;9", "fome;sal;5.0;5",
        "dor;fome;2.0;2", "dor;febre;7.0;7"))
    _gravar(p, "simi/simi_centralidades.csv", _linhas(
        "forma;grau;forca;intermediacao", "fome;3;16;0.5", "prato;1;9;0",
        "sal;1;5;0", "dor;2;9;0.3", "febre;1;7;0", "casa;0;0;0"))
    _gravar(p, "simi/simi_palavra_fome.json", {
        "forma": "fome", "vizinhos": [{"forma": "dor", "peso": 2.0},
                                      {"forma": "prato", "peso": 9.0},
                                      {"forma": "sal", "peso": 5.0}]})

    # 20 trechos: 11 no tópico 2 (55%), 8 no 1 e 1 no 3 (5%).
    _gravar(p, "lda/lda_comparison.json", {
        "k": 3, "level": "uce", "topic_stability_jaccard": 0.796,
        "ktuning": {"k_min": 2, "k_max": 10, "k_sugerido_combinado": 10,
                    "k_otimo_por_metrica": {"Griffiths2004": 10, "Deveaud2014": 3,
                                            "CaoJuan2009": 3, "Arun2010": 9}}})
    _gravar(p, "lda/lda_doc_topics.csv", _linhas(
        "doc_id;topico_dominante", *[f"t{i};2" for i in range(11)],
        *[f"u{i};1" for i in range(8)], "v0;3"))
    _gravar(p, "lda/lda_topics_py.csv", _linhas(
        "topico;rank;forma;peso", "1;1;casa;3", "2;2;prato;4", "2;1;fome;5",
        "2;3;sal;3", "2;4;sopa;2", "3;1;dor;2", "3;2;febre;1"))
    _gravar(p, "lda/lda_topicos_por_papel.csv", _linhas(
        "grupo;n;topico;peso_medio", "mae;14;1;0.2", "mae;14;2;0.75", "mae;14;3;0.05",
        "médico;6;1;0.45", "médico;6;2;0.45", "médico;6;3;0.1"))
    _gravar(p, "extras/mapa_topicos.csv", _linhas(
        "topico;x;y;proporcao;rotulo", "1;0;0;0.55;fome, prato, sal",
        "2;1;0;0.4;casa, irmão, avô", "3;0;1;0.05;dor, febre, soro"))
    _gravar(p, "extras/mapa_topicos_distancias.csv", _linhas(
        "topico_a;topico_b;js", "1;2;0.434", "1;3;0.15", "2;3;0.5"))

    # Médias: mae (0,1 + 0,4) / 2 = 0,25, pai 0,2 e médico 0,35.
    _gravar(p, "labbe/labbe_distance.csv", _linhas(
        ";mae;pai;médico", "mae;0.0;0.1;0.4", "pai;0.1;0.0;0.3",
        "médico;0.4;0.3;0.0"))
    _gravar(p, "labbe/manifesto_labbe.json", {"avisos": [
        "grupo de 900 palavras (Labbé e Labbé 2003, parágrafo 24)"]})
    _gravar(p, "embeddings/topicos_embeddings_rotulos.csv", _linhas(
        "topico;n_uce;rotulo;termos", "1;30;fome / prato / sal;x",
        "2;10;dor / febre / soro;x"))
    _gravar(p, "embeddings/topicos_embeddings_similaridade.csv", _linhas(
        "topico_a;topico_b;cosseno", "1;2;0.412"))
    # o Rand gravado é de outra CHD. Tópico 1 = classes 1 e 2 mais 2 da 3.
    _gravar(p, "embeddings/topicos_embeddings.json", {"rand_ajustado_chd": 1.0})
    _gravar(p, "embeddings/topicos_embeddings.csv", _linhas(
        "uce_id;topico;similaridade",
        *[f"{uce};{1 if i < 30 else 2};0.9"
          for i, (uce, _) in enumerate(_ler_classes(p))]))
    _gravar(p, "extras/mapa_tematico_comunidades.csv", _linhas(
        "comunidade;n_formas;centralidade;densidade;quadrante;rotulo;formas",
        "1;9;6;6;motor;fome, prato;x", "2;4;1;2;periférico;dor, febre;x",
        "3;3;5;1;básico;casa, irmão;x", "4;3;2;5;especializado;sono;x"))

    # 5 ocorrências: 3 em d1, que é mais da metade, e 1 em d2 e em d3.
    _gravar(p, "kwic/kwic_fome_lemma.csv", _linhas(
        "uci_id;esquerda;palavra;direita", "d1;a;fome;b", "d1;a;fome;b",
        "d1;a;fome;b", "d2;a;fome;b", "d3;a;fome;b"))
    _gravar(p, "kwic/manifesto_kwic_fome_lemma.json",
            {"parametros": {"query": "fome", "mode": "lemma"}})
    _gravar(p, "extras/bigramas.csv", _linhas(
        "ngrama;frequencia", "fome noite;6", "prato frio;3", "sal grosso;3",
        "dor forte;2"))
    _gravar(p, "extras/yake_keyphrases.csv", _linhas(
        "expressao;score_yake", "prato frio;0.02", "fome;0.01", "sal;0.03",
        "dor;0.04"))
    _gravar(p, "extras/expressoes_candidatas.csv", _linhas(
        "expressao;n;frequencia;n_uce;pmi;g2", "prato frio;2;6;5;2.0;9",
        "sonda nasal;2;4;4;8.25;7"))
    _gravar(p, "extras/wordtree_fome_both.csv", _linhas(
        "lado;profundidade;pai;filho;contagem", "esquerda;1;fome;muita;4",
        "esquerda;2;fome muita;tinha;9", "direita;1;fome;noite;3",
        "direita;1;fome;sono;1"))
    _gravar(p, "extras/associacoes_fome.csv", _linhas(
        "foco;colocado;g2;sinal;conjunto;n_foco;n_colocado;n_uce;esperado;p_valor",
        "fome;prato;30.0;+;9;24;10;40;6;0.01", "fome;febre;12.0;-;1;24;8;40;5;0.01",
        "fome;sal;8.0;+;6;24;8;40;5;0.01", "fome;dor;4.0;-;2;24;9;40;5;0.05"))
    _gravar(p, "extras/ngram_net_n2_frequencia.csv", _linhas(
        "ngrama;frequencia;indice;valor", "fome noite;6;frequencia;6.0",
        "fome prato;3;frequencia;3.0", "dor forte;2;frequencia;2.0"))
    _gravar(p, "extras/ppmi_pares.csv", _linhas(
        "forma_a;forma_b;coocorrencia;ppmi;pmi", "fome;prato;9;1.5;1.5",
        "dor;febre;1;2.5;2.5"))
    _gravar(p, "extras/conceitos_frequencia.csv", _linhas(
        "conceito;n_termos;ocorrencias;n_uce", "comer;2;81;24", "sentir;2;7;6",
        "rezar;2;0;0"))
    _gravar(p, "extras/conceitos_arestas.csv", _linhas(
        "conceito_a;conceito_b;janelas", "comer;sentir;12"))
    _gravar(p, "extras/keyness_classe_2.csv", _linhas(
        "forma;estatistica;p_valor;n_alvo;n_referencia;por_milhao_alvo;"
        "por_milhao_referencia;lado", "febre;90.0;0;45;1;87378.6;500.0;alvo",
        "dor;50.0;0;9;0;20000.0;0.0;alvo", "sal;-9.0;0;0;9;0.0;9000.0;referencia",
        "fome;-40.0;0;0;49;0.0;47115.4;referencia"))
    _gravar(p, "extras/manifesto_extras_keyness_classe_2.json",
            {"parametros": {"classe": 2}})

    # Amplitudes: fome 0,9 - 0,05 = 0,85, prato 0,3, casa 0,1 e as outras 0 a 0,07.
    formas = {"fome": (0.9, 0.05), "prato": (0.5, 0.2), "casa": (0.3, 0.2),
              "sal": (0.2, 0.13), "dor": (0.1, 0.05), "febre": (0.1, 0.07),
              "avô": (0.2, 0.2)}
    _gravar(p, "extras/heatmap_forms_classes.csv", _linhas(
        "forma;classe;proporcao", *[f"{f};{c};{v}" for f, par in formas.items()
                                    for c, v in enumerate(par, start=1)]))
    _gravar(p, "extras/nuvem_classes.csv", _linhas(
        "classe;forma;tamanho", "1;fome;9.0", "1;prato;8.0", "2;febre;7.0",
        "2;dor;7.0"))
    _gravar(p, "extras/resumo_classes.csv", _linhas(
        "classe;posicao;uce_id;frase;termos_casados", "1;1;a;x;fome, prato",
        "1;2;b;x;prato, sal", "1;3;c;x;prato, sal, sopa", "2;1;d;x;dor"))

    # comida: d1 no começo, d2 com pico empatado no começo e no fim, d3 com duas
    # janelas, d4 sem ela.
    janelas = [("d1", (7, 1, 0, 0)), ("d2", (2, 0, 2)), ("d3", (1, 0)),
               ("d4", (0, 0, 0))]
    _gravar(p, "janela/janela_termos.csv", _linhas(
        "uci_id;janela;inicio;fim;termo;contagem;proporcao;presenca",
        *[f"{doc};{i};{10 * i - 9};{10 * i + 40};comida;{n};0;0"
          for doc, ns in janelas for i, n in enumerate(ns, start=1)]))
    _gravar(p, "janela/janela_termos.json", {
        "modo": "por_uci", "n_uci": 4,
        "termos": [{"termo": "comida", "forma": "comida"}]})

    # Medo a cada cem palavras: mae 9 de 300 = 3, pai 1 de 200 = 0,5.
    emocoes = "raiva;antecipação;nojo;medo;alegria;tristeza;surpresa;confiança"
    _gravar(p, "emotions/emotions.json",
            {"contagem": {"n_tokens": 500, "n_casados": 75}})
    _gravar(p, "emotions/emotions_auditoria_tokens.csv", _linhas(
        "doc_id;posicao;token;sentimentos;variante_de",
        *["d1;1;x;positivo|medo;"] * 55, *["d1;1;y;positivo;"] * 20,
        *["d1;1;z;;"] * 425))
    _gravar(p, "emotions/emotions_overall.csv", _linhas(
        ";media_corpus", "positivo;50", "confiança;12.5", "medo;9", "tristeza;8",
        "raiva;4", "alegria;4", "nojo;3", "surpresa;2", "antecipação;1.25"))
    _gravar(p, "emotions/emotions_per_doc.csv", _linhas(
        f"doc_id;{emocoes};n_tokens;n_casados;quem é", "d1;0;0;0;4;1;0;0;0;100;5;mae",
        "d2;0;0;0;5;1;0;0;0;200;6;mae", "d3;0;0;0;1;1;0;0;0;200;2;pai",
        "d4;0;0;0;90;0;0;0;0;100;90;"))
    _gravar(p, "emotions/emotions_by_quem__.csv", _linhas(
        f"quem é;{emocoes}", "mae;0;0;0;4.5;1;0;0;0", "pai;0;0;0;1;1;0;0;0"))

    _gravar(p, "sentiment/manifesto_sentiment.json", {"parametros": {"level": "uce"}})
    _gravar(p, "sentiment/sentiment_uce.csv", _linhas(
        "doc_id;score;n_pos;n_neg;rotulo", *["a;2;2;0;positivo"] * 6,
        "b;0;0;0;neutro", "b;0;1;1;neutro", *["c;-1;0;1;negativo"] * 2))
    _gravar(p, "sentiment/sentiment_uce_por_papel.csv", _linhas(
        "variavel;valor;rotulo;n;proporcao", "papel;mae;positivo;5;0.625",
        "papel;mae;neutro;2;0.25", "papel;mae;negativo;1;0.125",
        "papel;pai;positivo;1;0.5", "papel;pai;neutro;0;0.0",
        "papel;pai;negativo;1;0.5", "papel;(sem valor);positivo;3;1.0"))

    _gravar(p, "saturation/manifesto_saturation.json", {"parametros": {"min_freq": 3}})
    _gravar(p, "saturation/saturation_summary.json", {
        "ordem_dos_grupos": ["g1", "g2", "g3", "g4"],
        "saturacao_por_criterio": {"vocabulario": 2, "chd_estabilidade": 4,
                                   "formas_caracteristicas": 3, "combinada": 4},
        "saturacao_tematica_declarada": None,
        "limiares": {"new_ratio": 0.05, "chd_ari": 0.8, "char_jaccard": 0.8}})
    _gravar(p, "saturation/saturation_chronological.csv", _linhas(
        "k;grupos;vocab;novas;new_ratio;chd_ari;char_jaccard;chd_erro",
        "1;g1;50;;;;;", "2;g1+g2;80;30;0.375;0.9;0.9;",
        "4;g1+g2+g3+g4;100;4;0.04;0.9;0.9;"))
    return p


def _frases(resultado: Interpretacao) -> list[str]:
    """Todos os textos de uma interpretação."""
    textos = [*resultado.frases, *(f for fs in resultado.figuras.values() for f in fs)]
    return textos + ([resultado.cautela] if resultado.cautela else [])


# preparação -------------------------------------------------------------------

def test_preparacao_diz_tamanho_palavras_e_trechos_vazios(rodada: Path) -> None:
    lida = interpretar(rodada, ETAPA_PREPARACAO)
    assert lida.frases == (
        "O corpus tem 4 documentos, divididos em 40 trechos.",
        "De cada 100 palavras do texto, 40 entram na análise. Entre as que ficam de "
        "fora, o motivo mais comum é ser palavra gramatical, como artigo ou "
        "preposição (50% delas).",
        "Na mediana, cada trecho guarda 12 palavras diferentes da análise, e quanto "
        "menos, mais difícil separar classes.")
    # 40 - 38 = 2 trechos, 5% de 40
    assert lida.cautela == ("2 trechos (5%) ficaram sem nenhuma palavra da análise e "
                            "não entram nas classes.")
    assert lida.figuras["uce_sizes.png"] == (
        "Metade dos trechos tem até 36,5 palavras. O menor tem 9 e o maior, 49.",)


def test_preparacao_com_um_documento_usa_o_singular(rodada: Path) -> None:
    _atualizar(rodada, "prepared_diagnostics.json", n_uci=1, n_uce=1,
               uces_nao_vazias=1)
    lida = interpretar(rodada, ETAPA_PREPARACAO)
    assert lida.frases[0] == "O corpus tem 1 documento, dividido em 1 trecho."
    assert lida.cautela is None


def test_preparacao_sem_a_auditoria_perde_so_a_frase_dela(rodada: Path) -> None:
    (rodada / "auditoria_preparo.json").unlink()
    frases = interpretar(rodada, ETAPA_PREPARACAO).frases
    assert len(frases) == 2
    assert not any("De cada 100" in frase for frase in frases)


# CHD ----------------------------------------------------------------------------

def test_chd_diz_divisao_tamanhos_estabilidade_e_espalhamento(rodada: Path) -> None:
    assert interpretar(rodada, "chd").frases == (
        "Os 40 trechos foram divididos em 4 classes, o número pedido.",
        'A maior é a classe 1 (40% dos trechos): "fome", "prato" e "sal". A menor é a '
        'classe 4 (10%): "fé", "bem estar" e "amor".',
        "Em 8 repetições com parte dos trechos, os da mesma classe caíram juntos em "
        "80% das vezes, em média, e os de classes diferentes, em 5%.",
        "A classe menos espalhada é a classe 4, que aparece em 1 dos 4 documentos.")


@pytest.mark.parametrize(("pares", "frase"), [
    # nenhum par de classes diferentes passa da metade: 0,5 exato não entra
    ({(1, 1): 0.9, (2, 2): 0.8, (1, 2): 0.5}, None),
    ({(1, 1): 0.66, (3, 3): 1.0, (3, 4): 0.75, (4, 4): 0.92, (1, 2): 0.0},
     "Trechos das classes 3 e 4 caíram juntos em 75% das vezes: a separação entre elas "
     "se repete pouco."),
    ({(1, 1): 0.4, (2, 2): 0.45, (1, 2): 0.1},
     "Trechos da classe 1 só ficaram juntos em 40% (e há mais 1 classe assim): essa "
     "parte da divisão se repete pouco."),
    ({(1, 1): 0.4, (2, 2): 0.9, (1, 2): 0.6, (2, 3): 0.55},
     "Trechos das classes 1 e 2 caíram juntos em 60% das vezes (e há mais 1 par "
     "assim), e os da classe 1 só ficaram juntos em 40%: essa parte da divisão se "
     "repete pouco.")])
def test_chd_diz_a_classe_que_a_media_da_estabilidade_esconde(
    rodada: Path, pares: dict[tuple[int, int], float], frase: str | None,
) -> None:
    _gravar(rodada, "chd/estabilidade_pares.csv", _linhas(
        "classe_a;classe_b;proporcao", *[f"{a};{b};{v}" for (a, b), v in pares.items()],
        "4;5;"))
    frases = interpretar(rodada, "chd").frases
    assert frases[3] == (frase or (
        "A classe menos espalhada é a classe 4, que aparece em 1 dos 4 documentos."))


def test_chd_sem_a_tabela_dos_pares_diz_que_e_media(rodada: Path) -> None:
    (rodada / "chd/estabilidade_pares.csv").unlink()
    assert interpretar(rodada, "chd").frases[3] == (
        "É uma média de todas as classes, e uma delas pode se repetir menos do que as "
        "outras.")


def test_chd_percentual_e_dos_classificados(rodada: Path) -> None:
    # 24 de 44 = 55% dos classificados, e 24% dos 100 trechos
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 24, 2: 20}, selecao={"n_uce_total": 100, "classificadas": 44}))
    assert ("A maior é a classe 1 (55% dos trechos classificados)"
            in interpretar(rodada, "chd").frases[1])


@pytest.mark.parametrize(("selecao", "frase"), [
    ({"modo": "k", "n_classes_pedido": 6},
     "Os 40 trechos foram divididos em 4 classes, e não nas 6 pedidas, porque as "
     "que saíram não puderam ser divididas de novo."),
    ({"modo": "iramuteq"},
     "Os 40 trechos foram divididos pelo vocabulário, e o algoritmo ficou com 4 "
     "classes."),
    ({}, "Os 40 trechos foram divididos em 4 classes, pelo vocabulário.")])
def test_chd_diz_de_onde_veio_o_numero_de_classes(
    rodada: Path, selecao: dict[str, Any], frase: str,
) -> None:
    _atualizar(rodada, "chd/comparison.json", selecao=selecao)
    assert interpretar(rodada, "chd").frases[0] == frase


def test_chd_cautela_fica_nas_duas_primeiras(rodada: Path) -> None:
    # classe 4 inteira em d4; classes 3 e 4 abaixo de 2 x 5 = 10
    assert interpretar(rodada, "chd").cautela == (
        "Mais da metade dos trechos da classe 4 vem de um documento só: ela pode "
        "refletir esse documento, e não um tema. As classes 3 e 4 têm menos de 10 "
        "trechos cada uma: leia todos antes de dar nome a elas.")


def test_chd_metade_exata_num_documento_nao_e_mais_da_metade(tmp_path: Path) -> None:
    _gravar(tmp_path, "chd/chd_classes.csv", _chd({
        (1, "d1"): 10, (1, "d2"): 5, (1, "d3"): 5, (2, "d1"): 10, (2, "d3"): 10}))
    assert interpretar(tmp_path, "chd").cautela is None


def test_chd_com_dois_documentos_nao_avisa_do_documento_so(tmp_path: Path) -> None:
    _gravar(tmp_path, "chd/chd_classes.csv", _chd({
        (1, "d1"): 10, (2, "d2"): 10}))
    assert interpretar(tmp_path, "chd").cautela is None


def test_chd_demais_cautelas(rodada: Path) -> None:
    (rodada / "chd/chd_classes.csv").unlink()
    # 90 de 100 classificadas; 80 e 10 trechos, e 10 não é menor que 10
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 80, 2: 10}, n_uce=100, stability=None,
        selecao={"modo": "iramuteq", "n_uce_total": 100, "classificadas": 90}))
    lida = interpretar(rodada, "chd")
    assert lida.cautela == (
        "10 trechos (10%) ficaram fora das classes. A estabilidade das classes não foi "
        "medida nesta rodada, então não se sabe se a divisão se repete.")
    assert lida.frases[0] == ("Dos 100 trechos, 90 foram divididos pelo vocabulário, e "
                              "o algoritmo ficou com 2 classes.")
    assert not any("repetições" in frase for frase in lida.frases)


@pytest.mark.parametrize(("rand", "texto"), [(0.9994, "0,999"), (0.01, "0,01")])
def test_chd_rand_menor_que_um_nao_diz_em_parte(
    rodada: Path, rand: float, texto: str,
) -> None:
    (rodada / "chd/chd_classes.csv").unlink()
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 20, 2: 20}, r_reference={"adjusted_rand_index_vs_python": rand}))
    lida = interpretar(rodada, "chd")
    assert lida.cautela == (
        "O cálculo do IRaMuTeQ em R não deu a mesma divisão: o Rand ajustado foi "
        f"{texto}, em que 1 é a mesma divisão e 0 é o acaso.")
    assert lida.frases[1] == "As classes têm o mesmo tamanho: 20 trechos cada uma."


def test_chd_empate_no_primeiro_lugar_e_dito(rodada: Path) -> None:
    _gravar(rodada, "chd/comparison.json", _comparacao({1: 15, 2: 5, 3: 15, 4: 5}))
    assert interpretar(rodada, "chd").frases[1] == (
        "As maiores, empatadas, são as classes 1 e 3 (38% dos trechos cada). As "
        "menores, empatadas, são as classes 2 e 4 (13% cada).")


@pytest.mark.parametrize(("pedido", "tem_motivo"), [(4, True), (1, False)])
def test_chd_de_uma_classe(rodada: Path, pedido: int, tem_motivo: bool) -> None:
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 40}, stability=None, selecao={"n_classes_pedido": pedido,
                                          "n_uce_total": 40, "classificadas": 40}))
    _gravar(rodada, "chd/chd_classes.csv", _chd({
        (1, "d1"): 30, (1, "d2"): 5, (1, "d3"): 5}))
    lida = interpretar(rodada, "chd")
    assert len(lida.frases) == 1
    assert lida.frases[0].startswith(
        "O corpus não se dividiu: todos os trechos ficaram numa classe só.")
    assert ("poucas palavras por trecho" in lida.frases[0]) is tem_motivo
    assert lida.cautela is None


def test_chd_da_selecao_que_fica_com_uma_classe_diz_quantos_trechos(
    rodada: Path,
) -> None:
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 40}, stability=None,
        selecao={"modo": "iramuteq", "n_uce_total": 71, "classificadas": 40}))
    _gravar(rodada, "chd/chd_classes.csv", _chd({
        (1, "d1"): 20, (1, "d2"): 20, (0, "d3"): 31}))
    lida = interpretar(rodada, "chd")
    assert lida.frases == ("Só uma classe ficou, com 40 dos 71 trechos.",)
    assert "31 trechos (44%) ficaram fora das classes." in (lida.cautela or "")


def test_chd_usa_o_nome_dado_a_classe(rodada: Path) -> None:
    lida = interpretar(rodada, "chd", nomes={1: "Rotina do hospital.", "4": "Fé"})
    assert lida.frases[1].startswith(
        'A maior é a classe 1, Rotina do hospital (40% dos trechos): "fome"')
    assert "A classe menos espalhada é a classe 4, Fé, que aparece" in lida.frases[3]
    assert "As classes 3 e 4 (Fé) têm menos de 10" in (lida.cautela or "")
    assert ",," not in " ".join(_frases(lida)) and ",." not in " ".join(_frases(lida))


@pytest.mark.parametrize(("obtidas", "frase"), [
    ([4, 4, 4], None), ([4, 3, 4], "Em 1 das 3 repetições, o algoritmo não ficou com 4 "
                                   "classes."),
    ([3, 3, 5], "Em nenhuma das 3 repetições o algoritmo ficou com 4 classes.")])
def test_chd_da_selecao_guarda_o_ponto_fraco_e_as_repeticoes(
    rodada: Path, obtidas: list[int], frase: str | None,
) -> None:
    _atualizar(rodada, "chd/comparison.json", selecao={"modo": "iramuteq"}, stability={
        "n_runs": 3, "within_class_coassoc": 0.8, "between_class_coassoc": 0.05,
        "stability": 0.75, "n_classes_by_run": obtidas})
    _gravar(rodada, "chd/estabilidade_pares.csv", _linhas(
        "classe_a;classe_b;proporcao", "1;1;0.4", "1;2;0.1"))
    fraco = ("Trechos da classe 1 só ficaram juntos em 40% das vezes em que os dois "
             "foram classificados: essa parte da divisão se repete pouco.")
    assert interpretar(rodada, "chd").frases[3] == (
        f"{fraco} {frase}" if frase else fraco)


def test_dendrograma_diz_a_primeira_divisao_e_o_ultimo_par(rodada: Path) -> None:
    assert interpretar(rodada, "chd").figuras["chd/dendrogram.png"] == (
        "A primeira divisão separou as classes 1 e 3 das classes 2 e 4.",
        "As classes 2 e 4 ficaram juntas até a 3ª divisão: compare as palavras das "
        "duas antes de dar nome a elas.")


def test_dendrograma_de_duas_classes_tem_uma_frase(rodada: Path) -> None:
    _gravar(rodada, "chd/divisoes.csv", _linhas(
        "ordem;qui2;lado_a;lado_b;n_a;n_b", "1;90.0;1;2;24;16"))
    assert interpretar(rodada, "chd").figuras["chd/dendrogram.png"] == (
        "A primeira divisão separou a classe 1 da classe 2.",)


def test_figura_das_palavras_diz_a_primeira_de_cada_classe(rodada: Path) -> None:
    """RF-06 A forma de sinal menos não conta, e as classes que sobram são ditas."""
    assert interpretar(rodada, "chd").figuras["chd/palavras_das_classes.png"] == (
        'A palavra mais característica é "fome" na classe 1, "dor" na classe 2 e '
        '"casa" na classe 3. Há mais 1 classe na figura.',)


def test_figura_dos_pares_diz_a_mistura_e_a_classe_menos_firme(rodada: Path) -> None:
    """RF-06 A figura da estabilidade diz o par e a classe que pedem cuidado."""
    assert interpretar(rodada, "chd").figuras["chd/estabilidade_pares.png"] == (
        "As que mais se misturam são as classes 1 e 2: trechos delas caíram juntos "
        "em 5% das vezes.",
        "A que menos se repete é a classe 1: os trechos dela continuaram juntos em "
        "70% das vezes.")


@pytest.mark.parametrize("pares", [
    ("1;1;0.9", "1;2;0.0", "2;2;0.9"), ("1;1;1", "1;2;0", "2;2;1")])
def test_figura_dos_pares_que_nao_se_misturam(
    rodada: Path, pares: tuple[str, ...],
) -> None:
    """RF-06 Sem mistura e com empate, a frase não aponta um par qualquer."""
    _gravar(rodada, "chd/estabilidade_pares.csv", _linhas(
        "classe_a;classe_b;proporcao", *pares))
    assert interpretar(rodada, "chd").figuras["chd/estabilidade_pares.png"] == (
        "Trechos de classes diferentes nunca caíram juntos nas repetições.",)


# AFC ----------------------------------------------------------------------------

def test_afc_diz_o_mapa_e_as_palavras_de_cada_grupo(rodada: Path) -> None:
    lida = interpretar(rodada, "afc_spec")
    # 40 + 31,4 = 71,4
    assert lida.frases == (
        "Os dois primeiros eixos resumem 71% da diferença de vocabulário entre as "
        "classes.",
        'Por papel, passam do corte de escore 2: médico, até 7 ("exame") e mae, até 5 '
        '("fome", "prato" e "sal").',
        "Nenhum grupo de turno tem palavra acima do corte.")


def test_afc_diz_os_lados_de_cada_eixo(rodada: Path) -> None:
    figuras = interpretar(rodada, "afc_spec").figuras
    assert figuras["afc_spec/afc_plane.png"] == (
        "Na horizontal (40% da diferença), pesam mais a classe 1, à esquerda, e a "
        "classe 4, à direita.",
        "Na vertical (31% da diferença), pesa mais a classe 2, embaixo.")
    # média 1/3: no eixo 1 só médico (0,5); no eixo 2, mae (0,4) e pai (0,5)
    assert figuras["afc_spec/afc_var_papel_2_plane.png"] == (
        "Na horizontal (60% da diferença), pesa mais o grupo médico, à direita.",
        "Na vertical (40% da diferença), pesam mais o grupo mae, embaixo, e o grupo "
        "pai, em cima: com 3 grupos, os dois eixos somam 100% por construção.")


def test_figura_das_especificidades_diz_os_dois_sentidos(rodada: Path) -> None:
    """RF-06 A variável sem palavra acima do corte fica sem frase."""
    figuras = interpretar(rodada, "afc_spec").figuras
    assert figuras["afc_spec/specificities_papel_2.png"] == (
        'A palavra mais específica é "exame", no grupo médico (escore 7).',
        'A mais evitada é "fé", no grupo pai (escore 3).')
    assert "afc_spec/specificities_turno.png" not in figuras


def test_afc_avisa_do_ponto_mal_representado(rodada: Path) -> None:
    assert interpretar(rodada, "afc_spec").cautela == (
        "A classe 3 está mal representada no mapa (30% da variação dela aparece), e "
        "a posição dela pode enganar. Nos mapas por variável, está mal representado 1 "
        "dos 3 grupos de papel: a posição dele pode enganar.")


@pytest.mark.parametrize(("n", "inercia", "trecho"), [
    (3, [60.0, 40.0], "Com 3 classes, o mapa resume 100%"),
    (2, [100.0], "Com 2 classes há um eixo só")])
def test_afc_de_poucas_classes_nao_trata_100_como_achado(
    rodada: Path, n: int, inercia: list[float], trecho: str,
) -> None:
    _atualizar(rodada, "afc_spec/afc_spec_comparison.json",
               afc={"inertia_pct_py": inercia})
    _gravar(rodada, "afc_spec/afc_coords_classes.csv", _linhas(
        ";eixo1;eixo2;ctr1;ctr2;qualidade_2d", "classe1;-1;0.1;0.6;0.1;1",
        "classe2;1;0.1;0.4;0.1;1", "classe3;0.1;1;0;0.8;1")
        if n == 3 else _linhas(";eixo1;ctr1", "classe1;-1;0.5", "classe2;1;0.5"))
    lida = interpretar(rodada, "afc_spec")
    assert lida.frases[0].startswith(trecho)
    assert ("afc_spec/afc_plane.png" in lida.figuras) is (n == 3)


def test_afc_limita_os_grupos_e_diz_quantos_sobraram(rodada: Path) -> None:
    _gravar(rodada, "afc_spec/specificities_turno.csv", _linhas(
        "form;part;score;sign", *[f"p{i};g{i};{9 - i};+" for i in range(6)]))
    assert interpretar(rodada, "afc_spec").frases[2] == (
        'Por turno, passam do corte de escore 2: g0 (até 9, "p0"), g1 (8, "p1"), g2 '
        '(7, "p2"), g3 (6, "p3") e mais 2 grupos na tabela.')


def test_afc_de_um_grupo_diz_quanto_passou_do_corte(rodada: Path) -> None:
    _gravar(rodada, "afc_spec/specificities_turno.csv", _linhas(
        "form;part;score;sign", "dor;dia;2.13;+"))
    assert interpretar(rodada, "afc_spec").frases[2] == (
        'Por turno, só um grupo passa do corte de escore 2: dia, até 2,1 ("dor").')


def test_afc_diz_quantas_variaveis_ficaram_na_tabela(rodada: Path) -> None:
    nomes = [f"v{i}" for i in range(5)]
    _atualizar(rodada, "afc_spec/afc_spec_comparison.json",
               specificities={nome: {} for nome in nomes})
    for nome in nomes:
        _gravar(rodada, f"afc_spec/specificities_{nome}.csv", "form;part;score;sign\n")
    frases = interpretar(rodada, "afc_spec").frases
    assert len(frases) == 4
    assert frases[3] == ("Nenhum grupo de v2 tem palavra acima do corte. Há mais 2 "
                         "variáveis na tabela.")
    # com variável de sobra, duas palavras por grupo
    _gravar(rodada, "afc_spec/specificities_v0.csv", _linhas(
        "form;part;score;sign", *[f"p{i};mae;{9 - i};+" for i in range(3)]))
    assert interpretar(rodada, "afc_spec").frases[1].endswith(
        'mae, até 9 ("p0" e "p1").')


def test_afc_avisa_do_grupo_de_um_documento(rodada: Path) -> None:
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;papel;turno;n_tokens;n_active", "a1;d1;mae;dia;9;4",
        "a2;d1;mae;dia;9;4", "b1;d2;pai;dia;9;4", "c1;d3;pai;dia;9;4"))
    cautela = interpretar(rodada, "afc_spec").cautela
    assert cautela and cautela.startswith(
        "O grupo mae tem 1 documento só: o resultado é dele, e não do grupo.")
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;papel;turno;n_tokens;n_active", "a1;d1;mae;dia;9;4",
        "b1;d2;pai;noite;9;4", "c1;d3;pai;dia;9;4"))
    cautela = interpretar(rodada, "afc_spec").cautela
    assert cautela and cautela.startswith(
        "Têm 1 documento só 1 dos 2 grupos de papel e 1 dos 2 grupos de turno: o "
        "resultado é do documento, e não do grupo.")


def test_afc_nao_cita_a_variavel_que_e_o_nome_do_documento(rodada: Path) -> None:
    _atualizar(rodada, "afc_spec/afc_spec_comparison.json",
               specificities={"source": {}})
    _gravar(rodada, "afc_spec/specificities_source.csv", _linhas(
        "form;part;score;sign", "dor;d1;9;+"))
    # também quando a tabela dos trechos não existe
    for _ in range(2):
        assert not [f for f in _frases(interpretar(rodada, "afc_spec")) if "d1" in f]
        (rodada / "uce_meta.csv").unlink(missing_ok=True)


def test_afc_chama_de_documento_a_variavel_do_importador(rodada: Path) -> None:
    # "source" com outro nome que não o do documento: a frase das palavras sai
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;source", *[f"{i};d{i};t{i}" for i in range(6)]))
    _atualizar(rodada, "afc_spec/afc_spec_comparison.json",
               specificities={"source": {}, "papel": {}}, nomes_de_arquivo={},
               afc_por_variavel={"source": {"inertia_pct_py": [60.0, 40.0]}})
    _gravar(rodada, "afc_spec/specificities_source.csv", _linhas(
        "form;part;score;sign", "dor;t1;9;+", "sal;t2;4;+"))
    _gravar(rodada, "afc_spec/afc_var_source_coords_modalidades.csv", _linhas(
        ";eixo1;eixo2;ctr1;ctr2;qualidade_2d",
        *[f"t{i};0.{i};0.1;0.{i};0.1;{0.004 if i < 3 else 0.9}" for i in range(6)]))
    _gravar(rodada, "afc_spec/afc_coords_classes.csv", _linhas(
        ";eixo1;eixo2;eixo3;ctr1;ctr2;ctr3;qualidade_2d",
        *[f"classe{c};0.1;0.1;0;0.2;0.1;0.2;{0.004 if c == 3 else 0.9}"
          for c in range(1, 5)]))
    lida = interpretar(rodada, "afc_spec")
    assert lida.frases[1] == (
        'Por documento, passam do corte de escore 2: t1, até 9 ("dor") e t2, até 4 '
        '("sal").')
    assert lida.cautela == (
        "A classe 3 está mal representada no mapa (menos de 1% da variação dela "
        "aparece), e a posição dela pode enganar. Nos mapas por variável, estão mal "
        "representados 3 dos 6 documentos: a posição deles pode enganar.")
    assert not [f for f in _frases(lida) if "source" in f or "só menos" in f]


def test_afc_de_idade_escreve_o_nome_da_variavel(rodada: Path) -> None:
    _gravar(rodada, "afc_spec/afc_var_papel_2_coords_modalidades.csv", _linhas(
        ";eixo1;eixo2;ctr1;ctr2;qualidade_2d", "11;-0.5;-0.4;0.6;0.4;0.9",
        "14;0.1;0.5;0.1;0.5;0.9", "16;0.8;0.1;0.3;0.1;0.9"))
    assert interpretar(rodada, "afc_spec").figuras[
        "afc_spec/afc_var_papel_2_plane.png"][0] == (
        "Na horizontal (60% da diferença), pesa mais o grupo de papel 11, à esquerda.")


# similitude ------------------------------------------------------------------------

def test_simi_diz_a_rede_o_centro_e_a_ligacao(rodada: Path) -> None:
    lida = interpretar(rodada, "simi")
    assert lida.frases == (
        "A rede liga 5 palavras e forma 2 grupos.",
        "No desenho, que guarda só as ligações mais fortes, a palavra com mais "
        'ligações é "fome", com 3, seguida de "dor" (2) e "prato" (1).',
        'A ligação mais forte é entre "fome" e "prato", juntas em 9 trechos.')
    assert lida.cautela == (
        "A divisão em grupos saiu igual em 7 de 20 tentativas. Quanto menos, mais "
        "incerto é o limite entre os grupos, e o número de grupos não é um achado.")
    assert lida.figuras == {
        "simi/simi_graph.png": (
            'O maior grupo reúne "fome", "prato" e "sal".',
            'A palavra que mais faz ponte entre partes da rede é "fome".'),
        "simi/simi_palavra_fome.png": (
            'As palavras mais ligadas a "fome" são "prato", "sal" e "dor".',)}


def test_simi_sem_ligacao_diz_que_nao_ha_grupos(rodada: Path) -> None:
    _gravar(rodada, "simi/simi_edges.csv", "forma_i;forma_j;peso;coocorrencia\n")
    _gravar(rodada, "simi/simi_centralidades.csv", _linhas(
        "forma;grau;forca;intermediacao", "fome;0;0;0", "sal;0;0;0"))
    lida = interpretar(rodada, "simi")
    assert lida.frases == (
        "Nenhuma ligação passou do corte, e a rede não forma grupos.",)
    assert lida.cautela is None
    assert "simi/simi_graph.png" not in lida.figuras


def test_simi_do_grafo_completo_nao_fala_em_ligacoes_que_sobraram(rodada: Path) -> None:
    _atualizar(rodada, "simi/simi_comparison.json", grafo="completo")
    assert interpretar(rodada, "simi").frases[1].startswith(
        'A palavra com mais ligações é "fome", com 3')


def test_simi_empate_e_janela(rodada: Path) -> None:
    _atualizar(rodada, "simi/simi_comparison.json", janela=5)
    assert interpretar(rodada, "simi").frases[2] == (
        'A ligação mais forte é entre "fome" e "prato", perto uma da outra 9 vezes.')
    _gravar(rodada, "simi/simi_edges.csv", _linhas(
        "forma_i;forma_j;peso;coocorrencia", "fome;prato;9.0;9", "dor;febre;9.0;9"))
    assert interpretar(rodada, "simi").frases[2] == (
        'As ligações mais fortes, empatadas, são "fome" com "prato" e "dor" com '
        '"febre".')


# LDA e tópicos ------------------------------------------------------------------------

def test_lda_diz_topicos_e_numero_sugerido(rodada: Path) -> None:
    lida = interpretar(rodada, "lda")
    assert lida.frases == (
        'Dos 3 tópicos, o mais presente é o 2, principal em 55% dos trechos: "fome", '
        '"prato" e "sal".',
        'O menos presente é o 3, com 5%: "dor" e "febre".',
        "Entre sorteios, a semelhança das palavras de cada tópico foi de 0,8, em que 1 "
        "é igual. Quanto menor, menos firmes são as palavras de cada tópico.")
    assert lida.figuras["lda/lda_ktuning.png"] == (
        "As quatro medidas, juntas, sugerem 10 tópicos, o maior número testado, e o "
        "melhor pode estar acima dele. Esta rodada usou 3.",
        "Sozinhas, elas apontam 10, 3, 3 e 9, ou seja, não concordam.")


def test_figuras_da_lda_dizem_a_palavra_e_o_topico_de_cada_grupo(
    rodada: Path,
) -> None:
    """RF-06 O empate entre tópicos num grupo é dito."""
    figuras = interpretar(rodada, "lda").figuras
    assert figuras["lda/lda_palavras.png"] == (
        'A palavra de maior peso é "casa" no tópico 1, "fome" no tópico 2 e "dor" no '
        "tópico 3.",)
    assert figuras["lda/lda_topicos_por_papel.png"] == (
        "O tópico de maior peso médio é o 2 no grupo mae (0,75) e o 1 e o 2 no "
        "grupo médico (0,45).",)


def test_figura_da_lda_aponta_o_topico_sem_uso(rodada: Path) -> None:
    """RF-06 Tópico em que nenhuma palavra chega a peso 1 não foi usado."""
    _gravar(rodada, "lda/lda_topics_py.csv", _linhas(
        "topico;rank;forma;peso", "1;1;casa;3", "2;1;fome;0.1", "2;2;sal;0.1"))
    assert interpretar(rodada, "lda").figuras["lda/lda_palavras.png"] == (
        'A palavra de maior peso é "casa" no tópico 1.',
        "O tópico 2 ficou quase sem uso: nenhuma palavra dele chega a peso 1.")


def test_mapa_de_topicos_deixa_fora_o_topico_sem_uso(rodada: Path) -> None:
    """RN-35 As palavras e a distância do tópico vazio não dizem nada."""
    _gravar(rodada, "lda/lda_topics_py.csv", _linhas(
        "topico;rank;forma;peso", "1;1;fome;9", "2;1;casa;8", "3;1;dor;0.3"))
    lida = interpretar(rodada, "extras", "mapa_topicos")
    assert lida.frases == (
        'O maior tópico é o 1, com 55% das palavras analisadas: "fome", "prato" e '
        '"sal". O menor é o 2, com 40%: "casa", "irmão" e "avô".',
        "O tópico 3 ficou quase sem uso: nenhuma palavra dele chega a peso 1.")
    assert lida.figuras["extras/mapa_topicos.png"][0] == (
        "A distância entre o 1 e o 2 é 0,43.")


def test_mapa_de_topicos_com_um_topico_usado_nao_compara(rodada: Path) -> None:
    """RN-35 Com um tópico usado só, não há par nem tamanho a comparar."""
    _gravar(rodada, "lda/lda_topics_py.csv", _linhas(
        "topico;rank;forma;peso", "1;1;fome;9", "2;1;casa;0.3", "3;1;dor;0.3"))
    lida = interpretar(rodada, "extras", "mapa_topicos")
    assert lida.frases == (
        "Os tópicos 2 e 3 ficaram quase sem uso: nenhuma palavra deles chega a peso "
        "1.",)
    assert not any("distância é" in f for f in lida.figuras.get(
        "extras/mapa_topicos.png", ()))


def test_figura_da_lda_nao_cita_o_nome_do_documento(rodada: Path) -> None:
    """RF-06 Quando o grupo é o documento, a figura fica com a frase do catálogo."""
    _gravar(rodada, "uce_meta.csv", _linhas("uce_id;uci_id;source", "a;d1;d1"))
    _gravar(rodada, "lda/lda_topicos_por_source.csv", _linhas(
        "grupo;n;topico;peso_medio", "d1;1;1;0.9"))
    assert "lda/lda_topicos_por_source.png" not in interpretar(rodada, "lda").figuras


def test_lda_medida_no_limite_testado(rodada: Path) -> None:
    dados = {"k_min": 2, "k_max": 10, "k_sugerido_combinado": 7,
             "k_otimo_por_metrica": {"a": 10, "b": 3, "c": 3, "d": 10}}
    _atualizar(rodada, "lda/lda_comparison.json", ktuning=dados)
    assert interpretar(rodada, "lda").figuras["lda/lda_ktuning.png"][1] == (
        "Sozinhas, elas apontam 10, 3, 3 e 10, ou seja, não concordam. O 10 é o maior "
        "número testado.")


def test_lda_empate_de_peso_sai_como_no_mapa_de_topicos(rodada: Path) -> None:
    # as três empatam no 2º lugar, e o rótulo do mapa desempata pela palavra
    _gravar(rodada, "lda/lda_topics_py.csv", _linhas(
        "topico;rank;forma;peso", "2;1;conseguir;9", "2;2;água;5", "2;3;mucosite;5",
        "2;4;doer;5", "3;1;dor;2"))
    assert interpretar(rodada, "lda").frases[0].endswith(
        '"conseguir", "doer" e "mucosite".')


def test_lda_empate_traz_as_palavras_dos_dois(rodada: Path) -> None:
    _gravar(rodada, "lda/lda_doc_topics.csv", _linhas(
        "doc_id;topico_dominante", "a;1", "b;1", "c;3", "d;3", "e;2"))
    # 2 de 5 = 40%
    assert interpretar(rodada, "lda").frases[0] == (
        "Dos 3 tópicos, os mais presentes, empatados, são os principais em 40% dos "
        'trechos cada um: o 1 ("casa") e o 3 ("dor" e "febre").')


def test_lda_topico_que_nunca_e_o_principal(rodada: Path) -> None:
    _atualizar(rodada, "lda/lda_comparison.json", k=4, level="uci",
               topic_stability_jaccard=None)
    lida = interpretar(rodada, "lda")
    assert "principal em 55% dos documentos" in lida.frases[0]
    assert lida.frases[1:] == ("O tópico 4 não é o principal em nenhum documento.",)


def test_lda_medidas_que_concordam(rodada: Path) -> None:
    _atualizar(rodada, "lda/lda_comparison.json", ktuning={
        "k_min": 2, "k_max": 10, "k_sugerido_combinado": 3,
        "k_otimo_por_metrica": {"a": 3, "b": 3, "c": 3, "d": 3}})
    assert interpretar(rodada, "lda").figuras["lda/lda_ktuning.png"] == (
        "As quatro medidas, juntas, sugerem 3 tópicos.", "Sozinhas, todas apontam 3.")


def test_mapa_de_topicos_usa_a_tabela_de_distancias(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "mapa_topicos")
    assert lida.frases == (
        'O maior tópico é o 1, com 55% das palavras analisadas: "fome", "prato" e '
        '"sal". O menor é o 3, com 5%: "dor", "febre" e "soro".',)
    assert lida.figuras["extras/mapa_topicos.png"] == (
        "A menor distância é entre o 1 e o 3 (0,15), e a maior, entre o 2 e o 3 "
        "(0,50).",
        "A distância vai de 0, tópicos iguais, a 0,69, nenhuma palavra em comum.")


@pytest.mark.parametrize(("js", "frase"), [
    ((0.281, 0.284, 0.283), "A menor distância é entre o 1 e o 2 (0,281), e a maior, "
     "entre o 1 e o 3 (0,284)."),
    ((0.3, 0.3000000001, 0.3),
     "As distâncias são quase iguais, em torno de 0,30."),
    ((0.4, 0.4, 0.4), "Todos os pares têm a mesma distância, 0,40."),
    ((0.2, 0.2, 0.6), "A menor distância é entre o 1 e o 2 e entre o 1 e o 3 (0,20 "
     "cada), e a maior, entre o 2 e o 3 (0,60).")])
def test_distancias_proximas_ou_empatadas(
    rodada: Path, js: tuple[float, float, float], frase: str,
) -> None:
    _gravar(rodada, "extras/mapa_topicos_distancias.csv", _linhas(
        "topico_a;topico_b;js", f"1;2;{js[0]}", f"1;3;{js[1]}", f"2;3;{js[2]}"))
    assert interpretar(rodada, "extras", "mapa_topicos").figuras[
        "extras/mapa_topicos.png"][0] == frase


def test_embeddings_diz_o_maior_topico_e_o_rand(rodada: Path) -> None:
    # 30 de 40 = 75%
    assert interpretar(rodada, "embeddings").frases == (
        "Os trechos foram agrupados em 2 tópicos, o número pedido, pela proximidade "
        'de sentido. O maior tem 75% deles: "fome", "prato" e "sal".',
        "Comparado às classes da CHD, o Rand ajustado foi 0,34, em que 1 é a mesma "
        "divisão e 0 é o esperado ao acaso.")
    _gravar(rodada, "embeddings/topicos_embeddings.csv", _linhas(
        "uce_id;topico;similaridade",
        *[f"{uce};{5 - classe};0.9" for uce, classe in _ler_classes(rodada)]))
    assert interpretar(rodada, "embeddings").frases[1] == (
        "A divisão é a mesma das classes da CHD (Rand ajustado 1).")
    # d4 fora das classes: a divisão só é a mesma nos classificados
    _gravar(rodada, "chd/chd_classes.csv", _linhas("uce_id;uci_id;classe_py", *[
        f"{uce};d;{0 if classe == 4 else classe}"
        for uce, classe in _ler_classes(rodada)]))
    assert interpretar(rodada, "embeddings").frases[1] == (
        "A divisão é a mesma das classes da CHD entre os trechos classificados (Rand "
        "ajustado 1).")
    # trecho que a CHD não tem: as duas tabelas são de preparações diferentes
    _gravar(rodada, "embeddings/topicos_embeddings.csv", _linhas(
        "uce_id;topico;similaridade",
        *[f"{uce};1;0.9" for uce, _ in _ler_classes(rodada)], "outro;2;0.9"))
    assert len(interpretar(rodada, "embeddings").frases) == 1


def test_figura_dos_embeddings_diz_o_par_mais_parecido(rodada: Path) -> None:
    """RF-06 Com um par só, não há o mais distante."""
    nome = "embeddings/topicos_embeddings_similaridade.png"
    assert interpretar(rodada, "embeddings").figuras[nome] == (
        "Os dois tópicos mais parecidos são o 1 e o 2 (cosseno 0,41).",)
    _gravar(rodada, "embeddings/topicos_embeddings_similaridade.csv", _linhas(
        "topico_a;topico_b;cosseno", "1;2;0.4", "1;3;0.9", "2;3;0.1"))
    assert interpretar(rodada, "embeddings").figuras[nome] == (
        "Os dois tópicos mais parecidos são o 1 e o 3 (cosseno 0,9), e os mais "
        "distantes, o 2 e o 3 (0,1).",)


def test_rand_recalculado_e_o_do_scikit_learn() -> None:
    metricas = pytest.importorskip("sklearn.metrics")
    from labiialex_pipeline.interpretacao.redes import _rand_ajustado

    sorteio = random.Random(7)
    for grupos in (1, 2, 4):
        pares = [(sorteio.randint(1, grupos), sorteio.randint(1, 3)) for _ in range(60)]
        assert _rand_ajustado(pares) == pytest.approx(
            metricas.adjusted_rand_score(*map(list, zip(*pares))))


def test_mapa_tematico_diz_so_os_quadrantes_com_tema(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "mapa_tematico")
    # as medianas são 3,5 e 3,5, e nenhum tema está sobre elas
    assert lida.frases == (
        'Centrais e desenvolvidos: "fome, prato".',
        'Centrais e pouco desenvolvidos: "casa, irmão".',
        'Desenvolvidos e pouco ligados aos outros: "sono".',
        'Pouco desenvolvidos e pouco ligados aos outros: "dor, febre".')
    assert lida.figuras["extras/mapa_tematico.png"] == (
        'O tema com mais palavras é "fome, prato", com 9.',)


def _gravar_temas(rodada: Path, *linhas: str) -> None:
    _gravar(rodada, "extras/mapa_tematico_comunidades.csv", _linhas(
        "comunidade;n_formas;centralidade;densidade;quadrante;rotulo;formas", *linhas))


def test_mapa_tematico_diz_o_tema_que_esta_na_linha(rodada: Path) -> None:
    """RN-36 O tema sobre a mediana fica sem quadrante no texto."""
    _gravar_temas(rodada, "1;9;8;2;básico;fome, prato;x",
                  "2;4;5;9;motor;dor, febre;x", "3;3;1;5;especializado;casa;x")
    lida = interpretar(rodada, "extras", "mapa_tematico")
    assert lida.frases == (
        'Centrais e pouco desenvolvidos: "fome, prato".',
        'Na linha da mediana, sem quadrante: "dor, febre" e "casa".')
    assert lida.cautela == "Com 3 temas, os quadrantes dizem pouco."


@pytest.mark.parametrize(("valores", "medida"), [
    (("0;1", "0;5", "0;9"), "centralidade"), (("1;4", "5;4", "9;4"), "densidade"),
    (("0;4", "0;4", "0;4"), "centralidade e a mesma densidade")])
def test_mapa_tematico_empatado_nao_classifica(
    rodada: Path, valores: tuple[str, ...], medida: str,
) -> None:
    """RN-36 Sem diferença num dos eixos, não há quadrante a dizer."""
    _gravar_temas(rodada, *(f"{i};{9 - i};{v};motor;tema {i};x"
                            for i, v in enumerate(valores, 1)))
    lida = interpretar(rodada, "extras", "mapa_tematico")
    assert lida.frases == (
        f"Todos os temas têm a mesma {medida}, então o mapa não os separa em "
        "quadrantes.",)
    assert not lida.cautela


def test_labbe_diz_a_distancia_media_e_os_pares(rodada: Path) -> None:
    lida = interpretar(rodada, "labbe")
    assert lida.frases == (
        "A distância média aos outros vai de 0,20 (pai) a 0,35 (médico).",
        "Na escala, 0 é o uso igual das mesmas palavras e 1 é nenhuma palavra em "
        "comum.")
    assert lida.cautela == ("Há grupo fora do tamanho que o método pede, então leia as "
                            "distâncias com cuidado.")
    assert lida.figuras == {
        "labbe/labbe_heatmap.png": (
            "A menor distância é entre mae e pai (0,10), e a maior, entre mae e médico "
            "(0,40).",),
        "labbe/labbe_clusters.png": (
            "Os grupos mae e pai são os primeiros a se juntar, porque têm a menor "
            "distância.",)}


def test_labbe_avisa_do_grupo_de_um_documento_e_nomeia_a_idade(rodada: Path) -> None:
    _gravar(rodada, "labbe/labbe_distance.csv", _linhas(
        ";11;14;16", "11;0.0;0.7949;0.7951", "14;0.7949;0.0;0.7851",
        "16;0.7951;0.7851;0.0"))
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;idade", "a;d1;11", "b;d2;14", "c;d3;16", "d;d4;14", "e;d5;16"))
    lida = interpretar(rodada, "labbe")
    # médias 0,795, 0,79 e 0,7901: a primeira é 0,80 com duas casas
    assert lida.frases[0] == ("A distância média aos outros vai de 0,79 (idade 14 e "
                              "16) a 0,80 (idade 11).")
    assert lida.cautela and lida.cautela.startswith(
        "O grupo de idade 11 tem 1 documento só: o resultado é dele, e não do grupo.")


def test_labbe_medias_iguais_em_duas_casas_empatam(rodada: Path) -> None:
    _gravar(rodada, "labbe/labbe_distance.csv", _linhas(
        ";mae;pai;médico", "mae;0.0;0.791;0.792", "pai;0.791;0.0;0.793",
        "médico;0.792;0.793;0.0"))
    assert interpretar(rodada, "labbe").frases[0] == (
        "Nenhum grupo se afasta mais do que os outros: a distância média fica em torno "
        "de 0,79.")


def test_labbe_entre_documentos_nao_cita_o_nome_deles(rodada: Path) -> None:
    _gravar(rodada, "labbe/labbe_distance.csv", _linhas(
        ";d1;d2", "d1;0.0;0.28", "d2;0.28;0.0"))
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;source", "a;d1;d1", "b;d2;d2"))
    assert interpretar(rodada, "labbe") == Interpretacao()


def test_labbe_de_dois_grupos_tem_uma_frase_so(rodada: Path) -> None:
    _gravar(rodada, "labbe/labbe_distance.csv", _linhas(
        ";mae;pai", "mae;0.0;0.28", "pai;0.28;0.0"))
    lida = interpretar(rodada, "labbe")
    assert lida.frases == (
        "A distância entre o vocabulário dos grupos mae e pai é 0,28, em que 0 é o uso "
        "igual das mesmas palavras e 1 é nenhuma palavra em comum.",)
    assert not any(lida.figuras.values())


# palavras -------------------------------------------------------------------------

def test_kwic_diz_ocorrencias_e_documentos(rodada: Path) -> None:
    lida = interpretar(rodada, "kwic", "fome_lemma")
    assert lida.frases == (
        'A busca por "fome" achou 5 ocorrências, em 3 dos 4 documentos.',
        "O documento com mais ocorrências tem 3 delas.")
    assert lida.cautela == ("Mais da metade das ocorrências vem de um documento só: o "
                            "uso pode ser próprio dele.")


def test_figura_do_kwic_diz_onde_esta_metade_das_ocorrencias(rodada: Path) -> None:
    """RF-06 Com menos de três documentos, a concentração não diz nada."""
    nome = "kwic/kwic_fome_lemma.png"
    assert interpretar(rodada, "kwic", "fome_lemma").figuras[nome] == (
        "Metade das ocorrências ou mais vem de um documento só da figura.",)
    _gravar(rodada, "kwic/kwic_fome_lemma.csv", _linhas(
        "uci_id;esquerda;palavra;direita", "d1;a;fome;b", "d2;a;fome;b"))
    assert nome not in interpretar(rodada, "kwic", "fome_lemma").figuras


def test_kwic_sem_ocorrencia_lembra_do_acento(rodada: Path) -> None:
    _gravar(rodada, "kwic/kwic_fome_lemma.csv", "uci_id;esquerda;palavra;direita\n")
    lida = interpretar(rodada, "kwic", "fome_lemma")
    assert lida.frases == ('A busca por "fome" não achou nenhuma ocorrência. Confira a '
                           "grafia e o acento.",)
    assert lida.cautela is None


def test_kwic_de_uma_ocorrencia_em_cada_documento(rodada: Path) -> None:
    _gravar(rodada, "kwic/kwic_fome_lemma.csv", _linhas(
        "uci_id;esquerda;palavra;direita", *[f"d{i};a;fome;b" for i in range(1, 5)]))
    assert interpretar(rodada, "kwic", "fome_lemma").frases == (
        'A busca por "fome" achou 4 ocorrências, em todos os 4 documentos.',
        "Nenhum documento tem mais de uma.")


def test_nuvem_do_corpus(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "wordcloud")
    assert lida.frases == ('As palavras mais usadas são "fome" (1.200 vezes), "prato" '
                           '(30) e "febre" (30).',)
    # 24 de 40 = 60%
    assert lida.figuras["extras/wordcloud.png"] == (
        '"fome" está em 60% dos trechos. Palavra presente em mais da metade dos '
        "trechos ajuda pouco a separar assuntos.",)
    _gravar(rodada, "prepared.json", {"n_uci": 4, "n_uce_total": 48})
    assert interpretar(rodada, "extras", "wordcloud").figuras[
        "extras/wordcloud.png"] == ('"fome" está em 50% dos trechos.',)


def test_ngramas(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "ngrams_n2")
    assert lida.frases == (
        'A sequência mais repetida é "fome noite", com 6 vezes, seguida de "prato '
        'frio" e "sal grosso".',
        "Das 4 sequências da lista, 3 aparecem 3 vezes ou mais.")
    assert lida.cautela == FORA_DA_FALA


def test_ngramas_de_contagem_baixa_tem_cautela(rodada: Path) -> None:
    _gravar(rodada, "extras/trigramas.csv", _linhas(
        "ngrama;frequencia", "a b c;2", "d e f;2", "g h i;1"))
    lida = interpretar(rodada, "extras", "ngrams_n3")
    # sequência rara pode ser nome de pessoa, e não é citada
    assert lida.frases == ("Nenhuma sequência aparece 3 vezes ou mais.",)
    assert lida.cautela == (
        f"Contagem tão baixa não sustenta interpretação. {FORA_DA_FALA}")
    _gravar(rodada, "extras/trigramas.csv", _linhas(
        "ngrama;frequencia", "a b c;4", "d e f;2"))
    assert interpretar(rodada, "extras", "ngrams_n3").frases[0] == (
        'A sequência mais repetida é "a b c", com 4 vezes.')


def test_ngramas_de_quatro_palavras_nao_sao_citados(rodada: Path) -> None:
    _gravar(rodada, "extras/4-gramas.csv", _linhas(
        "ngrama;frequencia", "muita fome de noite;5", "dor de cabeça forte;2"))
    assert interpretar(rodada, "extras", "ngrams_n4").frases[0] == (
        "A sequência mais repetida aparece 5 vezes.")


def test_yake_so_cita_o_que_aparece_tres_vezes_na_fala(rodada: Path) -> None:
    # "fome" 4 vezes, com maiúscula. "sal" 3, sem contar "salada". "prato frio" 2.
    _gravar(rodada, "uce_texts.csv", _linhas(
        "uce_id;texto", "a;Fome, fome e sal. Prato frio.", "b;fome sal salada fome",
        "c;o sal no prato frio"))
    lida = interpretar(rodada, "extras", "yake_n3")
    assert lida.frases == (
        "Entre as que aparecem 3 vezes ou mais, as mais bem colocadas pelo YAKE são "
        '"fome" e "sal".',)
    assert lida.cautela == PODE_TER_NOME
    _gravar(rodada, "uce_texts.csv", _linhas("uce_id;texto", "a;fome"))
    assert interpretar(rodada, "extras", "yake_n3").frases == (
        "Nenhuma expressão da lista aparece 3 vezes ou mais.",)


def test_expressoes_candidatas(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "expressoes_candidatas").frases == (
        'A candidata mais frequente é "prato frio", com 6 vezes em 5 trechos.',
        'Entre as de duas palavras, a mais presa é "sonda nasal" (PMI 8,3), com 4 '
        "vezes. Se for um termo só no seu estudo, ponha na lista de expressões e "
        "prepare de novo.")


def test_expressoes_nao_comparam_o_pmi_de_duas_com_o_de_tres(rodada: Path) -> None:
    # o PMI de três é maior por construção, e a de 2 vezes não é citada
    _gravar(rodada, "extras/expressoes_candidatas.csv", _linhas(
        "expressao;n;frequencia;n_uce;pmi;g2", "prato frio;2;6;5;2.0;9",
        "sonda nasal velha;3;5;4;11.6;7", "maria silva;2;2;2;9.1;7"))
    lida = interpretar(rodada, "extras", "expressoes_candidatas")
    assert lida.frases[1].startswith(
        'Entre as de duas palavras, a mais presa é "prato frio" (PMI 2), com 6 vezes.')
    assert lida.cautela == PODE_TER_NOME
    _gravar(rodada, "extras/expressoes_candidatas.csv", _linhas(
        "expressao;n;frequencia;n_uce;pmi;g2", "maria silva;2;2;2;9.1;7"))
    assert interpretar(rodada, "extras", "expressoes_candidatas").frases == (
        "Nenhuma candidata aparece 3 vezes ou mais.",)


def test_arvore_le_o_csv_e_so_o_primeiro_ramo(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "wordtree_fome_both").frases == (
        'Depois de "fome" vem mais "noite" (3 vezes).',
        'Antes de "fome" vem mais "muita" (4 vezes).')


def test_arvore_le_o_txt_quando_so_ele_existe(rodada: Path) -> None:
    _gravar(rodada, "extras/wordtree_dor_right.txt", _linhas(
        "[dor] (9)", "  forte (4)", "    demais (8)", "  leve (4)", "  sempre (1)"))
    assert interpretar(rodada, "extras", "wordtree_dor_right").frases == (
        'Depois de "dor" vêm mais, empatadas, "forte" e "leve" (4 das 9 vezes '
        "cada uma).",)
    _gravar(rodada, "extras/wordtree_dor_left.txt", _linhas(
        "[dor] (2)", "  muita (1)", "  pouca (1)"))
    assert interpretar(rodada, "extras", "wordtree_dor_left").frases == (
        'Nenhuma palavra se repete antes de "dor".',)


def test_associacoes_dos_dois_sinais(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "associacoes_fome").frases == (
        'As palavras mais associadas a "fome" são "prato" e "sal".',
        '"prato" está em 9 dos 24 trechos com "fome".',
        # "dor" tem p de 0,05
        'Aparece com "fome" menos do que o esperado, entre outras, "febre".')


def test_associacoes_abaixo_do_corte_nao_sao_citadas(rodada: Path) -> None:
    _gravar(rodada, "extras/associacoes_fome.csv", _linhas(
        "foco;colocado;g2;sinal;conjunto;n_foco;n_colocado;n_uce;esperado;p_valor",
        "fome;prato;0.02;+;9;24;10;40;6;0.88"))
    assert interpretar(rodada, "extras", "associacoes_fome").frases == (
        'Nenhuma palavra acompanha "fome" acima do corte de 0,01.',)


def test_rede_de_sequencias(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "ngram_net_n2_frequencia")
    assert lida.frases == ('A sequência mais forte pela frequência é "fome noite", com '
                           "6 vezes.",)
    assert lida.figuras["extras/ngram_net_n2_frequencia.png"] == (
        'A palavra que entra em mais sequências da rede é "fome", com 2.',)
    assert lida.cautela == FORA_DA_FALA


def test_rede_pelo_pmi_nao_cita_a_sequencia_rara(rodada: Path) -> None:
    _gravar(rodada, "extras/ngram_net_n2_pmi.csv", _linhas(
        "ngrama;frequencia;indice;valor", "maria silva;2;pmi;9.0",
        "fome noite;6;pmi;4.0"))
    assert interpretar(rodada, "extras", "ngram_net_n2_pmi").frases == (
        "Entre as que aparecem 3 vezes ou mais, a sequência mais forte pelo PMI é "
        '"fome noite", com 6 vezes.',)


def test_rede_de_sequencias_sem_palavra_central(rodada: Path) -> None:
    pares = ("a b", "b c", "c d", "d a")
    _gravar(rodada, "extras/ngram_net_n2_frequencia.csv", _linhas(
        "ngrama;frequencia;indice;valor", *[f"{p};2;frequencia;2.0" for p in pares]))
    assert interpretar(rodada, "extras", "ngram_net_n2_frequencia").figuras[
        "extras/ngram_net_n2_frequencia.png"] == (
        "Nenhuma palavra concentra a rede: 4 delas entram em 2 sequências cada uma.",)


def test_ppmi_pelo_valor_e_nao_pela_ordem(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "ppmi_pares").frases == (
        'O par que mais se atrai é "dor" e "febre", juntos em 1 trecho.',)


def test_conceitos(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "conceitos").frases == (
        'O conceito mais presente é "comer", com 81 ocorrências em 24 trechos.',
        'O menos presente é "sentir", com 7 em 6 trechos.',
        'Não apareceu no corpus: "rezar".',
        'O par que mais aparece junto é "comer" e "sentir", em 12 janelas.')
    _gravar(rodada, "extras/conceitos_arestas.csv", "conceito_a;conceito_b;janelas\n")
    assert interpretar(rodada, "extras", "conceitos").frases[-1] == (
        "Nenhum par de conceitos apareceu junto na mesma janela.")


def test_keyness_de_classe(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "keyness_classe_2")
    # 87.378,6 por milhão = 87 por mil; 500 por milhão = 0,5 por mil
    assert lida.frases == (
        'As palavras mais típicas da classe 2 são "febre" e "dor".',
        'A cada mil palavras analisadas, "febre" aparece 87 vezes na classe e 0,5 no '
        "resto.",
        'No resto, as mais típicas são "fome" e "sal".')
    assert lida.cautela == ("A classe já foi montada pelo vocabulário, então valor "
                            "alto era esperado.")


def test_keyness_de_grupo_nao_tem_a_cautela_da_classe(rodada: Path) -> None:
    _gravar(rodada, "extras/keyness_papel_mae.csv", _linhas(
        "forma;estatistica;p_valor;por_milhao_alvo;por_milhao_referencia;lado",
        "fome;9.0;0.0027;4500.0;0.0;alvo", "sal;3.5;0.061;900.0;0.0;alvo"))
    _gravar(rodada, "extras/manifesto_extras_keyness_papel_mae.json",
            {"parametros": {"variavel": "papel", "valor": "mae"}})
    lida = interpretar(rodada, "extras", "keyness_papel_mae")
    assert lida.frases == (
        'A palavra mais típica do grupo mae é "fome".',
        'A cada mil palavras analisadas, "fome" aparece 4,5 vezes no grupo e nenhuma '
        "no resto.")
    assert lida.cautela is None


def test_keyness_sem_palavra_acima_do_corte(rodada: Path) -> None:
    _gravar(rodada, "extras/keyness_idade_15.csv", _linhas(
        "forma;estatistica;p_valor;por_milhao_alvo;por_milhao_referencia;lado",
        "dieta;3.5;0.061;9.0;0.0;alvo", "peso;3.5;0.061;9.0;0.0;alvo"))
    _gravar(rodada, "extras/manifesto_extras_keyness_idade_15.json",
            {"parametros": {"variavel": "idade", "valor": "15"}})
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;idade", "a;d1;15", "b;d1;15", "c;d2;11", "d;d3;11"))
    lida = interpretar(rodada, "extras", "keyness_idade_15")
    assert lida.frases == (
        "Nenhuma palavra do grupo de idade 15 passa do corte de 0,01.",)
    assert lida.cautela == (
        "O grupo de idade 15 tem 1 documento só: o resultado é dele, e não do grupo.")


# frases das figuras de palavras --------------------------------------------------------

@pytest.mark.parametrize(("variante", "figura", "frases"), [
    ("wordtree_fome_both", "wordtree_fome_both", (
        'Depois de "fome" vêm 2 palavras diferentes, e 1 delas se repete.',
        'Antes de "fome" vem uma palavra só.')),
    ("ngrams_n2", "bigramas", (
        "Pelo menos metade das 4 sequências da tabela aparece 3 vezes ou menos.",)),
    ("yake_n3", "yake_keyphrases", (
        "Das 4 expressões da lista, 3 têm uma palavra só.",)),
    # "dor" tem p de 0,05
    ("associacoes_fome", "associacoes_fome", (
        '"fome" atrai 2 palavras e afasta 1, com o corte de 0,01.',)),
    ("ppmi_pares", "ppmi_pares", (
        "Nenhuma palavra da tabela entra em mais de um par.",)),
    ("conceitos", "conceitos_frequencia", (
        'Das 88 ocorrências somadas, "comer" tem 81, ou 92%.',)),
    ("conceitos", "conceitos_rede", (
        "Cada conceito da rede aparece junto de 1 outro.",)),
    ("keyness_classe_2", "keyness_classe_2", (
        "Há 2 palavras típicas da classe 2 e 2 do resto, com o corte de 0,01.",)),
])
def test_figura_de_palavras_tem_a_sua_frase(
    rodada: Path, variante: str, figura: str, frases: tuple[str, ...],
) -> None:
    """RF-06 A frase embaixo da figura diz outra coisa que a do bloco."""
    lida = interpretar(rodada, "extras", variante)
    assert lida.figuras[f"extras/{figura}.png"] == frases
    assert not set(frases) & set(lida.frases)


def test_figura_da_arvore_de_um_lado_le_o_txt(rodada: Path) -> None:
    _gravar(rodada, "extras/wordtree_dor_left.txt", _linhas(
        "[dor] (9)", "  forte (4)", "    demais (8)", "  leve (4)", "  sempre (1)"))
    _gravar(rodada, "extras/wordtree_sal_right.txt", _linhas(
        "[sal] (2)", "  muito (1)", "  pouco (1)"))
    assert interpretar(rodada, "extras", "wordtree_dor_left").figuras == {
        "extras/wordtree_dor_left.png": (
            'Antes de "dor" vêm 3 palavras diferentes, e 2 delas se repetem.',)}
    assert interpretar(rodada, "extras", "wordtree_sal_right").figuras == {
        "extras/wordtree_sal_right.png": (
            'Depois de "sal" vêm 2 palavras diferentes, e nenhuma se repete.',)}


@pytest.mark.parametrize(("linhas", "frase"), [
    (("a b;4",), "A tabela tem uma sequência só."),
    (("a b;4", "b c;4"), "As 2 sequências da tabela aparecem 4 vezes cada uma."),
])
def test_figura_das_sequencias_com_empate(
    rodada: Path, linhas: tuple[str, ...], frase: str,
) -> None:
    _gravar(rodada, "extras/bigramas.csv", _linhas("ngrama;frequencia", *linhas))
    assert interpretar(rodada, "extras", "ngrams_n2").figuras == {
        "extras/bigramas.png": (frase,)}


@pytest.mark.parametrize(("expressoes", "frase"), [
    (("a", "b"), "Todas as expressões da lista têm uma palavra só."),
    (("a b", "b c"), "Todas as expressões da lista têm mais de uma palavra."),
    (("a", "b c"), "Das 2 expressões da lista, 1 tem uma palavra só."),
])
def test_figura_do_yake_conta_as_de_uma_palavra(
    rodada: Path, expressoes: tuple[str, ...], frase: str,
) -> None:
    _gravar(rodada, "extras/yake_keyphrases.csv", _linhas(
        "expressao;score_yake", *[f"{e};0.1" for e in expressoes]))
    assert interpretar(rodada, "extras", "yake_n3").figuras == {
        "extras/yake_keyphrases.png": (frase,)}


@pytest.mark.parametrize(("pares", "frase"), [
    (("a;b", "a;c", "d;e"), 'A palavra em mais pares da tabela é "a", com 2.'),
    (("a;b", "b;c", "d;e", "e;f"),
     'As palavras em mais pares da tabela, empatadas, são "b" e "e", com 2 cada '
     "uma."),
    (("a;b", "b;c", "c;d", "d;a"),
     "Nenhuma palavra concentra os pares da tabela: 4 delas entram em 2 cada uma."),
])
def test_figura_do_ppmi_diz_a_palavra_mais_ligada(
    rodada: Path, pares: tuple[str, ...], frase: str,
) -> None:
    _gravar(rodada, "extras/ppmi_pares.csv", _linhas(
        "forma_a;forma_b;coocorrencia;ppmi;pmi", *[f"{p};2;1.5;1.5" for p in pares]))
    assert interpretar(rodada, "extras", "ppmi_pares").figuras == {
        "extras/ppmi_pares.png": (frase,)}


@pytest.mark.parametrize(("pares", "frase"), [
    (("a;b", "a;c"), 'O conceito junto de mais outros é "a", com 2.'),
    (("a;b", "b;c", "c;d"),
     'Os conceitos juntos de mais outros, empatados, são "b" e "c", com 2 cada um.'),
    (("a;b", "b;c", "c;a"), "Cada conceito da rede aparece junto de 2 outros."),
    (("a;b", "b;c", "c;d", "d;a", "a;e", "b;e", "c;e", "d;e", "f;a", "f;b", "f;c",
      "f;d", "g;a"), 'O conceito junto de mais outros é "a", com 5.'),
])
def test_figura_da_rede_de_conceitos_diz_o_mais_ligado(
    rodada: Path, pares: tuple[str, ...], frase: str,
) -> None:
    _gravar(rodada, "extras/conceitos_arestas.csv", _linhas(
        "conceito_a;conceito_b;janelas", *[f"{p};3" for p in pares]))
    assert interpretar(rodada, "extras", "conceitos").figuras[
        "extras/conceitos_rede.png"] == (frase,)


def test_figura_dos_conceitos_empatados(rodada: Path) -> None:
    _gravar(rodada, "extras/conceitos_frequencia.csv", _linhas(
        "conceito;n_termos;ocorrencias;n_uce", "comer;2;5;4", "sentir;2;5;3"))
    assert interpretar(rodada, "extras", "conceitos").figuras[
        "extras/conceitos_frequencia.png"] == (
        "As ocorrências dos conceitos somam 10.",)


# o que sai das classes ----------------------------------------------------------------

def test_mapa_de_calor(rodada: Path) -> None:
    lida = interpretar(rodada, "extras", "heatmap")
    # amplitudes: sal 0,07, dor 0,05, febre 0,03 e avô 0
    assert lida.frases == (
        'As palavras do mapa que mais mudam de uma classe para outra são "fome", '
        '"prato" e "casa".',
        'As que menos mudam são "avô", "febre" e "dor".')
    assert lida.figuras["extras/heatmap_forms_classes.png"] == (
        '"fome" está em 90% dos trechos da classe 1 e em 5% dos da classe 2.',)


def test_mapa_de_calor_sem_a_tabela_nao_diz_nada(rodada: Path) -> None:
    (rodada / "extras/heatmap_forms_classes.csv").unlink()
    assert not _frases(interpretar(rodada, "extras", "heatmap"))


def test_nuvem_por_classe(rodada: Path) -> None:
    assert interpretar(rodada, "extras", "nuvem_classes").figuras == {
        "extras/nuvem_classe_1.png": (
            'As palavras mais acima do esperado na classe 1 são "fome" e "prato".',),
        "extras/nuvem_classe_2.png": (
            "As palavras mais acima do esperado na classe 2, empatadas, são "
            '"febre" e "dor".',)}


def test_nuvem_por_classe_pela_frequencia_nao_diz_mais_proprias(rodada: Path) -> None:
    _gravar(rodada, "extras/manifesto_extras_nuvem_classes.json",
            {"parametros": {"tamanho": "frequencia"}})
    assert interpretar(rodada, "extras", "nuvem_classes", {1: "Comer"}).figuras[
        "extras/nuvem_classe_1.png"] == (
        "Das palavras acima do esperado na classe 1, Comer, as mais frequentes são "
        '"fome" e "prato".',)


def test_resumo_conta_em_quantas_frases_a_palavra_esta(rodada: Path) -> None:
    # classe 1: prato em 3 frases, sal em 2, fome e sopa em 1
    assert interpretar(rodada, "extras", "resumo").frases == (
        'As frases da classe 1 juntam "prato", "sal" e "fome". As da classe 2 juntam '
        '"dor".',)


def test_corpus_colorido(rodada: Path) -> None:
    # d1: 7 de 15; d2: 4 de 11; d3: 4 de 7; d4: 4 de 7
    assert interpretar(rodada, "extras", "corpus_colorido").frases == (
        "Em 2 dos 4 documentos, uma classe sozinha tem mais da metade dos trechos.",
        "A classe mais espalhada é a classe 1, em todos os 4 documentos, e a menos "
        "espalhada, a classe 4, em 1.")


# documentos -------------------------------------------------------------------

def test_janela_diz_presenca_e_lugar_do_pico(rodada: Path) -> None:
    lida = interpretar(rodada, "janela")
    # janela 1: de 1 a 50
    assert lida.frases == (
        '"comida" aparece nas janelas de 3 dos 4 documentos. A janela mais densa tem 7 '
        "ocorrências em 50 palavras analisadas.",)
    assert lida.figuras["janela/janela_termos.png"] == (
        'Em 1 documento, a janela com mais "comida" fica no começo do texto. Ficaram '
        "de fora 2 documentos, por empate ou por ter menos de 3 janelas.",)


def test_janela_no_modo_global(rodada: Path) -> None:
    _atualizar(rodada, "janela/janela_termos.json", modo="global")
    _gravar(rodada, "janela/janela_termos.csv", _linhas(
        "uci_id;janela;inicio;fim;termo;contagem", "d1;1;1;50;comida;0",
        "d1|d2;2;11;60;comida;6", "d2;3;21;70;comida;2"))
    lida = interpretar(rodada, "janela")
    assert lida.frases == (
        '"comida" aparece em 2 das 3 janelas. A janela mais densa tem 6 ocorrências em '
        "50 palavras analisadas.",)
    assert lida.figuras["janela/janela_termos.png"] == (
        '"comida" chega ao máximo na 2ª das 3 janelas.',)
    assert lida.cautela is None  # nenhuma janela passa de um documento para outro
    _atualizar(rodada, "janela/janela_termos.json", n_janelas_que_atravessam=866)
    assert interpretar(rodada, "janela").cautela == (
        "866 janelas juntam o fim de um documento com o começo de outro, e o lugar do "
        "máximo depende da ordem dos arquivos.")


@pytest.mark.parametrize(("contagens", "terco"), [
    ((5, 0, 0), "começo"), ((0, 5, 0), "meio"), ((0, 0, 5), "fim"),
    # 7 janelas: posições 0, 1/6, 2/6, ..., 1; 2/6 já é o meio
    ((0, 5, 5, 0, 0, 0, 0), None), ((0, 0, 5, 0, 5, 0, 0), "meio"),
    ((5, 0), None)])
def test_terco_do_pico(contagens: tuple[int, ...], terco: str | None) -> None:
    from labiialex_pipeline.interpretacao.documentos import _terco_do_pico

    assert _terco_do_pico(list(enumerate(contagens, start=1))) == terco


def test_emocoes(rodada: Path) -> None:
    lida = interpretar(rodada, "emotions")
    assert lida.frases == (
        # 75 e 55 de 500: as outras 20 só têm o polo
        "15% das palavras do corpus estão no léxico, e 11% têm alguma emoção marcada.",
        "As emoções com mais palavras contadas são confiança, medo e tristeza, e a com "
        "menos, antecipação.")
    assert lida.figuras == {
        "emotions/emotions_overall.png": (
            "Em média, cada documento tem 12,5 palavras ligadas a confiança e 1,3 "
            "ligadas a antecipação.",),
        "emotions/emotions_by_quem__.png": (
            "Descontado o tamanho dos textos, a maior diferença é em medo: 3 a cada "
            "cem palavras no grupo mae e 0,5 no grupo pai.",)}
    assert lida.cautela == LEXICO_DESIGUAL


def test_emocoes_com_diferenca_minima_quase_nao_diferem(rodada: Path) -> None:
    # nojo: 21 e 20 em cada mil palavras, ou 2,1 e 2 a cada cem
    emocoes = "raiva;antecipação;nojo;medo;alegria;tristeza;surpresa;confiança"
    _gravar(rodada, "emotions/emotions_per_doc.csv", _linhas(
        f"doc_id;{emocoes};n_tokens;n_casados;quem é",
        "d1;0;0;21;0;0;0;0;0;1000;21;mae", "d2;0;0;20;0;0;0;0;0;1000;20;pai"))
    figuras = interpretar(rodada, "emotions").figuras
    assert figuras["emotions/emotions_by_quem__.png"] == (
        "Descontado o tamanho dos textos, os grupos quase não diferem em nenhuma "
        "emoção.",)


def test_emocoes_sem_a_auditoria_diz_so_o_lexico(rodada: Path) -> None:
    (rodada / "emotions/emotions_auditoria_tokens.csv").unlink()
    assert interpretar(rodada, "emotions").frases[0] == (
        "15% das palavras do corpus estão no léxico, com emoção ou só com polo "
        "positivo ou negativo.")


def test_emocoes_avisam_do_grupo_de_um_documento(rodada: Path) -> None:
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;quem é", "a;d1;mae", "b;d2;mae", "c;d3;pai"))
    assert interpretar(rodada, "emotions").cautela == (
        f"{LEXICO_DESIGUAL} O grupo pai tem 1 documento só: o resultado é dele, e não "
        "do grupo.")


def test_sentimento(rodada: Path) -> None:
    lida = interpretar(rodada, "sentiment")
    assert lida.frases == (
        "Saldo é a conta das palavras positivas menos as negativas do léxico. De 10 "
        "trechos, 6 têm saldo positivo, 2 neutro e 2 negativo.",
        "Em 1 trecho, nenhuma palavra do léxico apareceu, e por isso conta como "
        "neutro.")
    assert lida.figuras == {
        "sentiment/sentiment_uce_geral.png": ("Predomina o saldo positivo, com 60%.",),
        "sentiment/sentiment_uce_por_papel.png": (
            "O saldo positivo vai de 50% no grupo pai (2 trechos) a 63% no grupo mae "
            "(8 trechos).",
            "O saldo negativo vai de 13% no grupo mae (8 trechos) a 50% no grupo pai "
            "(2 trechos).")}
    assert lida.cautela is None


def test_sentimento_diz_o_tamanho_dos_grupos_empatados(rodada: Path) -> None:
    _gravar(rodada, "sentiment/sentiment_uce_por_papel.csv", _linhas(
        "variavel;valor;rotulo;n;proporcao", "papel;A;positivo;1;1.0",
        "papel;A;negativo;0;0.0", "papel;B;positivo;1;1.0", "papel;B;negativo;0;0.0",
        "papel;C;positivo;10;0.25", "papel;C;negativo;30;0.75"))
    _gravar(rodada, "uce_meta.csv", _linhas(
        "uce_id;uci_id;papel", "a;d1;A", "b;d2;B", "c;d3;C", "d;d4;C"))
    lida = interpretar(rodada, "sentiment")
    assert lida.figuras["sentiment/sentiment_uce_por_papel.png"][0] == (
        "O saldo positivo vai de 25% no grupo C (40 trechos) a 100% nos grupos A e B "
        "(1 trecho cada).")
    assert lida.cautela == ("Têm 1 documento só 2 dos 3 grupos de papel: o resultado é "
                            "do documento, e não do grupo.")


def test_sentimento_quase_na_metade_e_quase_igual(rodada: Path) -> None:
    _gravar(rodada, "sentiment/sentiment_uce.csv", _linhas(
        "doc_id;score;n_pos;n_neg;rotulo", *["a;1;1;0;positivo"] * 198,
        *["b;-1;0;1;negativo"] * 201))
    _gravar(rodada, "sentiment/sentiment_uce_por_papel.csv", _linhas(
        "variavel;valor;rotulo;n;proporcao", "papel;mae;positivo;1;0.2",
        "papel;mae;negativo;4;0.487", "papel;pai;positivo;1;0.5",
        "papel;pai;negativo;1;0.494"))
    figuras = interpretar(rodada, "sentiment").figuras
    assert figuras["sentiment/sentiment_uce_geral.png"] == (
        "O saldo negativo passa pouco da metade: 201 de 399 trechos.",)
    assert figuras["sentiment/sentiment_uce_por_papel.png"][1] == (
        "O saldo negativo fica em torno de 49% em todos os grupos.")


def test_sentimento_de_um_documento_so(rodada: Path) -> None:
    _gravar(rodada, "sentiment/sentiment_uce.csv", _linhas(
        "doc_id;score;n_pos;n_neg;rotulo", "a;1;1;0;positivo"))
    assert interpretar(rodada, "sentiment").frases == (
        "No único trecho há mais palavras positivas do que negativas do léxico (saldo "
        "positivo).",)


def test_sentimento_na_metade_exata_nao_predomina(rodada: Path) -> None:
    _gravar(rodada, "sentiment/sentiment_uce.csv", _linhas(
        "doc_id;score;n_pos;n_neg;rotulo", "a;1;1;0;positivo", "b;-1;0;1;negativo"))
    lida = interpretar(rodada, "sentiment")
    assert lida.frases == (
        "Saldo é a conta das palavras positivas menos as negativas do léxico. De 2 "
        "trechos, 1 tem saldo positivo e 1 negativo, e nenhum, neutro.",)
    assert lida.figuras["sentiment/sentiment_uce_geral.png"] == (
        "Nenhum saldo passa da metade: positivo 50%, neutro 0% e negativo 50%.",)


def test_sentimento_todos_com_o_mesmo_saldo(rodada: Path) -> None:
    _gravar(rodada, "sentiment/sentiment_uce.csv", _linhas(
        "doc_id;score;n_pos;n_neg;rotulo", *["a;-1;0;1;negativo"] * 3))
    _gravar(rodada, "sentiment/sentiment_uce_por_papel.csv", _linhas(
        "variavel;valor;rotulo;n;proporcao", "papel;mae;positivo;0;0.0",
        "papel;mae;negativo;2;1.0", "papel;pai;positivo;0;0.0",
        "papel;pai;negativo;1;1.0"))
    lida = interpretar(rodada, "sentiment")
    assert lida.frases == (
        "Em todos os 3 trechos há mais palavras negativas do que positivas do léxico "
        "(saldo negativo).",)
    # a figura geral só repetiria a frase
    assert "sentiment/sentiment_uce_geral.png" not in lida.figuras
    assert lida.figuras["sentiment/sentiment_uce_por_papel.png"] == (
        "O saldo positivo fica em 0% em todos os grupos.",
        "O saldo negativo fica em 100% em todos os grupos.")


def test_saturacao_sem_palavra_nova_depois_do_primeiro_grupo(rodada: Path) -> None:
    _gravar(rodada, "saturation/saturation_chronological.csv", _linhas(
        "k;new_ratio", "1;", "2;0.0", "3;0.0"))
    assert interpretar(rodada, "saturation").figuras[
        "saturation/saturation_curve.png"] == (
        "Entre as palavras que estão em 3 trechos ou mais, nenhuma nova entrou depois "
        "do 1º grupo.",)


@pytest.mark.parametrize(("manifesto", "quais"), [
    ({"parametros": {"min_freq": 2}}, "da análise que estão em 2 trechos ou mais"),
    ({"parametros": {"min_freq": 1}}, "da análise"), ({}, "que entram nesta conta")])
def test_saturacao_diz_as_palavras_da_curva_pelo_corte(
    rodada: Path, manifesto: dict[str, Any], quais: str,
) -> None:
    # a preparação cortou em 3 vezes: com 2 na saturação, faltam palavras de 2 trechos
    _gravar(rodada, "saturation/manifesto_saturation.json", manifesto)
    _gravar(rodada, "saturation/saturation_chronological.csv", _linhas(
        "k;new_ratio", "1;", "2;0.0", "3;0.0"))
    lida = interpretar(rodada, "saturation")
    assert lida.figuras["saturation/saturation_curve.png"] == (
        f"Entre as palavras {quais}, nenhuma nova entrou depois do 1º grupo.",)
    if not manifesto:
        assert lida.cautela == "As palavras raras não entram nesta conta."


def test_saturacao_atingida_no_ultimo_grupo(rodada: Path) -> None:
    lida = interpretar(rodada, "saturation")
    assert lida.frases == (
        "O vocabulário da análise se estabilizou depois de 2 grupos, as classes depois "
        "de 4 e as palavras típicas depois de 3.",
        "Os três critérios valem juntos a partir de 4 dos 4 grupos. Isso ocorreu no "
        "último grupo, sem passo seguinte que confirme.",
        "A saturação medida aqui é a do vocabulário da análise, e não a dos temas.")
    assert lida.cautela == ("As palavras raras não entram nesta conta: 4 palavras "
                            "ficaram abaixo do corte.")
    assert lida.figuras["saturation/saturation_curve.png"] == (
        "O 2º grupo trouxe 38% do vocabulário da análise reunido até ali, e o 4º, "
        "4%.",)


def test_saturacao_nao_atingida_com_a_tematica_declarada(rodada: Path) -> None:
    _atualizar(rodada, "saturation/saturation_summary.json",
               saturacao_por_criterio={"vocabulario": None, "chd_estabilidade": 3,
                                       "formas_caracteristicas": None,
                                       "combinada": None},
               saturacao_tematica_declarada=3)
    _gravar(rodada, "saturation/saturation_chronological.csv", _linhas(
        "k;new_ratio", "1;", "2;0.3", "3;0.2", "4;0.12"))
    assert interpretar(rodada, "saturation").frases == (
        "As classes se estabilizaram depois de 3 grupos. Com 4 grupos, o vocabulário "
        "da análise e as palavras típicas não se estabilizaram.",
        "O último grupo ainda trouxe 12% do vocabulário da análise, e o critério é "
        "menos de 5%. Mais grupos ainda podem trazer palavras novas.",
        "A saturação medida aqui é a do vocabulário da análise, e não a dos temas, que "
        "você declarou em 3 grupos.")


def test_saturacao_so_culpa_o_vocabulario_quando_e_ele_que_falha(rodada: Path) -> None:
    _atualizar(rodada, "saturation/saturation_summary.json",
               saturacao_por_criterio={"vocabulario": 2, "chd_estabilidade": None,
                                       "formas_caracteristicas": None,
                                       "combinada": None})
    assert not any("palavras novas" in f for f in
                   interpretar(rodada, "saturation").frases)


# teste de número de classes ---------------------------------------------------

def _linha_do_teste(k: int, estabilidade: float | None, menor: int | None,
                    **campos: Any) -> dict[str, Any]:
    return {"k": k, "n_classes": k, "estabilidade": estabilidade,
            "menor_classe": menor, "desatualizado": False} | campos


def test_teste_de_classes_compara_sem_escolher() -> None:
    lida = interpretar_teste_de_classes([
        _linha_do_teste(3, 0.7, 20), _linha_do_teste(4, 0.9436, 12),
        _linha_do_teste(5, 0.99, 2, desatualizado=True), _linha_do_teste(6, None, 9)])
    assert lida.frases == (
        "A maior estabilidade foi com 4 classes (0,94, em que 1 é a mais firme).",
        "Com 4, a menor classe tem 12 trechos.")


def test_teste_de_classes_diz_o_empate() -> None:
    lida = interpretar_teste_de_classes([
        _linha_do_teste(3, 0.8, 20), _linha_do_teste(4, 0.8, 1)])
    assert lida.frases == (
        "A maior estabilidade (0,8, em que 1 é a mais firme) empatou entre 3 e 4 "
        "classes.",
        "A menor classe tem 20 trechos com 3 e 1 trecho com 4.")


def test_teste_de_classes_iguais_na_precisao_mostrada_empatam() -> None:
    lida = interpretar_teste_de_classes([
        _linha_do_teste(3, 0.8301, 20), _linha_do_teste(4, 0.8299, 9)])
    assert lida.frases[0] == ("A maior estabilidade (0,83, em que 1 é a mais firme) "
                              "empatou entre 3 e 4 classes.")


def test_teste_de_classes_diz_quando_saiu_menos_do_que_o_pedido() -> None:
    lida = interpretar_teste_de_classes([
        _linha_do_teste(4, 0.7, 20), _linha_do_teste(5, 0.9, 12, n_classes=4)])
    assert lida.frases == (
        "A maior estabilidade (0,9, em que 1 é a mais firme) foi com o pedido de 5 "
        "classes, que deu 4.",
        "Com 5 pedidas, a menor classe tem 12 trechos.")
    assert interpretar_teste_de_classes([
        _linha_do_teste(4, 0.83, 20), _linha_do_teste(5, 0.83, 20, n_classes=4),
        _linha_do_teste(6, 0.7, 9, n_classes=5)]).frases == (
        "A maior estabilidade (0,83, em que 1 é a mais firme) empatou entre os pedidos "
        "de 4 e de 5 classes, e o de 5 deu 4.",
        "A menor classe tem 20 trechos com 4 e 20 trechos com 5.",
        "O corpus não chegou ao número pedido em todos os testes: com 6 pedidas, "
        "saíram 5.")
    assert interpretar_teste_de_classes(
        [_linha_do_teste(5, 0.9, 12, n_classes=4)]).frases[0] == (
        "Com o pedido de 5 classes, que deu 4, a estabilidade foi 0,9, em que 1 é a "
        "mais firme.")


@pytest.mark.parametrize("linhas", [[], [{}], [None], [{"k": "x"}], None])
def test_teste_de_classes_sem_dado_nao_diz_nada(linhas: Any) -> None:
    assert interpretar_teste_de_classes(linhas) == Interpretacao()


# números e listas -------------------------------------------------------------

@pytest.mark.parametrize(("valor", "texto"), [
    (0, "0%"), (0.04, "menos de 1%"), (0.99, "menos de 1%"), (1, "1%"),
    (4.25, "4,3%"), (5.0, "5%"), (9.94, "9,9%"), (9.96, "10%"), (12.5, "13%"),
    (99.2, "mais de 99%"), (100, "100%")])
def test_escrever_porcento(valor: float, texto: str) -> None:
    assert nucleo.escrever_porcento(valor) == texto


@pytest.mark.parametrize(("valor", "casas", "texto"), [
    (0.5, 2, "0,5"), (1234.5, 1, "1.234,5"), (0.9994, 2, "0,999"), (1.0, 2, "1"),
    (0.0, 2, "0"), (0.003, 2, "0,003"), (-0.12, 2, "-0,12"), (12.0, 1, "12")])
def test_escrever_decimal(valor: float, casas: int, texto: str) -> None:
    assert nucleo.escrever_decimal(valor, casas) == texto


@pytest.mark.parametrize("valor", [-1, 100.5, 250])
def test_percentual_impossivel_e_recusado(valor: float) -> None:
    with pytest.raises(nucleo.SemDado):
        nucleo.escrever_porcento(valor)


@pytest.mark.parametrize(("valores", "textos"), [
    ((0.7,), ["0,70"]), ((0.8, 0.784), ["0,80", "0,78"]),
    # 0,281 e 0,284 dariam 0,28 nos dois
    ((0.281, 0.284), ["0,281", "0,284"]), ((0.5, 0.5), ["0,50", "0,50"]),
    ((0.999,), ["0,999"]), ((0.0, 1.0), ["0,00", "1,00"]),
    # iguais até a sexta casa: ficam as duas
    ((0.3, 0.30000001), ["0,30", "0,30"])])
def test_escrever_distancias(valores: tuple[float, ...], textos: list[str]) -> None:
    assert nucleo.escrever_distancias(*valores) == textos


def test_contagem_impossivel_e_recusada() -> None:
    for errada in (lambda: nucleo.ler_inteiro("-1"), lambda: nucleo.contar(-1, "x"),
                   lambda: nucleo.dizer_alcance(4, 0),
                   lambda: nucleo.dizer_alcance(5, 4)):
        with pytest.raises(nucleo.SemDado):
            errada()


def test_grupo_so_com_numero_leva_o_nome_da_variavel() -> None:
    assert nucleo.citar_grupos(["11"], "idade") == "o grupo de idade 11"
    assert nucleo.citar_grupos(["8", "11"], "faixa_etaria") == (
        "os grupos de faixa etaria 8 e 11")
    assert nucleo.citar_grupos(["mae", "2"], "papel") == "os grupos mae e 2"


def test_nome_de_classe_que_e_marca_de_ausente_e_ignorado() -> None:
    assert nucleo.limpar_nomes({1: "nan", 2: " Fé. ", 3: None}) == {"2": "Fé"}


def test_citar_troca_sublinhado_e_recusa_trecho_longo() -> None:
    assert nucleo.citar("bem_estar") == '"bem estar"'
    with pytest.raises(nucleo.SemDado):
        nucleo.citar("ela não quis comer")
    with pytest.raises(nucleo.SemDado):
        nucleo.citar("nan")


def test_dizer_primeiros_so_cita_os_empatados_no_primeiro_lugar() -> None:
    pares = [("a", 5.0), ("b", 9.0), ("c", 9.0), ("d", 9.0), ("e", 9.0)]
    assert nucleo.dizer_primeiros("A", "As", pares) == (
        'As, empatadas, são "b", "c", "d" e mais 1.')


# robustez ---------------------------------------------------------------------

def _todos_os_pedidos() -> list[tuple[str, str | None]]:
    return list(ETAPA_DO_COMANDO.values())


def test_pasta_vazia_nao_diz_nada_e_nao_falha(tmp_path: Path) -> None:
    for etapa, variante in _todos_os_pedidos():
        assert not _frases(interpretar(tmp_path, etapa, variante))
    assert interpretar(tmp_path / "nao_existe", "chd") == Interpretacao()
    assert interpretar(tmp_path, "etapa_desconhecida") == Interpretacao()
    assert interpretar(tmp_path, "extras") == Interpretacao()


@pytest.mark.parametrize("conteudo", [
    "", "\n", "{", "[]", "null", "{}", "a;b\n", "a;b\n1\n1;2;3\n", "\x00\x01"])
def test_arquivo_estragado_nao_levanta_nem_escreve_vazio(
    rodada: Path, conteudo: str,
) -> None:
    for arquivo in [p for p in rodada.rglob("*") if p.is_file()]:
        original = arquivo.read_bytes()
        arquivo.write_text(conteudo, encoding="utf-8")
        for etapa, variante in _todos_os_pedidos():
            for frase in _frases(interpretar(rodada, etapa, variante)):
                assert not SEM_VALOR.search(frase), (arquivo.name, frase)
        arquivo.write_bytes(original)


@pytest.mark.parametrize("conteudo", [
    "uci_id;esquerda;palavra;direita\nd1;a;fome;b\nd1;a;fo",   # cortado no fim
    "uci_id;esquerda;palavra;direita\nd1;a;fome;b\nd1;a\n",   # linha curta
    "uci_id;esquerda;palavra;direita\nd1;a;fome;b;c\n",       # linha comprida
    "lixo\n", "documento;palavra\n"])
def test_kwic_cortado_ou_de_outro_cabecalho_nao_vira_contagem(
    rodada: Path, conteudo: str,
) -> None:
    _gravar(rodada, "kwic/kwic_fome_lemma.csv", conteudo)
    assert interpretar(rodada, "kwic", "fome_lemma") == Interpretacao()


@pytest.mark.parametrize(("arquivo", "etapa", "variante"), [
    ("simi/simi_edges.csv", "simi", None),
    ("extras/expressoes_candidatas.csv", "extras", "expressoes_candidatas"),
    ("extras/ppmi_pares.csv", "extras", "ppmi_pares"),
    ("extras/conceitos_arestas.csv", "extras", "conceitos"),
    ("afc_spec/specificities_turno.csv", "afc_spec", None),
    ("extras/ngram_net_n2_frequencia.csv", "extras", "ngram_net_n2_frequencia"),
    ("extras/keyness_classe_2.csv", "extras", "keyness_classe_2")])
def test_cabecalho_estranho_nao_vira_nenhum(
    rodada: Path, arquivo: str, etapa: str, variante: str | None,
) -> None:
    _gravar(rodada, arquivo, "lixo\n")
    assert not [f for f in _frases(interpretar(rodada, etapa, variante))
                if f.startswith(("Nenhum", "Nenhuma"))]


def test_valor_ausente_em_qualquer_coluna_nao_chega_a_frase(rodada: Path) -> None:
    for arquivo in list(rodada.rglob("*.csv")):
        original = arquivo.read_text(encoding="utf-8")
        cabecalho, *corpo = original.splitlines()
        for coluna in range(len(cabecalho.split(";"))):
            for marca in ("nan", "None", ""):
                linhas = [linha.split(";") for linha in corpo]
                for linha in linhas:
                    if coluna < len(linha):
                        linha[coluna] = marca
                arquivo.write_text(_linhas(cabecalho, *map(";".join, linhas)),
                                   encoding="utf-8")
                for etapa, variante in _todos_os_pedidos():
                    for frase in _frases(interpretar(rodada, etapa, variante)):
                        assert not SEM_VALOR.search(frase), (arquivo.name, frase)
                        assert '""' not in frase and "  " not in frase
        arquivo.write_text(original, encoding="utf-8")


def test_a_mesma_pasta_da_sempre_o_mesmo_texto(rodada: Path) -> None:
    for etapa, variante in _todos_os_pedidos():
        assert (interpretar(rodada, etapa, variante)
                == interpretar(str(rodada), etapa, variante))


# cobertura e forma ------------------------------------------------------------

def _comandos() -> list[dict[str, Any]]:
    catalogo = RAIZ / "aqs_interface" / "catalogo.json"
    return json.loads(catalogo.read_text(encoding="utf-8"))["comandos"]


def test_toda_analise_e_toda_figura_do_catalogo_tem_interpretacao(rodada: Path) -> None:
    _gravar(rodada, "extras/trigramas.csv", _linhas(
        "ngrama;frequencia", "fome noite fria;3", "prato frio cedo;2"))
    faltam = []
    for comando in _comandos():
        nome = comando["id"]
        if nome in SEM_INTERPRETACAO:
            continue
        if nome == "testar_classes":
            lida = interpretar_teste_de_classes([_linha_do_teste(3, 0.7, 20)])
        else:
            lida = interpretar(rodada, *ETAPA_DO_COMANDO[nome])
        figuras = dict(lida.figuras)
        if nome == "ngrams":   # a figura dos trios é de outra variante
            figuras |= interpretar(rodada, "extras", "ngrams_n3").figuras
        if nome == "wordcloud":   # e a nuvem nas cores das classes também
            figuras |= interpretar(rodada, "extras", "wordcloud_classes").figuras
        if not _frases(lida):
            faltam.append(nome)
        faltam += [saida["arquivo"] for saida in comando["saidas"]
                   if saida["tipo"] == "figura"
                   and not any(fnmatch(f, saida["arquivo"]) and textos
                               for f, textos in figuras.items())]
    assert faltam == []


def test_toda_etapa_do_manifesto_tem_interprete_ou_motivo() -> None:
    from labiialex_pipeline.interpretacao import INTERPRETES

    com_variante = {"extras"}
    assert (set(PASTA_DA_ETAPA)
            == set(INTERPRETES) | com_variante | {"explorador"})
    assert all(SEM_INTERPRETACAO.values())


def _conferir_regras(lida: Interpretacao, trechos: set[tuple[str, ...]]) -> None:
    """Confere os limites de tamanho e as regras 1, 2, 3, 5 e 8 do texto."""
    assert len(lida.frases) <= 4
    assert all(1 <= len(textos) <= 2 for textos in lida.figuras.values())
    for texto in _frases(lida):
        assert not re.search("[\u2014\u2013;*<>\n]", texto), texto
        assert not SEM_VALOR.search(texto), texto
        assert not any(p in texto.casefold() for p in PROIBIDAS), texto
        assert texto.endswith("."), texto
        assert not re.search(r"\d\.\d(?!\d\d)", texto), texto
        for frase in re.split(r"(?<=[.:]) ", texto):
            assert len(frase.split()) <= MAX_PALAVRAS_DA_FRASE, frase
        palavras = re.findall(r"[^\W\d_]+", texto.casefold())
        for i in range(len(palavras) - 3):
            assert tuple(palavras[i:i + 4]) not in trechos, texto


def test_as_frases_da_rodada_de_teste_seguem_as_regras(rodada: Path) -> None:
    for etapa, variante in _todos_os_pedidos():
        _conferir_regras(interpretar(rodada, etapa, variante), set())


def test_as_frases_do_corpus_synth_seguem_as_regras(
    preparada: Path, rodar: Callable[..., int],
) -> None:
    import run_afc_spec
    import run_extras
    import run_kwic
    import run_labbe
    import run_lda
    import run_saturation
    import run_simi

    pasta = str(preparada)
    assert rodar(run_afc_spec, "--prepared", pasta) == 0
    assert rodar(run_simi, "--prepared", pasta, "--palavra", "comida") == 0
    assert rodar(run_lda, "--prepared", pasta, "--k", "3", "--stability") == 0
    assert rodar(run_labbe, "--prepared", pasta) == 0
    assert rodar(run_kwic, "--prepared", pasta, "--query", "comida") == 0
    assert rodar(run_saturation, "--prepared", pasta, "--runs", "1") == 0
    for argumentos in (["wordcloud"], ["ngrams"], ["expressoes"], ["heatmap"],
                       ["wordtree", "--query", "comida", "--direction", "both"],
                       ["associacoes", "--query", "comida"], ["ppmi"], ["ngram_net"],
                       ["nuvem_classes"], ["resumo"], ["mapa_topicos"],
                       ["mapa_tematico"], ["keyness", "--classe", "1"]):
        assert rodar(run_extras, "--prepared", pasta, "--what", *argumentos) == 0
    textos = (preparada / "uce_texts.csv").read_text(encoding="utf-8").casefold()
    trechos: set[tuple[str, ...]] = set()
    for linha in textos.splitlines()[1:]:
        palavras = re.findall(r"[^\W\d_]+", linha)
        trechos |= {tuple(palavras[i:i + 4]) for i in range(len(palavras) - 3)}

    from labiialex_pipeline.situacao_etapas import situar_etapas

    lidas = {(s.etapa, s.variante): interpretar(pasta, s.etapa, s.variante)
             for s in situar_etapas(pasta)}
    lidas[(ETAPA_PREPARACAO, None)] = interpretar(pasta, ETAPA_PREPARACAO)
    assert trechos and len(lidas) >= 20
    assert not [chave for chave, lida in lidas.items() if not _frases(lida)]
    for lida in lidas.values():
        _conferir_regras(lida, trechos)


def test_o_pacote_so_usa_a_biblioteca_padrao() -> None:
    for arquivo in PASTA_DO_PACOTE.glob("*.py"):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Import):
                modulos = [nome.name for nome in no.names]
            elif isinstance(no, ast.ImportFrom) and no.level == 0:
                modulos = [no.module or ""]
            else:
                continue
            assert {m.split(".")[0] for m in modulos} <= sys.stdlib_module_names


def test_o_aviso_e_o_combinado() -> None:
    assert AVISO_DA_INTERPRETACAO == (
        "Texto automático, feito por regras a partir dos números desta rodada. Confira "
        "nas falas antes de usar.")


# as quatro graves da segunda revisão --------------------------------------------

def test_associacoes_abaixo_do_esperado_nao_e_a_que_menos_aparece(rodada: Path) -> None:
    # "dose" fica mais abaixo do esperado e está em mais trechos do que "casa"
    _gravar(rodada, "extras/associacoes_medo.csv", _linhas(
        "foco;colocado;g2;sinal;conjunto;n_foco;n_colocado;n_uce;esperado;p_valor",
        "medo;cair;90.0;-;52;700;900;3000;210;0.001",
        "medo;dose;80.0;-;59;700;982;3000;229;0.001",
        "medo;casa;12.0;-;3;700;60;3000;14;0.001"))
    assert interpretar(rodada, "extras", "associacoes_medo").frases[-1] == (
        'Aparecem com "medo" menos do que o esperado, entre outras, "cair" e "dose".')


def test_saturacao_conta_as_raras_que_ela_mesma_corta(rodada: Path) -> None:
    # preparação sem corte, e 80 palavras em 1 ou 2 trechos cortadas na saturação
    _atualizar(rodada, "auditoria_preparo.json", abaixo_do_min_freq={
        "min_freq": 1, "formas": 0, "ocorrencias": 0})
    _gravar(rodada, "forms.csv", _linhas(
        "forme;frequencia;n_uce", "fome;30;24", "sal;3;3",
        *[f"rara{i};4;{1 + i % 2}" for i in range(80)]))
    _gravar(rodada, "saturation/manifesto_saturation.json",
            {"parametros": {"min_freq": 3}})
    _gravar(rodada, "saturation/saturation_chronological.csv", _linhas(
        "k;new_ratio", "1;", "2;0.0", "3;0.0"))
    lida = interpretar(rodada, "saturation")
    assert lida.cautela == ("As palavras raras não entram nesta conta: 80 palavras "
                            "ficaram abaixo do corte.")
    assert lida.figuras["saturation/saturation_curve.png"] == (
        "Entre as palavras que estão em 3 trechos ou mais, nenhuma nova entrou depois "
        "do 1º grupo.",)


def test_chd_da_selecao_diz_a_base_e_as_repeticoes_com_outro_numero(
    rodada: Path,
) -> None:
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 11, 2: 11, 3: 9, 4: 8, 5: 8, 6: 8, 7: 7}, n_uce=71,
        selecao={"modo": "iramuteq", "n_uce_total": 71, "classificadas": 62},
        stability={"n_runs": 8, "within_class_coassoc": 0.9171,
                   "between_class_coassoc": 0.0163, "stability": 0.9008,
                   "n_classes_by_run": [6, 7, 6, 6, 7, 7, 7, 7]}))
    assert interpretar(rodada, "chd").frases[2:] == (
        "Em 8 repetições, os trechos da mesma classe caíram juntos em 92% das vezes em "
        "que os dois foram classificados, e os de classes diferentes, em 1,6%.",
        "Em 3 das 8 repetições, o algoritmo não ficou com 7 classes.")


def test_chd_com_trecho_e_documento_vazios_conta_os_do_corpus(rodada: Path) -> None:
    # 74 trechos e 13 documentos: 3 trechos, um documento inteiro, sem palavra
    _gravar(rodada, "prepared.json", {"n_uci": 13, "n_uce_total": 74})
    _gravar(rodada, "chd/comparison.json", _comparacao(
        {1: 24, 2: 23, 3: 13, 4: 11}, n_uce=71,
        selecao={"modo": "k", "n_classes_pedido": 4, "n_uce_total": 74,
                 "classificadas": 71}))
    # classes 1 e 4 em d1 a d4, 2 em d5 a d8 e 3 em d9 a d12: sobra d13
    _gravar(rodada, "chd/chd_classes.csv", _chd({
        (c, f"d{4 * (c - 1) % 12 + i}"): 5 for c in range(1, 5) for i in range(1, 5)}))
    _gravar(rodada, "uce_meta.csv", _linhas("uce_id;uci_id", *[
        f"{i}_{j};d{i}" for i in range(1, 14) for j in range(11 if i == 5 else 10)]))
    lida = interpretar(rodada, "chd")
    assert lida.frases[0] == (
        "Dos 74 trechos, 71 foram divididos em 4 classes, o número pedido.")
    assert "a classe 1 (34% dos trechos classificados)" in lida.frases[1]
    assert lida.frases[3] == "Cada classe aparece em 4 dos 13 documentos."
    colorido = interpretar(rodada, "extras", "corpus_colorido").frases
    # d5 tem 5 dos 11 trechos na classe 2, e os de d5 a d12 têm 5 de 10: não é mais
    # da metade, embora sejam todos os que têm palavra da análise
    assert colorido == (
        "Nenhum documento tem mais da metade dos trechos numa classe só.",
        "Cada classe aparece em 4 dos 13 documentos.")


def test_nuvem_nas_cores_das_classes(rodada: Path) -> None:
    """RN-53 Diz de que classe são as mais usadas, com o empate na menor classe."""
    _gravar(rodada, "forms.csv", _linhas(
        "forme;frequencia;n_uce", "fome;9;4", "sal;8;4", "dor;7;4", "avô;2;2"))
    _gravar(rodada, "chd/characteristic_terms.csv", _linhas(
        "classe;forma;qui2;sinal", "1;fome;9;+", "2;fome;4;+", "2;dor;5;+",
        "1;dor;5;+", "2;sal;8;+", "1;avô;8;-"))
    figuras = interpretar(rodada, "extras", "wordcloud_classes", {1: "Comer"}).figuras
    assert figuras["extras/wordcloud_classes.png"] == (
        "Das 4 palavras mais usadas, 2 são mais típicas da classe 1, Comer, 1 é mais "
        "típica da classe 2 e 1 não é típica de nenhuma classe.",)
