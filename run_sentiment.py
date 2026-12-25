#!/usr/bin/env python3
"""Parte 5c: sentimento pt-BR (léxico + negação). Baseline transparente, não clínico.

Uso:
    python run_sentiment.py --prepared OUT_DIR [--level uci] [--lexicon meu_lexico.csv]

--lexicon (opcional): CSV com colunas 'forma' e 'polaridade' (pos, neg ou neu)
para ajustar o léxico-semente ao seu domínio. A entrada do usuário substitui a
polaridade da semente: pos e neg movem o termo para o conjunto indicado, e neu
o tira dos dois. Com o mesmo termo em mais de uma linha, vale a última. O
separador (tab, ponto e vírgula ou vírgula) sai da primeira linha. Polaridade
desconhecida para com erro e o número da linha.

Saídas em OUT_DIR/sentiment/: sentiment_<level>.csv (uma linha por documento
ou UCE), a proporção de positivo, neutro e negativo no corpus
(sentiment_<level>_geral.csv e .png) e por valor de cada variável do
metadata.csv (sentiment_<level>_por_<trecho>.csv e .png, com o nome da
variável trocado por um trecho seguro para arquivo). Os valores da variável
saem em ordem de ponto de código depois da NFC, e o documento sem a variável
entra como "(sem valor)", no fim. Ficam sem gráfico, com aviso: a variável
source que o import cria sem o metadata.csv, a variável de um valor só e a
variável em que cada valor tem um documento só (identificador). Sem nenhuma
variável que sobre, sai só o gráfico geral.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
import unicodedata
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.text import Text

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    figuras,
    manifesto,
    segment_uces,
)
from labiialex_pipeline.corpus import (  # noqa: E402
    Uci,
    import_prepared,
    text_tokens,
)
from labiialex_pipeline.figuras_classes import (  # noqa: E402
    escrever_em_duas_linhas)
from labiialex_pipeline.nome_de_arquivo import cortar_nome  # noqa: E402
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.preprocess import (  # noqa: E402
    SYNONYM_DELIMITERS,
    Preprocessor,
    load_preprocessor,
    read_config_text,
)
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402
from labiialex_pipeline.sentiment import (  # noqa: E402
    SEED_NEGATIVE,
    SEED_POSITIVE,
    label_for,
    score_text,
)
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ConfigError,
    PipelineError,
)

#: Colunas do léxico do usuário (--lexicon).
COL_FORMA = "forma"
COL_POLARIDADE = "polaridade"
#: Polaridades aceitas no léxico do usuário.
POLARIDADE_POSITIVA = "pos"
POLARIDADE_NEGATIVA = "neg"
POLARIDADE_NEUTRA = "neu"
POLARIDADES: tuple[str, ...] = (
    POLARIDADE_POSITIVA, POLARIDADE_NEGATIVA, POLARIDADE_NEUTRA,
)

#: Aviso das entradas do léxico do usuário que não casam com nada.
AVISO_ENTRADAS_AUSENTES = (
    "{ausentes} de {total} entradas do --lexicon não ocorrem no "
    "corpus e não contam. Confira a grafia, o acento e, na entrada de mais de "
    "uma palavra, se ela está no --expressions da preparação."
)

#: Classes do sentimento, na ordem das figuras e dos CSV de apoio.
ROTULOS: tuple[str, ...] = ("positivo", "neutro", "negativo")
#: Cor de cada classe nas figuras.
CORES: dict[str, str] = {
    "positivo": figuras.COR_ACIMA, "neutro": figuras.LINHA,
    "negativo": figuras.COR_ABAIXO,
}
#: Cor do texto escrito sobre cada classe.
TINTAS: dict[str, str] = {
    rotulo: figuras.letra_sobre(fundo) for rotulo, fundo in CORES.items()}
#: Colunas do sentimento que não são variável do corpus, na ordem da mensagem.
ORDEM_COLUNAS_FIXAS: tuple[str, ...] = (
    "doc_id", "uci_id", "score", "n_pos", "n_neg", "rotulo")
COLUNAS_FIXAS: frozenset[str] = frozenset(ORDEM_COLUNAS_FIXAS)
#: Colunas que o quadro de cada nível tem de fato. No nível ``uci`` não há
#: ``uci_id``, e a variável com esse nome vira coluna comum do quadro.
COLUNAS_DO_QUADRO: dict[str, tuple[str, ...]] = {
    "uci": tuple(c for c in ORDEM_COLUNAS_FIXAS if c != "uci_id"),
    "uce": ORDEM_COLUNAS_FIXAS,
}
#: Erro da variável com o nome de uma coluna do quadro. Cita só nomes.
ERRO_COLUNA_CALCULADA = (
    "variável do corpus com o nome de uma coluna do quadro do sentimento no "
    "nível {nivel} ({colunas}): {variaveis}. O valor calculado sobrescreveria "
    "a variável. Renomeie a coluna no metadata.csv (ou na planilha do corpus) "
    "e rode de novo."
)
#: Colunas dos CSV de apoio. O por variável começa por variável e valor, com
#: nomes fixos, para que nenhuma variável colida com outra coluna.
COL_VARIAVEL = "variavel"
COL_VALOR = "valor"
COL_ROTULO = "rotulo"
COL_N = "n"
COL_PROPORCAO = "proporcao"
#: O que vira ``_`` no trecho do nome de arquivo tirado do nome da variável.
PADRAO_FORA_DO_NOME = re.compile(r"[^A-Za-z0-9_-]")
#: Aviso das figuras de uma rodada anterior que saíram da pasta. Não cita a
#: variável.
AVISO_SOBRAS = (
    "a pasta {pasta} tinha gráficos {prefixo}* de uma rodada anterior, que "
    "esta rodada não grava. Arquivos apagados: {total}."
)
#: Valor do documento sem a variável, sempre no fim da ordem.
SEM_VALOR = "(sem valor)"
#: Variável que o import cria quando o corpus não tem metadata.csv.
VARIAVEL_DO_IMPORT = "source"
#: Ressalva que vai na nota de toda figura, como no README.
RESSALVA = "contagem por léxico, não validada clinicamente"
#: Altura de cada barra e do resto da figura, em polegadas.
ALTURA_DA_BARRA = 0.32
MARGEM_DA_FIGURA = 1.05
#: Formato dos CSV de apoio, como os demais CSV do pacote.
SEPARADOR_CSV = ";"
FIM_DE_LINHA = "\n"
#: Avisos da escolha das variáveis. Nenhum cita valor de variável.
AVISO_SEM_VARIAVEL = (
    ">>> AVISO: nenhuma variável para os gráficos por valor (sem "
    "metadata.csv, a variável 'source' com o nome de cada documento fica de "
    "fora); sai só o gráfico geral do sentimento."
)
AVISO_VALOR_UNICO = (
    ">>> AVISO: a variável '{variavel}' tem um valor só; sem gráfico por "
    "'{variavel}'."
)
AVISO_COLUNA_CALCULADA = (
    ">>> AVISO: a variável '{variavel}' tem o nome de uma coluna calculada "
    "pelo sentimento, que a substitui no quadro; sem gráfico e sem CSV por "
    "'{variavel}'. Renomeie a coluna no metadata.csv."
)
AVISO_IDENTIFICADOR = (
    ">>> AVISO: a variável '{variavel}' tem um documento por valor, como um "
    "identificador; sem gráfico e sem CSV por '{variavel}'."
)
AVISO_MEDIA_IDENTIFICADOR = (
    ">>> AVISO: a variável '{variavel}' tem um documento por valor, como um "
    "identificador; sem score médio por '{variavel}' no terminal."
)
#: Motivo de cada variável na escolha dos gráficos e do score médio.
MOTIVO_GRAFICO = "grafico"
MOTIVO_IMPORT = "import"
MOTIVO_COLUNA_CALCULADA = "coluna_calculada"
MOTIVO_VALOR_UNICO = "valor_unico"
MOTIVO_IDENTIFICADOR = "identificador"


def load_extra_lexicon(
    path: Path, processor: Preprocessor,
) -> tuple[frozenset[str], frozenset[str]]:
    """Ajusta o léxico semente com os termos do arquivo do usuário.

    O arquivo tem as colunas ``forma`` e ``polaridade``. O separador (tab,
    ponto e vírgula ou vírgula) sai da primeira linha, como nos sinônimos. A
    polaridade é ``pos``, ``neg`` ou ``neu``, sem diferenciar caixa. A entrada
    do usuário substitui a da semente: ``pos`` e ``neg`` põem o lema só no
    conjunto indicado, e ``neu`` o tira dos dois. Quando o mesmo lema aparece
    em mais de uma linha (a mesma forma repetida ou duas formas do mesmo
    lema), vale a última linha.

    Args:
        path: Caminho do CSV do léxico do usuário.
        processor: Pré-processador da preparação, que dá o lema de cada forma.

    Returns:
        Os conjuntos de lemas positivos e negativos.

    Raises:
        ConfigError: se o arquivo não pode ser lido, se falta a coluna
            ``forma`` ou ``polaridade``, ou se uma linha traz polaridade
            desconhecida (a mensagem dá o número da linha).
    """
    pos, neg = set(SEED_POSITIVE), set(SEED_NEGATIVE)
    for lemma, polarity in _ler_escolhas(path, processor).items():
        pos.discard(lemma)
        neg.discard(lemma)
        if polarity == POLARIDADE_POSITIVA:
            pos.add(lemma)
        elif polarity == POLARIDADE_NEGATIVA:
            neg.add(lemma)
    return frozenset(pos), frozenset(neg)


def _ler_escolhas(path: Path, processor: Preprocessor) -> dict[str, str]:
    """Lê a polaridade de cada lema do arquivo do usuário.

    A forma passa pela forma de busca do KWIC (``Preprocessor.query_form``) e
    vira lema: a expressão do estudo vale escrita com espaço ou sublinhado.

    Args:
        path: Caminho do CSV do léxico do usuário.
        processor: Pré-processador da preparação.

    Returns:
        A polaridade de cada lema. Com o lema repetido, vale a última linha.

    Raises:
        ConfigError: como em ``load_extra_lexicon``.
    """
    lines = read_config_text(path).splitlines()
    if not lines:
        return {}
    delimiter = next((d for d in SYNONYM_DELIMITERS if d in lines[0]), ",")
    reader = csv.DictReader(lines, delimiter=delimiter)
    header = [h.strip().lower() for h in reader.fieldnames or []]
    missing = [c for c in (COL_FORMA, COL_POLARIDADE) if c not in header]
    if missing:
        raise ConfigError(
            f"Léxico {path}: falta a coluna {', '.join(missing)} no cabeçalho "
            f"(esperado {COL_FORMA}{delimiter}{COL_POLARIDADE})."
        )
    reader.fieldnames = header
    escolhas: dict[str, str] = {}   # lema -> polaridade, a última linha vence
    for row in reader:
        form = (row.get(COL_FORMA) or "").lower().strip()
        polarity = (row.get(COL_POLARIDADE) or "").lower().strip()
        if not form:
            continue
        if polarity not in POLARIDADES:
            raise ConfigError(
                f"Léxico {path}, linha {reader.line_num}: polaridade "
                f"desconhecida {polarity!r}; use {', '.join(POLARIDADES)}."
            )
        escolhas[processor.lemma(processor.query_form(form))] = polarity
    return escolhas


def _avisos_do_lexico(
    path: Path, processor: Preprocessor, ucis: list[Uci],
) -> list[str]:
    """Avisa quantas entradas do léxico do usuário não ocorrem no corpus.

    Args:
        path: Caminho do CSV do léxico do usuário.
        processor: Pré-processador da preparação.
        ucis: documentos do corpus.

    Returns:
        Um aviso, só com as contagens de lemas, ou nenhum.
    """
    entradas = set(_ler_escolhas(path, processor))
    no_corpus = {processor.lemma(token) for uci in ucis
                 for token in set(text_tokens(uci.text, processor))}
    ausentes = len(entradas - no_corpus)
    if not ausentes:
        return []
    return [AVISO_ENTRADAS_AUSENTES.format(ausentes=ausentes,
                                           total=len(entradas))]


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentimento pt-BR (léxico + negação)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--level", choices=["uci", "uce"], default="uci")
    parser.add_argument("--lexicon", default="")
    args = parser.parse_args()

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "sentiment", args, Path(args.prepared),
            arquivos={"lexicon": args.lexicon or None},
            avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Pontua o sentimento por documento.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos já mostrados (do léxico e das
        figuras apagadas), que vão para o manifesto. O manifesto só é gravado com código 0.
    """
    prepared = Path(args.prepared)
    info = ler_pasta_preparada(prepared)
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    _conferir_colunas_calculadas(ucis, args.level)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)

    positive, negative = SEED_POSITIVE, SEED_NEGATIVE
    if args.lexicon:
        positive, negative = load_extra_lexicon(Path(args.lexicon), processor)
    print(f"Léxico: {len(positive)} positivos, {len(negative)} negativos.")
    avisos: list[str] = []
    if args.lexicon:
        avisos = _avisos_do_lexico(Path(args.lexicon), processor, ucis)
        for linha in manifesto.formatar_avisos(avisos):
            print(linha)

    rows = []
    if args.level == "uci":
        for uci in ucis:
            score, npos, nneg = score_text(uci.text, processor, positive, negative)
            rows.append({"doc_id": uci.uci_id, **uci.variables,
                         "score": score, "n_pos": npos, "n_neg": nneg,
                         "rotulo": label_for(score)})
    else:
        # o mesmo estado do lema da preparação (RN-11); o escore não o usa
        processor.set_lemma_states(build_lemma_states(ucis, processor))
        for uci in ucis:
            for uce in segment_uces(uci, processor, uce_size=info.get("uce_size_target", 40)):
                score, npos, nneg = score_text(uce.text, processor, positive, negative)
                rows.append({"doc_id": uce.uce_id, "uci_id": uci.uci_id, **uci.variables,
                             "score": score, "n_pos": npos, "n_neg": nneg,
                             "rotulo": label_for(score)})

    frame = pd.DataFrame(rows)
    out_dir = abrir_etapa("sentiment", prepared)
    out_path = out_dir / f"sentiment_{args.level}.csv"
    frame.to_csv(out_path, sep=";", index=False, encoding="utf-8")

    print(f"\nDistribuição geral: "
          f"{dict(frame['rotulo'].value_counts())}")
    for linha in linhas_score_medio(frame, ucis):
        print(linha)
    for linha in gravar_graficos(frame, ucis, out_dir, args.level):
        print(linha)
    prefixo = f"sentiment_{args.level}_por_"
    trechos = nomes_de_arquivo(escolher_variaveis(ucis)[0])
    novos = apagar_sobras(out_dir, prefixo, trechos.values())
    for linha in manifesto.formatar_avisos(novos):
        print(linha)
    avisos = [*avisos, *novos]
    print(f"\nResultados em {out_path}")
    print(f"Aviso: {RESSALVA}; amplie o léxico ao seu domínio.")
    return 0, avisos


