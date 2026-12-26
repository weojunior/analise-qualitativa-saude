#!/usr/bin/env python3
"""Parte 9: análises complementares (nuvem, n-gramas, árvore de palavras, heatmap, YAKE).

Uso:
    python run_extras.py --prepared OUT_DIR --what wordcloud [--cores classes]
    python run_extras.py --prepared OUT_DIR --what ngrams --n 2
    python run_extras.py --prepared OUT_DIR --what wordtree --query criança \
        --direction both --depth 2 --min-ramo 2   (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what heatmap        (requer Parte 2)
    python run_extras.py --prepared OUT_DIR --what yake --n 3
    python run_extras.py --prepared OUT_DIR --what ngram_net --n 2 --indice g2 \
        --top 30 --min-freq 2                   (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what corpus_colorido
                                                (requer a Parte 2, fora do run_all)
    python run_extras.py --prepared OUT_DIR --what associacoes \
        --query termo1,termo2 --top 30 --min-freq 2      (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what expressoes \
        --top 30 --min-freq 2                   (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what resumo --frases 3
                                                (requer a Parte 2, fora do run_all)
    python run_extras.py --prepared OUT_DIR --what conceitos \
        --conceitos conceitos.csv --janela 10   (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what keyness --classe 2 \
        --medida lr --correcao padrao --min-freq 3 --top 20
                                                (requer a Parte 2, fora do run_all)
    python run_extras.py --prepared OUT_DIR --what keyness \
        --variavel tema --valor familia         (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what ppmi \
        --alpha 0.75 --min-cooc 2 --top 200     (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what mapa_topicos --frases 3
                                                (requer a Parte 5a, fora do run_all)
    python run_extras.py --prepared OUT_DIR --what mapa_tematico --top 120 \
        --min-cooc 2 --max-arestas 400 --resolucao 0.5   (fora do run_all)
    python run_extras.py --prepared OUT_DIR --what nuvem_classes --top 100 \
        --tamanho qui2                          (requer a Parte 2, fora do run_all)
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import math
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Collection, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    segment_uces,
)
from labiialex_pipeline.corpus import Uci, import_prepared  # noqa: E402
from labiialex_pipeline import (  # noqa: E402
    associacoes,
    conceitos,
    corpus_colorido,
    expressoes,
    extras,
    figuras,
    figuras_palavras,
    keyness,
    lda_mapa,
    manifesto,
    mapa_tematico,
    ngramas_rede,
    nuvem_classes,
    ppmi,
    resumo,
)
from labiialex_pipeline.corpus import text_tokens  # noqa: E402
from labiialex_pipeline.corpus_colorido import UceDoCorpus  # noqa: E402
from labiialex_pipeline.interpretacao.base import (  # noqa: E402
    achar_topicos_sem_uso,
    juntar,
    situar_na_mediana,
    tirar_acentos,
)
from labiialex_pipeline.kwic import (  # noqa: E402
    DEFAULT_KWIC_MODE,
    aviso_sem_ocorrencia,
    query_file_stem,
    validar_consulta,
)
from labiialex_pipeline.layout import force_atlas2, juntar_pedacos  # noqa: E402
from labiialex_pipeline.matrix import build_count_matrix  # noqa: E402
from labiialex_pipeline.argtypes import finite_float, positive_int  # noqa: E402
from labiialex_pipeline.nome_de_arquivo import cortar_nome  # noqa: E402
from labiialex_pipeline.pasta_preparada import (  # noqa: E402
    exigir_chd_atual,
    ler_pasta_preparada,
)
from labiialex_pipeline.reinert import CharacteristicTerm  # noqa: E402
from labiialex_pipeline.preprocess import (  # noqa: E402
    Preprocessor,
    load_preprocessor,
)
from labiialex_pipeline.rotulos_plano import Caixa  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_pasta  # noqa: E402
from labiialex_pipeline.similitude_exportacao import texto_gexf  # noqa: E402
from labiialex_pipeline.similitude_palavra import nome_seguro  # noqa: E402
from labiialex_pipeline.situacao_etapas import (  # noqa: E402
    DIFERENCA_INTERROMPIDA,
    explicar_diferenca,
)
from labiialex_pipeline.tokenize import tokenize  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ChdError,
    ConfigError,
    CorpusImportError,
    MatrixError,
    NgramaError,
    PipelineError,
)

#: Subcomandos que carregam o dicionário. Os outros leem só a matriz da preparação.
LEEM_O_DICIONARIO = (
    "ngrams", "wordtree", "yake", "ngram_net", "associacoes", "expressoes",
    "resumo", "conceitos", "keyness",
)
#: Figura e tabela do heatmap, apagadas antes de cada rodada dele.
ARQUIVOS_DO_HEATMAP = ("heatmap_forms_classes.png", "heatmap_forms_classes.csv")
#: Casas decimais da proporção de trechos na tabela do heatmap.
CASAS_DO_HEATMAP = 6
#: Figura do heatmap, em polegadas: altura da linha e do resto e largura de cada
#: classe e do resto. Mais formas que o máximo não cabem na página.
ALTURA_DA_FORMA = 0.19
MARGEM_DO_HEATMAP = 0.9
LARGURA_DA_CLASSE = 0.62
LARGURA_DAS_FORMAS = 2.2
MAX_FORMAS_DO_HEATMAP = 80
#: Menor altura da linha, em pontos, para o número caber na célula.
LINHA_COM_NUMERO = 9.0
#: Largura da coluna, em corpos de letra, para o nome da classe caber.
COLUNA_POR_LETRA = 4.8
#: E a que basta para só o número dela e o de trechos.
COLUNA_POR_NUMERO = 3.4
#: Semente da nuvem: fixa a posição das palavras, e a imagem se repete.
WORDCLOUD_RANDOM_STATE = 0
#: Largura e altura, em pixels, da nuvem do corpus e da de cada classe. A imagem
#: sai ``ESCALA_DA_NUVEM`` vezes maior, com as palavras no mesmo lugar, e ocupa a
#: largura da página a 600 dpi.
LARGURA_DA_NUVEM = 1080
ALTURA_DA_NUVEM = 660
ESCALA_DA_NUVEM = 4
#: Menor letra da nuvem, em pixels antes da escala: 6,2 pontos no papel.
MENOR_LETRA_DA_NUVEM = 13
#: Formas da nuvem do corpus, no máximo (o padrão do ``wordcloud``).
MAX_FORMAS_DA_NUVEM = 200
#: Maior letra, em pixels antes da escala.
MAIOR_LETRA_DA_NUVEM = 130
#: Espaço entre as palavras, em pixels antes da escala. O segundo só vale quando
#: alguma palavra não cabe com o primeiro.
MARGENS_DA_NUVEM = (18, 10)
#: Contorno da letra clara demais para o papel, em pixels depois da escala: meio
#: ponto no papel.
CONTORNO_DA_LETRA_CLARA = 4
#: Altura, em polegadas, da nota embaixo da nuvem.
ALTURA_DA_NOTA_DA_NUVEM = 0.24
#: Cores da nuvem do corpus: uma só, ou a da classe típica de cada palavra.
UMA_COR = "uma"
CORES_DAS_CLASSES = "classes"
CORES_DA_NUVEM = (UMA_COR, CORES_DAS_CLASSES)
VARIANTE_DA_NUVEM_COLORIDA = "wordcloud_classes"
NOTA_DAS_CORES = "Cor: classe de maior qui-quadrado."
SEM_CLASSE_TIPICA = "sem classe típica"
#: Itens por linha da legenda da nuvem.
LEGENDA_POR_LINHA = 6
COR_SEM_CLASSE = figuras.NEUTRO
#: Altura, em polegadas, da faixa com o nome das classes.
ALTURA_DA_LEGENDA_DA_NUVEM = 0.28
#: Saídas da nuvem por classe, na pasta ``extras``.
MEDIDAS_DA_NUVEM = {
    nuvem_classes.TAMANHO_PELO_QUI2: "qui-quadrado da palavra na classe",
    nuvem_classes.TAMANHO_PELA_FREQUENCIA: "frequência da palavra na classe"}
ARQUIVO_DA_NUVEM_POR_CLASSE = "nuvem_classes.csv"
FIGURA_DA_NUVEM_DA_CLASSE = "nuvem_classe_{classe}.png"
#: Nome da figura de uma classe, para achar as de uma rodada anterior.
PADRAO_DA_FIGURA_DA_NUVEM = re.compile(r"nuvem_classe_([1-9][0-9]*)\.png")
#: Cabeçalho do CSV das arestas da árvore de palavras dos dois lados.
COLUNAS_DA_ARVORE_DOS_DOIS_LADOS = ("lado", "profundidade", "pai", "filho",
                                    "contagem")
#: Opções que só a rede de n-gramas usa. Ficam fora do manifesto dos outros
#: subcomandos, para o manifesto do run_all seguir igual ao de antes do B3-5.
OPCOES_DA_REDE_NGRAMAS = ("indice", "min_freq")
#: Opções que só as associações por G2 usam, fora do manifesto dos outros.
OPCOES_DAS_ASSOCIACOES = ("min_freq",)
#: Opções que só os candidatos a expressão usam, fora do manifesto dos outros.
OPCOES_DAS_EXPRESSOES = ("min_freq",)
#: Opções que só o resumo extrativo usa, fora do manifesto dos outros.
OPCOES_DO_RESUMO = ("frases",)
#: Opções que só a análise de conceitos usa, fora do manifesto dos outros. O
#: ``conceitos`` é caminho: no manifesto do próprio subcomando ele sai dos
#: parâmetros e entra na configuração, por nome e SHA-256.
OPCOES_DOS_CONCEITOS = ("janela", "conceitos")
#: Opções que só o keyness usa, fora do manifesto dos outros.
OPCOES_DO_KEYNESS = ("classe", "variavel", "valor", "medida", "correcao",
                     "min_freq")
#: Opções que só o PPMI usa, fora do manifesto dos outros.
OPCOES_DO_PPMI = ("alpha", "min_cooc")
#: Opções que só o mapa entre tópicos usa (as frases de cada tópico).
OPCOES_DO_MAPA = ("frases",)
#: Opções que só o mapa temático usa. O ``min_cooc`` é o mesmo do PPMI.
OPCOES_DO_MAPA_TEMATICO = ("min_cooc", "max_arestas", "resolucao")
#: Opções que só a nuvem por classe usa.
OPCOES_DA_NUVEM_POR_CLASSE = ("tamanho",)
#: Opções que só a árvore de palavras usa.
OPCOES_DA_ARVORE = ("min_ramo",)
#: Opções próprias de cada subcomando. As que aparecem aqui ficam fora do
#: manifesto dos subcomandos que não as listam.
OPCOES_PROPRIAS: dict[str, tuple[str, ...]] = {
    "ngram_net": OPCOES_DA_REDE_NGRAMAS,
    "wordtree": OPCOES_DA_ARVORE,
    "associacoes": OPCOES_DAS_ASSOCIACOES,
    "expressoes": OPCOES_DAS_EXPRESSOES,
    "resumo": OPCOES_DO_RESUMO,
    "conceitos": OPCOES_DOS_CONCEITOS,
    "keyness": OPCOES_DO_KEYNESS,
    "ppmi": OPCOES_DO_PPMI,
    "mapa_topicos": OPCOES_DO_MAPA,
    "mapa_tematico": OPCOES_DO_MAPA_TEMATICO,
    "nuvem_classes": OPCOES_DA_NUVEM_POR_CLASSE,
    "wordcloud": ("cores",),
}
#: Padrão do ``--top`` em todos os subcomandos menos o keyness, o PPMI, o
#: mapa temático e a nuvem por classe.
TOP_PADRAO = 30
#: Índice padrão da rede de n-gramas: a contagem, que vale para n = 2 e 3.
INDICE_PADRAO_DA_REDE = "frequencia"
#: Cabeçalho do CSV da rede de n-gramas.
COLUNAS_DA_REDE_NGRAMAS = ("ngrama", "frequencia", "indice", "valor")
#: Casas decimais do valor do índice no CSV da rede de n-gramas.
CASAS_DA_REDE_NGRAMAS = 6
#: Semente da posição inicial do ForceAtlas2 na figura da rede de n-gramas.
SEMENTE_DA_REDE_NGRAMAS = 42
#: Nome de cada índice na nota da figura da rede de n-gramas.
NOMES_DOS_INDICES = {"frequencia": "frequência", "pmi": "PMI", "g2": "G²"}
#: O que a medida quer dizer, na nota da figura.
SENTIDOS_DOS_INDICES = {
    "frequencia": "",
    "pmi": " PMI: quanto a sequência aparece a mais do que o acaso daria. Um a mais "
           "é o dobro de vezes.",
    "g2": " G²: quanto a frequência do par se afasta da que o acaso daria."}
NOMES_DOS_NGRAMAS = {2: "bigramas", 3: "trigramas"}
#: Arquivo do corpus colorido por classe, na pasta ``extras``.
ARQUIVO_DO_CORPUS_COLORIDO = "corpus_colorido.html"
#: Colunas do ``uce_meta.csv`` que não são variáveis da UCI.
COLUNAS_FIXAS_DO_META = ("uce_id", "uci_id", "n_tokens", "n_active")
#: Coluna da classe do pipeline no ``chd_classes.csv``.
COLUNA_DA_CLASSE = "classe_py"
#: Prefixo do CSV das associações de cada foco, na pasta ``extras``.
PREFIXO_DAS_ASSOCIACOES = "associacoes"
#: Colocados de cada foco mostrados no console.
COLOCADOS_NO_CONSOLE = 10
#: Nome dos arquivos dos candidatos a expressão (CSV, TXT e manifesto).
NOME_DAS_EXPRESSOES = "expressoes_candidatas"
#: CSV do resumo extrativo por classe, na pasta ``extras``.
ARQUIVO_DO_RESUMO = "resumo_classes.csv"
#: Arquivos da CHD e da preparação que o resumo lê.
ARQUIVO_DAS_CLASSES = "chd_classes.csv"
ARQUIVO_DOS_TERMOS = "characteristic_terms.csv"
ARQUIVO_DOS_TEXTOS = "uce_texts.csv"
#: Colunas do ``chd/characteristic_terms.csv`` que o resumo lê.
COLUNAS_DOS_TERMOS = ("classe", "forma", "qui2", "sinal", "n_classe", "n_total")
#: Saídas da análise de conceitos, na pasta ``extras``.
ARQUIVO_DA_FREQUENCIA_DOS_CONCEITOS = "conceitos_frequencia.csv"
ARQUIVO_DAS_ARESTAS_DOS_CONCEITOS = "conceitos_arestas.csv"
ARQUIVO_DO_GRAFO_DOS_CONCEITOS = "conceitos.gexf"
FIGURA_DA_FREQUENCIA_DOS_CONCEITOS = "conceitos_frequencia.png"
FIGURA_DA_REDE_DOS_CONCEITOS = "conceitos_rede.png"
#: Arquivo da preparação com as formas da matriz e a coluna delas.
ARQUIVO_DAS_FORMAS = "forms.csv"
#: N-gramas mais frequentes que o CSV do ``ngrams`` traz.
LIMITE_DE_NGRAMAS = 200
#: Expressões de menor score que o CSV do YAKE traz.
LIMITE_DO_YAKE = 30
ARQUIVO_DO_YAKE = "yake_keyphrases.csv"
#: Nome exato do manifesto do YAKE, com o ``--n`` da rodada.
MANIFESTO_DO_YAKE = re.compile(r"manifesto_extras_yake_n(\d+)\.json")
COLUNA_DA_FORMA = "forme"
#: Matriz UCE x forma e metadados das UCEs, da preparação.
ARQUIVO_DA_MATRIZ = "dtm.csv"
ARQUIVO_DO_META = "uce_meta.csv"
#: Prefixo do CSV e do manifesto do keyness, na pasta ``extras``.
PREFIXO_DO_KEYNESS = "keyness"
#: Nome do CSV e do manifesto do PPMI, na pasta ``extras``.
NOME_DO_PPMI = "ppmi_pares"
#: Pares do PPMI mostrados no console.
PARES_DO_PPMI_NO_CONSOLE = 10
#: Pasta e arquivos da LDA que o mapa entre tópicos lê (gravados pelo run_lda).
PASTA_DA_LDA = "lda"
ARQUIVO_DO_PHI = "lda_phi.csv"
ARQUIVO_DO_THETA = "lda_theta.csv"
ARQUIVO_DAS_CONTAGENS_DA_LDA = "_counts.csv"
ARQUIVO_DA_COMPARACAO_DA_LDA = "lda_comparison.json"
ARQUIVO_DAS_PALAVRAS_DA_LDA = "lda_topics_py.csv"
COLUNAS_DO_PHI = ("topico", "forma", "peso")
COLUNAS_DO_THETA = ("doc_id", "topico", "peso")
#: Níveis da LDA. Só o da UCE tem frases representativas.
NIVEIS_DA_LDA = ("uci", "uce")
NIVEL_DAS_FRASES = "uce"
#: Saídas do mapa entre tópicos, na pasta ``extras``.
ARQUIVO_DO_MAPA = "mapa_topicos.csv"
ARQUIVO_DAS_DISTANCIAS_DO_MAPA = "mapa_topicos_distancias.csv"
FIGURA_DO_MAPA = "mapa_topicos.png"
ARQUIVO_DAS_FRASES_DO_MAPA = "mapa_topicos_frases.csv"
#: Altura da figura dos dois mapas, em polegadas, e raio do círculo, em pontos:
#: o maior e o menor, que ainda se vê.
ALTURA_DO_MAPA = 5.6
RAIOS_DO_MAPA = (3.0, 24.0)
#: Acima deste número de círculos, o maior raio diminui.
CIRCULOS_FOLGADOS = 6
#: Espaço entre o maior círculo e a borda do gráfico, em pontos.
FOLGA_DO_MAPA = 20.0
#: Arquivos do mapa temático, na pasta ``extras``.
ARQUIVO_DAS_COMUNIDADES_DO_TEMATICO = "mapa_tematico_comunidades.csv"
ARQUIVO_DOS_NOS_DO_TEMATICO = "mapa_tematico_nos.csv"
ARQUIVO_DAS_ARESTAS_DO_TEMATICO = "mapa_tematico_arestas.csv"
FIGURA_DO_TEMATICO = "mapa_tematico.png"
#: Eixos do mapa temático e a conta de cada um, para a nota.
EIXO_DA_CENTRALIDADE = "centralidade (ligação com os outros temas)"
EIXO_DA_DENSIDADE = "densidade (coesão do tema)"
SENTIDO_DA_CENTRALIDADE = (
    "Centralidade: 10 vezes a soma da equivalência das ligações com palavras de "
    "outros temas.")
SENTIDO_DA_DENSIDADE = (
    "Densidade: 100 vezes a soma da equivalência das ligações dentro do tema, "
    "dividida pelo número de palavras.")
#: Nome de cada quadrante do mapa temático, no canto.
CANTOS_DO_TEMATICO = (
    (mapa_tematico.MOTOR, 0.98, 0.98, "right", "top"),
    (mapa_tematico.BASICO, 0.98, 0.02, "right", "bottom"),
    (mapa_tematico.ESPECIALIZADO, 0.02, 0.98, "left", "top"),
    (mapa_tematico.PERIFERICO, 0.02, 0.02, "left", "bottom"),
)


def _avisar(avisos: list[str], texto: str) -> None:
    """Mostra um aviso no console e o guarda para o manifesto da etapa.

    Args:
        avisos: avisos desta chamada, que vão para o manifesto.
        texto: o aviso, sem o marcador ``>>>`` e sem texto do corpus.
    """
    avisos.append(texto)
    for linha in manifesto.formatar_avisos([texto]):
        print(linha)


def _avisar_sem_figura(avisos: list[str], motivo: str | None) -> bool:
    """Mostra por que a figura não saiu, se ela não saiu.

    Args:
        avisos: avisos desta chamada, que vão para o manifesto.
        motivo: o que a função da figura devolveu, None quando ela desenhou.

    Returns:
        Se há figura.
    """
    if motivo:
        _avisar(avisos, motivo)
    return motivo is None


def _load(prepared: Path):
    info = json.loads((prepared / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)
    # o mesmo estado do lema da preparação, para n-gramas e YAKE (RN-11)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    return info, processor, ucis


def _segment(ucis, processor, info):
    out = []
    for uci in ucis:
        out.extend(segment_uces(uci, processor, uce_size=info.get("uce_size_target", 40)))
    return out


def _montar_nuvem(
    pesos: dict[str, float], tinta: str | dict[str, str],
    max_words: int = MAX_FORMAS_DA_NUVEM,
) -> Any:
    """Põe as palavras no lugar, deitadas, com a letra das figuras.

    Args:
        pesos: palavra e tamanho.
        tinta: cor da nuvem, ou a de cada palavra.
        max_words: palavras desenhadas, no máximo.

    Returns:
        O ``WordCloud`` já com as posições.

    Raises:
        ValueError: o ``wordcloud`` não acha espaço para desenhar.
    """
    from wordcloud import WordCloud

    def pintar(word: str, *_args: object, **_opcoes: object) -> str:
        return tinta if isinstance(tinta, str) else tinta[word]

    for margem in MARGENS_DA_NUVEM:
        nuvem = WordCloud(
            width=LARGURA_DA_NUVEM, height=ALTURA_DA_NUVEM, scale=ESCALA_DA_NUVEM,
            background_color="white", color_func=pintar, prefer_horizontal=1.0,
            font_path=figuras.caminho_da_fonte(), margin=margem,
            min_font_size=MENOR_LETRA_DA_NUVEM, max_font_size=MAIOR_LETRA_DA_NUVEM,
            max_words=max_words, random_state=WORDCLOUD_RANDOM_STATE,
        ).generate_from_frequencies(pesos)
        if len(nuvem.layout_) >= min(len(pesos), max_words):
            break
    if not nuvem.layout_:   # com maior letra fixa, o wordcloud não avisa
        raise ValueError("nenhuma palavra cabe na nuvem")
    return nuvem


def _pintar_nuvem(nuvem: Any) -> np.ndarray:
    """Imagem da nuvem. A letra clara demais para o papel ganha contorno escuro.

    A cor continua a escolhida, para a palavra não parecer de outra classe.
    """
    imagem = nuvem.to_image()
    claras = [item for item in nuvem.layout_
              if figuras.cor_do_traco(item[-1]) != item[-1]]
    if not claras:
        return np.asarray(imagem)
    from PIL import ImageDraw, ImageFont

    desenho = ImageDraw.Draw(imagem)
    for (palavra, _), corpo, (y, x), _, tinta in claras:
        letra = ImageFont.truetype(nuvem.font_path, int(corpo * nuvem.scale))
        # o wordcloud encosta a tinta da palavra no canto, sem a folga da fonte
        folga_x, folga_y, *_ = letra.getbbox(palavra)
        canto = int(x * nuvem.scale) - folga_x, int(y * nuvem.scale) - folga_y
        desenho.text(canto, palavra, fill=figuras.TINTA, font=letra,
                     stroke_width=CONTORNO_DA_LETRA_CLARA)
        # por cima do traço, que entra na letra
        desenho.text(canto, palavra, fill=tinta, font=letra)
    return np.asarray(imagem)


def _gravar_nuvem(
    nuvem: Any, caminho: Path, nota: str,
    legenda: Sequence[tuple[str, str]] = (),
) -> None:
    """Grava a nuvem, ponto a ponto, com a nota embaixo e a legenda em cima.

    Args:
        nuvem: nuvem montada.
        caminho: arquivo PNG.
        nota: texto do rodapé.
        legenda: nome e cor de cada item, na ordem de leitura.
    """
    imagem = _pintar_nuvem(nuvem)
    altura, largura = imagem.shape[:2]
    embaixo = ALTURA_DA_NOTA_DA_NUVEM
    linhas = math.ceil(len(legenda) / LEGENDA_POR_LINHA)
    em_cima = ALTURA_DA_LEGENDA_DA_NUVEM * linhas
    with figuras.estilo():
        fig = figuras.plt.figure(figsize=(
            largura / figuras.DPI, altura / figuras.DPI + embaixo + em_cima))
        fig.figimage(imagem, 0, round(embaixo * figuras.DPI))
        if legenda:
            colunas = min(len(legenda), LEGENDA_POR_LINHA)
            # o matplotlib preenche por coluna, e a leitura é por linha
            itens = [item for c in range(colunas) for item in legenda[c::colunas]]
            fig.legend(
                [figuras.marca_da_legenda(cor) for _, cor in itens],
                [nome for nome, _ in itens],
                loc="upper left", ncols=colunas, borderaxespad=0.2,
                handlelength=0.9, handletextpad=0.4, columnspacing=1.0)
        figuras.anotar(fig, nota)
        figuras.salvar(fig, caminho)


def _dizer_palavras(desenhadas: int, total: int) -> str:
    """Quantas palavras a nuvem tem e, se faltou alguma, de quantas."""
    de_quantas = "" if desenhadas == total else f"{desenhadas} de "
    return f"{de_quantas}{total} {'palavra' if total == 1 else 'palavras'}."


def _classe_de_cada_palavra(prepared: Path) -> dict[str, int]:
    """Classe em que cada palavra é mais típica, pelo perfil da CHD.

    Args:
        prepared: pasta preparada, com a CHD feita.

    Returns:
        ``nuvem_classes.achar_classe_tipica`` do perfil.

    Raises:
        ChdError: sem o perfil da CHD.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: coluna faltando ou célula não numérica no perfil.
    """
    perfil = prepared / "chd" / ARQUIVO_DOS_TERMOS
    if not perfil.is_file():
        raise ChdError("a nuvem nas cores das classes requer a Parte 2 "
                       f"(run_chd.py): falta {perfil}")
    exigir_chd_atual(prepared)
    return nuvem_classes.achar_classe_tipica(
        (classe, t.form, t.chi2, t.sign)
        for classe, termos in _ler_perfis_da_chd(perfil).items() for t in termos)


def do_wordcloud(prepared: Path, out_dir: Path, cores: str = UMA_COR) -> None:
    """Grava a nuvem do corpus, numa cor só ou nas cores das classes.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        cores: um de ``CORES_DA_NUVEM``. As classes acima da paleta saem na cor
            das palavras sem classe, porque cor repetida pareceria a mesma classe.

    Raises:
        ChdError: com as cores das classes, sem o perfil da CHD.
    """
    por_classe = cores == CORES_DAS_CLASSES
    classes = _classe_de_cada_palavra(prepared) if por_classe else {}
    variante = VARIANTE_DA_NUVEM_COLORIDA if por_classe else "wordcloud"
    # como texto: as formas "nan" e "null" não são valor ausente
    forms = pd.read_csv(prepared / ARQUIVO_DAS_FORMAS, sep=";", dtype=str,
                        encoding="utf-8", keep_default_na=False)
    freq = dict(zip(forms["forme"], forms["frequencia"].astype(int)))
    com_cor = {f: c for f, c in classes.items() if c <= len(figuras.CORES)}
    wc = _montar_nuvem(freq, {
        f: figuras.CORES[com_cor[f] - 1] if f in com_cor else COR_SEM_CLASSE
        for f in freq} if por_classe else figuras.COR_PRINCIPAL)
    abrir_pasta(out_dir, "extras", variante)
    # o wordcloud desenha no máximo 200 e deixa fora a que não cabe
    desenhadas = len(wc.layout_)
    total = f"{len(freq)} formas"
    if desenhadas < len(freq):
        total = f"{desenhadas} de {total}"
    nota = f"Tamanho: frequência da palavra. {_dizer_palavras(desenhadas, len(freq))}"
    if por_classe:
        nota += " " + NOTA_DAS_CORES
        if len(com_cor) < len(classes):
            nota += (f" Classe acima da {len(figuras.CORES)} na cor das palavras "
                     f"{SEM_CLASSE_TIPICA}.")
    caminho = out_dir / f"{variante}.png"
    legenda: list[tuple[str, str]] = []
    if por_classe:
        na_nuvem = {com_cor.get(palavra, 0) for (palavra, _), *_ in wc.layout_}
        legenda = [(f"Classe {c}", figuras.CORES[c - 1]) for c in sorted(na_nuvem) if c]
        if 0 in na_nuvem:
            legenda.append((SEM_CLASSE_TIPICA, COR_SEM_CLASSE))
    _gravar_nuvem(wc, caminho, nota, legenda)
    print(f"Nuvem de palavras -> {caminho} ({total})")


def do_ngrams(prepared, out_dir, processor, ucis, info, n, avisos):
    uces = _segment(ucis, processor, info)
    counts = extras.ngram_counts(uces, n=n)
    # o empate na ordem do texto deixaria remontar a fala pela tabela
    ordenados = sorted(counts.items(), key=lambda par: (
        -par[1], [tirar_acentos(forma) for forma in par[0]], par[0]))
    rows = [{"ngrama": " ".join(g), "frequencia": c}
            for g, c in ordenados[:LIMITE_DE_NGRAMAS]]
    label = {2: "bigramas", 3: "trigramas"}.get(n, f"{n}-gramas")
    path = out_dir / f"{label}.csv"
    pd.DataFrame(rows, columns=["ngrama", "frequencia"]).to_csv(
        path, sep=";", index=False, encoding="utf-8")
    print(f"{label.capitalize()} -> {path}")
    for r in rows[:12]:
        print(f"  {r['frequencia']:4d}  {r['ngrama']}")
    if len(counts) > len(rows):
        _avisar(avisos, f"o {path.name} traz {len(rows)} de {len(counts)} "
                        f"{label} distintos, os mais frequentes.")
    _avisar_sem_figura(avisos, figuras_palavras.figura_das_sequencias(
        path.with_suffix(".png"), [(r["ngrama"], r["frequencia"]) for r in rows]))


def _nome_da_rede_ngramas(n: int, indice: str) -> str:
    """Nome-base dos arquivos e da variante do manifesto da rede de n-gramas.

    Args:
        n: tamanho do n-grama.
        indice: índice da rede.

    Returns:
        ``ngram_net_n{n}_{indice}``.
    """
    return f"ngram_net_n{n}_{indice}"


def do_ngram_net(
    prepared: Path, out_dir: Path, processor, ucis, info: dict,
    n: int, indice: str, top: int, min_freq: int,
) -> None:
    """Grava o CSV e o PNG da rede de bigramas ou trigramas (RN-25).

    A sequência é a mesma do ``do_ngrams``. Sem n-grama na frequência mínima,
    o CSV sai só com o cabeçalho, a figura de uma rodada anterior é apagada e
    o console mostra um aviso.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        processor: pré-processador com o estado dos lemas.
        ucis: documentos do corpus.
        info: conteúdo do ``prepared.json``.
        n: 2 ou 3.
        indice: ``frequencia``, ``pmi`` ou ``g2`` (só bigramas).
        top: K, quantos n-gramas entram na rede.
        min_freq: frequência mínima do n-grama.

    Raises:
        NgramaError: combinação inválida de ``n``, índice, K ou frequência.
    """
    ngramas_rede.validar_opcoes(n, indice)
    uces = _segment(ucis, processor, info)
    associacoes = ngramas_rede.associar_ngramas(
        ngramas_rede.sequencias_das_uces(uces), n)
    # um a mais, só para saber se o corte separa n-gramas empatados
    candidatos = ngramas_rede.selecionar_ngramas(
        associacoes, indice, top + 1, min_freq) if top > 0 else []
    selecionados = ngramas_rede.selecionar_ngramas(
        associacoes, indice, top, min_freq)
    nome = _nome_da_rede_ngramas(n, indice)
    csv_path, png_path = out_dir / f"{nome}.csv", out_dir / f"{nome}.png"
    linhas = [";".join(COLUNAS_DA_REDE_NGRAMAS)]
    linhas += [
        f"{ngramas_rede.rotulo_ngrama(a.ngrama)};{a.frequencia};{indice};"
        f"{a.indice(indice):.{CASAS_DA_REDE_NGRAMAS}f}"
        for a in selecionados
    ]
    csv_path.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    rotulo = NOMES_DOS_NGRAMAS[n]
    if not selecionados:
        png_path.unlink(missing_ok=True)
        print(f">>> AVISO: nenhum dos {rotulo} chega à frequência mínima "
              f"{min_freq}; a rede ficou vazia e o PNG não foi gravado.")
        print(f"Rede de {rotulo} -> {csv_path}")
        return
    nota = (f"{len(selecionados)} {rotulo} de maior {NOMES_DOS_INDICES[indice]}, com "
            f"frequência mínima de {min_freq}. Seta: da palavra anterior para a "
            f"seguinte. Espessura: {NOMES_DOS_INDICES[indice]}."
            f"{SENTIDOS_DOS_INDICES[indice]}")
    if (len(candidatos) > len(selecionados) and math.isclose(
            candidatos[-1].indice(indice), selecionados[-1].indice(indice))):
        nota += " Empate no corte: entraram os primeiros em ordem alfabética."
    _desenhar_rede_ngramas(
        ngramas_rede.arestas_da_rede(selecionados, indice), nota, png_path)
    print(f"Rede de {rotulo} ({indice}) -> {csv_path} e {png_path}")
    for a in selecionados[:12]:
        print(f"  {a.indice(indice):10.4f}  {ngramas_rede.rotulo_ngrama(a.ngrama)}")


def _desenhar_rede_ngramas(
    arestas: list[tuple[str, str, float]], nota: str, png_path: Path,
) -> None:
    """Desenha a rede dirigida, com layout e semente fixos.

    O ForceAtlas2 recebe as formas em ordem alfabética e cada par de formas
    ligado uma vez, com peso 1, porque o PMI pode ser negativo. Os pedaços
    soltos da rede são aproximados depois. A largura da seta cresce com o peso,
    e o tamanho do nó, com o número de ligações.

    Args:
        arestas: (origem, destino, peso), como ``arestas_da_rede``.
        nota: texto do rodapé.
        png_path: arquivo de saída.
    """
    formas = sorted({forma for origem, destino, _ in arestas
                     for forma in (origem, destino)})
    posicao = {forma: k for k, forma in enumerate(formas)}
    pares = sorted({tuple(sorted((posicao[o], posicao[d])))
                    for o, d, _ in arestas if o != d})
    layout = force_atlas2(len(formas), [(i, j, 1.0) for i, j in pares],
                          seed=SEMENTE_DA_REDE_NGRAMAS)
    lugares = juntar_pedacos(layout.positions, pares)
    ligacoes = Counter(forma for o, d, _ in arestas for forma in {o, d})
    figuras.figura_de_rede(
        png_path,
        [figuras.No(forma, *lugares[k], ligacoes[forma])
         for forma, k in posicao.items()],
        arestas, nota=f"{nota} Tamanho: número de ligações.", dirigida=True)


def _nome_da_arvore(query: str, direction: str) -> str:
    """Nome dos arquivos e da variante do manifesto da árvore de palavras."""
    return cortar_nome(f"wordtree_{query_file_stem(query)}", f"_{direction}")


def _figura_da_arvore(
    caminho: Path, trees: dict[str, extras.WordTreeNode], min_ramo: int, depth: int,
    avisos: list[str],
) -> bool:
    """Desenha a árvore e avisa se nenhum ramo chega ao corte da figura.

    Args:
        caminho: arquivo PNG.
        trees: árvore de cada lado, pelo nome do lado.
        min_ramo: o ``--min-ramo``.
        depth: o ``--depth``.
        avisos: avisos desta chamada, que vão para o manifesto.

    Returns:
        Se há figura. Sem ocorrência da consulta não há, e o aviso é o da consulta.
    """
    motivo = figuras_palavras.figura_da_arvore(caminho, trees, min_ramo, depth)
    if not any(tree.count for tree in trees.values()):
        return False
    return _avisar_sem_figura(avisos, motivo)


def do_wordtree(prepared, out_dir, processor, ucis, query, direction, depth,
                avisos, min_ramo=figuras_palavras.CORTE_DOS_RAMOS):
    tree = extras.word_tree(ucis, processor, query, direction=direction, depth=depth)
    lines = extras.render_word_tree(tree)
    path = out_dir / f"{_nome_da_arvore(query, direction)}.txt"
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Árvore de palavras ('{query}', {direction}) -> {path}\n")
    print("\n".join(lines[:25]))
    lado = next(nome for nome, direcao in extras.WORD_TREE_BOTH_SIDES
                if direcao == direction)
    png = path.with_suffix(".png")
    if _figura_da_arvore(png, {lado: tree}, min_ramo, depth, avisos):
        print(f"  -> {png}")
        _avisar(avisos, f"o {path.name} e o {png.name} trazem trechos do corpus "
                        f"(até {depth} palavras de contexto). Não os versione nem "
                        "os compartilhe.")
    elif tree.count:
        _avisar(avisos, f"o {path.name} traz trechos do corpus (até {depth} "
                        "palavras de contexto). Não o versione nem o "
                        "compartilhe.")
    else:
        _avisar(avisos, aviso_sem_ocorrencia(ucis, processor, query, arvore=True))


def _conferir_saidas_da_arvore(out_dir: Path, caminhos: tuple[Path, ...]) -> None:
    """Para quando a pasta ``extras`` ou uma saída não pode ser um arquivo.

    Args:
        out_dir: pasta ``extras``.
        caminhos: TXT, CSV e PNG da árvore dos dois lados.

    Raises:
        ConfigError: ``extras`` existe e não é pasta, ou o caminho de uma
            saída existe e não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise ConfigError(f"{out_dir} existe e não é uma pasta; remova ou "
                          "renomeie antes de rodar a árvore de palavras")
    for caminho in caminhos:
        if caminho.exists() and not caminho.is_file():
            raise ConfigError(f"{caminho} existe e não é um arquivo; remova ou "
                              "renomeie antes de rodar a árvore de palavras")


