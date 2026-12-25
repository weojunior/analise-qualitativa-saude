#!/usr/bin/env python3
"""Gera um relatório HTML consolidado a partir da pasta de saída de um estudo.

Reúne a checagem do ambiente (checagem_ambiente.json, gravado pelo run_all.py),
o manifesto da preparação (manifesto_prepare.json), diagnóstico, auditoria da
preparação (auditoria_preparo.json, só contagens), CHD (classes,
palavras características, segmentos típicos), AFC, especificidades, AFC por
variável, similitude (com as formas de maior intermediação, a sensibilidade das
comunidades e as redes de uma palavra do --palavra), LDA, emoções, nuvem,
n-gramas, YAKE, conceitos do pesquisador, pares que se atraem, palavras típicas,
palavras associadas, árvore de palavras e KWIC, com as figuras embutidas (base64).
Da árvore entra a figura, e o texto inteiro fica no arquivo dela. Seções sem
arquivos são omitidas. Cada seção da preparação atual abre com uma interpretação breve
(labiialex_pipeline/interpretacao), que também sai embaixo das figuras. A etapa que não é da preparação atual fica de fora, com uma frase
no lugar (labiialex_pipeline/situacao_etapas.py), e as etapas que falharam na
rodada do run_all.py saem no alto.

Uso: python report.py --prepared OUT_DIR [--nomes-classes ARQUIVO.json]
"""

from __future__ import annotations

import argparse
import base64
import html
import io
import re
import sys
from collections.abc import Mapping
from pathlib import Path

import pandas as pd
from PIL import Image, UnidentifiedImageError

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import manifesto, situacao_etapas  # noqa: E402
from labiialex_pipeline.arquivos_de_variavel import (  # noqa: E402
    NOME_UCE_META,
    PREFIXO_AFC_DA_VARIAVEL,
    PREFIXO_ESPECIFICIDADES,
    PREFIXO_LDA,
    achar_variavel,
    ler_nomes_da_afc,
    ler_colunas,
    ler_variaveis,
    nomear_nas_emocoes,
)
from labiialex_pipeline.auditoria_preparo import (  # noqa: E402
    CHAVE_ATIVOS,
    CHAVE_EXPRESSOES,
    CHAVE_FORMAS,
    CHAVE_MOTIVOS,
    CHAVE_OCORRENCIAS,
    CHAVE_PARES,
    CHAVE_SINONIMOS,
    CHAVE_TOKENS,
    CHAVE_TOTAL,
    NOME_ARQUIVO_AUDITORIA,
    ORIGEM_LEXICO,
    ORIGEM_USUARIO,
)
from labiialex_pipeline.preprocess import (  # noqa: E402
    MOTIVO_ADVERBIO,
    MOTIVO_ANON,
    MOTIVO_DESCONHECIDA,
    MOTIVO_STOPWORD,
    MOTIVO_SUPLEMENTAR,
    MOTIVO_TAMANHO_MINIMO,
    MOTIVOS_INATIVOS,
)
from labiialex_pipeline.preflight import (  # noqa: E402
    RECORD_NAME,
    describe_record,
    record_is_clean,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ConfigError,
    PastaPreparadaError,
    PipelineError,
)
from labiialex_pipeline.interpretacao_relatorio import (  # noqa: E402
    CSS_DA_INTERPRETACAO,
    InterpretacaoDoRelatorio,
    ler_nomes_das_classes,
)
from labiialex_pipeline.kwic import (  # noqa: E402
    KWIC_FILE_PREFIX, MODO_REGEX, forma_regex, kwic_variant,
)
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.similitude import (  # noqa: E402
    COMMUNITY_ALGORITHM,
    EDGE_BETWEENNESS_ALGORITHM,
    GRAPH_TREE,
)
from labiialex_pipeline.similitude_centralidades import (  # noqa: E402
    ARQUIVO_CENTRALIDADES,
)
from labiialex_pipeline.similitude_janela import descrever_janela  # noqa: E402
from labiialex_pipeline.similitude_palavra import PREFIXO_ARQUIVO  # noqa: E402
from labiialex_pipeline.similitude_sensibilidade import (  # noqa: E402
    ARQUIVO_FORMAS,
    ARQUIVO_JSON,
)
from labiialex_pipeline.situacao_etapas import (  # noqa: E402
    ATUAL,
    FORA_DO_RELATORIO,
    VARIANTE_DO_YAKE,
    SituacaoEtapa,
)
from run_all import (  # noqa: E402
    MANIFESTO_DO_PASSO,
    PREFIXO_KWIC,
    manifesto_da_etapa,
)

#: Nome de cada linha do diagnóstico. O nome técnico vai junto, entre parênteses.
ROTULO_DO_DIAGNOSTICO = {
    "n_uci": "Documentos",
    "n_uce": "Trechos",
    "tokens_ativos": "Palavras que entram na análise",
    "proporcao_ativos": "Parte das palavras que entra, de 0 a 1",
    "vocabulario_ativo": "Formas diferentes que entram",
    "hapax_pct": "Formas que aparecem uma vez só, em %",
    "formas_retidas_min_freq": "Formas com a frequência mínima",
    "uces_retidas_pct": "Trechos com alguma dessas formas, em %",
    "mediana_formas_retidas_por_uce": "Dessas formas, quantas há num trecho (mediana)",
}
#: Ambiente e dicionário, recolhidos na tela. A impressão abre, pelo evento do
#: navegador e também pelo CSS.
DETALHES_TECNICOS = (
    "<details class='tecnicos'><summary>Detalhes técnicos</summary>{linhas}</details>"
    "<script>addEventListener('beforeprint',()=>document.querySelectorAll('details')"
    ".forEach(d=>{{d.open=true}}))</script>"
)
CSS = """
body{font-family:-apple-system,Helvetica,Arial,sans-serif;max-width:980px;margin:24px auto;
padding:0 16px;color:#1a1a1a;line-height:1.5}
h1{border-bottom:3px solid #2c7fb8;padding-bottom:6px}
h2{color:#2c7fb8;margin-top:34px;border-bottom:1px solid #ddd;padding-bottom:4px}
h3{color:#444;margin-top:20px}
table{border-collapse:collapse;margin:10px 0;font-size:13px}
th,td{border:1px solid #ccc;padding:4px 8px;text-align:left}
th{background:#eef5fa}
img{max-width:100%;border:1px solid #ddd;margin:8px 0}
.muted{color:#666;font-size:13px}
.warn{background:#fff3cd;border:1px solid #ffe69c;padding:8px 12px;border-radius:4px}
code{background:#f4f4f4;padding:1px 4px;border-radius:3px}
summary{cursor:pointer;color:#666;font-size:13px}
@media print{details::details-content{content-visibility:visible;block-size:auto}}
""" + CSS_DA_INTERPRETACAO.lstrip()

#: Cópia da figura embutida no relatório: cores (o máximo da paleta do PNG) e
#: divisor da largura, que leva os 600 dpi a 300.
CORES_NO_RELATORIO = 256
REDUCAO_NO_RELATORIO = 2
#: Aviso no lugar de uma tabela sem linhas.
EMPTY_TABLE_MSG = "Tabela sem linhas."
#: Aviso no lugar do KWIC de um termo que não aparece no corpus.
EMPTY_KWIC_MSG = "Nenhuma ocorrência do termo no corpus."
#: Erro do JSON de resultado que não dá para ler.
UNREADABLE_JSON_MSG = (
    "{arquivo} não é um objeto JSON legível. Rode de novo o {script} e depois o "
    "report.py.")
#: Valor ausente (ARI indefinido entre partições triviais) nas tabelas.
UNDEFINED_VALUE = "indefinido"
#: Contagem de comunidades da rede sem ligação.
NO_COMMUNITIES = "Sem comunidades"
#: Formas instáveis listadas na sensibilidade e vizinhos na rede da palavra.
MAX_UNSTABLE_FORMS = 10
MAX_WORD_NEIGHBORS = 20
#: Opções da rede da palavra comparadas com as da rede padrão: chave do json,
#: nome no relatório e valor quando o simi_comparison.json não traz a chave.
WORD_OPTION_FIELDS = (("index", "índice", None), ("grafo", "grafo", GRAPH_TREE),
                      ("comunidades", "comunidades", COMMUNITY_ALGORITHM),
                      ("seuil", "limiar", None),
                      ("n_forms", "formas selecionadas pelo --top", None),
                      ("janela", "janela", None))
#: Aviso da rede da palavra gravada com outras opções que a rede padrão.
WORD_OTHER_RUN_WARNING = ("a rede da palavra é de outra rodada, com opções "
                          "diferentes das da rede padrão ({fields})")
#: Aviso da forma da palavra que não está na rede padrão atual.
WORD_FORM_OUTSIDE_WARNING = ("a forma '{form}' não está entre as formas da rede "
                             "padrão (simi_nodes.csv)")
#: Casas decimais da fração por forma na lista das formas instáveis.
STABILITY_DECIMALS = 2
#: Formas de maior intermediação no relatório e casas decimais do valor.
MAX_BETWEENNESS_FORMS = 5
BETWEENNESS_DECIMALS = 4
#: Nota da tabela de rótulos da CHD (definição própria, RN-26).
CLASS_LABELS_NOTE = ("Sugestão automática pelas formas de sinal + de maior "
                     "qui-quadrado de cada classe, sem marcadores nem números. "
                     "Revise antes de dar nome à classe.")
#: Frase no lugar da etapa que não é da preparação atual (F5-01), no relatório
#: e no console.
OUTSIDE_MSG = "Fora deste relatório: {descricao}"
OUTSIDE_CONSOLE_MSG = ">>> AVISO: {titulo} fica fora do relatório: {descricao}"
#: Linha da pasta sem um manifesto da preparação que dê para ler.
SEM_CONFERENCIA_MSG = (
    "Esta pasta não tem um manifesto da preparação legível. A preparação é de "
    "versão antiga do programa, foi interrompida ou está com o arquivo "
    "estragado. O relatório não conferiu se as etapas são todas da mesma "
    "preparação. Para conferir, rode o estudo de novo.")