def proporcao_geral(frame: pd.DataFrame) -> pd.DataFrame:
    """Conta as classes do sentimento no corpus e a proporção de cada uma.

    Args:
        frame: quadro do sentimento, com a coluna ``rotulo``.

    Returns:
        Uma linha por classe, na ordem de ``ROTULOS`` e com zero na classe
        ausente: ``rotulo``, ``n`` e ``proporcao`` (n sobre o total).
    """
    contagem = frame[COL_ROTULO].value_counts()
    n = [int(contagem.get(rotulo, 0)) for rotulo in ROTULOS]
    total = sum(n)
    return pd.DataFrame({
        COL_ROTULO: list(ROTULOS),
        COL_N: n,
        COL_PROPORCAO: [k / total if total else 0.0 for k in n],
    })


def proporcao_por_variavel(frame: pd.DataFrame, variavel: str) -> pd.DataFrame:
    """Conta as classes do sentimento por valor de uma variável.

    O valor passa a NFC, sem espaço nas pontas, e o documento sem a variável
    (vazio ou ausente) entra como ``SEM_VALOR``. Os valores saem em ordem de
    ponto de código, com ``SEM_VALOR`` no fim, e as classes na ordem de
    ``ROTULOS``.

    Args:
        frame: quadro do sentimento, com a coluna ``rotulo`` e a da variável.
        variavel: nome da coluna da variável.

    Returns:
        Uma linha por valor e classe, com as colunas fixas ``variavel`` (o
        nome original), ``valor``, ``rotulo``, ``n`` e ``proporcao`` (n sobre
        o total do valor, que soma 1 por valor).
    """
    valores = _valores_da_variavel(frame, variavel)
    partes = []
    for valor in _ordenar_valores(valores):
        tabela = proporcao_geral(frame[valores == valor])
        partes.append(pd.DataFrame({
            COL_VARIAVEL: variavel, COL_VALOR: valor,
            COL_ROTULO: tabela[COL_ROTULO], COL_N: tabela[COL_N],
            COL_PROPORCAO: tabela[COL_PROPORCAO],
        }))
    return pd.concat(partes, ignore_index=True)