def _avisos_das_arvores(
    trees: dict[str, extras.WordTreeNode], ucis: list[Uci],
    processor: Preprocessor, query: str,
) -> list[str]:
    """Avisos da consulta ausente e do lado sem ramo, sem a consulta.

    Args:
        trees: saída do ``extras.word_tree_both``.
        ucis: documentos do corpus.
        processor: pré-processador com o estado dos lemas.
        query: consulta como veio da linha de comando.

    Returns:
        Um aviso quando a consulta não ocorre no corpus, ou um por lado sem
        ramo (a consulta na borda do documento em todas as ocorrências), e
        nenhum quando os dois lados têm ramo. Os arquivos são gravados assim
        mesmo.
    """
    if all(tree.count == 0 for tree in trees.values()):
        aviso = aviso_sem_ocorrencia(ucis, processor, query, arvore=True)
        return [f"{aviso} O TXT traz só as raízes, com contagem 0, e o CSV só o "
                "cabeçalho."]
    return [f"a consulta não tem contexto à {lado} em nenhuma ocorrência (fica "
            f"na borda do documento em todas); o lado {lado} traz só a raiz e "
            "nenhuma linha no CSV"
            for lado, _direcao in extras.WORD_TREE_BOTH_SIDES
            if not trees[lado].children]