#: Arquivos de rodada anterior que sobraram na pasta de uma etapa atual.
LEFTOVER_MSG = "{n} arquivos de antes da preparação atual ficaram de fora ({pasta}/)."
LEFTOVER_ONE_MSG = "1 arquivo de antes da preparação atual ficou de fora ({pasta}/)."
#: Lista das etapas que falharam, no alto do relatório.
FAILED_STEPS_MSG = (
    "Etapas que não terminaram nesta rodada: {etapas}. O motivo de cada uma está "
    "na pasta logs/.")
#: Etapas depois da que foi interrompida, embaixo da lista das que falharam.
NOT_RUN_STEPS_MSG = (
    "A rodada do run_all.py parou antes do fim, e estas etapas não rodaram: "
    "{etapas}.")
PASSO_DO_RELATORIO = "relatorio"
#: Fim do nome das especificidades calculadas pelo R, que não vão ao relatório.
SUFIXO_DO_R = "_r"
#: Linha da variável dos grupos na seção do Labbé.
LABBE_VARIABLE_MSG = "Grupos da variável '{variavel}'."
#: Frase no lugar da figura do Labbé que é de outra rodada da etapa.
LABBE_SKIPPED_MSG = (
    "Fora deste relatório: a última rodada do run_labbe.py foi pulada, e a figura "
    "que está na pasta é de outra rodada. Rode de novo o run_labbe.py com uma "
    "variável de dois ou mais grupos.")
#: Sem o --by, o run_labbe.py usa "grupo" ou a primeira variável.
PREFIXO_DE_CONTAGEM = "n_"
VARIAVEL_DE_GRUPO_PADRAO = "grupo"
#: Título de cada seção de etapa.
TITULO_CHD = "2. Classificação Hierárquica Descendente (Reinert)"
TITULO_AFC = "3. Análise Fatorial de Correspondência e especificidades"
TITULO_SIMI = "4. Análise de similitude"
TITULO_LDA = "5. Modelagem de tópicos (LDA)"
TITULO_LABBE = "6. Distância intertextual de Labbé (entre grupos)"
TITULO_EMOCOES = "7. Emoções (NRC)"
TITULO_EXTRAS = "8. Análises complementares"
TITULO_EMBEDDINGS = "10. Tópicos por sentido (embeddings)"
TITULO_DA_ETAPA = {
    "chd": TITULO_CHD, "afc_spec": TITULO_AFC, "simi": TITULO_SIMI,
    "lda": TITULO_LDA, "labbe": TITULO_LABBE, "emotions": TITULO_EMOCOES,
    "embeddings": TITULO_EMBEDDINGS,
}
#: Título de cada variante do run_extras.py que o relatório mostra.
TITULO_DO_EXTRA = {
    "wordcloud": "Nuvem de palavras",
    "wordcloud_classes": "Nuvem de palavras nas cores das classes",
    "heatmap": "Heatmap das formas por classe",
    "ngrams_n2": "Bigramas",
    "ngrams_n3": "Trigramas",
    VARIANTE_DO_YAKE: "YAKE (termos-chave)",
    "conceitos": "Conceitos do pesquisador",
    "ppmi_pares": "Pares que se atraem (PPMI)",
}
PREFIXO_DAS_ASSOCIACOES = "associacoes_"
PREFIXO_DA_ARVORE = "wordtree_"
#: Começo do nome das variantes que mudam com o pedido, na ordem do relatório,
#: e o título de cada uma, com o que foi pedido.
TITULO_DOS_PEDIDOS = {
    situacao_etapas.PREFIXO_DO_KEYNESS: "Palavras típicas {pedido}",
    PREFIXO_DAS_ASSOCIACOES: 'Palavras associadas a "{pedido}"',
    PREFIXO_DA_ARVORE: 'Árvore de palavras de "{pedido}"{lado}',
}
#: O que o título da árvore de um lado só acrescenta à palavra buscada.
LADO_DA_ARVORE = {"right": " (o que vem depois)", "left": " (o que vem antes)"}
#: Teto de linhas de cada classe ou modalidade. Nas palavras características,
#: as de sinal + vêm antes das de sinal -. Todo grupo aparece no relatório.
TERMOS_POR_CLASSE = 15
SEGMENTOS_POR_CLASSE = 10
FORMAS_POR_MODALIDADE = 10
#: Colunas de grupo dos CSV e o nome do grupo na nota do corte.
COLUNA_DA_CLASSE = "classe"
#: Coluna do nome que a pessoa deu à classe, na tabela dos rótulos.
COLUNA_DO_NOME = "nome dado"
COLUNA_DA_MODALIDADE = "part"
#: Coluna do lado nas palavras típicas e a do sinal nas associadas.
COLUNA_DO_LADO = "lado"
COLUNA_DO_SINAL = "sinal"
NOME_DO_GRUPO = {COLUNA_DA_CLASSE: "classe", COLUNA_DA_MODALIDADE: "modalidade",
                 COLUNA_DO_LADO: "lado", COLUNA_DO_SINAL: "sinal"}
#: Teto de linhas das tabelas sem grupo.
NGRAMAS_MAXROWS = 15
#: Teto de linhas de cada lado nas palavras típicas e nas associadas.
PALAVRAS_POR_LADO = 10
TABELA_MAXROWS = 20
#: Nota embaixo da tabela cortada.
CUT_NOTE = ("Mostrando as {n} primeiras{escopo}, de {total}. Tabela completa "
            "em <code>{arquivo}</code>.")
#: Nota embaixo da árvore de palavras, que não entra em texto.
ARVORE_NOTE = "A árvore com todos os ramos está em <code>{arquivo}</code>."
#: Sinal da forma sobre-representada na classe no characteristic_terms.csv.
POSITIVE_SIGN = "+"
#: Nome de cada motivo de ficar fora da matriz na tabela da auditoria (RN-11).
AUDIT_REASON_LABELS = {
    MOTIVO_ANON: "marcador de anonimização",
    MOTIVO_TAMANHO_MINIMO: "tamanho mínimo",
    MOTIVO_STOPWORD: "stopword",
    MOTIVO_ADVERBIO: "advérbio",
    MOTIVO_DESCONHECIDA: "forma desconhecida",
    MOTIVO_SUPLEMENTAR: "estado do lema não ativo",
}
#: Nota da tabela da auditoria da preparação.
AUDIT_NOTE = ("Tokens fora da matriz por motivo, na ordem dos filtros: cada token "
              "conta no primeiro filtro que o tira. Na coluna formas, os sinônimos "
              "contam pares variante e canônico. As formas mais frequentes de cada "
              "motivo estão no " + NOME_ARQUIVO_AUDITORIA + ", menos as do marcador "
              "de anonimização, as das formas desconhecidas e as formas curtas "
              "fora do dicionário, que só têm contagem.")
#: Aviso da AFC por variável com UCEs sem valor (RN-05), no plural e no
#: singular, com o número e o nome da variável, nunca o valor.
MISSING_VALUES_WARNING = ("Aviso: {n} UCEs sem valor em {var} ficaram fora "
                          "das especificidades e da AFC dessa variável.")
MISSING_VALUE_WARNING = ("Aviso: {n} UCE sem valor em {var} ficou fora "
                         "das especificidades e da AFC dessa variável.")
#: O que o modo do KWIC acrescenta ao título da seção (o lema é o padrão).
KWIC_MODE_LABELS = {"lemma": "", "exact": " (forma exata)"}
#: Nome do CSV do modo regex do KWIC: ``kwic_<stem>_regex_<hash>``.
KWIC_REGEX_STEM = re.compile(rf"_{MODO_REGEX}_([0-9a-f]{{8}})$")
#: Título da seção do modo regex, com a expressão ou, sem o manifesto, o stem
#: e o hash do nome do arquivo.
KWIC_REGEX_LABEL = "{consulta} (expressão regular)"
KWIC_REGEX_LABEL_SEM_MANIFESTO = "{stem} (expressão regular {hash})"


def _read_json(path: Path) -> dict | None:
    """Lê um JSON de resultado, que precisa ser um objeto.

    Args:
        path: arquivo na raiz da saída ou na pasta de uma etapa.

    Returns:
        O objeto, ou None sem o arquivo.

    Raises:
        PastaPreparadaError: o arquivo existe e não é um objeto JSON legível.
            A mensagem diz o arquivo e o script que o grava.
    """
    if not path.exists():
        return None
    dados = manifesto.ler_json(path)
    if dados is None:
        raise PastaPreparadaError(UNREADABLE_JSON_MSG.format(
            arquivo=path, script=_script_que_grava(path)))
    return dados


def _script_que_grava(path: Path) -> str:
    """Script que grava um JSON do estudo, pela pasta em que ele está."""
    if path.name == RECORD_NAME:
        return "run_all.py"
    etapa = manifesto.ETAPA_PREPARACAO
    if not (path.parent / manifesto.NOME_PREPARED).exists():
        etapas = {pasta: nome for nome, pasta in manifesto.PASTA_DA_ETAPA.items()}
        etapa = etapas.get(path.parent.name, etapa)
    return situacao_etapas.SCRIPT_DA_ETAPA[etapa]


def _texto(valor: object) -> str:
    """Escapa um texto do estudo (variável, forma, opção, aviso) para o HTML."""
    return html.escape(str(valor), quote=False)


def _ler_csv(path: Path, numericas: tuple[str, ...] = ()) -> pd.DataFrame:
    """Lê um CSV do pipeline como texto, sem trocar "nan" e "null" por vazio.

    Args:
        path: CSV separado por ponto e vírgula, em UTF-8.
        numericas: colunas convertidas em número. A célula que não é número
            vira NaN.

    Returns:
        A tabela, com texto em todas as colunas fora de ``numericas``.

    Raises:
        pd.errors.EmptyDataError: arquivo sem cabeçalho.
    """
    df = pd.read_csv(path, sep=";", dtype=str, keep_default_na=False,
                     encoding="utf-8")
    for coluna in numericas:
        if coluna in df.columns:
            df[coluna] = pd.to_numeric(df[coluna], errors="coerce")
    return df