def escolher_variaveis(ucis: list[Uci]) -> tuple[list[str], list[str]]:
    """Escolhe as variáveis que ganham gráfico por valor.

    Ficam de fora, com aviso: a variável ``source`` que o import cria quando
    o documento não está no metadata.csv (o valor é o próprio nome do
    documento), a variável com o nome de uma coluna calculada
    (``COLUNAS_FIXAS``; pelo ``main()`` só chega aqui a ``uci_id`` no nível
    ``uci``, porque as que colidem com o quadro do nível param antes, em
    ``_conferir_colunas_calculadas``), a variável de um valor só e a
    variável em que cada valor presente tem um documento só, como um
    identificador de participante. Os
    documentos sem a variável contam como um valor, ``SEM_VALOR``, que não
    entra na conta do identificador.

    Args:
        ucis: documentos do corpus, com as variáveis.

    Returns:
        As variáveis na ordem em que aparecem no corpus, e os avisos, que não
        citam nenhum valor.
    """
    motivos = classificar_variaveis(ucis)
    if all(m == MOTIVO_IMPORT for m in motivos.values()):
        return [], [AVISO_SEM_VARIAVEL]
    escolhidas: list[str] = []
    avisos: list[str] = []
    for nome, motivo in motivos.items():
        if motivo == MOTIVO_COLUNA_CALCULADA:
            avisos.append(AVISO_COLUNA_CALCULADA.format(variavel=nome))
        elif motivo == MOTIVO_VALOR_UNICO:
            avisos.append(AVISO_VALOR_UNICO.format(variavel=nome))
        elif motivo == MOTIVO_IDENTIFICADOR:
            avisos.append(AVISO_IDENTIFICADOR.format(variavel=nome))
        elif motivo == MOTIVO_GRAFICO:
            escolhidas.append(nome)
    return escolhidas, avisos