def _texto_das_arestas(
    arestas: list[tuple[str, int, str, str, int]],
) -> str:
    """CSV das arestas da árvore dos dois lados.

    Args:
        arestas: saída do ``extras.word_tree_both_edges``.

    Returns:
        O texto do CSV, com ``;``, cabeçalho, LF e aspas só quando preciso
        (``csv.writer``).
    """
    destino = io.StringIO()
    escritor = csv.writer(destino, delimiter=";", lineterminator="\n")
    escritor.writerow(COLUNAS_DA_ARVORE_DOS_DOIS_LADOS)
    escritor.writerows(arestas)
    return destino.getvalue()


def do_wordtree_both(
    prepared: Path, out_dir: Path, query: str, depth: int, avisos: list[str],
    min_ramo: int = figuras_palavras.CORTE_DOS_RAMOS,
) -> None:
    """Grava a árvore da esquerda e a da direita da mesma consulta.

    Confere a consulta e os caminhos, lê o corpus e monta as duas árvores
    antes de criar a pasta: com erro, nada é gravado. A consulta ausente e o
    lado sem ramo gravam o TXT e o CSV, com ``>>> AVISO``. A figura só traz os
    ramos que chegam ao ``min_ramo``, e o TXT e o CSV trazem todos. O console
    mostra só as ocorrências da raiz, o número de ramos de cada lado e os
    caminhos.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        query: palavra-chave ou expressão, como na árvore de um lado.
        depth: quantos tokens cada árvore desce a partir da consulta.
        avisos: recebe os avisos mostrados, para o manifesto.
        min_ramo: ocorrências a partir das quais o ramo entra na figura.

    Raises:
        ConfigError: com a pasta ``extras`` ou uma saída
            ocupada por outro tipo de arquivo.
    """
    nome = _nome_da_arvore(query, extras.WORD_TREE_BOTH)
    txt, csv_, png = (out_dir / f"{nome}.{tipo}" for tipo in ("txt", "csv", "png"))
    _conferir_saidas_da_arvore(out_dir, (txt, csv_, png))
    _info, processor, ucis = _load(prepared)
    trees = extras.word_tree_both(ucis, processor, query, depth=depth)
    arestas = extras.word_tree_both_edges(
        trees, extras.word_tree_query_form(processor, query))
    abrir_pasta(out_dir, "extras", nome)
    txt.write_text("\n".join(extras.render_word_tree_both(trees)),
                   encoding="utf-8", newline="\n")
    csv_.write_text(_texto_das_arestas(arestas), encoding="utf-8", newline="\n")
    ramos = Counter(aresta[0] for aresta in arestas)
    raiz = trees["direita"]
    print(f"Árvore de palavras ('{raiz.word}', {extras.WORD_TREE_BOTH}, "
          f"profundidade {depth}): {raiz.count} ocorrências")
    for lado, _direcao in extras.WORD_TREE_BOTH_SIDES:
        print(f"  {lado}: {ramos[lado]} ramos")
    print(f"  -> {txt}")
    print(f"  -> {csv_}")
    nomes = f"o {txt.name} e o {csv_.name}"
    if _figura_da_arvore(png, trees, min_ramo, depth, avisos):
        print(f"  -> {png}")
        nomes = f"o {txt.name}, o {csv_.name} e o {png.name}"
    _avisar(avisos, f"{nomes} trazem trechos do corpus "
                    f"(até {depth} palavras de cada lado da consulta). Não os "
                    "versione nem os compartilhe.")
    for aviso in _avisos_das_arvores(trees, ucis, processor, query):
        _avisar(avisos, aviso)


def ordenar_por_classe(proporcoes: np.ndarray) -> list[int]:
    """Ordem das formas na figura: pela classe em que a proporção é maior.

    Args:
        proporcoes: uma linha por forma e uma coluna por classe.

    Returns:
        As linhas da classe 1, depois as da 2 e assim por diante. Dentro da
        classe, da maior proporção à menor e, no empate, a ordem da tabela.
    """
    return sorted(range(len(proporcoes)), key=lambda i: (
        int(proporcoes[i].argmax()), -proporcoes[i].max()))


def _desenhar_heatmap(
    proporcoes: np.ndarray, formas: list[str], tamanhos: np.ndarray, caminho: Path,
    total: int | None = None,
) -> None:
    """Desenha a proporção de trechos de cada classe que têm a forma.

    Args:
        proporcoes: uma linha por forma e uma coluna por classe.
        formas: forma de cada linha.
        tamanhos: trechos de cada classe, com a classe 0 na posição 0.
        caminho: arquivo PNG.
        total: formas do corpus, das quais ``formas`` são as presentes em mais
            trechos. Sem ele, ``formas`` são todas.
    """
    ordem = ordenar_por_classe(proporcoes)
    total = total or len(ordem)
    nota = "Número: proporção de trechos da classe que têm a palavra."
    if len(ordem) > MAX_FORMAS_DO_HEATMAP:
        # as de maior proporção em alguma classe, sem mudar a ordem
        maiores = set(sorted(ordem, key=lambda i: -proporcoes[i].max())
                      [:MAX_FORMAS_DO_HEATMAP])
        ficam = "as de maior proporção em alguma classe."
        nota += f" {MAX_FORMAS_DO_HEATMAP} de {total} palavras" + (
            f", {ficam}" if total == len(ordem) else
            f". Das {len(ordem)} presentes em mais trechos do corpus, ficaram {ficam}")
        ordem = [i for i in ordem if i in maiores]
    elif total > len(ordem):
        nota += (f" {len(ordem)} de {total} palavras, as presentes em mais trechos "
                 "do corpus.")
    if total > len(ordem):
        nota += " A palavra característica de uma classe pode não estar aqui."
    n_classes = proporcoes.shape[1]
    colunas = [f"Classe {c}\n(n = {tamanhos[c]})" for c in range(1, n_classes + 1)]
    with figuras.estilo():
        fig, ax = figuras.nova(
            min(max(LARGURA_DAS_FORMAS + LARGURA_DA_CLASSE * n_classes, 4.2),
                figuras.LARGURA_DA_PAGINA),
            len(ordem) * ALTURA_DA_FORMA + MARGEM_DO_HEATMAP)
        imagem = figuras.desenhar_calor(ax, proporcoes[ordem],
                                        [formas[i] for i in ordem], colunas,
                                        maximo=1.0)
        ax.xaxis.tick_top()
        ax.tick_params(length=0)
        figuras.barra_de_cor(fig, imagem, ax, "proporção de trechos")
        figuras.anotar(fig, nota)
        fig.canvas.draw()   # posição final, para medir a linha
        linha = ax.get_window_extent().height / max(len(ordem), 1) * 72 / fig.dpi
        figuras.encolher_nomes(ax.get_yticklabels(), linha)
        coluna = ax.get_window_extent().width / n_classes * 72 / fig.dpi
        corpo = coluna / COLUNA_POR_LETRA
        if corpo < figuras.CORPO_MINIMO:   # o nome não cabe, e o número basta
            corpo = max(coluna / COLUNA_POR_NUMERO, figuras.CORPO_MINIMO)
            ax.set_xticks(ax.get_xticks(), [
                f"{c}\n({tamanhos[c]})" for c in range(1, n_classes + 1)])
            ax.xaxis.set_label_position("top")
            ax.set_xlabel("classe (número de trechos)")
        for nome in ax.get_xticklabels():
            nome.set_fontsize(min(figuras.CORPO, corpo))
        if linha < LINHA_COM_NUMERO:
            for texto in list(ax.texts):
                texto.remove()
        figuras.salvar(fig, caminho)


def do_heatmap(prepared, out_dir, top):
    chd = prepared / "chd" / "chd_classes.csv"
    if not chd.exists():
        raise ChdError(f"o heatmap requer a Parte 2 (run_chd.py): falta {chd}")
    exigir_chd_atual(prepared)
    frame = pd.read_csv(prepared / "dtm.csv", sep=";", dtype=str, encoding="utf-8")
    forms = list(frame.columns[1:])
    dtm = frame.iloc[:, 1:].to_numpy(dtype=float)
    uce_ids = frame.iloc[:, 0].astype(str).tolist()
    meta = pd.read_csv(chd, sep=";", dtype=str, encoding="utf-8").set_index("uce_id")
    assignments = np.array([int(meta.loc[u, "classe_py"]) for u in uce_ids])
    n_classes = int(assignments.max())
    mat, rows, _ = extras.form_class_proportions(dtm, assignments, forms, n_classes, top=top)
    # o manifesto sai antes da figura e da tabela anteriores
    abrir_pasta(out_dir, "extras", "heatmap")
    figura, tabela = (out_dir / nome for nome in ARQUIVOS_DO_HEATMAP)
    for anterior in (figura, tabela):
        anterior.unlink(missing_ok=True)
    _desenhar_heatmap(mat, rows, np.bincount(assignments, minlength=n_classes + 1),
                      figura, total=len(forms))
    pd.DataFrame(
        [(forma, classe, f"{mat[i, classe - 1]:.{CASAS_DO_HEATMAP}f}")
         for i, forma in enumerate(rows) for classe in range(1, n_classes + 1)],
        columns=["forma", "classe", "proporcao"],
    ).to_csv(tabela, sep=";", index=False, encoding="utf-8")
    print(f"Heatmap -> {figura}")
    print(f"  -> {tabela}")


def _tirar_manifestos_do_yake(out_dir: Path, n: int, avisos: list[str]) -> None:
    """Apaga o manifesto do YAKE de outro ``--n``, que ficou sem o CSV dele.

    O CSV tem um nome só, e o do ``--n`` anterior vai ser trocado.

    Args:
        out_dir: pasta ``extras``.
        n: ``--n`` desta chamada.
        avisos: recebe um aviso por manifesto apagado.
    """
    for caminho in sorted(out_dir.glob("manifesto_extras_yake_n*.json")):
        outro = MANIFESTO_DO_YAKE.fullmatch(caminho.name)
        if outro and int(outro[1]) != n:
            caminho.unlink()
            _avisar(avisos, f"o {ARQUIVO_DO_YAKE} da rodada com --n {outro[1]} "
                            f"foi trocado pelo desta, com --n {n}, e o "
                            f"{caminho.name} daquela rodada foi apagado.")


def do_yake(prepared, out_dir, processor, ucis, info, n, avisos):
    text = "\n".join(u.text for u in ucis)
    # mapeia lema -> superfície: toda forma não ativa (suplementar ou stopword,
    # em qualquer flexão presente no corpus) vira stopword do YAKE.
    surface_stops = {tok for tok in set(tokenize(text)) if not processor.is_active(tok)}
    kws = extras.yake_keyphrases(text, lang=info.get("lang", "pt"), n=n,
                                 top=LIMITE_DO_YAKE, stopwords=surface_stops)
    rows = [{"expressao": k, "score_yake": round(s, 4)} for k, s in kws]
    path = out_dir / ARQUIVO_DO_YAKE
    _tirar_manifestos_do_yake(out_dir, n, avisos)
    pd.DataFrame(rows, columns=["expressao", "score_yake"]).to_csv(
        path, sep=";", index=False, encoding="utf-8")
    print(f"YAKE (menor score = mais relevante) -> {path}")
    for r in rows[:15]:
        print(f"  {r['score_yake']:.4f}  {r['expressao']}")
    # o escore inteiro, porque no corpus grande as quatro casas do CSV empatam
    _avisar_sem_figura(avisos, figuras_palavras.figura_do_yake(
        path.with_suffix(".png"), kws))


def _ler_tabela(
    caminho: Path, exigidas: tuple[str, ...] = (),
) -> list[dict[str, str]]:
    """Lê um CSV com ``;`` e cabeçalho, em UTF-8, como texto.

    Args:
        caminho: arquivo CSV.
        exigidas: colunas que o cabeçalho precisa ter.

    Returns:
        Uma linha por registro, com o cabeçalho como chave.

    Raises:
        CorpusImportError: falta uma coluna exigida.
    """
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        faltam = [c for c in exigidas if c not in (leitor.fieldnames or [])]
        if faltam:
            raise CorpusImportError(
                f"falta a coluna {', '.join(faltam)} em {caminho}")
        return list(leitor)


def ler_corpus_colorido(
    prepared: Path,
) -> tuple[list[UceDoCorpus], dict[str, int], dict[int, str] | None]:
    """Lê da pasta preparada o que o corpus colorido usa, sem reler o corpus.

    Args:
        prepared: pasta preparada, com a CHD feita.

    Returns:
        As UCEs na ordem do ``uce_meta.csv``, a classe de cada UCE do
        ``chd/chd_classes.csv`` e o rótulo de cada classe do
        ``chd/rotulos_classes.csv`` (None quando esse arquivo não existe).

    Raises:
        ChdError: sem o ``chd/chd_classes.csv``.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: sem o ``uce_meta.csv`` ou o ``uce_texts.csv``,
            com UCE do ``uce_meta.csv`` sem texto ou com coluna faltando.
    """
    chd = prepared / "chd" / "chd_classes.csv"
    if not chd.is_file():
        raise ChdError(f"o corpus colorido requer a Parte 2 (run_chd.py): "
                       f"falta {chd}")
    for nome in ("uce_meta.csv", "uce_texts.csv"):
        if not (prepared / nome).is_file():
            raise CorpusImportError(
                f"o corpus colorido requer a preparação: falta {prepared / nome}")
    exigir_chd_atual(prepared)
    classes = {linha["uce_id"]: int(linha[COLUNA_DA_CLASSE])
               for linha in _ler_tabela(chd, ("uce_id", COLUNA_DA_CLASSE))}
    textos = {linha["uce_id"]: linha["texto"]
              for linha in _ler_tabela(prepared / "uce_texts.csv",
                                       ("uce_id", "texto"))}
    meta = _ler_tabela(prepared / "uce_meta.csv", ("uce_id", "uci_id"))
    sem_texto = sum(linha["uce_id"] not in textos for linha in meta)
    if sem_texto:
        raise CorpusImportError(
            f"{sem_texto} UCEs do uce_meta.csv sem texto no uce_texts.csv")
    uces = [
        UceDoCorpus(
            uce_id=linha["uce_id"], uci_id=linha["uci_id"],
            texto=textos[linha["uce_id"]],
            variaveis=tuple((nome, valor) for nome, valor in linha.items()
                            if nome not in COLUNAS_FIXAS_DO_META),
        )
        for linha in meta
    ]
    caminho_rotulos = prepared / "chd" / "rotulos_classes.csv"
    rotulos = None
    if caminho_rotulos.is_file():
        rotulos = {int(linha["classe"]): linha["rotulo"]
                   for linha in _ler_tabela(caminho_rotulos, ("classe", "rotulo"))}
    return uces, classes, rotulos


def do_corpus_colorido(prepared: Path, out_dir: Path) -> None:
    """Grava o corpus colorido por classe, lendo só os CSV da pasta preparada.

    Lê tudo antes de criar a pasta ``extras``: sem a CHD, nada é gravado. O
    console mostra o caminho e as contagens, nunca o texto de uma UCE.

    Args:
        prepared: pasta preparada, com a CHD feita.
        out_dir: pasta ``extras``.

    Raises:
        ChdError: sem o ``chd/chd_classes.csv``.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: preparação incompleta.
    """
    uces, classes, rotulos = ler_corpus_colorido(prepared)
    abrir_pasta(out_dir, "extras", "corpus_colorido")
    caminho = out_dir / ARQUIVO_DO_CORPUS_COLORIDO
    caminho.write_text(
        corpus_colorido.montar_corpus_colorido(uces, classes, rotulos or {}),
        encoding="utf-8", newline="\n")
    contagem = corpus_colorido.contar_por_selo(uces, classes)
    selos = [*sorted(c for c in contagem if c is not None and c > 0),
             corpus_colorido.CLASSE_SEM_CLASSE, None]
    por_classe = [f"{corpus_colorido.selo(c)}: {contagem.get(c, 0)}" for c in selos]
    print(f"Corpus colorido por classe -> {caminho}")
    print(f"  {len(uces)} UCEs ({'; '.join(por_classe)})")
    if rotulos is None:
        print(">>> AVISO: sem chd/rotulos_classes.csv; a legenda segue sem "
              "rótulo sugerido.")
    print(">>> AVISO: o corpus_colorido.html contém o texto do corpus. "
          "Não o versione nem o compartilhe.")


def _ler_matriz(
    prepared: Path, analise: str = "as associações",
) -> tuple[np.ndarray, list[str]]:
    """Lê a matriz binária UCE x forma do ``dtm.csv`` da preparação.

    Args:
        prepared: pasta preparada.
        analise: quem lê, para a mensagem de erro (``as associações``,
            ``o PPMI``).

    Returns:
        A matriz (0 ou 1) e a forma de cada coluna, na ordem do arquivo.

    Raises:
        CorpusImportError: sem o ``dtm.csv``, com ele vazio ou ilegível, ou
            com célula que não é inteiro.
        MatrixError: com a mesma forma em mais de uma coluna.
    """
    caminho = prepared / "dtm.csv"
    if not caminho.is_file():
        raise CorpusImportError(
            f"{analise} requer{'em' if analise.endswith('s') else ''} a "
            f"preparação: falta {caminho}")
    try:
        # sem cabeçalho no pandas: a coluna repetida não vira "a.1"
        frame = pd.read_csv(caminho, sep=";", dtype=str, encoding="utf-8",
                            header=None, keep_default_na=False)
    except ValueError as erro:
        # EmptyDataError, ParserError e UnicodeDecodeError são ValueError
        raise CorpusImportError(
            f"{caminho} está vazio ou não é um CSV legível") from erro
    formas = list(frame.iloc[0, 1:])
    repetidas = sorted(forma for forma, n in Counter(formas).items() if n > 1)
    if repetidas:
        raise MatrixError(f"{caminho} tem a mesma forma em mais de uma "
                          f"coluna: {', '.join(repetidas)}")
    try:
        matriz = frame.iloc[1:, 1:].to_numpy(dtype=int)
    except (TypeError, ValueError) as erro:
        raise CorpusImportError(
            f"{caminho} tem célula que não é número inteiro") from erro
    return matriz, formas