def _nota_do_corte(path: Path, n: int, total: int, grupo: str | None) -> str:
    """Diz quantas linhas a tabela mostra e onde está a tabela completa.

    Args:
        path: CSV de origem, na pasta da etapa.
        n: teto de linhas, por grupo quando há grupo.
        total: linhas do CSV.
        grupo: coluna do grupo, ou None.

    Returns:
        O parágrafo da nota.
    """
    if grupo is None:
        escopo, linhas = " linhas", _inteiro(total)
    else:
        escopo = f" de cada {NOME_DO_GRUPO[grupo]}"
        linhas = f"{_inteiro(total)} linhas"
    nota = CUT_NOTE.format(n=n, escopo=escopo, total=linhas,
                           arquivo=_texto(f"{path.parent.name}/{path.name}"))
    return f"<p class='muted'>{nota}</p>"


def _table(path: Path, maxrows: int | None = None, query=None,
           empty_msg: str = EMPTY_TABLE_MSG, grupo: str | None = None) -> str:
    """Tabela de um CSV do pipeline, com a nota do corte quando ela é cortada.

    Args:
        path: CSV de origem.
        maxrows: teto de linhas, por grupo quando ``grupo`` é uma coluna.
        query: função que reordena ou renomeia a tabela antes do corte.
        empty_msg: frase no lugar da tabela sem linhas.
        grupo: coluna do grupo, ou None para o corte da tabela inteira.

    Returns:
        O HTML, ou texto vazio sem o arquivo.
    """
    if not path.exists():
        return ""
    try:
        df = _ler_csv(path)
    except pd.errors.EmptyDataError:
        # CSV gravado sem cabeçalho a partir de uma lista vazia de linhas.
        df = pd.DataFrame()
    if df.empty:
        return f"<p class='muted'>{empty_msg}</p>"
    if query is not None:
        df = query(df)
    total = len(df)
    if grupo not in df.columns:
        grupo = None
    if maxrows:
        df = (df.head(maxrows) if grupo is None
              else df.groupby(grupo, sort=False).head(maxrows))
    note = _nota_do_corte(path, maxrows, total, grupo) if len(df) < total else ""
    return df.to_html(index=False, border=0) + note


def _copia_leve(path: Path) -> bytes:
    """Bytes da figura com 300 dpi e até 256 cores, para embutir.

    O relatório junta dezenas de figuras de 600 dpi, e a cópia inteira deixaria o
    arquivo pesado para abrir e enviar. O PNG da pasta não muda.

    Args:
        path: arquivo da figura.

    Returns:
        O PNG reduzido, ou os bytes do arquivo se ele não abre como imagem ou se
        a redução não o deixa menor.
    """
    original = path.read_bytes()
    try:
        with Image.open(io.BytesIO(original)) as imagem:
            saida = io.BytesIO()
            imagem.convert("RGB").reduce(REDUCAO_NO_RELATORIO).quantize(
                CORES_NO_RELATORIO, dither=Image.Dither.NONE).save(saida, "PNG")
    except (UnidentifiedImageError, OSError):
        return original
    return min(saida.getvalue(), original, key=len)


def _img(path: Path, alt: str = "") -> str:
    if not path.exists():
        return ""
    data = base64.b64encode(_copia_leve(path)).decode("ascii")
    return f'<img src="data:image/png;base64,{data}" alt="{html.escape(alt)}">'


def _figura(path: Path, alt: str, leitura: InterpretacaoDoRelatorio) -> str:
    """Imagem embutida, com a frase da interpretação embaixo quando há uma."""
    return _img(path, alt) + leitura.legenda(path)


def _decimal(value: float) -> str:
    """Escreve o número com vírgula decimal e sem zeros à direita."""
    return f"{value:g}".replace(".", ",")


def _simi_options(scmp: dict) -> str:
    """Descreve as opções de seleção da similitude que diferem do padrão.

    Args:
        scmp: conteúdo do simi_comparison.json.

    Returns:
        Grafo, comunidades e limiar separados por vírgula, ou texto vazio com
        os padrões (o json não traz as chaves).
    """
    parts = []
    if "grafo" in scmp:
        parts.append(f"grafo {scmp['grafo']}")
    if "comunidades" in scmp:
        parts.append(f"comunidades {scmp['comunidades']}")
    if "seuil" in scmp:
        text = f"limiar {_decimal(scmp['seuil'])}"
        removed = scmp.get("seuil_removed_forms") or []
        if removed:
            text += (f" com {len(removed)} formas fora do grafo "
                     f"({', '.join(removed)})")
        parts.append(text)
    if "janela" in scmp:
        parts.append(descrever_janela(scmp["janela"]))
    return ", ".join(parts)


def _decimal_or_undefined(value: float | None) -> str:
    """Número com vírgula decimal, ou ``UNDEFINED_VALUE`` para None."""
    return UNDEFINED_VALUE if value is None else _decimal(value)


def _simi_sensitivity(simi: Path) -> str:
    """Sensibilidade das comunidades, a partir do simi_sensibilidade.json.

    Args:
        simi: pasta simi/ da saída.

    Returns:
        A subseção (tabela curta e formas instáveis no Louvain, ou a nota do
        edge betweenness), ou texto vazio sem o arquivo (sem comunidades).
    """
    info = _read_json(simi / ARQUIVO_JSON)
    if info is None:
        return ""
    parts = ["<h3>Sensibilidade das comunidades</h3>"]
    if info.get("deterministico"):
        parts.append("<p class='muted'>Edge betweenness é determinístico: a "
                     "partição não depende de sorteio, e não há reinícios.</p>")
        return "".join(parts)
    table = pd.DataFrame([{
        "reinícios iguais à escolhida": (f"{info['reinicios_iguais_a_escolhida']}"
                                         f" de {info['n_reinicios']}"),
        "NMI médio": _decimal_or_undefined(info.get("nmi_medio")),
        "NMI mínimo": _decimal_or_undefined(info.get("nmi_minimo")),
        "ARI médio": _decimal_or_undefined(info.get("ari_medio")),
        "ARI mínimo": _decimal_or_undefined(info.get("ari_minimo")),
    }])
    parts.append("<p class='muted'>Cada reinício do Louvain comparado com a "
                 "partição escolhida, que não muda.</p>")
    parts.append(table.to_html(index=False, border=0))
    forms_path = simi / ARQUIVO_FORMAS
    if forms_path.exists():
        forms = _ler_csv(forms_path, ("fracao_mesma_comunidade",))
        unstable = forms[forms["fracao_mesma_comunidade"] < 1].sort_values(
            "fracao_mesma_comunidade", kind="stable").head(MAX_UNSTABLE_FORMS)
        if unstable.empty:
            parts.append("<p class='muted'>Nenhuma forma muda de comunidade "
                         "entre os reinícios.</p>")
        else:
            listed = ", ".join(
                f"{html.escape(str(form), quote=False)} "
                f"({_decimal(round(fraction, STABILITY_DECIMALS))})"
                for form, fraction in zip(unstable["forma"],
                                          unstable["fracao_mesma_comunidade"]))
            hidden = int((forms["fracao_mesma_comunidade"] < 1).sum()) - len(
                unstable)
            if hidden:
                listed += f", e mais {hidden} formas"
            parts.append("<p class='muted'>Formas que mudam de comunidade em "
                         f"algum reinício: {listed}.</p>")
    return "".join(parts)


def _word_options(info: dict) -> str:
    """Opções da rede da palavra por extenso.

    Args:
        info: conteúdo do simi_palavra_<nome>.json.

    Returns:
        Índice, grafo, comunidades, limiar (ou "sem limiar"), número de
        formas selecionadas pelo --top e, só quando houve, a janela,
        separados por vírgula.
    """
    seuil = info.get("seuil")
    text = (f"índice {info.get('index', '?')}, grafo {info.get('grafo', '?')}, "
            f"comunidades {info.get('comunidades', '?')}, "
            + ("sem limiar" if seuil is None else f"limiar {_decimal(seuil)}")
            + f", {info.get('n_forms', '?')} formas selecionadas")
    if info.get("janela") is not None:
        text += f", {descrever_janela(info['janela'])}"
    return text


def _simi_betweenness(simi: Path) -> str:
    """Formas de maior intermediação, a partir do simi_centralidades.csv.

    Args:
        simi: pasta simi/ da saída.

    Returns:
        Um parágrafo com até ``MAX_BETWEENNESS_FORMS`` formas de intermediação
        positiva, da maior para a menor, com o empate na ordem do arquivo, ou
        texto vazio sem o arquivo ou sem intermediação positiva.
    """
    path = simi / ARQUIVO_CENTRALIDADES
    if not path.exists():
        return ""
    table = _ler_csv(path, ("intermediacao",))
    top = table[table["intermediacao"] > 0].sort_values(
        "intermediacao", ascending=False, kind="stable").head(MAX_BETWEENNESS_FORMS)
    if top.empty:
        return ""
    listed = ", ".join(
        f"{html.escape(form, quote=False)} "
        f"({_decimal(round(value, BETWEENNESS_DECIMALS))})"
        for form, value in zip(top["forma"], top["intermediacao"]))
    return f"<p class='muted'>Formas de maior intermediação: {listed}.</p>"


def _word_form_outside(info: dict, scmp: dict, simi: Path) -> bool:
    """Diz se a forma da palavra ficou fora da rede padrão atual.

    Args:
        info: conteúdo do simi_palavra_<nome>.json.
        scmp: conteúdo do simi_comparison.json.
        simi: pasta simi/ da saída.

    Returns:
        Verdadeiro quando a forma não está no simi_nodes.csv nem entre as
        formas que o limiar da rede padrão tirou.
    """
    present = set(_ler_csv(simi / "simi_nodes.csv")["forma"])
    present |= set(scmp.get("seuil_removed_forms") or [])
    return str(info.get("forma")) not in present


