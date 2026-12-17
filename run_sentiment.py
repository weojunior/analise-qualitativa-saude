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
metadata.csv (sentiment_<level>_por_<variavel>.csv e .png). Os valores da
variável saem em ordem alfabética, e o documento sem a variável entra como
"(sem valor)", no fim. Sem metadata.csv, ou com variável de um valor só, sai só
o gráfico geral, com aviso.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    manifesto,
    segment_uces,
)
from labiialex_pipeline.corpus import Uci, import_prepared  # noqa: E402
from labiialex_pipeline.preprocess import (  # noqa: E402
    SYNONYM_DELIMITERS,
    Preprocessor,
    load_preprocessor,
    read_config_text,
)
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

#: Classes do sentimento, na ordem das figuras e dos CSV de apoio.
ROTULOS: tuple[str, ...] = ("positivo", "neutro", "negativo")
#: Cor de cada classe nas figuras.
CORES: dict[str, str] = {
    "positivo": "#4C72B0", "neutro": "#B0B0B0", "negativo": "#DD8452",
}
#: Colunas do sentimento que não são variável do corpus.
COLUNAS_FIXAS: frozenset[str] = frozenset(
    {"doc_id", "uci_id", "score", "n_pos", "n_neg", "rotulo"})
#: Colunas dos CSV de apoio, depois da coluna da variável.
COL_ROTULO = "rotulo"
COL_N = "n"
COL_PROPORCAO = "proporcao"
#: Valor do documento sem a variável, sempre no fim da ordem.
SEM_VALOR = "(sem valor)"
#: Variável que o import cria quando o corpus não tem metadata.csv.
VARIAVEL_DO_IMPORT = "source"
#: Ressalva que vai no título de toda figura, como no README.
RESSALVA = "baseline lexical, não validado clinicamente"
#: Tamanho das figuras em polegadas e resolução, como nas emoções.
TAMANHO_GERAL: tuple[float, float] = (9, 5)
TAMANHO_POR_VARIAVEL: tuple[float, float] = (11, 6)
DPI_FIGURA = 130
#: Formato dos CSV de apoio, como os demais CSV do pacote.
SEPARADOR_CSV = ";"
FIM_DE_LINHA = "\n"
#: Avisos da escolha das variáveis.
AVISO_SEM_VARIAVEL = (
    "Aviso: o corpus não tem variável do metadata.csv; sai só o gráfico "
    "geral do sentimento."
)
AVISO_VALOR_UNICO = (
    "Aviso: a variável '{variavel}' tem um valor só; sem gráfico por "
    "'{variavel}'."
)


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
    lines = read_config_text(path).splitlines()
    if not lines:
        return frozenset(pos), frozenset(neg)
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
        escolhas[processor.lemma(form)] = polarity
    for lemma, polarity in escolhas.items():
        pos.discard(lemma)
        neg.discard(lemma)
        if polarity == POLARIDADE_POSITIVA:
            pos.add(lemma)
        elif polarity == POLARIDADE_NEGATIVA:
            neg.add(lemma)
    return frozenset(pos), frozenset(neg)