def _resolver_focos(
    termos: list[str], processor: Preprocessor, formas: list[str],
) -> tuple[list[str], list[str]]:
    """Forma da matriz de cada termo, resolvida como no KWIC.

    O termo passa pela forma de busca (expressão, NFKC e minúsculas) e vira o
    lema com os sinônimos do estudo, que é o que a matriz guarda.

    Args:
        termos: termos do ``--query``.
        processor: pré-processador da preparação.
        formas: formas da matriz.

    Returns:
        Os focos sem repetição, na ordem dos termos, e os avisos dos termos
        fora da matriz ou repetidos, sem o marcador ``>>>``.
    """
    na_matriz = set(formas)
    focos: list[str] = []
    avisos: list[str] = []
    for termo in termos:
        forma = processor.lemma(processor.query_form(termo))
        if forma not in na_matriz:
            avisos.append(f"o termo {termo!r} (forma {forma!r}) está fora da "
                          "matriz; as associações seguem sem ele.")
        elif forma in focos:
            avisos.append(f"o termo {termo!r} repete o foco {forma!r}; "
                          "entra uma vez só.")
        else:
            focos.append(forma)
    return focos, avisos


def _arquivo_das_associacoes(foco: str) -> str:
    """Nome do CSV do foco: ``associacoes_<nome seguro do foco>.csv``."""
    return f"{PREFIXO_DAS_ASSOCIACOES}_{nome_seguro(foco)}.csv"


def _csv_de_outro_foco(caminho: Path, foco: str) -> bool:
    """Se o CSV de associações já gravado com este nome é de outro foco.

    Args:
        caminho: CSV que vai ser gravado.
        foco: foco desta chamada, como na matriz.

    Returns:
        True quando a coluna ``foco`` do CSV existente traz outro termo. CSV
        ausente, ilegível ou só com o cabeçalho dá False.
    """
    try:
        linhas = _ler_tabela(caminho, ("foco",))
    except (OSError, ValueError, csv.Error, CorpusImportError):
        return False
    return any(_nfc(linha["foco"] or "") != _nfc(foco) for linha in linhas)