def _word_option_mismatch(info: dict, scmp: dict) -> list[str]:
    """Opções da rede da palavra que diferem das da rede padrão.

    Args:
        info: conteúdo do simi_palavra_<nome>.json.
        scmp: conteúdo do simi_comparison.json (as opções de seleção só
            aparecem fora do padrão).

    Returns:
        Os nomes das opções diferentes, na ordem de ``WORD_OPTION_FIELDS``.
    """
    return [label for key, label, default in WORD_OPTION_FIELDS
            if info.get(key, default) != scmp.get(key, default)]


def _simi_word_networks(
    simi: Path, scmp: dict, leitura: InterpretacaoDoRelatorio,
    sobras: frozenset[Path] = frozenset(),
) -> str:
    """Redes de uma palavra pedidas pelo --palavra (simi_palavra_*.json).

    Cada subseção mostra as opções da rede da palavra por extenso, e avisa
    quando elas (inclusive o número de formas do --top) diferem das da rede
    padrão, e quando a forma não está na rede padrão: o json fica na pasta
    entre rodadas, e a rede pode ser de outra rodada.

    Args:
        simi: pasta simi/ da saída.
        scmp: conteúdo do simi_comparison.json da rede padrão.
        leitura: interpretação do relatório, para a frase embaixo da rede.
        sobras: arquivos de antes da preparação atual, que ficam de fora.

    Returns:
        Uma subseção por palavra, em ordem de nome de arquivo, ou texto vazio.
    """
    parts = []
    for path in sorted(set(simi.glob(f"{PREFIXO_ARQUIVO}*.json")) - sobras):
        info = _read_json(path) or {}
        form = html.escape(str(info.get("forma", "?")), quote=False)
        parts.append(f"<h3>Rede da palavra '{form}'</h3>")
        parts.append(f"<p class='muted'>Opções da rede da palavra: "
                     f"{_texto(_word_options(info))}.</p>")
        mismatch = _word_option_mismatch(info, scmp)
        if mismatch:
            warning = WORD_OTHER_RUN_WARNING.format(fields=", ".join(mismatch))
            parts.append(f"<p class='warn'>Aviso: {warning}.</p>")
        if _word_form_outside(info, scmp, simi):
            warning = WORD_FORM_OUTSIDE_WARNING.format(form=form)
            parts.append(f"<p class='warn'>Aviso: {warning}.</p>")
        if info.get("aviso"):
            warning = html.escape(info["aviso"], quote=False)
            parts.append(f"<p class='warn'>Aviso: {warning}.</p>")
            continue
        parts.append(f"<p class='muted'>{info.get('n_vizinhos', 0)} vizinhos, "
                     f"força {_decimal(info.get('forca', 0.0))}.</p>")
        parts.append(_figura(path.with_suffix(".png"),
                             f"rede da palavra {info.get('forma', '?')}", leitura))
        neighbors = pd.DataFrame(info.get("vizinhos", []))
        if not neighbors.empty:
            neighbors = neighbors.head(MAX_WORD_NEIGHBORS)
            neighbors["peso"] = neighbors["peso"].map(_decimal)
            neighbors.columns = ["vizinho", "peso"]
            parts.append(neighbors.to_html(index=False, border=0))
    return "".join(parts)


def _percent(value: float) -> str:
    """Percentual com uma casa e vírgula decimal (88,5)."""
    return f"{value:.1f}".replace(".", ",")


def _inteiro(value: int) -> str:
    """Formata um inteiro com o ponto de milhar do português (2.395)."""
    return f"{value:,}".replace(",", ".")


def _missing_values_lines(contagem: object) -> str:
    """Monta um aviso por variável com UCEs sem valor (RN-05).

    Só a variável com contagem acima de zero ganha linha. Contagem vazia, zero
    em todas as variáveis ou ausente (JSON anterior à chave ``uces_sem_valor``)
    não acrescenta nada ao relatório. Valor que não é inteiro positivo, bool
    incluído, também fica de fora.

    Args:
        contagem: valor de ``uces_sem_valor`` no ``afc_spec_comparison.json``,
            nome da variável para número de UCEs, ou ``None``.

    Returns:
        Os parágrafos de aviso em HTML, ou texto vazio.
    """
    if not isinstance(contagem, dict):
        return ""
    lines = []
    for var, n in contagem.items():
        if isinstance(n, bool) or not isinstance(n, int) or n <= 0:
            continue
        template = MISSING_VALUE_WARNING if n == 1 else MISSING_VALUES_WARNING
        text = template.format(n=_inteiro(n),
                               var=html.escape(str(var), quote=False))
        lines.append(f"<p class='warn'>{text}</p>")
    return "".join(lines)


def _emotions_line(info: dict) -> str:
    """Descreve o método das emoções a partir do ``emotions.json``.

    Args:
        info: conteúdo do ``emotions.json`` gravado pelo ``run_emotions.py``.

    Returns:
        A frase do relatório, com a versão do syuzhet, a regra da contagem e
        os tokens casados.
    """
    lexico = info.get("lexico", {})
    contagem = info.get("contagem", {})
    return (
        f"Léxico NRC em português do syuzhet {lexico.get('versao_syuzhet', '?')}, "
        "contagem por ocorrência, casamento exato com acento, "
        f"{_inteiro(lexico.get('n_multipalavra', 0))} entradas multipalavra fora. "
        f"{_inteiro(contagem.get('n_casados', 0))} de "
        f"{_inteiro(contagem.get('n_tokens', 0))} tokens casados. Eixo: "
        "ocorrências médias por documento. Cada token e os sentimentos dele "
        "estão em emotions/emotions_auditoria_tokens.csv. Esse arquivo traz o "
        "texto do corpus, token a token: fica só na pasta de saída e não vai a "
        "repositório nem a anexo público."
    )


def _selection_line(selection: dict, n_classes: object) -> str:
    """Frase das classes e das UCEs classificadas da CHD.

    Args:
        selection: bloco ``selecao`` do comparison.json.
        n_classes: número de classes formadas.

    Returns:
        No modo k, as classes pedidas. No modo iramuteq, as classes da seleção
        com os parâmetros. Nos dois, "N de M UCEs classificadas (P%)".
    """
    classified = (f"{selection['classificadas']} de {selection['n_uce_total']} "
                  f"UCEs classificadas ({_percent(selection['percentual'])}%).")
    if selection.get("modo") == "iramuteq":
        return (f"{n_classes} classes pela seleção do IRaMuTeQ "
                f"({selection['nbcl_p1']} classes terminais na fase 1, mínimo de "
                f"{selection['mincl']} UCEs por classe). {classified}")
    return f"{selection['n_classes_pedido']} classes pedidas. {classified}"


def _class_labels(path: Path, nomes: Mapping[str, str] | None = None) -> str:
    """Tabela do ``rotulos_classes.csv``, com o rótulo vazio em branco.

    Args:
        path: caminho do ``chd/rotulos_classes.csv``.
        nomes: nome que a pessoa deu a cada classe. Com algum, a tabela ganha a
            coluna dele, ao lado do número da classe.

    Returns:
        O título, a nota e a tabela, ou vazio quando o arquivo não existe.
    """
    if not path.exists():
        return ""
    frame = _ler_csv(path)
    if nomes and COLUNA_DA_CLASSE in frame.columns:
        frame.insert(frame.columns.get_loc(COLUNA_DA_CLASSE) + 1, COLUNA_DO_NOME,
                     frame[COLUNA_DA_CLASSE].map(lambda c: nomes.get(c, "")))
    table = (frame.to_html(index=False, border=0) if not frame.empty
             else f"<p class='muted'>{EMPTY_TABLE_MSG}</p>")
    return ("<h3>Rótulos sugeridos das classes</h3>"
            f"<p class='muted'>{CLASS_LABELS_NOTE}</p>{table}")


def _positive_terms_first(frame: pd.DataFrame) -> pd.DataFrame:
    """Põe as linhas de sinal + antes das demais, cada grupo na ordem do CSV.

    Args:
        frame: o ``characteristic_terms.csv`` lido.

    Returns:
        As mesmas linhas, com as de sinal + primeiro.
    """
    if "sinal" not in frame.columns:
        return frame
    positive = frame["sinal"] == POSITIVE_SIGN
    return pd.concat([frame[positive], frame[~positive]])


def _audit_table(audit: dict) -> str:
    """Tabela curta da auditoria da preparação, só com contagens.

    Args:
        audit: conteúdo do ``auditoria_preparo.json``.

    Returns:
        O título, a nota e a tabela: tokens no total e ativos, ocorrências e
        formas de cada motivo, sinônimos e expressões no total. Nenhuma forma.
    """
    tokens = audit.get(CHAVE_TOKENS, {})
    motives = audit.get(CHAVE_MOTIVOS, {})
    synonyms = audit.get(CHAVE_SINONIMOS, {})
    expressions = audit.get(CHAVE_EXPRESSOES, {})
    expression_forms = sum(expressions.get(origin, {}).get(CHAVE_FORMAS, 0)
                           for origin in (ORIGEM_USUARIO, ORIGEM_LEXICO))
    rows = [("tokens no total", _inteiro(tokens.get(CHAVE_TOTAL, 0)), ""),
            ("tokens ativos", _inteiro(tokens.get(CHAVE_ATIVOS, 0)), "")]
    for motive in MOTIVOS_INATIVOS:
        block = motives.get(motive, {})
        rows.append((AUDIT_REASON_LABELS[motive],
                     _inteiro(block.get(CHAVE_OCORRENCIAS, 0)),
                     _inteiro(block.get(CHAVE_FORMAS, 0))))
    rows.append(("sinônimos aplicados",
                 _inteiro(synonyms.get(CHAVE_OCORRENCIAS, 0)),
                 _inteiro(synonyms.get(CHAVE_PARES, 0))))
    rows.append(("expressões fundidas",
                 _inteiro(expressions.get(CHAVE_OCORRENCIAS, 0)),
                 _inteiro(expression_forms)))
    body = "".join(f"<tr><td>{label}</td><td>{n}</td><td>{forms}</td></tr>"
                   for label, n, forms in rows)
    return ("<h3>Auditoria da preparação</h3>"
            f"<p class='muted'>{AUDIT_NOTE}</p>"
            "<table><tr><th>item</th><th>ocorrências</th><th>formas</th></tr>"
            f"{body}</table>")