def classificar_variaveis(ucis: list[Uci]) -> dict[str, str]:
    """Dá o motivo de cada variável do corpus, a regra única da escolha.

    Os gráficos (``escolher_variaveis``) e o score médio do terminal
    (``linhas_score_medio``) partem desta classificação, para que a regra do
    identificador não se repita.

    Args:
        ucis: documentos do corpus, com as variáveis.

    Returns:
        Cada variável, na ordem em que aparece no corpus, com o motivo:
        ``MOTIVO_IMPORT`` (a ``source`` do import), ``MOTIVO_COLUNA_CALCULADA``,
        ``MOTIVO_VALOR_UNICO``, ``MOTIVO_IDENTIFICADOR`` (cada valor presente
        com um documento só) ou ``MOTIVO_GRAFICO``.
    """
    nomes: list[str] = []
    for uci in ucis:
        for nome in uci.variables:
            if nome not in nomes:
                nomes.append(nome)
    motivos: dict[str, str] = {}
    for nome in nomes:
        valores = [_limpar_valor(uci.variables.get(nome)) for uci in ucis]
        presentes = [v for v in valores if v != SEM_VALOR]
        if _e_variavel_do_import(nome, ucis):
            motivos[nome] = MOTIVO_IMPORT
        elif nome in COLUNAS_FIXAS:
            motivos[nome] = MOTIVO_COLUNA_CALCULADA
        elif len(set(valores)) < 2:
            motivos[nome] = MOTIVO_VALOR_UNICO
        elif len(set(presentes)) == len(presentes):
            motivos[nome] = MOTIVO_IDENTIFICADOR
        else:
            motivos[nome] = MOTIVO_GRAFICO
    return motivos