def do_associacoes(
    prepared: Path, out_dir: Path, query: str, top: int, min_freq: int,
    avisos_da_etapa: list[str],
) -> list[str]:
    """Grava as associações por G2 de cada foco (RN-28).

    Lê o dicionário só para resolver os termos e a matriz do ``dtm.csv``, sem
    reler o corpus. Tudo é calculado antes de criar a pasta ``extras``: com
    erro, nada é gravado. O console mostra o caminho, as contagens e os
    colocados de maior G2, nunca texto de UCE.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        query: o ``--query``, de 1 a 6 termos separados por vírgula.
        top: K, colocados por foco.
        min_freq: mínimo de UCEs com o colocado.
        avisos_da_etapa: recebe o aviso do CSV de outro foco que foi trocado e
            o do foco sem figura.

    Returns:
        A variante do manifesto de cada foco, igual ao nome do CSV sem a
        extensão (``associacoes_<nome seguro do foco>``), na ordem dos focos.

    Raises:
        ConfigError: consulta sem termo, com mais de 6, sem termo na matriz
            ou com dois focos no mesmo nome de arquivo.
        CorpusImportError: sem o ``dtm.csv``.
    """
    # a consulta é conferida só aqui, antes de ler o dicionário e de gravar
    termos = associacoes.separar_focos(query)
    info = json.loads((prepared / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    matriz, formas = _ler_matriz(prepared)
    focos, avisos = _resolver_focos(termos, processor, formas)
    for aviso in avisos:
        print(f">>> AVISO: {aviso}")
    if not focos:
        raise ConfigError("nenhum termo do --query está na matriz; "
                          "nada foi gravado")
    nomes = [_arquivo_das_associacoes(foco) for foco in focos]
    repetidos = sorted({nome for nome in nomes if nomes.count(nome) > 1})
    if repetidos:
        raise ConfigError(f"focos diferentes dão o mesmo arquivo "
                          f"{', '.join(repetidos)}. Rode um de cada vez e "
                          "copie o CSV do primeiro para outra pasta antes de "
                          "rodar o segundo, que grava no mesmo nome")
    selecionadas = [
        associacoes.selecionar_associacoes(
            associacoes.associar_foco(matriz, formas, foco), top, min_freq)
        for foco in focos
    ]
    for nome in nomes:
        abrir_pasta(out_dir, "extras", Path(nome).stem)
    for foco, nome, lista in zip(focos, nomes, selecionadas):
        caminho = out_dir / nome
        if _csv_de_outro_foco(caminho, foco):
            _avisar(avisos_da_etapa, f"o {nome} era de outro foco com o mesmo "
                                     "nome de arquivo e foi trocado por este.")
        caminho.write_text(
            "\n".join(associacoes.linhas_do_csv(lista)) + "\n",
            encoding="utf-8", newline="\n")
        print(f"Associações de {foco!r} por G2 -> {caminho} "
              f"({len(lista)} colocados, frequência mínima {min_freq})")
        if not lista:
            print(f">>> AVISO: nenhum colocado de {foco!r} chega à frequência "
                  f"mínima {min_freq}; o CSV saiu só com o cabeçalho.")
        for a in lista[:COLOCADOS_NO_CONSOLE]:
            print(f"  {a.g2:10.4f} {a.sinal}  {a.colocado}")
        _avisar_sem_figura(avisos_da_etapa, figuras_palavras.figura_das_associacoes(
            caminho.with_suffix(".png"), lista, foco))
    return [Path(nome).stem for nome in nomes]


def _uces_de_superficie(
    ucis, processor: Preprocessor, info: dict,
) -> list[list[tuple[str, bool]]]:
    """(token, ativo) de cada UCE, com as formas de superfície do texto.

    Args:
        ucis: documentos do corpus.
        processor: pré-processador com o estado dos lemas.
        info: conteúdo do ``prepared.json``.

    Returns:
        Os ``Uce.tokens`` de cada UCE, na ordem do texto, com o
        ``is_active`` de cada um e a marca de quebra em pontuação e número
        (``expressoes.pares_da_uce``).

    Raises:
        NgramaError: os trechos de uma UCE não reproduzem os tokens dela. A
            mensagem dá a posição da UCE na ordem do corpus, sem o id.
    """
    uces = []
    for posicao, uce in enumerate(_segment(ucis, processor, info), start=1):
        try:
            uces.append(expressoes.pares_da_uce(uce, processor))
        except NgramaError as erro:
            # a posição na ordem do corpus, sem o id do documento
            raise NgramaError(f"UCE {posicao} na ordem do corpus: {erro}") from erro
    return uces


def do_expressoes(
    out_dir: Path, processor: Preprocessor, ucis, info: dict,
    top: int, min_freq: int,
) -> None:
    """Grava os candidatos a expressão multipalavra (RN-29).

    Relê o corpus e o dicionário como o ``do_ngrams``. Tudo é calculado antes
    de criar a pasta ``extras``. O console mostra os caminhos e as contagens,
    nunca um candidato nem texto de UCE.

    Args:
        out_dir: pasta ``extras``.
        processor: pré-processador com o estado dos lemas.
        ucis: documentos do corpus.
        info: conteúdo do ``prepared.json``.
        top: K, candidatos de cada tamanho.
        min_freq: frequência mínima do n-grama.

    Raises:
        NgramaError: K ou frequência mínima inválidos.
    """
    uces = _uces_de_superficie(ucis, processor, info)
    por_tamanho = {
        n: expressoes.selecionar_candidatos(
            expressoes.associar_candidatos(uces, n), top, min_freq)
        for n in expressoes.TAMANHOS_DOS_CANDIDATOS
    }
    selecionados = [c for n in expressoes.TAMANHOS_DOS_CANDIDATOS
                    for c in por_tamanho[n]]
    abrir_pasta(out_dir, "extras", NOME_DAS_EXPRESSOES)
    csv_path = out_dir / f"{NOME_DAS_EXPRESSOES}.csv"
    txt_path = out_dir / f"{NOME_DAS_EXPRESSOES}.txt"
    csv_path.write_text(
        "\n".join(expressoes.linhas_do_csv(selecionados)) + "\n",
        encoding="utf-8", newline="\n")
    linhas_txt = expressoes.linhas_do_txt(selecionados)
    txt_path.write_text("".join(f"{linha}\n" for linha in linhas_txt),
                        encoding="utf-8", newline="\n")
    contagens = " e ".join(f"{len(por_tamanho[n])} {NOMES_DOS_NGRAMAS[n]}"
                           for n in expressoes.TAMANHOS_DOS_CANDIDATOS)
    print(f"Candidatos a expressão -> {csv_path} e {txt_path}")
    print(f"  {contagens}, frequência mínima {min_freq}, até {top} de cada")
    if not selecionados:
        print(f">>> AVISO: nenhum candidato chega à frequência mínima "
              f"{min_freq}; o CSV saiu só com o cabeçalho e o TXT vazio.")
    print(">>> AVISO: os candidatos são vocabulário do corpus e podem trazer "
          "nome próprio que escapou da anonimização. Revise a lista antes de "
          "usá-la no --expressions.")


def _numero(
    linha: dict[str, str], coluna: str, caminho: Path,
    tipo: type[int] | type[float] = int,
) -> int | float:
    """Converte uma célula de CSV em número.

    Args:
        linha: registro lido por ``_ler_tabela``.
        coluna: coluna da célula.
        caminho: arquivo de onde a linha veio, para a mensagem.
        tipo: ``int`` ou ``float``.

    Returns:
        O valor convertido.

    Raises:
        CorpusImportError: a célula não é número. A mensagem dá a coluna e o
            arquivo, sem o valor da célula.
    """
    try:
        return tipo(linha[coluna])
    except (TypeError, ValueError) as erro:
        raise CorpusImportError(
            f"valor não numérico na coluna {coluna} de {caminho}") from erro


def _ler_insumos_do_resumo(
    prepared: Path,
) -> tuple[dict[int, list[tuple[str, str]]], dict[int, list[str]]]:
    """Lê da pasta preparada as UCEs e os termos de cada classe da CHD.

    Args:
        prepared: pasta preparada, com a CHD feita.

    Returns:
        (``uce_id``, texto) das UCEs de cada classe maior que 0, na ordem do
        ``uce_texts.csv``, e os termos do tema de cada classe
        (``resumo.termos_do_tema``). Classe sem forma positiva que entre no
        rótulo fica com a lista vazia.

    Raises:
        ChdError: sem o ``chd/chd_classes.csv`` ou o
            ``chd/characteristic_terms.csv``.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: sem o ``uce_texts.csv``, com coluna faltando, com
            célula não numérica onde se espera número ou com UCE de classe
            sem texto. A mensagem dá só a contagem, a coluna ou o arquivo.
    """
    chd = prepared / "chd"
    for nome in (ARQUIVO_DAS_CLASSES, ARQUIVO_DOS_TERMOS):
        if not (chd / nome).is_file():
            raise ChdError(f"o resumo requer a Parte 2 (run_chd.py): "
                           f"falta {chd / nome}")
    textos = prepared / ARQUIVO_DOS_TEXTOS
    if not textos.is_file():
        raise CorpusImportError(f"o resumo requer a preparação: falta {textos}")
    exigir_chd_atual(prepared)
    caminho_classes = chd / ARQUIVO_DAS_CLASSES
    classes = {
        linha["uce_id"]: int(_numero(linha, COLUNA_DA_CLASSE, caminho_classes))
        for linha in _ler_tabela(caminho_classes, ("uce_id", COLUNA_DA_CLASSE))
    }
    linhas_textos = _ler_tabela(textos, ("uce_id", "texto"))
    com_texto = {linha["uce_id"] for linha in linhas_textos}
    sem_texto = sum(c > 0 and u not in com_texto for u, c in classes.items())
    if sem_texto:
        raise CorpusImportError(
            f"{sem_texto} UCEs das classes do chd/{ARQUIVO_DAS_CLASSES} sem "
            f"texto no {ARQUIVO_DOS_TEXTOS}. A CHD pode ser de outra preparação.")
    uces: dict[int, list[tuple[str, str]]] = {
        c: [] for c in sorted(set(classes.values())) if c > 0}
    for linha in linhas_textos:
        classe = classes.get(linha["uce_id"], 0)
        if classe > 0:
            uces[classe].append((linha["uce_id"], linha["texto"]))
    caracteristicos = _ler_perfis_da_chd(chd / ARQUIVO_DOS_TERMOS)
    termos = {c: resumo.termos_do_tema(caracteristicos.get(c, [])) for c in uces}
    return uces, termos


def _ler_classes_da_chd(caminho: Path) -> set[int]:
    """Classes da CHD na coluna ``classe_py`` do ``chd/chd_classes.csv``.

    Args:
        caminho: o ``chd_classes.csv``.

    Returns:
        As classes que aparecem, a 0 inclusive.

    Raises:
        CorpusImportError: coluna faltando ou célula não numérica.
    """
    return {int(_numero(linha, COLUNA_DA_CLASSE, caminho))
            for linha in _ler_tabela(caminho, (COLUNA_DA_CLASSE,))}


def _ler_perfis_da_chd(caminho: Path) -> dict[int, list[CharacteristicTerm]]:
    """Lê o perfil de cada classe do ``chd/characteristic_terms.csv``.

    Args:
        caminho: o ``characteristic_terms.csv``.

    Returns:
        As formas características de cada classe, dos dois sinais, na ordem
        do arquivo.

    Raises:
        CorpusImportError: coluna faltando ou célula não numérica onde se
            espera número. A mensagem dá a coluna e o arquivo.
    """
    perfis: dict[int, list[CharacteristicTerm]] = {}
    for linha in _ler_tabela(caminho, COLUNAS_DOS_TERMOS):
        perfis.setdefault(int(_numero(linha, "classe", caminho)), []).append(
            CharacteristicTerm(
                form=linha["forma"],
                chi2=float(_numero(linha, "qui2", caminho, float)),
                sign=linha["sinal"],
                n_in_class=int(_numero(linha, "n_classe", caminho)),
                n_total=int(_numero(linha, "n_total", caminho))))
    return perfis


def do_resumo(prepared: Path, out_dir: Path, n_frases: int) -> None:
    """Grava as frases representativas de cada classe da CHD.

    Lê os CSV da CHD e o ``uce_texts.csv`` antes do dicionário: sem a CHD,
    nada é relido nem gravado. O dicionário e o corpus entram só para os
    lemas ativos de cada frase, com o estado do lema da preparação (RN-11).
    Tudo é calculado antes de criar a pasta ``extras``. O console mostra o
    caminho e as contagens, nunca uma frase.

    Args:
        prepared: pasta preparada, com a CHD feita.
        out_dir: pasta ``extras``.
        n_frases: frases gravadas por classe.

    Raises:
        ChdError: sem a CHD.
        CorpusImportError: preparação incompleta ou de outra CHD.
        ConfigError: ``n_frases`` menor que 1.
    """
    uces, termos = _ler_insumos_do_resumo(prepared)
    _, processor, _ = _load(prepared)

    def _lematizar(frase: str) -> list[str]:
        return [processor.lemma(t) for t in text_tokens(frase, processor)
                if processor.is_active(t)]

    blocos, contagens, avisos = [], [], []
    for classe, uces_da_classe in uces.items():
        if not termos[classe]:
            avisos.append(f"classe {classe} sem termo do tema (forma positiva "
                          "que entre no rótulo); a classe ficou fora do resumo.")
            continue
        candidatas = resumo.montar_candidatas(uces_da_classe, _lematizar)
        if not candidatas:
            avisos.append(f"classe {classe} sem frase candidata (frase com lema "
                          "ativo); a classe ficou fora do resumo.")
            continue
        escolhidas = resumo.selecionar_frases(
            resumo.pontuar_frases(candidatas, termos[classe]), n_frases)
        blocos.append((classe, escolhidas))
        contagens.append(f"  classe {classe}: {len(uces_da_classe)} UCEs, "
                         f"{len(candidatas)} frases candidatas, "
                         f"{len(escolhidas)} gravadas, "
                         f"{len(termos[classe])} termos do tema")
    abrir_pasta(out_dir, "extras", "resumo")
    caminho = out_dir / ARQUIVO_DO_RESUMO
    caminho.write_text(resumo.texto_do_csv(blocos), encoding="utf-8", newline="\n")
    print(f"Resumo extrativo por classe -> {caminho} (até {n_frases} frases "
          "por classe)")
    for linha in contagens:
        print(linha)
    for aviso in avisos:
        print(f">>> AVISO: {aviso}")
    print(f">>> AVISO: o {ARQUIVO_DO_RESUMO} contém o texto do corpus. "
          "Não o versione nem o compartilhe.")


def _formas_da_matriz(prepared: Path) -> set[str]:
    """Formas da matriz, da coluna ``forme`` do ``forms.csv`` da preparação.

    Args:
        prepared: pasta preparada.

    Returns:
        As formas.

    Raises:
        CorpusImportError: sem o ``forms.csv`` ou sem a coluna ``forme``.
    """
    caminho = prepared / ARQUIVO_DAS_FORMAS
    if not caminho.is_file():
        raise CorpusImportError(
            f"os conceitos requerem a preparação: falta {caminho}")
    return {linha[COLUNA_DA_FORMA] for linha in _ler_tabela(
        caminho, (COLUNA_DA_FORMA,))}


def _contagem(numeros: tuple[int, ...], singular: str, plural: str) -> str:
    """``1 termo (linha 4)`` ou ``2 termos (linhas 4, 6)``."""
    if len(numeros) == 1:
        return f"1 {singular} (linha {numeros[0]})"
    return f"{len(numeros)} {plural} (linhas {', '.join(map(str, numeros))})"


def do_conceitos(
    prepared: Path, out_dir: Path, caminho: str | None, janela: int,
    avisos: list[str],
) -> None:
    """Grava a frequência e a rede de conceitos de um dicionário manual.

    Lê o dicionário e as formas da matriz antes do corpus. Cada termo vira a
    forma da matriz como no ``--query`` das associações, e a sequência de
    cada UCE é a dos lemas ativos, com o estado do lema da preparação
    (RN-11). Tudo é calculado antes de criar a pasta ``extras``: com erro,
    nada é gravado. O console mostra caminhos, contagens e números de linha
    do dicionário, nunca um termo, um conceito ou texto de UCE.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        caminho: o ``--conceitos``, CSV ``conceito;termo``.
        janela: o ``--janela``, em lemas.
        avisos: recebe os avisos das figuras, para o manifesto.

    Raises:
        ConfigError: sem ``--conceitos``, janela menor que 2, dicionário
            ilegível ou inválido, forma em dois conceitos ou nenhum termo na
            matriz.
        CorpusImportError: sem o ``forms.csv``.
    """
    if not caminho:
        raise ConfigError("informe --conceitos com o arquivo conceito;termo")
    conceitos.validar_janela(janela)
    termos = conceitos.ler_dicionario(caminho)
    vocabulario = _formas_da_matriz(prepared)
    info, processor, ucis = _load(prepared)
    resolvido = conceitos.resolver_dicionario(
        termos, lambda termo: processor.lemma(processor.query_form(termo)),
        vocabulario)
    sequencias = [uce.active_lemmas for uce in _segment(ucis, processor, info)]
    rede = conceitos.analisar_conceitos(
        sequencias, resolvido.conceito_da_forma, janela)
    abrir_pasta(out_dir, "extras", "conceitos")
    caminhos = [out_dir / nome for nome in (
        ARQUIVO_DA_FREQUENCIA_DOS_CONCEITOS, ARQUIVO_DAS_ARESTAS_DOS_CONCEITOS,
        ARQUIVO_DO_GRAFO_DOS_CONCEITOS)]
    textos = (conceitos.texto_da_frequencia(rede), conceitos.texto_das_arestas(rede),
              texto_gexf(conceitos.grafo_dos_conceitos(rede)))
    for destino, texto in zip(caminhos, textos):
        destino.write_text(texto, encoding="utf-8", newline="\n")
    print(f"Conceitos com dicionário -> {caminhos[0]}, {caminhos[1]} e "
          f"{caminhos[2]}")
    print(f"  {len(rede.frequencias)} conceitos com "
          f"{len(resolvido.conceito_da_forma)} formas da matriz, "
          f"{len(rede.arestas)} pares, {rede.n_janelas} janelas de {janela} "
          f"lemas em {rede.n_uces} UCEs")
    if resolvido.linhas_fora:
        print(f">>> AVISO: {_contagem(resolvido.linhas_fora, 'termo', 'termos')}"
              " do dicionário fora da matriz; a análise segue sem eles.")
    if resolvido.conceitos_fora:
        print(">>> AVISO: "
              f"{_contagem(resolvido.conceitos_fora, 'conceito', 'conceitos')}"
              " sem termo na matriz; ficaram fora da análise.")
    if not rede.arestas:
        print(f">>> AVISO: nenhum par de conceitos dividiu uma janela de {janela} "
              "lemas; o CSV das arestas saiu só com o cabeçalho e o GEXF sem "
              "aresta.")
    _avisar_sem_figura(avisos, figuras_palavras.figura_da_frequencia_dos_conceitos(
        out_dir / FIGURA_DA_FREQUENCIA_DOS_CONCEITOS, rede,
        [t.conceito for t in termos if t.linha in resolvido.conceitos_fora]))
    _avisar_sem_figura(avisos, figuras_palavras.figura_da_rede_dos_conceitos(
        out_dir / FIGURA_DA_REDE_DOS_CONCEITOS, rede, janela))


def _nfc(texto: str) -> str:
    """O texto em NFC, a normalização das formas e dos metadados (RN-01)."""
    return unicodedata.normalize(keyness.NORMALIZACAO, texto)


def _nome_do_alvo(
    classe: int | None, variavel: str | None, valor: str | None,
) -> tuple[str, str]:
    """Confere o alvo do keyness e dá o nome do arquivo e o rótulo.

    Args:
        classe: o ``--classe``.
        variavel: o ``--variavel``.
        valor: o ``--valor``.

    Returns:
        O nome do CSV e do manifesto sem a extensão
        (``keyness_<nome seguro do alvo>``) e o rótulo do alvo no console
        (``classe K`` ou ``variavel=valor``, em NFC).

    Raises:
        ConfigError: nenhum alvo, os dois alvos, ou variável sem valor (ou
            valor sem variável, ou um dos dois vazio).
    """
    por_variavel = variavel is not None or valor is not None
    if (classe is not None) == por_variavel:
        raise ConfigError("informe um alvo só: --classe K, ou --variavel NOME "
                          "com --valor V")
    if classe is not None:
        return f"{PREFIXO_DO_KEYNESS}_classe_{classe}", f"classe {classe}"
    if not variavel or not valor:
        raise ConfigError("o alvo por variável pede --variavel e --valor, "
                          "os dois preenchidos")
    variavel, valor = _nfc(variavel), _nfc(valor)
    alvo = nome_seguro(f"{variavel}_{valor}", maximo=None)
    return cortar_nome(f"{PREFIXO_DO_KEYNESS}_{alvo}"), f"{variavel}={valor}"


def _ler_uces_e_formas_da_matriz(prepared: Path) -> tuple[list[str], list[str]]:
    """UCEs (linhas) e formas (colunas) do ``dtm.csv``, sem ler os valores.

    Args:
        prepared: pasta preparada.

    Returns:
        Os ``uce_id`` das linhas e as formas das colunas, na ordem do arquivo.

    Raises:
        CorpusImportError: sem o ``dtm.csv``.
    """
    caminho = prepared / ARQUIVO_DA_MATRIZ
    if not caminho.is_file():
        raise CorpusImportError(f"o keyness requer a preparação: falta {caminho}")
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        leitor = csv.reader(arquivo, delimiter=";")
        formas = next(leitor, [])[1:]
        return [linha[0] for linha in leitor if linha], formas


def _partes_por_classe(
    prepared: Path, classe: int, uces: list[str],
) -> tuple[set[str], set[str]]:
    """Alvo (UCEs da classe) e referência (as outras, classe 0 inclusive).

    Args:
        prepared: pasta preparada, com a CHD feita.
        classe: a classe do alvo.
        uces: UCEs da matriz.

    Returns:
        O alvo e a referência.

    Raises:
        ChdError: sem o ``chd/chd_classes.csv``.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: coluna faltando ou classe não numérica.
    """
    caminho = prepared / "chd" / ARQUIVO_DAS_CLASSES
    if not caminho.is_file():
        raise ChdError(f"o keyness por classe requer a Parte 2 (run_chd.py): "
                       f"falta {caminho}")
    exigir_chd_atual(prepared)
    classes = {
        linha["uce_id"]: int(_numero(linha, COLUNA_DA_CLASSE, caminho))
        for linha in _ler_tabela(caminho, ("uce_id", COLUNA_DA_CLASSE))
    }
    alvo = {u for u in uces if classes[u] == classe}
    return alvo, set(uces) - alvo


def _partes_por_variavel(
    prepared: Path, variavel: str, valor: str, uces: list[str],
) -> tuple[set[str], set[str], list[str]]:
    """Alvo (UCEs com a variável igual ao valor) e referência (outro valor).

    Variável, valor e células do ``uce_meta.csv`` são comparados em NFC.

    Args:
        prepared: pasta preparada.
        variavel: o ``--variavel``.
        valor: o ``--valor``.
        uces: UCEs da matriz.

    Returns:
        O alvo, a referência e os avisos, sem o marcador ``>>>``. UCE da
        matriz com valor vazio (ou fora do ``uce_meta.csv``) fica fora das
        duas partes.

    Raises:
        CorpusImportError: sem o ``uce_meta.csv`` ou sem a coluna ``uce_id``.
        ConfigError: a variável não é coluna de variável do ``uce_meta.csv``.
    """
    caminho = prepared / ARQUIVO_DO_META
    if not caminho.is_file():
        raise CorpusImportError(f"o keyness requer a preparação: falta {caminho}")
    linhas = _ler_tabela(caminho, ("uce_id",))
    colunas = {_nfc(coluna): coluna for coluna in (linhas[0] if linhas else {})
               if coluna not in COLUNAS_FIXAS_DO_META}
    if _nfc(variavel) not in colunas:
        raise ConfigError(f"a variável {_nfc(variavel)!r} não é coluna de "
                          f"variável do {caminho}")
    coluna, pedido = colunas[_nfc(variavel)], _nfc(valor)
    valores = {linha["uce_id"]: _nfc(linha[coluna] or "") for linha in linhas}
    alvo = {u for u in uces if valores.get(u) == pedido}
    referencia = {u for u in uces if valores.get(u) and valores[u] != pedido}
    sem_valor = sum(not valores.get(u) for u in uces)
    avisos = []
    if sem_valor:
        avisos.append(f"{sem_valor} UCEs da matriz sem valor de {_nfc(variavel)} "
                      "ficaram fora do alvo e da referência.")
    return alvo, referencia, avisos


def _ocorrencias_das_partes(
    prepared: Path, formas: list[str], alvo: set[str], referencia: set[str],
) -> tuple[dict[str, int], dict[str, int]]:
    """Recontagem das formas da matriz em cada parte, pela preparação.

    Relê o corpus e o dicionário com o estado do lema da preparação (RN-11)
    e conta as ocorrências dos lemas ativos de cada UCE sobre o vocabulário
    da matriz (``build_count_matrix``).

    Args:
        prepared: pasta preparada.
        formas: vocabulário da matriz.
        alvo: UCEs do alvo.
        referencia: UCEs da referência.

    Returns:
        As ocorrências de cada forma no alvo e na referência.

    Raises:
        CorpusImportError: UCE de uma parte que a resegmentação não produz.
    """
    info, processor, ucis = _load(prepared)
    partes = alvo | referencia
    uces = [u for u in _segment(ucis, processor, info) if u.uce_id in partes]
    contagens, ordem = build_count_matrix(uces, formas, level="uce")
    faltam = len(partes - set(ordem))
    if faltam:
        raise CorpusImportError(
            f"{faltam} UCEs da matriz não aparecem na resegmentação do corpus. "
            "A preparação pode ser de outro corpus ou de outro dicionário.")
    no_alvo = np.array([u in alvo for u in ordem], dtype=bool)
    soma_alvo = contagens[no_alvo].sum(axis=0)
    soma_referencia = contagens[~no_alvo].sum(axis=0)
    return ({f: int(n) for f, n in zip(formas, soma_alvo)},
            {f: int(n) for f, n in zip(formas, soma_referencia)})


def _outro_alvo_no_mesmo_nome(
    prepared: Path, nome: str, args: argparse.Namespace,
) -> bool:
    """Se o manifesto já gravado com este nome é de outro alvo.

    Alvos diferentes podem dar o mesmo nome seguro (``F`` e ``f``,
    ``família`` e ``familia``), e a chamada nova regrava o CSV e o manifesto.

    Args:
        prepared: pasta preparada.
        nome: nome do CSV e do manifesto, sem a extensão.
        args: argumentos da chamada, com o alvo em NFC.

    Returns:
        True quando o manifesto existe, é legível e traz outra classe,
        variável ou valor. Manifesto ausente ou ilegível dá False.
    """
    caminho = prepared / manifesto.caminho_relativo_manifesto("extras", nome)
    try:
        anterior = json.loads(caminho.read_text(encoding="utf-8"))["parametros"]
    except (OSError, ValueError, KeyError, TypeError):
        return False

    def _texto(valor: object) -> object:
        return _nfc(valor) if isinstance(valor, str) else valor

    return any(_texto(anterior.get(opcao)) != getattr(args, opcao)
               for opcao in ("classe", "variavel", "valor"))


def do_keyness(
    prepared: Path, out_dir: Path, args: argparse.Namespace,
    avisos_da_etapa: list[str],
) -> list[str]:
    """Grava o keyness do alvo contra a referência (o resto da matriz).

    Confere o alvo e as opções e lê a matriz e a CHD (ou o ``uce_meta.csv``)
    antes do dicionário. A recontagem relê o corpus. Tudo é calculado antes
    de criar a pasta ``extras``: com erro, nada é gravado. O console mostra
    caminhos, contagens e formas, nunca texto de UCE.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        args: argumentos da linha de comando, já com os padrões.
        avisos_da_etapa: recebe o aviso da figura, para o manifesto.

    Returns:
        A variante do manifesto, igual ao nome do CSV sem a extensão.

    Raises:
        ConfigError: alvo inválido, opção inválida, alvo ou referência sem
            UCE ou sem token depois do corte.
        ChdError: alvo por classe sem a CHD.
        CorpusImportError: preparação incompleta ou de outro corpus.
    """
    nome, rotulo = _nome_do_alvo(args.classe, args.variavel, args.valor)
    keyness.validar_opcoes(args.medida, args.correcao, args.min_freq)
    uces, formas = _ler_uces_e_formas_da_matriz(prepared)
    if args.classe is not None:
        alvo, referencia = _partes_por_classe(prepared, args.classe, uces)
        avisos: list[str] = []
    else:
        alvo, referencia, avisos = _partes_por_variavel(
            prepared, args.variavel, args.valor, uces)
    if not alvo:
        raise ConfigError(f"o alvo {rotulo} não tem UCE da matriz")
    if not referencia:
        raise ConfigError(f"a referência não tem UCE da matriz (o alvo "
                          f"{rotulo} tem {len(alvo)})")
    n_alvo, n_referencia = _ocorrencias_das_partes(
        prepared, formas, alvo, referencia)
    resultado = keyness.calcular_keyness(
        n_alvo, n_referencia, args.medida, args.correcao, args.min_freq)
    if _outro_alvo_no_mesmo_nome(prepared, nome, args):
        avisos.append(f"o extras/{nome}.csv e o manifesto dele eram de outro "
                      "alvo com o mesmo nome de arquivo e foram regravados.")
    abrir_pasta(out_dir, "extras", nome)
    caminho = out_dir / f"{nome}.csv"
    caminho.write_text(keyness.texto_do_csv(resultado), encoding="utf-8",
                       newline="\n")
    print(f"Keyness de {rotulo} contra o resto da matriz -> {caminho}")
    print(f"  medida {args.medida}, correção {args.correcao}, frequência "
          f"mínima {args.min_freq}")
    print(f"  alvo: {len(alvo)} UCEs, {resultado.tokens_alvo} ocorrências; "
          f"referência: {len(referencia)} UCEs, {resultado.tokens_referencia} "
          f"ocorrências")
    print(f"  {len(resultado.formas)} formas no CSV, "
          f"{resultado.formas_cortadas} abaixo da frequência mínima")
    do_alvo, da_referencia = keyness.formas_do_console(resultado, args.top)
    for titulo, lista in (("do alvo", do_alvo), ("da referência", da_referencia)):
        print(f"  Formas do lado {titulo} (até {args.top}):")
        for f in lista:
            print(f"    {f.estatistica:12.4f}  {f.forma}")
    _avisar_sem_figura(avisos_da_etapa, figuras_palavras.figura_do_keyness(
        caminho.with_suffix(".png"), resultado, args.medida,
        f"da {rotulo}" if args.classe is not None
        else f"de {args.variavel} = {args.valor}"))
    for aviso in avisos:
        print(f">>> AVISO: {aviso}")
    print(">>> AVISO: as formas são vocabulário do corpus e podem trazer nome "
          "próprio que escapou da anonimização. Revise a lista antes de "
          "publicá-la.")
    return [nome]


def do_ppmi(
    prepared: Path, out_dir: Path, alpha: float, min_cooc: int, top: int,
    avisos: list[str],
) -> list[str]:
    """Grava o PPMI dos pares de formas da matriz de presença.

    Lê só o ``dtm.csv``, sem o dicionário e sem o corpus. Confere as opções
    e calcula antes de criar a pasta ``extras``: com erro, nada é gravado.
    Sem par que passe, o CSV sai só com o cabeçalho e ``>>> AVISO``. O
    console mostra o caminho, as contagens e os primeiros pares, nunca
    texto de UCE.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        alpha: expoente da suavização do contexto, em (0, 1].
        min_cooc: mínimo de UCEs com as duas formas.
        top: pares gravados.
        avisos: recebe o aviso da figura, para o manifesto.

    Returns:
        A variante do manifesto, igual ao nome do CSV sem a extensão.

    Raises:
        ConfigError: opção fora do intervalo.
        CorpusImportError: sem o ``dtm.csv`` ou com célula que não é inteiro.
        MatrixError: célula fora de 0 e 1 ou forma repetida depois da NFC.
    """
    ppmi.validar_opcoes(alpha, min_cooc, top)
    matriz, formas = _ler_matriz(prepared, "o PPMI")
    resultado = ppmi.calcular_ppmi(matriz, formas, alpha, min_cooc, top)
    abrir_pasta(out_dir, "extras", NOME_DO_PPMI)
    caminho = out_dir / f"{NOME_DO_PPMI}.csv"
    caminho.write_text(ppmi.texto_do_csv(resultado.pares), encoding="utf-8",
                       newline="\n")
    print(f"PPMI dos pares de formas -> {caminho}")
    print(f"  alpha {alpha}, coocorrência mínima {min_cooc}, até {top} pares")
    print(f"  {resultado.n_uces} UCEs, {resultado.n_formas} formas, "
          f"{resultado.pares_com_coocorrencia} pares com coocorrência, "
          f"{resultado.pares_que_passam} com PPMI > 0 na coocorrência mínima, "
          f"{len(resultado.pares)} gravados")
    for par in resultado.pares[:PARES_DO_PPMI_NO_CONSOLE]:
        print(f"  {par.ppmi:10.4f} {par.coocorrencia:6d}  "
              f"{par.forma_a} {par.forma_b}")
    if resultado.formas_sem_coocorrencia:
        print(f">>> AVISO: {resultado.formas_sem_coocorrencia} formas não "
              "coocorrem com nenhuma outra e ficam fora dos pares.")
    if not resultado.pares:
        print(f">>> AVISO: nenhum par tem PPMI > 0 e coocorrência de pelo "
              f"menos {min_cooc}; o CSV saiu só com o cabeçalho.")
    _avisar_sem_figura(avisos, figuras_palavras.figura_do_ppmi(
        caminho.with_suffix(".png"), resultado.pares))
    print(">>> AVISO: as formas são vocabulário do corpus e podem trazer nome "
          "próprio que escapou da anonimização. Revise a lista antes de "
          "publicá-la.")
    return [NOME_DO_PPMI]


def _ler_csv_da_lda(
    caminho: Path, colunas: tuple[str, ...],
) -> list[dict[str, str]]:
    """Lê um CSV da LDA com o cabeçalho exato e o número certo de células.

    Args:
        caminho: arquivo da pasta ``lda/``.
        colunas: cabeçalho exigido, na ordem.

    Returns:
        Uma linha por registro, com o cabeçalho como chave.

    Raises:
        CorpusImportError: arquivo vazio, fora do UTF-8, ilegível, com
            cabeçalho diferente (coluna faltando, a mais ou repetida) ou com
            linha de outro número de células.
    """
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            linhas = list(csv.reader(arquivo, delimiter=";"))
    except (UnicodeDecodeError, csv.Error) as erro:
        raise CorpusImportError(f"{caminho} não é um CSV UTF-8 legível") from erro
    if not linhas or tuple(linhas[0]) != colunas:
        raise CorpusImportError(
            f"{caminho} precisa do cabeçalho {';'.join(colunas)}")
    tortas = sum(len(linha) != len(colunas) for linha in linhas[1:])
    if tortas:
        raise CorpusImportError(
            f"{caminho} tem {tortas} linha(s) sem {len(colunas)} células")
    return [dict(zip(colunas, linha)) for linha in linhas[1:]]


def _tokens_da_lda(caminho: Path, formas: tuple[str, ...]) -> dict[str, int]:
    """Tokens ativos de cada documento, pela matriz que a LDA recebeu.

    Args:
        caminho: ``lda/_counts.csv`` (documento x forma, com o ``doc_id``
            na primeira coluna).
        formas: formas do phi, em NFC.

    Returns:
        A soma da linha de cada documento.

    Raises:
        CorpusImportError: arquivo vazio, ilegível ou com célula que não é
            inteiro.
        MatrixError: forma repetida (depois da NFC), formas diferentes das
            do phi, documento repetido ou contagem negativa.
    """
    try:
        with caminho.open(encoding="utf-8", newline="") as arquivo:
            cabecalho, *linhas = list(csv.reader(arquivo, delimiter=";"))
    except (UnicodeDecodeError, csv.Error, ValueError) as erro:
        # ValueError: arquivo vazio, sem cabeçalho para desempacotar
        raise CorpusImportError(f"{caminho} não é um CSV legível") from erro
    nomes = [_nfc(forma) for forma in cabecalho[1:]]
    if len(set(nomes)) != len(nomes):
        raise MatrixError(f"{caminho} tem a mesma forma em mais de uma coluna")
    if set(nomes) != set(formas):
        raise MatrixError(f"as formas de {caminho} não são as do "
                          f"{ARQUIVO_DO_PHI}; a LDA parece de outra rodada")
    tokens: dict[str, int] = {}
    for linha in linhas:
        if len(linha) != len(cabecalho):
            raise CorpusImportError(
                f"{caminho} tem linha sem {len(cabecalho)} células")
        try:
            contagens = [int(celula) for celula in linha[1:]]
        except ValueError as erro:
            raise CorpusImportError(
                f"{caminho} tem célula que não é número inteiro") from erro
        if any(c < 0 for c in contagens):
            raise MatrixError(f"{caminho} tem contagem negativa")
        if linha[0] in tokens:
            raise MatrixError(f"{caminho} repete um documento")
        tokens[linha[0]] = sum(contagens)
    return tokens


def _comparacao_da_lda(prepared: Path) -> dict[str, object]:
    """Lê o ``lda/lda_comparison.json`` e confere o nível.

    Args:
        prepared: pasta preparada, com a LDA feita.

    Returns:
        O conteúdo do JSON.

    Raises:
        CorpusImportError: JSON ilegível ou sem nível conhecido.
    """
    caminho = prepared / PASTA_DA_LDA / ARQUIVO_DA_COMPARACAO_DA_LDA
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, ValueError) as erro:
        raise CorpusImportError(f"{caminho} não é um JSON legível") from erro
    if not isinstance(dados, dict) or dados.get("level") not in NIVEIS_DA_LDA:
        raise CorpusImportError(
            f"{caminho} não traz o nível da LDA ({' ou '.join(NIVEIS_DA_LDA)})")
    return dados


def _ler_insumos_do_mapa(
    prepared: Path,
) -> tuple[lda_mapa.Phi, lda_mapa.Theta, dict[str, int], str]:
    """Lê a pasta ``lda/`` e confere que os arquivos são da mesma rodada.

    Args:
        prepared: pasta preparada, com a LDA feita.

    Returns:
        O phi, o theta, os tokens de cada documento e o nível da LDA.

    Raises:
        CorpusImportError: arquivo da LDA ausente (inclusive LDA de antes do
            phi e do theta), vazio, ilegível ou com célula não numérica.
        MatrixError: phi ou theta degenerados, ou arquivos de rodadas
            diferentes (K, número de documentos ou formas).
    """
    lda = prepared / PASTA_DA_LDA
    for nome in (ARQUIVO_DO_PHI, ARQUIVO_DO_THETA, ARQUIVO_DAS_CONTAGENS_DA_LDA,
                 ARQUIVO_DA_COMPARACAO_DA_LDA):
        if not (lda / nome).is_file():
            raise CorpusImportError(
                f"o mapa entre tópicos requer a LDA (run_lda.py): falta "
                f"{lda / nome}. Uma LDA de antes desta versão não grava o phi "
                "e o theta: rode o run_lda.py de novo.")
    caminho_phi, caminho_theta = lda / ARQUIVO_DO_PHI, lda / ARQUIVO_DO_THETA
    phi = lda_mapa.montar_phi(
        (int(_numero(r, "topico", caminho_phi)), r["forma"],
         float(_numero(r, "peso", caminho_phi, float)))
        for r in _ler_csv_da_lda(caminho_phi, COLUNAS_DO_PHI))
    theta = lda_mapa.montar_theta(
        ((r["doc_id"], int(_numero(r, "topico", caminho_theta)),
          float(_numero(r, "peso", caminho_theta, float)))
         for r in _ler_csv_da_lda(caminho_theta, COLUNAS_DO_THETA)),
        phi.topicos)
    tokens = _tokens_da_lda(lda / ARQUIVO_DAS_CONTAGENS_DA_LDA, phi.formas)
    comparacao = _comparacao_da_lda(prepared)
    if (comparacao.get("k") != len(phi.topicos)
            or comparacao.get("n_docs") != len(theta.documentos)):
        raise MatrixError(
            f"o {ARQUIVO_DA_COMPARACAO_DA_LDA} não tem o K e o número de "
            f"documentos do {ARQUIVO_DO_PHI} e do {ARQUIVO_DO_THETA}; a LDA "
            "parece de outra rodada")
    return phi, theta, tokens, str(comparacao["level"])


def _exigir_lda_atual(prepared: Path, nivel: str) -> None:
    """Para o mapa quando a LDA da pasta não é da preparação atual.

    Vale a impressão da preparação que a LDA registrou no manifesto (ver
    ``situacao_etapas.explicar_diferenca``). A comparação das matrizes dá o
    motivo. Na pasta de versão anterior, sem a impressão, vale também a data.

    Args:
        prepared: pasta preparada, com a LDA já conferida por
            ``_ler_insumos_do_mapa``.
        nivel: nível da LDA, ``uce`` ou ``uci``.

    Raises:
        CorpusImportError: sem o ``dtm.csv`` ou o ``uce_meta.csv``.
        MatrixError: a LDA é de outra preparação ou não chegou ao fim. A
            mensagem não traz forma nem documento.
    """
    motivo = explicar_diferenca(
        prepared, "lda", lambda: _comparar_com_a_lda(prepared, nivel))
    if motivo == DIFERENCA_INTERROMPIDA:
        raise MatrixError(f"a LDA não serve: {motivo}. Rode de novo o run_lda.py "
                          "e depois o mapa")
    if motivo:
        raise MatrixError(f"a LDA é de outra preparação ({motivo}). Rode de novo "
                          "o run_lda.py e depois o mapa")


def _comparar_com_a_lda(prepared: Path, nivel: str) -> str | None:
    """Diz em que a matriz da LDA difere da matriz da preparação.

    Compara a matriz que a LDA recebeu (``lda/_counts.csv``) com a da
    preparação (``dtm.csv``): as formas, os documentos com alguma forma e a
    presença de cada forma em cada documento. No nível do documento, as UCEs
    do ``dtm.csv`` são somadas pelo ``uci_id`` do ``uce_meta.csv``.

    Args:
        prepared: pasta preparada, com a LDA já conferida por
            ``_ler_insumos_do_mapa``.
        nivel: nível da LDA, ``uce`` ou ``uci``.

    Returns:
        A diferença, sem forma nem documento, ou None.

    Raises:
        CorpusImportError: sem o ``dtm.csv`` ou o ``uce_meta.csv``.
    """
    dtm = _presencas(prepared / ARQUIVO_DA_MATRIZ)
    if nivel != NIVEL_DAS_FRASES:
        meta = prepared / ARQUIVO_DO_META
        if not meta.is_file():
            raise CorpusImportError(f"o mapa requer a preparação: falta {meta}")
        documento = {linha["uce_id"]: linha["uci_id"]
                     for linha in _ler_tabela(meta, ("uce_id", "uci_id"))}
        dtm = dtm.groupby(lambda uce: documento.get(uce, "")).any()
    lda = _presencas(prepared / PASTA_DA_LDA / ARQUIVO_DAS_CONTAGENS_DA_LDA)
    dtm, lda = dtm[dtm.any(axis=1)], lda[lda.any(axis=1)]
    if set(lda.columns) != set(dtm.columns):
        return "as formas não são as da matriz"
    if set(lda.index) != set(dtm.index):
        return "os documentos não são os da matriz"
    if not lda.equals(dtm.loc[lda.index, lda.columns]):
        return "os documentos não têm as formas que têm na matriz"
    return None


def _presencas(caminho: Path) -> pd.DataFrame:
    """Presença de cada forma (coluna, em NFC) em cada linha de uma matriz.

    Args:
        caminho: CSV com o identificador na primeira coluna.

    Returns:
        True onde a célula é diferente de "0".

    Raises:
        CorpusImportError: arquivo ausente, vazio ou ilegível.
    """
    if not caminho.is_file():
        raise CorpusImportError(f"o mapa requer a preparação: falta {caminho}")
    try:
        quadro = pd.read_csv(caminho, sep=";", dtype=str, encoding="utf-8",
                             header=None, keep_default_na=False)
    except ValueError as erro:
        raise CorpusImportError(
            f"{caminho} está vazio ou não é um CSV legível") from erro
    return pd.DataFrame(quadro.iloc[1:, 1:].to_numpy() != "0",
                        index=list(quadro.iloc[1:, 0]),
                        columns=[_nfc(forma) for forma in quadro.iloc[0, 1:]])


def _uces_por_topico(
    prepared: Path, theta: lda_mapa.Theta,
) -> dict[int, list[tuple[str, str]]]:
    """UCEs de cada tópico dominante, na ordem do ``uce_texts.csv``.

    Args:
        prepared: pasta preparada.
        theta: theta da LDA no nível da UCE.

    Returns:
        (``uce_id``, texto) das UCEs de cada tópico.

    Raises:
        CorpusImportError: sem o ``uce_texts.csv``, sem a coluna exigida ou
            com UCE da LDA sem texto. A mensagem dá só a contagem.
    """
    textos = prepared / ARQUIVO_DOS_TEXTOS
    if not textos.is_file():
        raise CorpusImportError(
            f"as frases do mapa requerem a preparação: falta {textos}")
    linhas = _ler_tabela(textos, ("uce_id", "texto"))
    dominante = lda_mapa.topicos_dominantes(theta)
    sem_texto = len(set(dominante) - {linha["uce_id"] for linha in linhas})
    if sem_texto:
        raise CorpusImportError(
            f"{sem_texto} UCEs da LDA sem texto no {ARQUIVO_DOS_TEXTOS}. A LDA "
            "pode ser de outra preparação.")
    uces: dict[int, list[tuple[str, str]]] = {t: [] for t in theta.topicos}
    for linha in linhas:
        if linha["uce_id"] in dominante:
            uces[dominante[linha["uce_id"]]].append(
                (linha["uce_id"], linha["texto"]))
    return uces


def _frases_do_mapa(
    prepared: Path, phi: lda_mapa.Phi, theta: lda_mapa.Theta, n_frases: int,
) -> tuple[list[tuple[int, list[resumo.FrasePontuada]]], list[str], list[str]]:
    """Frases representativas de cada tópico, pelas funções do resumo.

    Args:
        prepared: pasta preparada.
        phi: phi da LDA.
        theta: theta da LDA no nível da UCE.
        n_frases: frases gravadas por tópico.

    Returns:
        Os blocos (tópico, frases), as linhas de contagem e os avisos, só
        com números.

    Raises:
        CorpusImportError: preparação incompleta ou de outra LDA.
    """
    uces = _uces_por_topico(prepared, theta)
    _, processor, _ = _load(prepared)

    def _lematizar(frase: str) -> list[str]:
        return [processor.lemma(t) for t in text_tokens(frase, processor)
                if processor.is_active(t)]

    blocos, contagens, avisos = [], [], []
    for topico, uces_do_topico in uces.items():
        candidatas = resumo.montar_candidatas(uces_do_topico, _lematizar)
        if not candidatas:
            avisos.append(f"tópico {topico} sem frase candidata (frase com lema "
                          "ativo numa UCE do tópico); o tópico ficou fora das "
                          "frases.")
            continue
        escolhidas = resumo.selecionar_frases(resumo.pontuar_frases(
            candidatas, lda_mapa.termos_do_tema(phi, topico)), n_frases)
        blocos.append((topico, escolhidas))
        contagens.append(f"  tópico {topico}: {len(uces_do_topico)} UCEs, "
                         f"{len(candidatas)} frases candidatas, "
                         f"{len(escolhidas)} gravadas")
    return blocos, contagens, avisos


def _ler_topicos_sem_uso(prepared: Path) -> set[int]:
    """Tópicos que a LDA não usou, ou nenhum sem a tabela das palavras."""
    caminho = prepared / PASTA_DA_LDA / ARQUIVO_DAS_PALAVRAS_DA_LDA
    try:
        return achar_topicos_sem_uso(_ler_tabela(caminho, ("topico", "peso")))
    except (OSError, ValueError, CorpusImportError):
        return set()


def _desenhar_mapa_topicos(
    mapa: lda_mapa.MapaDeTopicos, caminho: Path, vazios: Collection[int] = (),
) -> None:
    """Desenha o mapa: círculo de área proporcional à proporção do tópico.

    Args:
        mapa: mapa calculado.
        caminho: arquivo PNG.
        vazios: tópicos sem uso, que saem sem as palavras.
    """
    nota = ("Área: proporção do tópico, com um tamanho mínimo para o círculo "
            "aparecer. Quanto mais longe um do outro, menos palavras os tópicos têm "
            "em comum. Eixos: coordenadas principais da divergência de "
            "Jensen-Shannon, que mede essa diferença.")
    if vazios:
        nota += " Sem uso: nenhuma palavra chega a uma ocorrência no tópico."
    pontos = np.array([(p.x, p.y) for p in mapa.pontos])
    with figuras.estilo():
        fig, ax = figuras.nova(altura=ALTURA_DO_MAPA)
        ax.axhline(0, color=figuras.LINHA, lw=0.8, zorder=0)
        ax.axvline(0, color=figuras.LINHA, lw=0.8, zorder=0)
        ax.set_xlabel("eixo 1")
        ax.set_ylabel("eixo 2")
        _por_circulos(
            fig, ax, pontos, [p.proporcao for p in mapa.pontos],
            [f"{p.topico}. {'sem uso' if p.topico in vazios else p.rotulo}"
             for p in mapa.pontos],
            [str(p.topico) for p in mapa.pontos], nota, proporcional=True)
        figuras.salvar(fig, caminho)


def limites_do_mapa(
    pontos: np.ndarray, tamanho: np.ndarray, margem: float, proporcional: bool,
) -> np.ndarray:
    """Limites dos eixos em que todo círculo cabe inteiro.

    Args:
        pontos: centro dos círculos, nas coordenadas dos eixos.
        tamanho: largura e altura do gráfico, em pontos tipográficos.
        margem: distância mínima do centro à borda, em pontos tipográficos.
        proporcional: a mesma escala nos dois eixos.

    Returns:
        Uma linha por eixo, com o começo e o fim.
    """
    faixa = np.ptp(pontos, axis=0)
    faixa = np.where(faixa > 0, faixa, faixa.max() or 1.0)
    por_ponto = faixa / (tamanho - 2 * margem)
    if proporcional:
        por_ponto = np.full(2, por_ponto.max())
    centro = (pontos.min(axis=0) + pontos.max(axis=0)) / 2
    meia = por_ponto * tamanho / 2
    return np.column_stack([centro - meia, centro + meia])


def _por_circulos(
    fig: Any, ax: Any, pontos: np.ndarray, valores: list[float],
    rotulos: list[str], numeros: list[str], nota: str,
    cruz: tuple[float, float] = (0.0, 0.0), cantos: tuple[Any, ...] = (),
    proporcional: bool = False,
) -> None:
    """Desenha um círculo por ponto, com o rótulo ao lado, e a nota.

    O rótulo que não cabe dá lugar ao número, no meio do círculo, e a nota diz
    quantos ficaram assim.

    Args:
        fig: figura, ainda com o arranjo automático.
        ax: eixos, ainda sem os limites.
        pontos: centro de cada círculo, nas coordenadas dos eixos.
        valores: valor que a área do círculo segue.
        rotulos: texto ao lado de cada círculo.
        numeros: número de cada círculo.
        nota: texto do rodapé.
        cruz: x e y das duas linhas do mapa, que ficam dentro da figura.
        cantos: textos dos cantos, que nenhum rótulo cobre.
        proporcional: a mesma escala nos dois eixos.
    """
    menor, maior = RAIOS_DO_MAPA
    maior = min(maior, maior * (CIRCULOS_FOLGADOS / len(valores)) ** 0.5)
    raios = np.maximum(
        maior * np.sqrt(np.array(valores) / (max(valores) or 1.0)), menor)
    ordem = np.argsort(-raios, kind="stable")
    pontos, raios = pontos[ordem], raios[ordem]
    ax.scatter(pontos[:, 0], pontos[:, 1], s=(2 * raios) ** 2, alpha=0.75,
               color=figuras.COR_PRINCIPAL,
               edgecolors=figuras.borda(figuras.COR_PRINCIPAL), linewidths=0.8,
               zorder=3)
    for eixo in (ax.xaxis, ax.yaxis):
        eixo.set_major_locator(figuras.MaxNLocator(6))
        figuras.usar_virgula(eixo)
    rodape = figuras.anotar(fig, nota)
    fig.canvas.draw()   # tamanho dos eixos, para os limites
    limites = limites_do_mapa(
        np.vstack([pontos, cruz]), ax.get_window_extent().size * 72 / fig.dpi,
        maior + FOLGA_DO_MAPA, proporcional)
    ax.set_xlim(*limites[0])
    ax.set_ylim(*limites[1])
    figuras.parar_arranjo(fig)
    couberam = figuras.por_rotulos(
        ax, [rotulos[i] for i in ordem], pontos, raios, [figuras.CORPO] * len(ordem),
        reservadas=[Caixa(*texto.get_window_extent().extents) for texto in cantos])
    for texto in ax.texts[len(cantos):]:   # a linha do mapa não risca o rótulo
        texto.set_bbox({"facecolor": "white", "edgecolor": "none", "pad": 0.6})
    for i, ponto, coube in zip(ordem, pontos, couberam):
        if not coube:
            ax.annotate(numeros[i], ponto, ha="center", va="center", zorder=7,
                        fontsize=figuras.CORPO_MENOR, fontweight="bold",
                        color=figuras.TINTA)
    if not all(couberam):
        rodape.set_text(f"{rodape.get_text()}\n{couberam.count(False)} só com o "
                        "número, por falta de espaço. As palavras estão na tabela.")


def do_mapa_topicos(prepared: Path, out_dir: Path, n_frases: int) -> bool:
    """Grava o mapa entre os tópicos da LDA e as frases representativas.

    Lê e confere a pasta ``lda/`` antes de tudo: sem ela, nada é relido nem
    gravado. O dicionário e o corpus entram só no nível da UCE, para os
    lemas das frases. Tudo é calculado antes de criar a pasta ``extras``. O
    console mostra caminhos, contagens e números, nunca uma frase nem um
    rótulo.

    Args:
        prepared: pasta preparada, com a LDA feita.
        out_dir: pasta ``extras``.
        n_frases: frases gravadas por tópico.

    Returns:
        Se o dicionário foi lido, o que só acontece no nível da UCE. O
        manifesto usa esta resposta, sem reler o JSON da LDA.

    Raises:
        CorpusImportError: LDA ausente ou ilegível, ou preparação incompleta.
        MatrixError: LDA degenerada, de outra rodada ou de outra preparação.
        ConfigError: o caminho do arquivo de frases é uma pasta.
    """
    phi, theta, tokens, nivel = _ler_insumos_do_mapa(prepared)
    _exigir_lda_atual(prepared, nivel)
    frases = out_dir / ARQUIVO_DAS_FRASES_DO_MAPA
    if frases.exists() and not frases.is_file():
        raise ConfigError(
            f"{frases} existe e não é um arquivo; remova ou renomeie antes de "
            "rodar o mapa")
    mapa = lda_mapa.calcular_mapa(phi, theta, tokens)
    com_frases = nivel == NIVEL_DAS_FRASES
    blocos, contagens, avisos = (
        _frases_do_mapa(prepared, phi, theta, n_frases) if com_frases
        else ([], [], []))
    abrir_pasta(out_dir, "extras", "mapa_topicos")
    caminho = out_dir / ARQUIVO_DO_MAPA
    caminho.write_text(lda_mapa.texto_do_mapa(mapa), encoding="utf-8",
                       newline="\n")
    (out_dir / ARQUIVO_DAS_DISTANCIAS_DO_MAPA).write_text(
        lda_mapa.texto_das_distancias(mapa), encoding="utf-8", newline="\n")
    _desenhar_mapa_topicos(mapa, out_dir / FIGURA_DO_MAPA,
                           _ler_topicos_sem_uso(prepared))
    apagou_frases = False
    if com_frases:
        frases.write_text(lda_mapa.texto_das_frases(blocos), encoding="utf-8",
                          newline="\n")
    elif frases.exists():
        frases.unlink()  # nunca as frases de outra rodada
        apagou_frases = True
    print(f"Mapa entre tópicos da LDA -> {caminho}")
    print(f"  {len(phi.topicos)} tópicos, {len(theta.documentos)} documentos "
          f"({nivel}), {len(mapa.distancias)} pares de tópicos")
    for ponto in mapa.pontos:
        print(f"  tópico {ponto.topico}: proporção {ponto.proporcao:.4f}, "
              f"eixo 1 {ponto.x:+.4f}, eixo 2 {ponto.y:+.4f}")
    print(f"  distâncias -> {out_dir / ARQUIVO_DAS_DISTANCIAS_DO_MAPA}")
    print(f"  figura -> {out_dir / FIGURA_DO_MAPA}")
    if com_frases:
        print(f"Frases representativas por tópico -> {frases} (até {n_frases} "
              "por tópico)")
        for linha in contagens:
            print(linha)
    for aviso in avisos:
        print(f">>> AVISO: {aviso}")
    if not com_frases:
        print(f">>> AVISO: a LDA foi ajustada no nível {nivel}; as frases "
              f"representativas pedem o nível {NIVEL_DAS_FRASES} e ficaram "
              "de fora.")
    if apagou_frases:
        print(f">>> AVISO: o {frases} de uma rodada anterior foi apagado, "
              "porque as frases não valem para esta LDA.")
    print(">>> AVISO: os rótulos do mapa são formas do corpus e podem trazer "
          "nome próprio que escapou da anonimização. Revise antes de "
          "publicar a figura.")
    if com_frases:
        print(f">>> AVISO: o {ARQUIVO_DAS_FRASES_DO_MAPA} contém o texto do "
              "corpus. Não o versione nem o compartilhe.")
    return com_frases


def _ler_matriz_do_tematico(prepared: Path) -> tuple[np.ndarray, list[str]]:
    """Lê o ``dtm.csv`` para o mapa temático, sem forma na mensagem de erro.

    Args:
        prepared: pasta preparada.

    Returns:
        A matriz e a forma de cada coluna, como ``_ler_matriz``.

    Raises:
        CorpusImportError: sem o ``dtm.csv``, com ele vazio ou ilegível, ou
            com célula que não é inteiro.
        MatrixError: com a mesma forma em mais de uma coluna. A mensagem não
            diz qual, para o console do mapa não trazer forma.
    """
    caminho = prepared / ARQUIVO_DA_MATRIZ
    try:
        return _ler_matriz(prepared, "o mapa temático")
    except MatrixError as erro:
        raise MatrixError(
            f"{caminho} tem a mesma forma em mais de uma coluna") from erro


def _saidas_do_tematico(out_dir: Path) -> tuple[Path, ...]:
    """Caminhos das saídas do mapa temático, CSV primeiro e figura no fim."""
    return tuple(out_dir / nome for nome in (
        ARQUIVO_DAS_COMUNIDADES_DO_TEMATICO, ARQUIVO_DOS_NOS_DO_TEMATICO,
        ARQUIVO_DAS_ARESTAS_DO_TEMATICO, FIGURA_DO_TEMATICO))


def _conferir_saidas_do_tematico(out_dir: Path) -> None:
    """Para quando a pasta ``extras`` ou uma saída não pode ser um arquivo.

    Args:
        out_dir: pasta ``extras``.

    Raises:
        ConfigError: ``extras`` existe e não é pasta, ou o caminho de uma
            saída existe e não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise ConfigError(f"{out_dir} existe e não é uma pasta; remova ou "
                          "renomeie antes de rodar o mapa temático")
    for caminho in _saidas_do_tematico(out_dir):
        if caminho.exists() and not caminho.is_file():
            raise ConfigError(f"{caminho} existe e não é um arquivo; remova ou "
                              "renomeie antes de rodar o mapa temático")


def _desenhar_mapa_tematico(
    mapa: mapa_tematico.MapaTematico, caminho: Path,
) -> None:
    """Desenha o diagrama estratégico: centralidade x densidade.

    Cada comunidade do diagrama é um círculo de área proporcional ao número
    de formas, com o número e o rótulo. As linhas tracejadas marcam as
    medianas, e o nome de cada quadrante fica no canto dele. Quando todos os temas
    têm a mesma centralidade ou a mesma densidade, sai a figura das barras.

    Args:
        mapa: mapa calculado.
        caminho: arquivo PNG.
    """
    comunidades = mapa.no_diagrama
    separador = mapa_tematico.SEPARADOR_DAS_FORMAS
    rotulos = [f"{c.numero}. {separador.join(c.rotulo)}" for c in comunidades]
    lados_x = situar_na_mediana([c.centralidade for c in comunidades])
    lados_y = situar_na_mediana([c.densidade for c in comunidades])
    if lados_x is None or lados_y is None:
        _desenhar_temas_empatados(comunidades, rotulos, lados_x is None,
                                  lados_y is None, caminho)
        return
    nota = (f"Área: número de palavras do tema. Linha tracejada: mediana. "
            f"{SENTIDO_DA_CENTRALIDADE} {SENTIDO_DA_DENSIDADE}")
    na_linha = [str(c.numero) for c, x, y in zip(comunidades, lados_x, lados_y)
                if not x or not y]
    if na_linha:
        nota += (f" Na linha tracejada, sem quadrante: "
                 f"{'tema' if len(na_linha) == 1 else 'temas'} {juntar(na_linha)}.")
    pontos = np.array([(c.centralidade, c.densidade) for c in comunidades])
    medianas = (mapa.mediana_centralidade, mapa.mediana_densidade)
    with figuras.estilo():
        fig, ax = figuras.nova(altura=ALTURA_DO_MAPA)
        tracejado = {"color": figuras.NEUTRO, "lw": 0.9, "ls": (0, (4, 2)), "zorder": 0}
        ax.axvline(medianas[0], **tracejado)
        ax.axhline(medianas[1], **tracejado)
        cantos = tuple(
            ax.text(x, y, nome, transform=ax.transAxes, ha=horizontal, va=vertical,
                    fontsize=figuras.CORPO + 1, fontweight="bold",
                    color=figuras.TINTA_SECUNDARIA)
            for nome, x, y, horizontal, vertical in CANTOS_DO_TEMATICO)
        ax.set_xlabel(EIXO_DA_CENTRALIDADE)
        ax.set_ylabel(EIXO_DA_DENSIDADE)
        _por_circulos(
            fig, ax, pontos, [c.n_formas for c in comunidades], rotulos,
            [str(c.numero) for c in comunidades], nota, medianas, cantos)
        # a margem dos círculos passa do zero, e as duas medidas, não
        for eixo, (inicio, fim) in (
                (ax.xaxis, ax.get_xlim()), (ax.yaxis, ax.get_ylim())):
            # marca fora dos limites esticaria o eixo depois dos rótulos postos
            eixo.set_ticks([v for v in eixo.get_majorticklocs()
                            if max(0, inicio) <= v <= fim])
        figuras.salvar(fig, caminho)


def _desenhar_temas_empatados(
    temas: Sequence[mapa_tematico.Comunidade], rotulos: Sequence[str],
    mesma_centralidade: bool, mesma_densidade: bool, caminho: Path,
) -> None:
    """Desenha uma barra por tema, com a medida que ainda os separa.

    Args:
        temas: comunidades do diagrama.
        rotulos: nome de cada uma.
        mesma_centralidade: se a centralidade é igual em todas.
        mesma_densidade: se a densidade é igual em todas.
        caminho: arquivo PNG.
    """
    iguais = [f"a mesma {nome} ({figuras.escrever_numero(valor)})"
              for nome, valor, igual in (
                  ("centralidade", temas[0].centralidade, mesma_centralidade),
                  ("densidade", temas[0].densidade, mesma_densidade)) if igual]
    if mesma_centralidade and mesma_densidade:
        medidas = [float(t.n_formas) for t in temas]
        textos = [str(t.n_formas) for t in temas]
        eixo, explica = "palavras do tema", ""
    else:
        medidas, eixo, explica = (
            ([t.densidade for t in temas], EIXO_DA_DENSIDADE, SENTIDO_DA_DENSIDADE)
            if mesma_centralidade else
            ([t.centralidade for t in temas], EIXO_DA_CENTRALIDADE,
             SENTIDO_DA_CENTRALIDADE))
        textos = [f"{figuras.escrever_numero(valor)} ({t.n_formas})"
                  for valor, t in zip(medidas, temas)]
        explica += " Entre parênteses, as palavras do tema."
    ordem = sorted(range(len(temas)), key=lambda i: -medidas[i])
    figuras.figura_de_barras(
        caminho, [figuras.Barra(rotulos[i], medidas[i], textos[i]) for i in ordem],
        eixo, f"Todos os temas têm {' e '.join(iguais)}. Sem diferença nessa medida, "
        f"o mapa não os separa em quadrantes. {explica}".rstrip(),
        largura=figuras.LARGURA_DA_PAGINA)


def do_mapa_tematico(
    prepared: Path, out_dir: Path, top: int, min_cooc: int, max_arestas: int,
    resolucao: float,
) -> None:
    """Grava o mapa temático (diagrama estratégico) da matriz de presença.

    Lê só o ``dtm.csv``, sem o dicionário e sem o corpus. Confere as opções,
    as saídas e a matriz e calcula antes de criar a pasta ``extras``: com
    erro, nada é gravado. O console mostra caminhos, contagens e medidas,
    nunca uma forma.

    Args:
        prepared: pasta preparada.
        out_dir: pasta ``extras``.
        top: formas do grafo.
        min_cooc: mínimo de UCEs com as duas formas da aresta.
        max_arestas: arestas que ficam.
        resolucao: resolução do Louvain.

    Raises:
        ConfigError: opção fora do intervalo ou caminho de saída ocupado.
        CorpusImportError: sem o ``dtm.csv`` ou com ele ilegível.
        MatrixError: matriz inválida, forma repetida, nenhuma aresta ou menos
            de 2 comunidades no diagrama.
    """
    mapa_tematico.validar_opcoes(top, min_cooc, max_arestas, resolucao)
    _conferir_saidas_do_tematico(out_dir)
    matriz, formas = _ler_matriz_do_tematico(prepared)
    mapa = mapa_tematico.calcular_mapa(matriz, formas, top, min_cooc,
                                       max_arestas, resolucao)
    abrir_pasta(out_dir, "extras", "mapa_tematico")
    comunidades, nos, arestas, figura = _saidas_do_tematico(out_dir)
    for caminho, texto in ((comunidades, mapa_tematico.texto_das_comunidades),
                           (nos, mapa_tematico.texto_dos_nos),
                           (arestas, mapa_tematico.texto_das_arestas)):
        caminho.write_text(texto(mapa), encoding="utf-8", newline="\n")
    _desenhar_mapa_tematico(mapa, figura)
    soltas = sum(c.n_formas for c in mapa.comunidades if c.quadrante is None)
    print(f"Mapa temático -> {comunidades}")
    print(f"  {mapa.n_uces} UCEs, {mapa.n_formas} formas na matriz, "
          f"{len(mapa.nos)} no grafo (até {top})")
    print(f"  {mapa.pares_na_coocorrencia_minima} pares com coocorrência de pelo "
          f"menos {min_cooc}, {len(mapa.arestas)} arestas gravadas (até "
          f"{max_arestas})")
    print(f"  Louvain do networkx, resolução {resolucao}, semente "
          f"{mapa_tematico.SEMENTE}: {len(mapa.no_diagrama)} comunidades no "
          f"diagrama, {soltas} forma(s) em comunidade de 1 forma, fora dele")
    print(f"  medianas: centralidade {mapa.mediana_centralidade:.4f}, "
          f"densidade {mapa.mediana_densidade:.4f}")
    for comunidade in mapa.no_diagrama:
        print(f"  comunidade {comunidade.numero}: {comunidade.n_formas} formas, "
              f"centralidade {comunidade.centralidade:.4f}, densidade "
              f"{comunidade.densidade:.4f}, {comunidade.quadrante}")
    print(f"  nós -> {nos}")
    print(f"  arestas -> {arestas}")
    print(f"  figura -> {figura}")
    print(">>> AVISO: os rótulos da figura e os CSV trazem formas do corpus e "
          "podem trazer nome próprio que escapou da anonimização. Revise antes "
          "de publicar.")


def _figuras_da_nuvem(
    out_dir: Path, nuvens: dict[int, list[nuvem_classes.PalavraDaNuvem]],
) -> tuple[dict[int, Path], list[Path]]:
    """Figuras a gravar e figuras de uma rodada anterior a apagar.

    Args:
        out_dir: pasta ``extras``.
        nuvens: formas de cada classe.

    Returns:
        O caminho da PNG de cada classe com forma, e os arquivos
        ``nuvem_classe_<k>.png`` que já existem e cuja classe ficou sem
        nuvem ou não existe mais.
    """
    gravar = {classe: out_dir / FIGURA_DA_NUVEM_DA_CLASSE.format(classe=classe)
              for classe, palavras in nuvens.items() if palavras}
    antigas = []
    if out_dir.is_dir():
        for caminho in sorted(out_dir.iterdir()):
            casou = PADRAO_DA_FIGURA_DA_NUVEM.fullmatch(caminho.name)
            if casou and caminho.is_file() and int(casou.group(1)) not in gravar:
                antigas.append(caminho)
    return gravar, antigas


def _conferir_saidas_da_nuvem(out_dir: Path, caminhos: list[Path]) -> None:
    """Para quando a pasta ``extras`` ou uma saída não pode ser um arquivo.

    Args:
        out_dir: pasta ``extras``.
        caminhos: saídas da nuvem por classe.

    Raises:
        ConfigError: ``extras`` existe e não é pasta, ou o caminho de uma
            saída existe e não é arquivo.
    """
    if out_dir.exists() and not out_dir.is_dir():
        raise ConfigError(f"{out_dir} existe e não é uma pasta; remova ou "
                          "renomeie antes de rodar a nuvem por classe")
    for caminho in caminhos:
        if caminho.exists() and not caminho.is_file():
            raise ConfigError(f"{caminho} existe e não é um arquivo; remova ou "
                              "renomeie antes de rodar a nuvem por classe")


def _gerar_nuvem_da_classe(
    palavras: list[nuvem_classes.PalavraDaNuvem], classe: int, total: int,
) -> Any:
    """Monta em memória a nuvem de uma classe, sem gravar.

    Mesmo desenho da nuvem global, nos tons da cor da classe. O ``max_words`` é
    o número de formas, para o ``wordcloud`` não cortar em 200 o que o CSV lista.

    Args:
        palavras: formas da classe, já em ordem.
        classe: número da classe.
        total: classes da CHD.

    Returns:
        O ``WordCloud`` já com as posições.

    Raises:
        ChdError: o ``wordcloud`` não acha espaço para desenhar (o
            ``ValueError`` dele). A mensagem dá a classe, não a forma.
    """
    try:
        return _montar_nuvem(nuvem_classes.frequencias_da_nuvem(palavras),
                             figuras.cor(classe - 1, total),
                             max_words=len(palavras))
    except ValueError as erro:
        # a mensagem do wordcloud pode trazer forma: não é repassada
        raise ChdError(f"o wordcloud não conseguiu desenhar a nuvem da classe "
                       f"{classe} ({len(palavras)} formas); reduza o --top ou "
                       "revise as formas longas do perfil") from erro


def do_nuvem_classes(
    prepared: Path, out_dir: Path, top: int, tamanho: str,
) -> None:
    """Grava a nuvem de palavras de cada classe da CHD e o CSV dos pesos.

    Lê só o ``chd/chd_classes.csv`` (as classes) e o
    ``chd/characteristic_terms.csv`` (o perfil), sem o dicionário e sem o
    corpus. Confere as opções, o perfil e as saídas, calcula e monta as
    nuvens em memória antes de criar a pasta ``extras``: com erro, nada é
    gravado. As PNG de uma rodada
    anterior de classe que ficou sem nuvem saem. O console mostra caminhos e
    contagens, nunca uma forma.

    Args:
        prepared: pasta preparada, com a CHD feita.
        out_dir: pasta ``extras``.
        top: formas de cada nuvem.
        tamanho: ``qui2`` ou ``frequencia``.

    Raises:
        ConfigError: opção inválida ou caminho de saída ocupado.
        ChdError: sem o perfil ou as classes da CHD, sem classe maior que
            0, com classe do perfil fora da CHD, sem nenhuma forma que entre,
            com forma repetida, com tamanho inválido ou sem espaço para
            desenhar uma nuvem.
        PastaPreparadaError: a CHD é de outra preparação.
        CorpusImportError: coluna faltando ou célula não numérica no perfil.
    """
    nuvem_classes.validar_opcoes(top, tamanho)
    chd = prepared / "chd"
    for nome in (ARQUIVO_DAS_CLASSES, ARQUIVO_DOS_TERMOS):
        if not (chd / nome).is_file():
            raise ChdError(f"a nuvem por classe requer a Parte 2 (run_chd.py): "
                           f"falta {chd / nome}")
    exigir_chd_atual(prepared)
    nuvens = nuvem_classes.montar_nuvens(
        _ler_perfis_da_chd(chd / ARQUIVO_DOS_TERMOS), top, tamanho,
        classes=_ler_classes_da_chd(chd / ARQUIVO_DAS_CLASSES))
    csv_path = out_dir / ARQUIVO_DA_NUVEM_POR_CLASSE
    figuras, antigas = _figuras_da_nuvem(out_dir, nuvens)
    _conferir_saidas_da_nuvem(out_dir, [csv_path, *figuras.values()])
    desenhos = {classe: _gerar_nuvem_da_classe(nuvens[classe], classe, len(nuvens))
                for classe in figuras}
    abrir_pasta(out_dir, "extras", "nuvem_classes")
    csv_path.write_text(nuvem_classes.texto_do_csv(
        {c: p for c, p in nuvens.items() if p}, tamanho),
        encoding="utf-8", newline="\n")
    for classe, caminho in figuras.items():
        desenhadas, formas = len(desenhos[classe].layout_), len(nuvens[classe])
        _gravar_nuvem(
            desenhos[classe], caminho,
            f"Classe {classe}. Tamanho: {MEDIDAS_DA_NUVEM[tamanho]}. "
            + _dizer_palavras(desenhadas, formas))
    for caminho in antigas:
        caminho.unlink()
    print(f"Nuvem por classe -> {csv_path} (tamanho pelo {tamanho}, até {top} "
          "formas por classe)")
    for classe, caminho in figuras.items():
        print(f"  classe {classe}: {len(nuvens[classe])} formas -> {caminho}")
    for classe, palavras in nuvens.items():
        if not palavras:
            print(f">>> AVISO: classe {classe} sem forma de sinal + que entre "
                  "na nuvem; a classe ficou sem PNG.")
    if antigas:
        print(f">>> AVISO: {len(antigas)} nuvens de classe de uma rodada "
              "anterior, de classe sem nuvem nesta rodada, foram apagadas.")
    print(">>> AVISO: as nuvens e o CSV trazem formas do corpus e podem trazer "
          "nome próprio que escapou da anonimização. Revise antes de publicar.")


def _variante(args: argparse.Namespace) -> str:
    """Nomeia a chamada do extras, para o manifesto não sobrescrever outro.

    Args:
        args: argumentos da linha de comando.

    Returns:
        O subcomando, com o n nos n-gramas e no YAKE e com o termo em NFC e a
        direção na árvore de palavras, como no nome do arquivo da árvore. As
        associações nomeiam o manifesto pelo foco (``do_associacoes``), e os
        candidatos a expressão pelo nome do CSV e do TXT.
    """
    if args.what in ("ngrams", "yake"):
        return f"{args.what}_n{args.n}"
    if args.what == "ngram_net":
        return _nome_da_rede_ngramas(args.n, args.indice)
    if args.what == "wordtree":
        return _nome_da_arvore(args.query, args.direction)
    if args.what == "expressoes":
        return NOME_DAS_EXPRESSOES
    if args.what == "wordcloud" and args.cores == CORES_DAS_CLASSES:
        return VARIANTE_DA_NUVEM_COLORIDA
    return args.what


def main() -> int:
    p = argparse.ArgumentParser(description="Análises complementares")
    p.add_argument("--prepared", required=True)
    p.add_argument("--what", required=True,
                   choices=["wordcloud", "ngrams", "wordtree", "heatmap", "yake",
                            "ngram_net", "corpus_colorido", "associacoes",
                            "expressoes", "resumo", "conceitos", "keyness",
                            "ppmi", "mapa_topicos", "mapa_tematico",
                            "nuvem_classes"])
    p.add_argument("--n", type=positive_int, default=2, help="n para n-gramas/YAKE")
    p.add_argument("--query", default="",
                   help="palavra-chave (wordtree); de 1 a 6 termos separados "
                        "por vírgula (associacoes)")
    p.add_argument("--direction", choices=list(extras.WORD_TREE_DIRECTIONS),
                   default=extras.WORD_TREE_BOTH,
                   help="lado da árvore de palavras: both (os dois, com o CSV "
                        "das arestas, o padrão), right (o que segue) ou left "
                        "(o que precede)")
    p.add_argument("--depth", type=positive_int, default=2)
    p.add_argument("--min-ramo", type=positive_int,
                   default=figuras_palavras.CORTE_DOS_RAMOS,
                   help="ocorrências a partir das quais o ramo entra na figura "
                        "da árvore de palavras (wordtree). O TXT e o CSV trazem "
                        "todos")
    p.add_argument("--top", type=positive_int, default=None,
                   help="formas no heatmap; n-gramas na rede (ngram_net); "
                        "colocados por foco (associacoes); candidatos de "
                        "cada tamanho (expressoes); formas de cada lado no "
                        "console (keyness); pares gravados (ppmi); formas do "
                        "grafo (mapa_tematico); formas de cada nuvem "
                        "(nuvem_classes). Padrão "
                        f"{TOP_PADRAO}, {keyness.TOP_PADRAO} no keyness, "
                        f"{ppmi.TOP_PADRAO} no ppmi, "
                        f"{mapa_tematico.TOP_PADRAO} no mapa_tematico e "
                        f"{nuvem_classes.TOP_PADRAO} no nuvem_classes")
    p.add_argument("--cores", choices=list(CORES_DA_NUVEM), default=UMA_COR,
                   help="cores da nuvem do corpus: uma só ou a da classe em que "
                        "a palavra é mais típica, que requer a CHD (wordcloud)")
    p.add_argument("--indice", choices=list(ngramas_rede.INDICES_DA_REDE),
                   default=INDICE_PADRAO_DA_REDE,
                   help="índice da rede de n-gramas (g2 só com --n 2)")
    p.add_argument("--min-freq", type=positive_int, default=None,
                   help="frequência mínima do n-grama na rede (ngram_net); "
                        "mínimo de UCEs do colocado (associacoes); "
                        "frequência mínima do candidato (expressoes); "
                        "frequência total mínima da forma (keyness). Padrão "
                        f"{ngramas_rede.MIN_FREQ_PADRAO}, e "
                        f"{keyness.MIN_FREQ_PADRAO} no keyness")
    p.add_argument("--frases", type=positive_int,
                   default=resumo.FRASES_POR_CLASSE_PADRAO,
                   help="frases gravadas por classe (resumo) ou por tópico "
                        "(mapa_topicos)")
    p.add_argument("--conceitos", default=None,
                   help="CSV conceito;termo do dicionário de conceitos "
                        "(conceitos)")
    p.add_argument("--janela", type=positive_int,
                   default=conceitos.JANELA_PADRAO,
                   help="tamanho da janela deslizante, em lemas ativos, "
                        "2 ou mais (conceitos)")
    p.add_argument("--classe", type=positive_int, default=None,
                   help="alvo do keyness: as UCEs desta classe da CHD")
    p.add_argument("--variavel", default=None,
                   help="alvo do keyness: variável do uce_meta.csv (com --valor)")
    p.add_argument("--valor", default=None,
                   help="alvo do keyness: valor da --variavel")
    p.add_argument("--medida", choices=list(keyness.MEDIDAS),
                   default=keyness.MEDIDA_PADRAO,
                   help="medida do keyness: lr (G2) ou chi2")
    p.add_argument("--correcao", choices=list(keyness.CORRECOES),
                   default=keyness.CORRECAO_PADRAO,
                   help="correção do keyness; padrao é o Yates condicional do "
                        "quanteda, williams só com --medida lr")
    p.add_argument("--alpha", type=float, default=ppmi.ALPHA_PADRAO,
                   help="expoente da suavização do contexto do PPMI, real "
                        "maior que 0 e no máximo 1 (1 = sem suavização)")
    p.add_argument("--min-cooc", type=positive_int,
                   default=ppmi.MIN_COOC_PADRAO,
                   help="mínimo de UCEs com as duas formas do par (ppmi, "
                        "mapa_tematico)")
    p.add_argument("--max-arestas", type=positive_int,
                   default=mapa_tematico.MAX_ARESTAS_PADRAO,
                   help="arestas de maior equivalência que ficam no grafo "
                        "(mapa_tematico)")
    p.add_argument("--resolucao", type=finite_float,
                   default=mapa_tematico.RESOLUCAO_PADRAO,
                   help="resolução do Louvain, real maior que 0 "
                        "(mapa_tematico)")
    p.add_argument("--tamanho", choices=list(nuvem_classes.TAMANHOS),
                   default=nuvem_classes.TAMANHO_PADRAO,
                   help="tamanho da forma na nuvem de cada classe: qui2 do "
                        "perfil ou frequencia na classe (nuvem_classes)")
    args = p.parse_args()
    avisos: list[str] = []
    if args.what == "yake" and args.top is not None:
        _avisar(avisos, "o --top não tem efeito no YAKE, que grava as "
                        f"{LIMITE_DO_YAKE} expressões de menor score.")
    args = _resolver_padroes(args)

    try:
        codigo, variantes, le_dicionario, novos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo = _registrar_manifestos(args, variantes, le_dicionario,
                                       [*avisos, *novos])
    return codigo


def _resolver_padroes(args: argparse.Namespace) -> argparse.Namespace:
    """Põe o padrão do ``--top`` e do ``--min-freq`` de cada subcomando.

    O keyness usa 20 e 3, o PPMI um ``--top`` de 200, como o labiia_lex
    1.20.1, o mapa temático um ``--top`` de 120 e a nuvem por classe um
    ``--top`` de 100. Os outros subcomandos
    seguem com 30 e 2, e o manifesto deles fica igual ao de antes. O
    ``--variavel`` e o ``--valor`` passam a NFC, e o manifesto os grava
    assim.

    Args:
        args: argumentos lidos, com None onde a opção não foi dada.

    Returns:
        Os mesmos argumentos, com os padrões no lugar de None.
    """
    do_keyness_ = args.what == "keyness"
    # o alvo do keyness em NFC, como no nome do arquivo e no manifesto
    for opcao in ("variavel", "valor"):
        if getattr(args, opcao) is not None:
            setattr(args, opcao, _nfc(getattr(args, opcao)))
    if args.top is None:
        args.top = (keyness.TOP_PADRAO if do_keyness_
                    else ppmi.TOP_PADRAO if args.what == "ppmi"
                    else mapa_tematico.TOP_PADRAO
                    if args.what == "mapa_tematico"
                    else nuvem_classes.TOP_PADRAO
                    if args.what == "nuvem_classes"
                    else TOP_PADRAO)
    if args.min_freq is None:
        args.min_freq = (keyness.MIN_FREQ_PADRAO if do_keyness_
                         else ngramas_rede.MIN_FREQ_PADRAO)
    return args


def _registrar_manifestos(
    args: argparse.Namespace, variantes: list[str], le_dicionario: bool,
    avisos: list[str],
) -> int:
    """Grava um manifesto por variante e mostra os avisos uma vez só.

    Args:
        args: argumentos da linha de comando, já com os padrões.
        variantes: nome de cada manifesto. As associações gravam um por foco.
        le_dicionario: se o subcomando carregou o dicionário.
        avisos: avisos que a análise já mostrou, gravados em cada manifesto.

    Returns:
        0, ou o código da primeira falha ao gravar um manifesto.
    """
    codigo, mostradas = 0, set()
    # o dicionário de conceitos entra por nome e SHA-256, como os do preparo
    arquivos = {"conceitos": args.conceitos} if args.what == "conceitos" else None
    for variante in variantes:
        codigo_desta, linhas = manifesto.registrar_etapa_cli(
            "extras", _parametros_do_manifesto(args), Path(args.prepared),
            variante=variante,
            le_dicionario=le_dicionario,
            arquivos=arquivos,
            avisos_da_etapa=avisos,
        )
        codigo = codigo or codigo_desta
        for linha in linhas:
            if linha not in mostradas:
                mostradas.add(linha)
                print(linha)
    return codigo


def _parametros_do_manifesto(args: argparse.Namespace) -> dict[str, object]:
    """Argumentos do manifesto, sem as opções próprias de outro subcomando.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        Os argumentos. Cada opção de ``OPCOES_PROPRIAS`` só fica no manifesto
        do subcomando que a lista, e o manifesto do run_all fica igual ao de
        antes do B3-5.
    """
    proprias = {opcao for opcoes in OPCOES_PROPRIAS.values() for opcao in opcoes}
    desta = OPCOES_PROPRIAS.get(args.what, ())
    return {chave: valor for chave, valor in vars(args).items()
            if chave not in proprias or chave in desta}


def _executar(
    args: argparse.Namespace,
) -> tuple[int, list[str], bool, list[str]]:
    """Roda a análise complementar pedida.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa, a variante de cada manifesto a gravar, se
        o dicionário foi carregado e os avisos já mostrados que vão para o
        manifesto. O mapa entre tópicos só o carrega no
        nível da UCE (frases), e os outros subcomandos seguem
        ``LEEM_O_DICIONARIO``.

    Raises:
        PastaPreparadaError: pasta inexistente, sem ``prepared.json`` ou, na
            nuvem de palavras, sem ``forms.csv``. Nada é criado.
    """
    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(
        (ARQUIVO_DAS_FORMAS,) if args.what == "wordcloud" else ()))
    if args.what == "mapa_topicos":
        # lê a LDA antes do dicionário e calcula antes de criar a pasta
        le_dicionario = do_mapa_topicos(prepared, prepared / "extras",
                                        args.frases)
        return 0, [_variante(args)], le_dicionario, []
    avisos: list[str] = []
    codigo, variantes = _executar_os_outros(args, avisos)
    return codigo, variantes, args.what in LEEM_O_DICIONARIO, avisos


def _executar_os_outros(
    args: argparse.Namespace, avisos: list[str],
) -> tuple[int, list[str]]:
    """Roda a análise complementar pedida, exceto o mapa entre tópicos.

    Args:
        args: argumentos da linha de comando, já com os padrões.
        avisos: recebe os avisos mostrados, para o manifesto.

    Returns:
        O código de saída da etapa e a variante de cada manifesto a gravar.
        O manifesto só é gravado com código 0. As associações têm um
        manifesto por foco, com o nome do CSV, e os outros subcomandos um só.
    """
    if args.what == "ngram_net":
        # erro de uso para antes de ler o dicionário e de gravar
        ngramas_rede.validar_opcoes(args.n, args.indice)
    if args.what == "wordtree":
        # a árvore casa pelo lema, como o modo padrão do KWIC
        validar_consulta(args.query or "", DEFAULT_KWIC_MODE)
    prepared = Path(args.prepared)
    out_dir = prepared / "extras"
    if args.what == "corpus_colorido":
        # lê os CSV antes de criar a pasta: sem a CHD, nada é gravado
        do_corpus_colorido(prepared, out_dir)
        return 0, [_variante(args)]
    if args.what == "associacoes":
        # calcula tudo antes de criar a pasta: com erro, nada é gravado
        return 0, do_associacoes(prepared, out_dir, args.query, args.top,
                                 args.min_freq, avisos)
    if args.what == "resumo":
        # lê a CHD antes do dicionário e calcula antes de criar a pasta
        do_resumo(prepared, out_dir, args.frases)
        return 0, [_variante(args)]
    if args.what == "conceitos":
        # lê o dicionário e a matriz antes do corpus e calcula antes de gravar
        do_conceitos(prepared, out_dir, args.conceitos, args.janela, avisos)
        return 0, [_variante(args)]
    if args.what == "keyness":
        # confere o alvo e lê a matriz antes do corpus; calcula antes de gravar
        return 0, do_keyness(prepared, out_dir, args, avisos)
    if args.what == "ppmi":
        # lê só a matriz e calcula antes de criar a pasta
        return 0, do_ppmi(prepared, out_dir, args.alpha, args.min_cooc,
                          args.top, avisos)
    if args.what == "mapa_tematico":
        # lê só a matriz e calcula antes de criar a pasta
        do_mapa_tematico(prepared, out_dir, args.top, args.min_cooc,
                         args.max_arestas, args.resolucao)
        return 0, [_variante(args)]
    if args.what == "nuvem_classes":
        # lê a CHD e monta as nuvens em memória antes de criar a pasta
        do_nuvem_classes(prepared, out_dir, args.top, args.tamanho)
        return 0, [_variante(args)]
    if args.what == "wordtree" and args.direction == extras.WORD_TREE_BOTH:
        # confere a consulta, lê o corpus e monta as duas árvores antes de
        # criar a pasta: com erro, nada é gravado
        do_wordtree_both(prepared, out_dir, args.query, args.depth, avisos,
                         args.min_ramo)
        return 0, [_variante(args)]
    if args.what == "expressoes":
        # relê o corpus e calcula antes de criar a pasta
        info, processor, ucis = _load(prepared)
        do_expressoes(out_dir, processor, ucis, info, args.top, args.min_freq)
        return 0, [_variante(args)]
    if args.what == "wordcloud":
        do_wordcloud(prepared, out_dir, args.cores)
        return 0, [_variante(args)]
    if args.what == "heatmap":
        do_heatmap(prepared, out_dir, args.top)
        return 0, [_variante(args)]
    info, processor, ucis = _load(prepared)
    # só depois de ler o dicionário e o corpus: erro neles não deixa pasta
    abrir_pasta(out_dir, "extras", _variante(args))
    if args.what == "ngrams":
        do_ngrams(prepared, out_dir, processor, ucis, info, args.n, avisos)
    elif args.what == "wordtree":
        do_wordtree(prepared, out_dir, processor, ucis, args.query,
                    args.direction, args.depth, avisos, args.min_ramo)
    elif args.what == "yake":
        do_yake(prepared, out_dir, processor, ucis, info, args.n, avisos)
    elif args.what == "ngram_net":
        do_ngram_net(prepared, out_dir, processor, ucis, info, args.n,
                     args.indice, args.top, args.min_freq)
    return 0, [_variante(args)]


if __name__ == "__main__":
    raise SystemExit(main())