def _situacao_do_extra(
    situacoes: list[SituacaoEtapa], variante: str,
) -> SituacaoEtapa | None:
    """Situação de uma variante do extras que o relatório mostra.

    O YAKE grava o mesmo CSV para qualquer n, e o manifesto leva o n no nome.
    Vale o manifesto mais recente, que é o do CSV que está na pasta.

    Args:
        situacoes: lista de ``situacao_etapas.situar_etapas``.
        variante: chave de ``TITULO_DO_EXTRA``.

    Returns:
        A situação, ou None quando a variante não tem arquivo na pasta.
    """
    if variante != VARIANTE_DO_YAKE:
        return situacao_etapas.procurar(situacoes, "extras", variante)
    candidatas = [s for s in situacoes if s.etapa == "extras"
                  and str(s.variante).split("_")[0] == VARIANTE_DO_YAKE]

    def instante(situacao: SituacaoEtapa) -> float:
        data = situacao_etapas.data_do_manifesto({"data": situacao.data})
        return data.timestamp() if data else float("-inf")

    return max(candidatas, key=instante, default=None)


def _extras_do_relatorio(
    out_dir: Path, situacoes: list[SituacaoEtapa],
) -> list[tuple[str, str, SituacaoEtapa | None]]:
    """Variantes do extras que o relatório mostra, na ordem dele.

    Args:
        out_dir: pasta de saída do estudo.
        situacoes: lista de ``situacao_etapas.situar_etapas``.

    Returns:
        O título em texto puro, o nome da variante e a situação dela, None quando
        não há arquivo na pasta. As variantes de nome fixo vêm primeiro.
    """
    achados = [(titulo, variante, _situacao_do_extra(situacoes, variante))
               for variante, titulo in TITULO_DO_EXTRA.items()]
    for prefixo in TITULO_DOS_PEDIDOS:
        dela = [s for s in situacoes
                if s.etapa == "extras" and str(s.variante).startswith(prefixo)]
        achados += [(_titulo_do_pedido(out_dir, prefixo, str(s.variante)),
                     str(s.variante), s)
                    for s in sorted(dela, key=lambda s: str(s.variante))]
    return achados


def _titulo_do_pedido(out_dir: Path, prefixo: str, variante: str) -> str:
    """Título de uma variante cujo nome muda com o pedido.

    Args:
        out_dir: pasta de saída do estudo.
        prefixo: chave de ``TITULO_DOS_PEDIDOS``.
        variante: nome da variante, que começa pelo prefixo.

    Returns:
        O título em texto puro, com a classe, o grupo ou a palavra do manifesto, ou
        com o que está no nome do arquivo quando o manifesto falta.
    """
    dados = manifesto.ler_json(
        out_dir / manifesto.caminho_relativo_manifesto("extras", variante)) or {}
    parametros = dados.get("parametros")
    parametros = parametros if isinstance(parametros, dict) else {}
    pedido, lado = variante.removeprefix(prefixo), ""
    if prefixo == situacao_etapas.PREFIXO_DO_KEYNESS:
        if parametros.get("classe") is not None:
            pedido = f"da classe {parametros['classe']}"
        elif parametros.get("variavel"):
            pedido = f"de {parametros['variavel']} = {parametros.get('valor')}"
        else:
            pedido = f"de {pedido.replace('_', ' ')}"
    elif prefixo == PREFIXO_DA_ARVORE:
        consulta, _, direcao = pedido.rpartition("_")
        pedido = parametros.get("query") or consulta.replace("_", " ")
        lado = LADO_DA_ARVORE.get(direcao, "")
    else:
        # o --query traz todas as palavras do pedido, e o arquivo é de uma só
        pedido = pedido.replace("_", " ")
    return TITULO_DOS_PEDIDOS[prefixo].format(pedido=pedido, lado=lado)


def etapas_fora(out_dir: Path) -> list[tuple[str, SituacaoEtapa]]:
    """Etapas que o relatório deixa de fora por não serem da preparação atual.

    Args:
        out_dir: pasta de saída do estudo.

    Returns:
        O título da seção, em texto puro, e a situação de cada etapa, na ordem
        do relatório. As etapas que o relatório nunca mostra não entram.
    """
    situacoes = situacao_etapas.situar_etapas(out_dir)
    achadas = [(titulo, situacao_etapas.procurar(situacoes, etapa))
               for etapa, titulo in TITULO_DA_ETAPA.items()]
    achadas += [(titulo, situacao) for titulo, _, situacao
                in _extras_do_relatorio(Path(out_dir), situacoes)]
    achadas += [
        ("KWIC " + html.unescape(_kwic_title(
            f"{KWIC_FILE_PREFIX}{s.variante}", Path(out_dir) / "kwic")), s)
        for s in situacoes if s.etapa == "kwic"]
    return [(titulo, s) for titulo, s in achadas
            if s is not None and s.situacao in FORA_DO_RELATORIO]


def _paragrafo_fora(situacao: SituacaoEtapa) -> str:
    """Parágrafo no lugar da etapa que não é da preparação atual."""
    frase = OUTSIDE_MSG.format(descricao=situacao_etapas.descrever(situacao))
    return f"<p class='warn'>{_texto(frase)}</p>"


def _sobras(out_dir: Path, pasta: Path) -> frozenset[Path]:
    """Arquivos de outra preparação na pasta de uma etapa atual.

    Args:
        out_dir: pasta de saída do estudo.
        pasta: pasta da etapa.

    Returns:
        Os caminhos, ou vazio quando a pasta não existe.
    """
    if not pasta.is_dir():
        return frozenset()
    return frozenset(
        caminho for caminho in pasta.iterdir()
        if caminho.is_file() and not caminho.name.startswith(".")
        and situacao_etapas.e_de_preparacao_anterior(caminho, out_dir))


def _especificidades_por_variavel(
    out_dir: Path, sobras: frozenset[Path],
) -> list[tuple[str, Path]]:
    """Especificidades de cada variável, com o nome dela e não o do arquivo.

    Args:
        out_dir: pasta de saída do estudo.
        sobras: arquivos que ficam de fora.

    Returns:
        A variável e o CSV, em ordem de nome de arquivo, sem as saídas do R.
        Sem ``uce_meta.csv``, vale o nome que está no arquivo.
    """
    nomes = ler_nomes_da_afc(out_dir)
    variaveis = ler_colunas(out_dir)
    if variaveis is None:
        variaveis = list(nomes)
    achadas = []
    for caminho in sorted(out_dir.glob(f"afc_spec/{PREFIXO_ESPECIFICIDADES}*.csv")):
        nome = caminho.stem.removeprefix(PREFIXO_ESPECIFICIDADES)
        variavel = achar_variavel(nome, variaveis, nomes)
        if nome.endswith(SUFIXO_DO_R) and (
                variavel is None
                or achar_variavel(nome.removesuffix(SUFIXO_DO_R), variaveis, nomes)):
            continue   # saída do R de outra variável
        if caminho not in sobras:
            achadas.append((variavel or nome, caminho))
    return achadas


def _topicos_por_variavel(
    out_dir: Path, sobras: frozenset[Path],
) -> list[tuple[str, Path]]:
    """Figura do peso dos tópicos de cada variável do corpus que tem uma."""
    nomes = nomear_nas_emocoes(ler_variaveis(out_dir) or [])
    figuras = [(variavel, out_dir / "lda" / f"{PREFIXO_LDA}{nome}.png")
               for variavel, nome in nomes.items()]
    return [(variavel, caminho) for variavel, caminho in figuras
            if caminho.exists() and caminho not in sobras]


def _nota_das_sobras(pasta: Path, sobras: frozenset[Path]) -> str:
    """Conta os arquivos de rodada anterior deixados de fora, ou texto vazio."""
    if not sobras:
        return ""
    modelo = LEFTOVER_ONE_MSG if len(sobras) == 1 else LEFTOVER_MSG
    return (f"<p class='warn'>Aviso: "
            f"{modelo.format(n=len(sobras), pasta=pasta.name)}</p>")


def _avisos_do_manifesto(caminho: Path, vistos: set[str]) -> str:
    """Avisos do campo ``avisos`` do manifesto de uma etapa.

    Args:
        caminho: manifesto da etapa.
        vistos: avisos que a seção já mostrou. Recebe os novos.

    Returns:
        Um parágrafo por aviso novo, ou texto vazio.
    """
    avisos = (manifesto.ler_json(caminho) or {}).get("avisos")
    parts = []
    for aviso in avisos if isinstance(avisos, list) else []:
        if str(aviso) not in vistos:
            vistos.add(str(aviso))
            parts.append(f"<p class='warn'>Aviso: {_texto(aviso)}</p>")
    return "".join(parts)


def _conferir_labbe(out_dir: Path) -> tuple[str | None, bool]:
    """Diz de que variável é a figura da distância de Labbé que está na pasta.

    A etapa que é pulada (variável inexistente ou com um grupo só) termina bem
    e, em versão anterior, deixa a figura da rodada de antes. Por isso a
    variável do manifesto só vale quando os grupos do ``labbe_distance.csv``
    estão entre os valores dela no ``uce_meta.csv``.

    Args:
        out_dir: pasta de saída do estudo.

    Returns:
        O nome da variável, ou None quando não dá para saber, e True quando a
        figura não é da última rodada da etapa.
    """
    distancia, meta = out_dir / "labbe/labbe_distance.csv", out_dir / NOME_UCE_META
    variaveis = ler_variaveis(out_dir)
    if variaveis is None or not distancia.exists():
        return None, False
    grupos = set(_ler_csv(distancia).columns[1:])
    valores = _ler_csv(meta)
    candidatas = [v for v in variaveis if grupos <= set(valores[v])]
    # sem o --by, o run_labbe.py deixa as que começam com n_ por último
    ordem = sorted(variaveis, key=lambda v: v.startswith(PREFIXO_DE_CONTAGEM))
    registrado = manifesto.ler_json(
        out_dir / manifesto.caminho_relativo_manifesto("labbe"))
    parametros = (registrado or {}).get("parametros")
    if not isinstance(parametros, dict):   # sem manifesto, só os grupos dizem
        ordem = [v for v in ordem if v in candidatas]
        parametros = {}
    padrao = (VARIAVEL_DE_GRUPO_PADRAO if VARIAVEL_DE_GRUPO_PADRAO in ordem
              else next(iter(ordem), None))
    usada = parametros.get("by") or padrao
    if usada in candidatas:
        return str(usada), False
    return None, registrado is not None