def linhas_score_medio(frame: pd.DataFrame, ucis: list[Uci]) -> list[str]:
    """Monta o score médio por variável para o terminal.

    A escolha vem só de ``classificar_variaveis``, a mesma regra dos
    gráficos: a variável que ganha gráfico ganha o bloco de médias, o
    identificador ganha um aviso sem valor no lugar do bloco, e as demais
    (``source`` do import, coluna calculada, que pelo ``main()`` só pode ser
    a ``uci_id`` no nível ``uci``, valor único) ficam sem bloco e
    sem linha aqui, porque os avisos delas já saem com os gráficos.

    Args:
        frame: quadro do sentimento do nível.
        ucis: documentos do corpus, para classificar as variáveis.

    Returns:
        As linhas para o terminal, na ordem das variáveis no corpus.
    """
    linhas: list[str] = []
    for var, motivo in classificar_variaveis(ucis).items():
        if motivo == MOTIVO_IDENTIFICADOR:
            linhas.append(AVISO_MEDIA_IDENTIFICADOR.format(variavel=var))
        elif motivo == MOTIVO_GRAFICO:
            linhas.append(f"\nScore médio por '{var}':")
            linhas.append(
                frame.groupby(var)["score"].mean().round(2).to_string())
    return linhas


def nomes_de_arquivo(variaveis: list[str]) -> dict[str, str]:
    """Dá a cada variável um trecho seguro para o nome do arquivo.

    O nome passa a NFC, cada caractere fora de ``[A-Za-z0-9_-]`` vira ``_``,
    e o nome longo é cortado (``cortar_nome``). Quando dois nomes dão o mesmo trecho, sem diferenciar caixa
    (``casefold``, porque o sistema de arquivos do macOS e o do Windows não
    diferenciam), ou o trecho já é de outra variável, o seguinte na ordem
    recebe o sufixo ``_2``, ``_3`` e assim por diante, o primeiro livre. Os
    trechos que não precisam de sufixo são reservados antes, para que o
    sufixo não tome o nome de outra variável.

    Args:
        variaveis: nomes das variáveis, na ordem dos gráficos.

    Returns:
        O trecho de cada variável, sem repetição.
    """
    base = {v: _trecho_seguro(v) for v in variaveis}
    usados: set[str] = set()
    trechos: dict[str, str] = {}
    pendentes: list[str] = []
    for variavel in variaveis:
        if base[variavel].casefold() in usados:
            pendentes.append(variavel)
        else:
            trechos[variavel] = base[variavel]
            usados.add(base[variavel].casefold())
    for variavel in pendentes:
        sufixo = 2
        while f"{base[variavel]}_{sufixo}".casefold() in usados:
            sufixo += 1
        trechos[variavel] = f"{base[variavel]}_{sufixo}"
        usados.add(trechos[variavel].casefold())
    return {v: trechos[v] for v in variaveis}