def main() -> int:
    parser = argparse.ArgumentParser(description="Sentimento pt-BR (léxico + negação)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--level", choices=["uci", "uce"], default="uci")
    parser.add_argument("--lexicon", default="")
    args = parser.parse_args()

    try:
        codigo = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "sentiment", args, Path(args.prepared),
            arquivos={"lexicon": args.lexicon or None},
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> int:
    """Pontua o sentimento por documento.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa. O manifesto só é gravado com código 0.
    """
    prepared = Path(args.prepared)
    info = json.loads((prepared / "prepared.json").read_text(encoding="utf-8"))
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)

    positive, negative = SEED_POSITIVE, SEED_NEGATIVE
    if args.lexicon:
        positive, negative = load_extra_lexicon(Path(args.lexicon), processor)
    print(f"Léxico: {len(positive)} positivos, {len(negative)} negativos.")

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
    out_dir = prepared / "sentiment"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"sentiment_{args.level}.csv"
    frame.to_csv(out_path, sep=";", index=False, encoding="utf-8")

    print(f"\nDistribuição geral: "
          f"{dict(frame['rotulo'].value_counts())}")
    var_cols = [c for c in frame.columns
                if c not in {"doc_id", "uci_id", "score", "n_pos", "n_neg", "rotulo"}]
    for var in var_cols:
        if frame[var].nunique() > 1:
            print(f"\nScore médio por '{var}':")
            print(frame.groupby(var)["score"].mean().round(2).to_string())
    for linha in gravar_graficos(frame, ucis, out_dir, args.level):
        print(linha)
    print(f"\nResultados em {out_path}")
    print("Aviso: baseline lexical, não validado clinicamente; amplie o léxico ao seu domínio.")
    return 0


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

    O documento sem a variável (vazio ou ausente) entra como ``SEM_VALOR``.
    Os valores saem em ordem alfabética (ordenação de texto do Python), com
    ``SEM_VALOR`` no fim, e as classes na ordem de ``ROTULOS``.

    Args:
        frame: quadro do sentimento, com a coluna ``rotulo`` e a da variável.
        variavel: nome da coluna da variável.

    Returns:
        Uma linha por valor e classe: a variável, ``rotulo``, ``n`` e
        ``proporcao`` (n sobre o total do valor, que soma 1 por valor).
    """
    valores = _valores_da_variavel(frame, variavel)
    partes = []
    for valor in _ordenar_valores(valores):
        tabela = proporcao_geral(frame[valores == valor])
        tabela.insert(0, variavel, valor)
        partes.append(tabela)
    return pd.concat(partes, ignore_index=True)


def escolher_variaveis(ucis: list[Uci]) -> tuple[list[str], list[str]]:
    """Escolhe as variáveis que ganham gráfico por valor.

    Fica de fora a variável ``source`` que o import cria quando o documento
    não está no metadata.csv (o valor é o próprio nome do documento) e a
    variável de um valor só. Os documentos sem a variável contam como um
    valor, ``SEM_VALOR``.

    Args:
        ucis: documentos do corpus, com as variáveis.

    Returns:
        As variáveis na ordem em que aparecem no corpus, e os avisos.
    """
    nomes: list[str] = []
    for uci in ucis:
        for nome in uci.variables:
            if nome not in nomes:
                nomes.append(nome)
    nomes = [n for n in nomes if not _e_variavel_do_import(n, ucis)]
    if not nomes:
        return [], [AVISO_SEM_VARIAVEL]
    escolhidas: list[str] = []
    avisos: list[str] = []
    for nome in nomes:
        valores = {_limpar_valor(uci.variables.get(nome)) for uci in ucis}
        if len(valores) > 1:
            escolhidas.append(nome)
        else:
            avisos.append(AVISO_VALOR_UNICO.format(variavel=nome))
    return escolhidas, avisos


def figura_geral(tabela: pd.DataFrame, nivel: str) -> Figure:
    """Desenha a proporção de cada classe no corpus.

    Args:
        tabela: saída de ``proporcao_geral``.
        nivel: nível do sentimento (``uci`` ou ``uce``), para o título.

    Returns:
        A figura, que o chamador grava e fecha.
    """
    figura, ax = plt.subplots(figsize=TAMANHO_GERAL)
    barras = ax.bar(tabela[COL_ROTULO], tabela[COL_PROPORCAO],
                    color=[CORES[r] for r in tabela[COL_ROTULO]])
    ax.bar_label(barras, labels=[f"{p:.2f} (n={n})" for p, n in
                                 zip(tabela[COL_PROPORCAO], tabela[COL_N])],
                 padding=2, fontsize=9)
    ax.set_ylim(0, 1.1)
    ax.set_ylabel(f"proporção de {_unidade(nivel)}")
    ax.set_title(f"Sentimento no corpus, nível {nivel}\n({RESSALVA})")
    figura.tight_layout()
    return figura


def figura_por_variavel(tabela: pd.DataFrame, variavel: str, nivel: str) -> Figure:
    """Desenha a proporção de cada classe por valor da variável, empilhada.

    Args:
        tabela: saída de ``proporcao_por_variavel``.
        variavel: nome da variável.
        nivel: nível do sentimento (``uci`` ou ``uce``), para o título.

    Returns:
        A figura, que o chamador grava e fecha.
    """
    largura = tabela.pivot(index=variavel, columns=COL_ROTULO,
                           values=COL_PROPORCAO)
    largura = largura.loc[list(dict.fromkeys(tabela[variavel])), list(ROTULOS)]
    figura, ax = plt.subplots(figsize=TAMANHO_POR_VARIAVEL)
    largura.plot(kind="bar", stacked=True, ax=ax,
                 color=[CORES[r] for r in ROTULOS])
    ax.set_ylim(0, 1)
    ax.set_ylabel(f"proporção de {_unidade(nivel)}")
    ax.set_xlabel(variavel)
    ax.set_title(f"Sentimento por '{variavel}', nível {nivel}\n({RESSALVA})")
    ax.legend(title="sentimento", bbox_to_anchor=(1.01, 1), loc="upper left")
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    figura.tight_layout()
    return figura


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
    for variavel in variaveis:
        tabela = proporcao_por_variavel(frame, variavel)
        nome = f"{prefixo}_por_{variavel}"
        _gravar_csv(tabela, out_dir / f"{nome}.csv")
        _gravar_figura(figura_por_variavel(tabela, variavel, nivel),
                       out_dir / f"{nome}.png")
        linhas.append(f"Proporção por '{variavel}' -> {nome}.csv / .png")
    return linhas


def _unidade(nivel: str) -> str:
    """Nome da unidade contada no eixo: documentos (UCI) ou UCEs."""
    return "documentos" if nivel == "uci" else "UCEs"


def _limpar_valor(valor: object) -> str:
    """Valor da variável como texto, com ``SEM_VALOR`` para vazio ou ausente."""
    if valor is None or pd.isna(valor):
        return SEM_VALOR
    texto = str(valor).strip()
    return texto or SEM_VALOR


def _valores_da_variavel(frame: pd.DataFrame, variavel: str) -> pd.Series:
    """Coluna da variável com os valores limpos por ``_limpar_valor``."""
    if variavel not in frame.columns:
        return pd.Series(SEM_VALOR, index=frame.index)
    return frame[variavel].map(_limpar_valor)


def _ordenar_valores(valores: pd.Series) -> list[str]:
    """Valores distintos em ordem alfabética, com ``SEM_VALOR`` no fim."""
    distintos = set(valores)
    ordem = sorted(distintos - {SEM_VALOR})
    if SEM_VALOR in distintos:
        ordem.append(SEM_VALOR)
    return ordem


def _e_variavel_do_import(nome: str, ucis: list[Uci]) -> bool:
    """Diz se a variável é a ``source`` que o import cria sem o metadata.csv.

    É quando o nome é ``source`` e, em todo documento que a tem, o valor é o
    próprio id do documento.
    """
    if nome != VARIAVEL_DO_IMPORT:
        return False
    return all(uci.variables[nome] == uci.uci_id
               for uci in ucis if nome in uci.variables)


def _gravar_csv(tabela: pd.DataFrame, destino: Path) -> None:
    """Grava um CSV de apoio com ``;``, UTF-8 e LF."""
    tabela.to_csv(destino, sep=SEPARADOR_CSV, index=False, encoding="utf-8",
                  lineterminator=FIM_DE_LINHA)


def _gravar_figura(figura: Figure, destino: Path) -> None:
    """Grava a figura em PNG e a fecha."""
    figura.savefig(destino, dpi=DPI_FIGURA)
    plt.close(figura)


if __name__ == "__main__":
    raise SystemExit(main())