def _etapas_da_rodada(
    out_dir: Path, situacoes: list[SituacaoEtapa],
) -> tuple[list[str], list[str]]:
    """Passos que faltam na rodada do run_all, pelo ``manifesto.json``.

    A rodada de antes da preparação atual não conta, nem o passo que depois foi
    rodado de novo com sucesso. A rodada que chegou ao fim tem o relatório na
    lista ou, enquanto ele é gerado, todos os outros passos.

    Args:
        out_dir: pasta de saída do estudo.
        situacoes: lista de ``situacao_etapas.situar_etapas``.

    Returns:
        Os nomes dos passos que falharam e os dos que não chegaram a rodar,
        cada lista na ordem da rodada.
    """
    rodada = manifesto.ler_json(out_dir / manifesto.NOME_MANIFESTO_RODADA)
    data = situacao_etapas.data_do_manifesto(rodada)
    preparacao = situacao_etapas.data_da_preparacao(out_dir)
    etapas = (rodada or {}).get("etapas")
    if not isinstance(etapas, list) or (data and preparacao and data < preparacao):
        return [], []
    passos = {str(passo.get("etapa")): bool(passo.get("ok"))
              for passo in etapas if isinstance(passo, dict)}

    def falta(nome: str) -> bool:
        """Diz se o passo não tem resultado atual na pasta."""
        try:
            destino = manifesto_da_etapa(nome)
        except ConfigError:
            destino = None
        achada = situacao_etapas.procurar(situacoes, *destino) if destino else None
        return achada is None or achada.situacao != ATUAL

    falharam = [nome for nome, ok in passos.items()
                if not ok and nome != PASSO_DO_RELATORIO and falta(nome)]
    if not passos or PASSO_DO_RELATORIO in passos:
        return falharam, []
    previstos = [*MANIFESTO_DO_PASSO, *_passos_do_kwic(rodada or {})]
    return falharam, [nome for nome in previstos
                      if nome not in passos and falta(nome)]


def _passos_do_kwic(rodada: dict) -> list[str]:
    """Passos do KWIC pedidos na rodada, pelo parâmetro do ``manifesto.json``."""
    parametros = rodada.get("parametros")
    termos = parametros.get("kwic") if isinstance(parametros, dict) else None
    if not isinstance(termos, str):
        return []
    return [f"{PREFIXO_KWIC}{termo.strip()}" for termo in termos.split(",")
            if termo.strip()]