def figura_geral(tabela: pd.DataFrame, nivel: str) -> Figure:
    """Desenha a proporção de cada classe no corpus, numa barra só.

    Args:
        tabela: saída de ``proporcao_geral``.
        nivel: nível do sentimento (``uci`` ou ``uce``), para o eixo.

    Returns:
        A figura, que o chamador grava e fecha.
    """
    return _figura_empilhada({"corpus": dict(zip(tabela[COL_ROTULO], tabela[COL_N]))},
                             nivel, "")


def figura_por_variavel(tabela: pd.DataFrame, variavel: str, nivel: str) -> Figure:
    """Desenha a proporção de cada classe por valor da variável, empilhada.

    O rótulo de cada valor traz o número de documentos (ou UCEs) dele.

    Args:
        tabela: saída de ``proporcao_por_variavel``.
        variavel: nome da variável.
        nivel: nível do sentimento (``uci`` ou ``uce``), para o eixo.

    Returns:
        A figura, que o chamador grava e fecha.
    """
    contagens: dict[str, dict[str, int]] = {}
    for valor, rotulo, n in zip(tabela[COL_VALOR], tabela[COL_ROTULO], tabela[COL_N]):
        contagens.setdefault(valor, {})[rotulo] = int(n)
    grupos, corte = figuras.cortar_grupos(
        {valor: sum(partes.values()) for valor, partes in contagens.items()})
    return _figura_empilhada({g: contagens[g] for g in grupos}, nivel,
                             f" Variável: {variavel}.{corte}")


def _figura_empilhada(
    contagens: dict[str, dict[str, int]], nivel: str, complemento: str,
) -> Figure:
    """Desenha uma barra deitada de 100% por grupo, com o percentual e o n.

    Args:
        contagens: por grupo, quantos de cada classe.
        nivel: nível do sentimento, para o eixo.
        complemento: fim da nota.

    Returns:
        A figura.
    """
    nomes = escrever_em_duas_linhas([str(g) for g in contagens], figuras.MAX_ROTULO)
    with figuras.estilo():
        figura, ax = figuras.nova(
            altura=len(contagens) * ALTURA_DA_BARRA + MARGEM_DA_FIGURA)
        inicio = np.zeros(len(contagens))
        textos: list[tuple[float, str, Text]] = []
        for rotulo in ROTULOS:
            ns = np.array([partes.get(rotulo, 0) for partes in contagens.values()])
            totais = np.array([max(sum(p.values()), 1) for p in contagens.values()])
            fatias = ns / totais
            ax.barh(range(len(contagens)), fatias, left=inicio, color=CORES[rotulo],
                    edgecolor=figuras.borda(CORES[rotulo]), linewidth=0.8, label=rotulo,
                    height=figuras.ESPESSURA_DA_BARRA)
            for y, (fatia, n) in enumerate(zip(fatias, ns)):
                if n:
                    percentual = f"{figuras.escrever_numero(100 * fatia, 0)}%"
                    textos.append((fatia, percentual, ax.text(
                        inicio[y] + fatia / 2, y, f"{percentual} ({n})",
                        ha="center", va="center", fontsize=figuras.CORPO_MENOR,
                        color=TINTAS[rotulo])))
            inicio += fatias
        ax.set_yticks(range(len(contagens)), [
            f"{nome} (n = {sum(partes.values())})"
            for nome, partes in zip(nomes, contagens.values())])
        ax.set_xlim(0, 1)
        ax.set_ylim(len(contagens) - 0.5, -0.5)
        ax.set_xticks(np.linspace(0, 1, 5), ["0%", "25%", "50%", "75%", "100%"])
        ax.set_xlabel(f"proporção de {_unidade(nivel)}")
        ax.tick_params(axis="y", length=0)
        ax.spines["left"].set_visible(False)
        figura.legend(*ax.get_legend_handles_labels(), loc="outside upper left",
                      ncols=len(ROTULOS), handlelength=1.0)
        nota = f"Sentimento: {RESSALVA}.{complemento}"
        rodape = figuras.anotar(figura, nota)
        figura.canvas.draw()   # posição final, para medir as fatias
        if _encurtar_textos(textos, ax.get_window_extent().width):
            rodape.set_text(figuras.quebrar_nota(
                figura, f"{nota} O número que não cabe na fatia está na tabela."))
    return figura