def build_report(out_dir: Path, nomes: Mapping[str, str] | None = None) -> Path:
    """Grava o ``report.html`` da pasta de saída de um estudo.

    A etapa que não é da preparação atual fica de fora, com uma frase no lugar
    (ver ``labiialex_pipeline/situacao_etapas.py``).

    Args:
        out_dir: pasta de saída do estudo.
        nomes: nome dado a cada classe da CHD que está na pasta.

    Returns:
        O caminho do ``report.html``.
    """
    out_dir = Path(out_dir)
    situacoes = situacao_etapas.situar_etapas(out_dir)
    leitura = InterpretacaoDoRelatorio(out_dir, situacoes, nomes)
    parts: list[str] = ["<html><head><meta charset='utf-8'>",
                        f"<style>{CSS}</style></head><body>"]

    def fora(etapa: str) -> bool:
        """Diz se a etapa fica de fora e, se fica, escreve o título e a frase."""
        situacao = situacao_etapas.procurar(situacoes, etapa)
        if situacao is None or situacao.situacao not in FORA_DO_RELATORIO:
            return False
        parts.append(f"<h2>{TITULO_DA_ETAPA[etapa]}</h2>")
        parts.append(_paragrafo_fora(situacao))
        return True

    def avisos(etapa: str, variante: str | None = None,
               vistos: set[str] | None = None) -> str:
        """Avisos do manifesto da etapa que ainda não estão na seção."""
        relativo = manifesto.caminho_relativo_manifesto(etapa, variante)
        return _avisos_do_manifesto(
            out_dir / relativo, set() if vistos is None else vistos)

    info = _read_json(out_dir / "prepared.json") or {}
    diag = _read_json(out_dir / "prepared_diagnostics.json") or {}

    parts.append("<h1>Relatório de análise textual</h1>")
    corpus_line = (
        f"Corpus: {info.get('n_uci', '?')} documentos, {diag.get('n_uce', '?')} "
        f"UCE, {info.get('n_active_forms', '?')} formas ativas. Língua: "
        f"{info.get('lang', '?')}.")
    parts.append(f"<p class='muted'>{_texto(corpus_line)}</p>")
    tecnicos: list[str] = []
    check = _read_json(out_dir / RECORD_NAME)
    if check:
        # a checagem com problema fica à vista
        limpa = record_is_clean(check)
        css, lugar = ("muted", tecnicos) if limpa else ("warn", parts)
        lugar.append(f"<p class='{css}'>"
                     f"{html.escape(describe_record(check), quote=False)}</p>")
    # o manifesto da preparação aponta o dicionário usado (RNF-06)
    prepared_manifest = manifesto.ler_json(
        out_dir / manifesto.NOME_MANIFESTO_PREPARACAO)
    if prepared_manifest:
        sentence = manifesto.descrever_manifesto(prepared_manifest)
        tecnicos.append(f"<p class='muted'>{html.escape(sentence, quote=False)}</p>")
    if tecnicos:
        parts.append(DETALHES_TECNICOS.format(linhas="".join(tecnicos)))
    if situacao_etapas.data_da_preparacao(out_dir) is None:
        parts.append(f"<p class='warn'>{SEM_CONFERENCIA_MSG}</p>")
    failed, not_run = _etapas_da_rodada(out_dir, situacoes)
    for names, message in ((failed, FAILED_STEPS_MSG), (not_run, NOT_RUN_STEPS_MSG)):
        if names:
            line = message.format(etapas=", ".join(names))
            parts.append(f"<p class='warn'>{_texto(line)}</p>")
    parts.append(avisos(manifesto.ETAPA_PREPARACAO))
    # o aviso da interpretação só sai se alguma seção tiver uma, e entra no fim
    lugar_do_aviso = len(parts)

    # --- diagnóstico ---
    if diag:
        parts.append("<h2>1. Diagnóstico da preparação</h2>")
        parts.append(leitura.bloco(manifesto.ETAPA_PREPARACAO))
        parts.append("<table>" + "".join(
            f"<tr><th>{rotulo} <span class='muted'>({k})</span></th>"
            f"<td>{_texto(diag[k])}</td></tr>"
            for k, rotulo in ROTULO_DO_DIAGNOSTICO.items() if k in diag) + "</table>")
        audit = _read_json(out_dir / NOME_ARQUIVO_AUDITORIA)
        if audit:
            parts.append(_audit_table(audit))

    # --- CHD ---
    chd = out_dir / "chd"
    cmp = None if fora("chd") else _read_json(chd / "comparison.json")
    if cmp:
        parts.append(f"<h2>{TITULO_CHD}</h2>")
        parts.append(leitura.bloco("chd"))
        sobras = _sobras(out_dir, chd)
        parts.append(_nota_das_sobras(chd, sobras))
        py = cmp.get("python", {})
        if cmp.get("selecao"):
            line = _selection_line(cmp["selecao"], py.get("n_classes", "?"))
            parts.append(f"<p>{_texto(line)}</p>")
        parts.append(f"<p>{py.get('n_classes', '?')} classes, tamanhos "
                     f"{_texto(py.get('class_sizes', {}))}.</p>")
        if cmp.get("r_reference"):
            parts.append(f"<p class='muted'>Concordância Python x R (Rand ajustado): "
                         f"{cmp['r_reference'].get('adjusted_rand_index_vs_python','?')}.</p>")
        if cmp.get("stability"):
            s = cmp["stability"]
            by_run = s.get("n_classes_by_run")
            runs = (" Classes da seleção nas subamostras: "
                    f"{', '.join(str(k) for k in by_run)}." if by_run else "")
            parts.append(f"<p class='muted'>Estabilidade: índice {s.get('stability','?')} "
                         f"(within {s.get('within_class_coassoc','?')}, "
                         f"between {s.get('between_class_coassoc','?')}).{runs}</p>")
        for w in cmp.get("warnings", []):
            parts.append(f"<p class='warn'>Aviso: {_texto(w)}</p>")
        parts.append(avisos("chd", vistos={str(w) for w in cmp.get("warnings", [])}))
        estabilidade = chd / "estabilidade_pares.png"
        if cmp.get("stability") and estabilidade not in sobras:
            parts.append(_figura(
                estabilidade, "estabilidade por par de classes", leitura))
        dendrogram = chd / "dendrogram.png"
        if dendrogram.exists() and dendrogram not in sobras:
            parts.append("<h3>Dendrograma da CHD</h3>")
            parts.append(_figura(dendrogram, "árvore de divisões", leitura))
        labels = chd / "rotulos_classes.csv"
        if labels not in sobras:
            parts.append(_class_labels(labels, nomes))
        parts.append("<h3>Palavras características</h3>")
        palavras = chd / "palavras_das_classes.png"
        if palavras not in sobras:
            parts.append(_figura(palavras,
                                 "palavras características de cada classe", leitura))
        parts.append(_table(chd / "characteristic_terms.csv",
                            maxrows=TERMOS_POR_CLASSE,
                            query=_positive_terms_first, grupo=COLUNA_DA_CLASSE))
        parts.append("<h3>Segmentos típicos</h3>")
        parts.append(_table(chd / "typical_segments.csv",
                            maxrows=SEGMENTOS_POR_CLASSE, grupo=COLUNA_DA_CLASSE))

    # --- AFC + especificidades ---
    afc = out_dir / "afc_spec"
    sobras = _sobras(out_dir, afc)
    specs = _especificidades_por_variavel(out_dir, sobras)
    nomes_na_afc = ler_nomes_da_afc(out_dir)
    colunas = ler_colunas(out_dir)
    afc_fora = fora("afc_spec")
    afc_cmp = ({} if afc_fora
               else _read_json(afc / "afc_spec_comparison.json") or {})
    afc_skip = afc_cmp.get("afc", {}).get("motivo")
    var_afcs = {var: c for var, c in afc_cmp.get("afc_por_variavel", {}).items()
                if not c.get("pulada")
                and (colunas is None or var in colunas)}
    has_afc = (afc / "afc_inertia.csv").exists() or specs or var_afcs
    if not afc_fora and has_afc:
        parts.append(f"<h2>{TITULO_AFC}</h2>")
        parts.append(leitura.bloco("afc_spec"))
        parts.append(_nota_das_sobras(afc, sobras))
        parts.append(avisos("afc_spec"))
        if afc_skip:
            parts.append(
                f"<p class='warn'>AFC não calculada: {_texto(afc_skip)}.</p>")
        else:   # com a AFC pulada, o plano que está na pasta é de outra rodada
            parts.append(_table(afc / "afc_inertia.csv"))
            parts.append(_figura(afc / "afc_plane.png", "plano fatorial", leitura))
        if (afc / "afc_coords_classes.csv").exists() and not afc_skip:
            parts.append("<h3>Classes no plano (coordenadas, COR=qualidade, CTR=contribuição)</h3>")
            parts.append(_table(
                afc / "afc_coords_classes.csv", maxrows=TABELA_MAXROWS,
                query=lambda df: df.rename(columns={df.columns[0]: "classe"})))
        # antes das análises por variável, longe da AFC das classes
        parts.append(_missing_values_lines(afc_cmp.get("uces_sem_valor")))
        for var, spec in specs:
            parts.append(f"<h3>Especificidades: {_texto(var)}</h3>")
            barras = spec.with_suffix(".png")
            if barras not in sobras:
                parts.append(_figura(barras, f"especificidades de {var}", leitura))
            parts.append(_table(spec, maxrows=FORMAS_POR_MODALIDADE,
                                grupo=COLUNA_DA_MODALIDADE))
        for var, c in var_afcs.items():
            prefix = f"{PREFIXO_AFC_DA_VARIAVEL}{nomes_na_afc.get(var, var)}"
            parts.append(f"<h3>AFC por variável: {_texto(var)}</h3>")
            if c.get("aviso"):
                parts.append(f"<p class='warn'>Aviso: {_texto(c['aviso'])}.</p>")
            parts.append(_table(afc / f"{prefix}_inertia.csv"))
            parts.append(_figura(afc / f"{prefix}_plane.png",
                                 f"plano fatorial de {var}", leitura))
            parts.append(_table(
                afc / f"{prefix}_coords_modalidades.csv", maxrows=TABELA_MAXROWS,
                query=lambda df: df.rename(columns={df.columns[0]: "modalidade"})))

    # --- similitude ---
    simi = out_dir / "simi"
    if not fora("simi") and (simi / "simi_nodes.csv").exists():
        parts.append(f"<h2>{TITULO_SIMI}</h2>")
        parts.append(leitura.bloco("simi"))
        sobras = _sobras(out_dir, simi)
        parts.append(_nota_das_sobras(simi, sobras))
        parts.append(avisos("simi"))
        scmp = _read_json(simi / "simi_comparison.json") or {}
        index = _texto(scmp.get("index", "?"))
        warning = scmp.get("community_warning")   # igraph ausente
        if warning:
            parts.append(f"<p class='warn'>Aviso: {_texto(warning)}.</p>")
            parts.append(f"<p class='muted'>Índice '{index}'.</p>")
        else:
            total = scmp.get("n_communities", "?")
            contagem = NO_COMMUNITIES if total == 0 else f"{total} comunidades"
            parts.append(f"<p class='muted'>{contagem}; índice '{index}'.</p>")
        index_warning = scmp.get("index_warning")   # só binomial e binomial_z
        if index_warning:
            parts.append(
                f"<p class='warn'>Aviso do índice: {_texto(index_warning)}.</p>")
        options = _simi_options(scmp)   # só fora do padrão
        if options:
            parts.append(
                f"<p class='muted'>Opções da similitude: {_texto(options)}.</p>")
        if scmp.get("seuil_warning"):
            parts.append(
                f"<p class='warn'>Aviso do limiar: "
                f"{_texto(scmp['seuil_warning'])}.</p>")
        # sem arestas ("nenhum") e sem igraph ("ausente") não há modularidade
        if scmp.get("community_algorithm") == COMMUNITY_ALGORITHM:
            restarts = scmp["community_restarts"]
            parts.append(
                f"<p class='muted'>Louvain, melhor de {restarts} reinícios: "
                f"modularidade {_decimal(scmp['community_modularity'])}, "
                f"estabilidade {_decimal(scmp['community_stability'])} "
                f"({scmp['community_restarts_best']} de {restarts}).</p>")
        elif scmp.get("community_algorithm") == EDGE_BETWEENNESS_ALGORITHM:
            parts.append(
                f"<p class='muted'>Edge betweenness: modularidade "
                f"{_decimal(scmp['community_modularity'])}.</p>")
        parts.append(_figura(simi / "simi_graph.png", "rede de similitude", leitura))
        nodes = simi / "simi_nodes.csv"
        # a rede sem ligação não tem comunidade a listar
        if not warning and scmp.get("n_communities") != 0:
            df = _ler_csv(nodes, ("comunidade",))
            comm = df.groupby("comunidade")["forma"].apply(
                lambda s: ", ".join(s.head(10))).reset_index()
            comm.columns = ["comunidade", "formas (top)"]
            parts.append(comm.to_html(index=False, border=0))
        parts.append(_simi_betweenness(simi))     # só com o arquivo
        parts.append(_simi_sensitivity(simi))     # só com comunidades
        parts.append(_simi_word_networks(simi, scmp, leitura, sobras))   # --palavra

    # --- LDA ---
    lda = out_dir / "lda"
    if not fora("lda") and (lda / "lda_topics_py.csv").exists():
        parts.append(f"<h2>{TITULO_LDA}</h2>")
        parts.append(leitura.bloco("lda"))
        parts.append(avisos("lda"))
        df = _ler_csv(lda / "lda_topics_py.csv", ("topico",))
        topics = df.groupby("topico")["forma"].apply(
            lambda s: ", ".join(s.head(10))).reset_index()
        topics.columns = ["tópico", "formas (top)"]
        parts.append(topics.to_html(index=False, border=0))
        sobras = _sobras(out_dir, lda)
        palavras = lda / "lda_palavras.png"
        if palavras not in sobras:
            parts.append(_figura(palavras, "palavras de cada tópico", leitura))
        for var, mapa in _topicos_por_variavel(out_dir, sobras):
            parts.append(f"<h3>Tópicos por grupo: {_texto(var)}</h3>")
            parts.append(_figura(
                mapa, f"peso médio dos tópicos por {var}", leitura))
        lcmp = _read_json(lda / "lda_comparison.json") or {}
        if lcmp.get("ktuning") and (lda / "lda_ktuning.png").exists():
            kt = lcmp["ktuning"]
            parts.append(f"<p class='muted'>Escolha de k (ldatuning): sugerido "
                         f"k={kt.get('k_sugerido_combinado','?')} "
                         f"(por métrica: {kt.get('k_otimo_por_metrica',{})}).</p>")
            parts.append(_figura(lda / "lda_ktuning.png", "k-tuning da LDA", leitura))

    # --- distância de Labbé ---
    labbe = out_dir / "labbe"
    heatmap = labbe / "labbe_heatmap.png"
    if not fora("labbe") and heatmap.exists():
        parts.append(f"<h2>{TITULO_LABBE}</h2>")
        sobras = _sobras(out_dir, labbe)
        variavel, de_outra_rodada = _conferir_labbe(out_dir)
        pulada = de_outra_rodada or heatmap in sobras
        parts.append("" if pulada else leitura.bloco("labbe"))
        parts.append(_nota_das_sobras(labbe, sobras))
        parts.append(avisos("labbe"))
        if pulada:
            parts.append(f"<p class='warn'>{LABBE_SKIPPED_MSG}</p>")
        else:
            if variavel is not None:
                variable_line = LABBE_VARIABLE_MSG.format(variavel=variavel)
                parts.append(f"<p class='muted'>{_texto(variable_line)}</p>")
            parts.append(_figura(heatmap, "distância de Labbé", leitura))
            clusters = labbe / "labbe_clusters.png"
            if clusters not in sobras:
                parts.append(_figura(clusters, "agrupamento dos grupos", leitura))

    # --- emoções ---
    emo = out_dir / "emotions"
    if not fora("emotions"):
        sobras = _sobras(out_dir, emo)
        secao = [leitura.bloco("emotions"), _nota_das_sobras(emo, sobras),
                 avisos("emotions")]
        emo_info = _read_json(emo / "emotions.json")
        if emo_info:
            secao.append(f"<p class='muted'>{_emotions_line(emo_info)}</p>")
        secao.append(_figura(
            emo / "emotions_overall.png", "emoções médias no corpus", leitura))
        for im in sorted(set(emo.glob("emotions_by_*.png")) - sobras):
            secao.append(_figura(im, "emoções", leitura))
        parts += _com_titulo(TITULO_EMOCOES, secao)

    # --- extras ---
    extras = out_dir / "extras"
    secao = []
    vistos: set[str] = set()
    for titulo, variante, situacao in _extras_do_relatorio(out_dir, situacoes):
        titulo = _texto(titulo)
        if situacao is not None and situacao.situacao in FORA_DO_RELATORIO:
            secao.append(f"<h3>{titulo}</h3>")
            secao.append(_paragrafo_fora(situacao))
            continue
        bloco = ("" if situacao is None
                 else leitura.bloco("extras", situacao.variante))
        conteudo = _conteudo_do_extra(extras, variante, leitura)
        if conteudo:
            secao += [f"<h3>{titulo}</h3>", bloco]
        if situacao is not None:
            secao.append(avisos("extras", situacao.variante, vistos))
        secao.append(conteudo)
    parts += _com_titulo(TITULO_EXTRAS, secao)

    # --- KWIC ---
    kwic = out_dir / "kwic"
    if kwic.exists():
        kfiles = sorted(kwic.glob("kwic_*.csv"))
        if kfiles:
            parts.append("<h2>9. Concordâncias (KWIC)</h2>")
            vistos = set()
            for kf in kfiles:
                parts.append(f"<h3>{_kwic_title(kf.stem, kwic)}</h3>")
                variante = kf.stem.removeprefix(KWIC_FILE_PREFIX)
                situacao = situacao_etapas.procurar(situacoes, "kwic", variante)
                if situacao is not None and situacao.situacao in FORA_DO_RELATORIO:
                    parts.append(_paragrafo_fora(situacao))
                    continue
                parts.append(leitura.bloco("kwic", variante))
                parts.append(avisos("kwic", variante, vistos))
                parts.append(_figura(
                    kf.with_suffix(".png"), "ocorrências em cada documento", leitura))
                parts.append(_table(kf, maxrows=TABELA_MAXROWS,
                                    empty_msg=EMPTY_KWIC_MSG))

    # --- tópicos por embeddings, fora da análise completa ---
    embeddings = out_dir / "embeddings"
    rotulos = embeddings / "topicos_embeddings_rotulos.csv"
    if rotulos.exists() and not fora("embeddings"):
        parts.append(f"<h2>{TITULO_EMBEDDINGS}</h2>")
        parts.append(leitura.bloco("embeddings"))
        parts.append(avisos("embeddings"))
        parts.append(_table(rotulos))
        parts.append(_figura(embeddings / "topicos_embeddings_similaridade.png",
                             "semelhança entre os tópicos", leitura))

    parts.append("<p class='muted'>Gerado pelo pipeline análise-qualitativa-saúde. "
                 "Resultados de análise textual automatizada. Interpretar com o "
                 "ROTEIRO.md.</p>")
    parts.append("</body></html>")
    parts.insert(lugar_do_aviso, leitura.aviso())
    report = out_dir / "report.html"
    report.write_text("\n".join(p for p in parts if p), encoding="utf-8")
    return report