def _encurtar_textos(textos: list[tuple[float, str, Text]], largura: float) -> bool:
    """Tira o n, e depois o percentual, do texto mais largo que a fatia.

    Args:
        textos: fatia, percentual escrito e texto desenhado.
        largura: largura do gráfico, em pixels.

    Returns:
        Se algum texto foi encurtado.
    """
    encurtou = False
    for fatia, percentual, texto in textos:
        for menor in (percentual, ""):
            if texto.get_window_extent().width <= fatia * largura * 0.92:
                break
            texto.set_text(menor)
            encurtou = True
    return encurtou


def gravar_graficos(
    frame: pd.DataFrame, ucis: list[Uci], out_dir: Path, nivel: str,
) -> list[str]:
    """Grava os gráficos geral e por variável e os CSV que os alimentam.

    Args:
        frame: quadro do sentimento do nível.
        ucis: documentos do corpus, para escolher as variáveis.
        out_dir: pasta ``sentiment``.
        nivel: nível do sentimento (``uci`` ou ``uce``).

    Returns:
        As linhas para o terminal: avisos e arquivos gravados.
    """
    prefixo = f"sentiment_{nivel}"
    linhas: list[str] = []
    geral = proporcao_geral(frame)
    _gravar_csv(geral, out_dir / f"{prefixo}_geral.csv")
    _gravar_figura(figura_geral(geral, nivel), out_dir / f"{prefixo}_geral.png")
    linhas.append(f"\nProporção geral -> {prefixo}_geral.csv / .png")
    variaveis, avisos = escolher_variaveis(ucis)
    linhas.extend(avisos)
    trechos = nomes_de_arquivo(variaveis)
    for variavel in variaveis:
        tabela = proporcao_por_variavel(frame, variavel)
        nome = f"{prefixo}_por_{trechos[variavel]}"
        _gravar_csv(tabela, out_dir / f"{nome}.csv")
        _gravar_figura(figura_por_variavel(tabela, variavel, nivel),
                       out_dir / f"{nome}.png")
        linhas.append(f"Proporção por '{variavel}' -> {nome}.csv / .png")
    return linhas


def apagar_sobras(pasta: Path, prefixo: str, trechos: Iterable[str]) -> list[str]:
    """Apaga os gráficos por variável que esta rodada não gravou.

    São os de uma variável que saiu do estudo ou que tinha outro nome de
    arquivo. Sem isso, o relatório mostraria a figura antiga ao lado da nova.
    Só saem CSV e PNG com o prefixo. O arquivo da rodada é reconhecido no
    disco, porque o macOS não separa caixa nem forma de acentuar.

    Args:
        pasta: pasta das saídas da etapa.
        prefixo: começo do nome dos gráficos por variável.
        trechos: resto do nome dos gráficos desta rodada, sem a extensão.

    Returns:
        Um aviso com o total apagado, ou nenhum.
    """
    atuais = [caminho for trecho in trechos for extensao in (".csv", ".png")
              if (caminho := pasta / f"{prefixo}{trecho}{extensao}").exists()]
    sobras = [arquivo for arquivo in sorted(pasta.iterdir())
              if arquivo.name.startswith(prefixo)
              and arquivo.suffix in (".csv", ".png") and arquivo.is_file()
              and not any(arquivo.samefile(atual) for atual in atuais)]
    for arquivo in sobras:
        arquivo.unlink()
    if not sobras:
        return []
    return [AVISO_SOBRAS.format(total=len(sobras), prefixo=prefixo,
                                pasta=pasta.name)]


def _trecho_seguro(variavel: str) -> str:
    """Troca por ``_`` o que não cabe no nome de arquivo.

    Args:
        variavel: nome da variável.

    Returns:
        O nome em NFC, com cada caractere fora de ``[A-Za-z0-9_-]`` trocado
        por ``_``, cortado se for longo.
    """
    return cortar_nome(
        PADRAO_FORA_DO_NOME.sub("_", unicodedata.normalize("NFC", variavel)))


def _unidade(nivel: str) -> str:
    """Dá o nome da unidade contada no eixo.

    Args:
        nivel: nível do sentimento (``uci`` ou ``uce``).

    Returns:
        ``documentos`` no nível ``uci`` e ``UCEs`` no nível ``uce``.
    """
    return "documentos" if nivel == "uci" else "UCEs"


def _limpar_valor(valor: object) -> str:
    """Normaliza o valor de uma variável para contar e ordenar.

    Args:
        valor: valor lido do quadro ou da UCI, que pode faltar.

    Returns:
        O valor como texto em NFC, sem espaço nas pontas, ou ``SEM_VALOR``
        quando é vazio ou ausente.
    """
    if valor is None or pd.isna(valor):
        return SEM_VALOR
    texto = unicodedata.normalize("NFC", str(valor)).strip()
    return texto or SEM_VALOR


def _valores_da_variavel(frame: pd.DataFrame, variavel: str) -> pd.Series:
    """Lê a coluna da variável com os valores normalizados.

    Args:
        frame: quadro do sentimento.
        variavel: nome da coluna da variável.

    Returns:
        Os valores por ``_limpar_valor``, com ``SEM_VALOR`` em todas as linhas
        quando a coluna não existe.
    """
    if variavel not in frame.columns:
        return pd.Series(SEM_VALOR, index=frame.index)
    return frame[variavel].map(_limpar_valor)


def _ordenar_valores(valores: pd.Series) -> list[str]:
    """Ordena os valores distintos de uma variável.

    Args:
        valores: valores já normalizados por ``_limpar_valor``.

    Returns:
        Os valores distintos em ordem de ponto de código, com ``SEM_VALOR``
        no fim.
    """
    distintos = set(valores)
    ordem = sorted(distintos - {SEM_VALOR})
    if SEM_VALOR in distintos:
        ordem.append(SEM_VALOR)
    return ordem


def _conferir_colunas_calculadas(ucis: list[Uci], nivel: str) -> None:
    """Para a etapa se uma variável tem o nome de uma coluna do quadro do nível.

    O nome é a chave que o import gravou em ``uci.variables`` (no
    metadata.csv, o cabeçalho sem os espaços das pontas; na planilha, o nome
    da coluna como está), comparado sem mudar a caixa, porque é essa chave
    que o quadro do sentimento usa e que o valor calculado sobrescreveria.
    A variável ``uci_id`` no nível ``uci`` não colide e segue para a
    classificação, que a deixa sem gráfico, com aviso.

    Args:
        ucis: documentos do corpus, com as variáveis.
        nivel: ``uci`` ou ``uce``, o nível do quadro.

    Raises:
        ConfigError: alguma variável se chama como uma coluna de
            ``COLUNAS_DO_QUADRO[nivel]``. A mensagem cita só os nomes, na
            ordem do corpus, e nenhum valor.
    """
    colunas = COLUNAS_DO_QUADRO[nivel]
    conflitos: list[str] = []
    for uci in ucis:
        for nome in uci.variables:
            if nome in colunas and nome not in conflitos:
                conflitos.append(nome)
    if conflitos:
        raise ConfigError(ERRO_COLUNA_CALCULADA.format(
            nivel=nivel,
            colunas=", ".join(colunas),
            variaveis=", ".join(f"'{nome}'" for nome in conflitos),
        ))


def _e_variavel_do_import(nome: str, ucis: list[Uci]) -> bool:
    """Diz se a variável é a ``source`` que o import cria sem o metadata.csv.

    Args:
        nome: nome da variável.
        ucis: documentos do corpus.

    Returns:
        True quando o nome é ``source`` e, em todo documento que a tem, o
        valor é o próprio id do documento.
    """
    if nome != VARIAVEL_DO_IMPORT:
        return False
    return all(uci.variables[nome] == uci.uci_id
               for uci in ucis if nome in uci.variables)


def _gravar_csv(tabela: pd.DataFrame, destino: Path) -> None:
    """Grava um CSV de apoio com ``;``, UTF-8 e LF.

    Args:
        tabela: quadro a gravar, sem índice.
        destino: caminho do CSV.
    """
    tabela.to_csv(destino, sep=SEPARADOR_CSV, index=False, encoding="utf-8",
                  lineterminator=FIM_DE_LINHA)


def _gravar_figura(figura: Figure, destino: Path) -> None:
    """Grava a figura em PNG e a fecha.

    Args:
        figura: figura desenhada.
        destino: caminho do PNG.
    """
    with figuras.estilo():
        figuras.salvar(figura, destino)


if __name__ == "__main__":
    raise SystemExit(main())