def _com_titulo(titulo: str, secao: list[str]) -> list[str]:
    """Põe o título na seção, ou devolve vazio quando ela não tem conteúdo."""
    return [f"<h2>{titulo}</h2>", *secao] if any(secao) else []


def _conteudo_do_extra(
    extras: Path, variante: str, leitura: InterpretacaoDoRelatorio,
) -> str:
    """Figuras e tabelas de uma variante do extras, ou vazio sem os arquivos.

    Args:
        extras: pasta ``extras`` da saída.
        variante: nome da variante, de ``_extras_do_relatorio``.
        leitura: interpretação do relatório, para a frase embaixo da figura.

    Returns:
        O HTML, sem o título.
    """
    def mostrar(nome: str, alt: str) -> str:
        return _figura(extras / f"{nome}.png", alt, leitura)

    if variante in ("wordcloud", "wordcloud_classes"):
        return mostrar(variante, "nuvem de palavras")
    if variante == "heatmap":
        return mostrar("heatmap_forms_classes", "heatmap")
    if variante == "conceitos":
        return (mostrar("conceitos_frequencia", "frequência dos conceitos")
                + _table(extras / "conceitos_frequencia.csv", TABELA_MAXROWS)
                + mostrar("conceitos_rede", "rede dos conceitos")
                + _table(extras / "conceitos_arestas.csv", TABELA_MAXROWS))
    if variante.startswith(PREFIXO_DA_ARVORE):
        return _arvore_do_extra(extras, variante, leitura)
    if variante.startswith(situacao_etapas.PREFIXO_DO_KEYNESS):
        return mostrar(variante, "palavras típicas dos dois lados") + _table(
            extras / f"{variante}.csv", PALAVRAS_POR_LADO, grupo=COLUNA_DO_LADO)
    if variante.startswith(PREFIXO_DAS_ASSOCIACOES):
        return mostrar(variante, "palavras atraídas e afastadas") + _table(
            extras / f"{variante}.csv", PALAVRAS_POR_LADO, grupo=COLUNA_DO_SINAL)
    nome, alt, maxrows = {
        "ngrams_n2": ("bigramas", "pares mais frequentes", NGRAMAS_MAXROWS),
        "ngrams_n3": ("trigramas", "trios mais frequentes", NGRAMAS_MAXROWS),
        VARIANTE_DO_YAKE: ("yake_keyphrases", "expressões-chave", TABELA_MAXROWS),
        "ppmi_pares": ("ppmi_pares", "rede dos pares que se atraem", TABELA_MAXROWS),
    }[variante]
    return mostrar(nome, alt) + _table(extras / f"{nome}.csv", maxrows)


def _arvore_do_extra(
    extras: Path, variante: str, leitura: InterpretacaoDoRelatorio,
) -> str:
    """Figura da árvore de palavras e o nome do arquivo com a árvore inteira."""
    texto = extras / f"{variante}.txt"
    imagem = _figura(extras / f"{variante}.png", "árvore de palavras", leitura)
    if not texto.exists():
        return imagem
    nota = ARVORE_NOTE.format(arquivo=_texto(f"{extras.name}/{texto.name}"))
    return f"{imagem}<p class='muted'>{nota}</p>"


def _kwic_title(stem: str, pasta: Path | None = None) -> str:
    """Título da seção de um CSV do KWIC, tirado do nome do arquivo.

    O nome é ``kwic_<consulta>_<modo>.csv``. O modo lema, o padrão, sai do
    título, e o modo exato vira "(forma exata)", para as duas concordâncias da
    mesma consulta não terem o mesmo título. Nome sem modo, de versão anterior,
    dá só a consulta. O modo regex (``kwic_<stem>_regex_<hash>.csv``) tem o
    título feito da expressão, lida do manifesto do mesmo nome, ou do stem e
    do hash quando o manifesto falta ou é de outra expressão.

    Args:
        stem: nome do arquivo sem a extensão.
        pasta: pasta ``kwic`` onde está o manifesto do modo regex.

    Returns:
        O título da seção, com o HTML escapado.
    """
    query = stem.removeprefix(KWIC_FILE_PREFIX)
    regex = KWIC_REGEX_STEM.search(query)
    if regex is not None:
        return _kwic_regex_title(query, regex.group(1), pasta)
    for mode, label in KWIC_MODE_LABELS.items():
        if query.endswith(f"_{mode}"):
            return f"{_texto(query.removesuffix(f'_{mode}'))}{label}"
    return _texto(query)


def _kwic_regex_title(variante: str, digest: str, pasta: Path | None) -> str:
    """Título da seção de um CSV do modo regex do KWIC.

    Args:
        variante: nome do arquivo sem o prefixo e a extensão.
        digest: hash do nome do arquivo.
        pasta: pasta ``kwic``, ou None para não ler o manifesto.

    Returns:
        A expressão do manifesto, escapada, quando ela dá a mesma variante, e
        senão o stem e o hash.
    """
    if pasta is not None:
        dados = manifesto.ler_json(pasta / manifesto.nome_manifesto("kwic", variante))
        parametros = (dados or {}).get("parametros")
        consulta = parametros.get("query") if isinstance(parametros, dict) else None
        if isinstance(consulta, str) and _variante_regex(consulta) == variante:
            return KWIC_REGEX_LABEL.format(consulta=html.escape(forma_regex(consulta)))
    stem = variante.removesuffix(f"_{MODO_REGEX}_{digest}")
    return KWIC_REGEX_LABEL_SEM_MANIFESTO.format(stem=html.escape(stem), hash=digest)


def _variante_regex(consulta: str) -> str | None:
    """Variante do nome do arquivo da expressão, ou None se ela não serve.

    Args:
        consulta: expressão lida do manifesto.

    Returns:
        A variante, ou None quando a expressão tem caractere fora do UTF-8.
    """
    try:
        return kwic_variant(consulta, MODO_REGEX)
    except ConfigError:
        return None


def main() -> int:
    """Gera o relatório da pasta e avisa cada etapa que fica de fora.

    Returns:
        0, ou 2 com "ERRO: ..." quando a pasta não é de saída do pipeline, o
        arquivo do ``--nomes-classes`` não serve ou o ``report.html`` não pode
        ser gravado.
    """
    parser = argparse.ArgumentParser(description="Relatório HTML consolidado")
    parser.add_argument("--prepared", required=True)
    parser.add_argument(
        "--nomes-classes", type=Path, default=None, metavar="ARQUIVO.json",
        help="nomes dados às classes da CHD: {\"divisao\": \"<12 primeiras letras "
             "do SHA-256 do chd_classes.csv>\", \"nomes\": {\"1\": \"...\"}}")
    args = parser.parse_args()
    prepared = Path(args.prepared)
    try:
        ler_pasta_preparada(prepared)
        nomes, aviso = {}, None
        if args.nomes_classes is not None:
            nomes, aviso = ler_nomes_das_classes(args.nomes_classes, prepared)
        path = build_report(prepared, nomes)
    except (PipelineError, OSError) as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if aviso:
        print(f">>> AVISO: {aviso}")
    for titulo, situacao in etapas_fora(prepared):
        print(OUTSIDE_CONSOLE_MSG.format(
            titulo=titulo, descricao=situacao_etapas.descrever(situacao)))
    print(f"Relatório gerado: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
