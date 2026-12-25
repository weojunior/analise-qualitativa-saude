#!/usr/bin/env python3
"""Parte 5a: LDA (modelagem de tópicos), Python (sklearn) x R (topicmodels).

A LDA é estocástica: Python e R usam algoritmos distintos (online/batch vs VEM),
então não há concordância exata. O cruzamento mede a sobreposição das palavras
de cada tópico (Jaccard do top-N), validando que ambos recuperam tópicos similares.
Os tópicos dos dois lados são pareados um a um pelo algoritmo húngaro, e o valor
gravado é a média dos pares. A estabilidade entre sementes usa o mesmo pareamento.
O phi (tópico x forma, linhas somando 1) e o theta (documento x tópico) do
sklearn ficam completos em ``lda_phi.csv`` e ``lda_theta.csv``, com o ``repr`` do
peso, para o ``run_extras.py --what mapa_topicos``.

As figuras são a ``lda_palavras.png``, com as palavras de cada tópico, e uma
``lda_topicos_por_<variável>.png`` por variável do corpus com dois grupos ou mais,
com o peso médio de cada tópico no grupo. O número dela fica no CSV de mesmo nome
(``grupo;n;topico;peso_medio``).

Uso:
    python run_lda.py --prepared OUT_DIR --k 3 [--level uci] [--n-terms 10]
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import (  # noqa: E402
    Lexique,
    build_lemma_states,
    figuras,
    manifesto,
    segment_uces,
)
from labiialex_pipeline.arquivos_de_variavel import (  # noqa: E402
    NOME_UCE_META, PREFIXO_LDA, ler_variaveis, nomear_nas_emocoes)
from labiialex_pipeline.corpus import import_prepared  # noqa: E402
from labiialex_pipeline.figuras_classes import (  # noqa: E402
    FIGURA_DOS_TOPICOS, calcular_media_por_grupo, desenhar_palavras_dos_topicos,
    desenhar_topicos_por_grupo)
from labiialex_pipeline.matrix import build_count_matrix  # noqa: E402
from labiialex_pipeline.preprocess import load_preprocessor  # noqa: E402
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from labiialex_pipeline.argtypes import non_negative_int, positive_int  # noqa: E402
from labiialex_pipeline.errors import EXIT_PIPELINE_ERROR, PipelineError  # noqa: E402
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada  # noqa: E402
from labiialex_pipeline.saida_etapa import abrir_etapa  # noqa: E402
from labiialex_pipeline.saida_r import r_gravou_dados  # noqa: E402
from labiialex_pipeline.variaveis import uces_com_valor  # noqa: E402

R_DIR = Path(__file__).resolve().parent / "r"
#: Arquivo da pasta preparada com as formas ativas, colunas da matriz da LDA.
NOME_FORMS = "forms.csv"
#: Aviso quando o R falha ou não grava a saída: a etapa segue só com o Python.
MSG_R_SEM_SAIDA = (
    "o R não gravou {saida} ou terminou com erro (código {codigo}). A "
    "comparação com o R fica de fora desta rodada."
)
#: O mesmo na escolha do K, que é só do R (pacote ldatuning).
MSG_KTUNING_SEM_SAIDA = (
    "o R não gravou {saida} ou terminou com erro (código {codigo}). A escolha do "
    "K fica de fora desta rodada. Ela usa o pacote ldatuning do R."
)
#: Aviso do --n-terms que cobre o vocabulário inteiro.
MSG_TERMOS_DEMAIS = (
    "--n-terms {n_terms} cobre as {formas} formas da matriz. Todo tópico lista as "
    "mesmas formas, e a sobreposição de palavras (Python x R e entre sementes) "
    "vale 1 por construção."
)
#: Aviso do K que não deixa documentos bastantes por tópico.
MSG_K_DEMAIS = (
    "--k {k} para {documentos} documentos. Com K maior ou igual ao número de "
    "documentos, os tópicos não resumem o corpus. Use um K menor."
)
#: Parte da largura da figura da escolha de k que fica com os nomes das linhas.
ESPACO_DOS_NOMES = 0.17
#: Aviso do K sugerido na borda da faixa testada.
MSG_K_NA_BORDA = (
    "o K sugerido ({k}) é o {ponta} da faixa testada ({k_min} a {k_max}). O melhor "
    "valor pode estar fora dela. Repita só a LDA, com a faixa maior (PASTA é a "
    "pasta preparada): {comando}"
)
#: O mesmo quando a faixa já chega ao número de documentos menos 1.
MSG_K_SEM_FAIXA_MAIOR = (
    "o K sugerido ({k}) é o maior da faixa testada ({k_min} a {k_max}), e o corpus "
    "não comporta mais tópicos, porque o K precisa ser menor que o número de "
    "documentos ({documentos})."
)
#: Menor K que a LDA do R aceita. Abaixo dele não há faixa a testar.
K_MINIMO_DO_R = 2
#: Menor --k e --n-terms: abaixo de 2 o R não ajusta a LDA nem lista os termos.
MINIMO_DE_K_E_TERMOS = 2
#: Quanto o --k-max cresce no comando sugerido pelo aviso da borda.
FATOR_DO_K_MAX = 2
#: Comparação com o R, gravada no fim. A de uma rodada anterior sai antes.
NOME_COMPARACAO = "lda_comparison.json"
#: phi completo do sklearn (tópico x forma, linhas somando 1), para o mapa.
NOME_PHI = "lda_phi.csv"
#: theta completo do sklearn (documento x tópico), para o mapa.
NOME_THETA = "lda_theta.csv"
#: Cabeçalhos do phi e do theta, em formato longo.
COLUNAS_PHI = ("topico", "forma", "peso")
COLUNAS_THETA = ("doc_id", "topico", "peso")
#: Peso médio de cada tópico nos grupos de uma variável, um CSV por variável.
COLUNAS_POR_GRUPO = ("grupo", "n", "topico", "peso_medio")
CASAS_DA_MEDIA = 6
#: Coluna do ``uce_meta.csv`` com o documento da LDA e o nome dele, por nível.
DOCUMENTO_DO_NIVEL = {"uci": ("uci_id", "documentos"), "uce": ("uce_id", "trechos")}
#: Com um grupo só não há o que comparar.
MIN_GRUPOS = 2
#: Variável que o import cria sem o metadata.csv, com um valor por documento. O
#: peso por documento já está no lda_theta.csv.
VARIAVEL_DO_IMPORT = "source"
MSG_SEM_META = (
    "falta o {arquivo} na pasta preparada. O peso dos tópicos por grupo não foi "
    "calculado."
)


def jaccard(a: set[str], b: set[str]) -> float:
    """Calcula o índice de Jaccard entre dois conjuntos de formas.

    Args:
        a: formas de um tópico.
        b: formas de outro tópico.

    Returns:
        ``|a & b| / |a | b|``, ou 0 quando os dois conjuntos são vazios.
    """
    uniao = a | b
    return len(a & b) / len(uniao) if uniao else 0.0


def parear_topicos(
    esquerda: list[set[str]], direita: list[set[str]],
) -> tuple[float, list[tuple[int, int, float]]]:
    """Pareia os tópicos de dois lados um a um e devolve o Jaccard médio.

    O pareamento maximiza a soma dos Jaccard pelo algoritmo húngaro
    (``scipy.optimize.linear_sum_assignment``), de modo que cada tópico de um
    lado casa com no máximo um tópico do outro. Com número de tópicos
    diferente entre os lados, os tópicos sem par contam como Jaccard 0 e a
    média é tomada sobre o lado maior, o que nunca infla o valor.

    Args:
        esquerda: formas de cada tópico do primeiro lado.
        direita: formas de cada tópico do segundo lado.

    Returns:
        O Jaccard médio e a lista de pares ``(i, j, jaccard)``, com os índices
        de cada lado contados a partir de 0, na ordem do lado esquerdo.
    """
    total = max(len(esquerda), len(direita))
    if total == 0:
        return 0.0, []
    matriz = np.array([[jaccard(a, b) for b in direita] for a in esquerda],
                      dtype=float).reshape(len(esquerda), len(direita))
    linhas, colunas = linear_sum_assignment(matriz, maximize=True)
    pares = [(int(i), int(j), float(matriz[i, j]))
             for i, j in zip(linhas, colunas)]
    media = sum(valor for _, _, valor in pares) / total
    return media, pares


def _gravar_longo(
    caminho: Path, colunas: tuple[str, str, str],
    rotulos: list[str], matriz: np.ndarray,
) -> None:
    """Grava uma matriz linha x tópico em formato longo, com ``repr`` do peso.

    Seis casas não bastam para o mapa entre tópicos, então o peso sai com o
    ``repr`` do ``float``, que a releitura devolve igual bit a bit. O
    ``csv.writer`` põe entre aspas o rótulo com ``;``, aspas ou quebra de linha.

    Args:
        caminho: arquivo CSV de saída.
        colunas: cabeçalho, com o tópico na coluna do meio ou na primeira.
        rotulos: rótulo de cada linha de ``matriz`` (forma ou ``doc_id``).
        matriz: no phi, tópico x forma; no theta, documento x tópico.
    """
    linhas: list[tuple[object, object, str]] = []
    if colunas[0] == "topico":
        for t in range(matriz.shape[0]):
            linhas.extend((t + 1, rotulo, repr(float(matriz[t, j])))
                          for j, rotulo in enumerate(rotulos))
    else:
        for i, rotulo in enumerate(rotulos):
            linhas.extend((rotulo, t + 1, repr(float(matriz[i, t])))
                          for t in range(matriz.shape[1]))
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";", lineterminator="\n")
        escritor.writerow(colunas)
        escritor.writerows(linhas)


def _avisar(avisos: list[str], aviso: str) -> None:
    """Escreve o aviso no console e o guarda para o manifesto da etapa.

    Args:
        avisos: avisos da etapa, que recebe mais um.
        aviso: frase sem o marcador.
    """
    print(f">>> AVISO: {aviso}")
    avisos.append(aviso)


def _dois_ou_mais(texto: str) -> int:
    """Converte o valor do ``--k`` ou do ``--n-terms``, que começam em 2.

    Args:
        texto: valor da opção, como veio da linha de comando.

    Returns:
        O inteiro.

    Raises:
        argparse.ArgumentTypeError: se não é inteiro ou é menor que
            ``MINIMO_DE_K_E_TERMOS``.
    """
    valor = positive_int(texto)
    if valor < MINIMO_DE_K_E_TERMOS:
        raise argparse.ArgumentTypeError(
            f"deve ser um inteiro maior ou igual a {MINIMO_DE_K_E_TERMOS}: "
            f"{texto!r}")
    return valor


def aviso_de_borda(
    sugerido: int, k_min: int, k_max: int, documentos: int,
    args: argparse.Namespace,
) -> str | None:
    """Diz se o K sugerido está na borda da faixa testada.

    Args:
        sugerido: K de maior suporte médio.
        k_min: menor K testado.
        k_max: maior K testado.
        documentos: número de documentos da matriz. O ``--k-max`` do comando
            não passa dele menos 1.
        args: argumentos da rodada, para o comando que alarga a faixa.

    Returns:
        O aviso, com o comando inteiro ou, se a faixa já chegou ao limite dos
        documentos, sem comando. None quando o K está no meio da faixa ou é o
        menor que o R aceita (``K_MINIMO_DO_R``).
    """
    limite = documentos - 1
    novo_min, novo_max = k_min, min(k_max, limite)
    if sugerido == k_max >= limite:
        return MSG_K_SEM_FAIXA_MAIOR.format(
            k=sugerido, k_min=k_min, k_max=k_max, documentos=documentos)
    if sugerido == k_max:
        ponta, novo_max = "maior", min(FATOR_DO_K_MAX * k_max, limite)
    elif sugerido == k_min > K_MINIMO_DO_R:
        ponta, novo_min = "menor", K_MINIMO_DO_R
    else:
        return None
    # o run_all.py não tem a faixa do K, e o caminho da pasta não vai ao aviso
    estabilidade = "--stability " if args.stability else ""
    comando = (
        f"run_lda.py --prepared PASTA --k {args.k} --level {args.level} "
        f"--n-terms {args.n_terms} --seed {args.seed} {estabilidade}--ktuning "
        f"--k-min {novo_min} --k-max {novo_max}")
    return MSG_K_NA_BORDA.format(
        k=sugerido, ponta=ponta, k_min=k_min, k_max=k_max, comando=comando)


def _r_gravou(
    proc: subprocess.CompletedProcess[str], saida: Path, avisos: list[str],
    mensagem: str = MSG_R_SEM_SAIDA,
) -> bool:
    """Indica se o R terminou com código 0 e gravou a saída esperada.

    Args:
        proc: processo do Rscript.
        saida: arquivo que o script R deveria gravar.
        avisos: avisos da etapa, que recebe o da falha.
        mensagem: aviso da falha, com ``{saida}`` e ``{codigo}``.

    Returns:
        Verdadeiro só com código 0 e o arquivo com dados. Nos demais casos
        imprime o aviso, e a etapa segue só com o Python.
    """
    if r_gravou_dados(proc, saida):
        return True
    _avisar(avisos, mensagem.format(codigo=proc.returncode, saida=saida.name))
    return False


def _desenhar_escolha_de_k(
    norm: pd.DataFrame, k_sugerido: int, caminho: Path,
) -> None:
    """Desenha as medidas da escolha de k, com o nome na ponta de cada linha.

    Args:
        norm: coluna ``k``, uma coluna por medida, de 0 a 1, e o suporte médio.
        k_sugerido: k de maior suporte médio.
        caminho: arquivo PNG.
    """
    medidas = [c for c in norm.columns if c not in ("k", "suporte_medio")]
    ks = norm["k"].to_numpy()
    with figuras.estilo():
        fig, ax = figuras.nova(altura=3.6)
        ax.axvline(k_sugerido, color=figuras.NEUTRO, lw=1.0, ls=(0, (4, 2)))
        for posicao, medida in enumerate(medidas):
            ax.plot(ks, norm[medida], "o-", lw=1.1, ms=3,
                    color=figuras.cor_do_traco(figuras.cor(posicao)))
        ax.plot(ks, norm["suporte_medio"], "o-", color=figuras.TINTA, lw=2.4, ms=4.5)
        ax.annotate(f"k sugerido = {k_sugerido}", (k_sugerido, 1),
                    xycoords=("data", "axes fraction"), xytext=(0, 3),
                    textcoords="offset points", va="bottom", fontweight="bold",
                    ha="right" if k_sugerido == ks[-1] and len(ks) > 1 else "center")
        ax.set_ylim(-0.05, 1.05)
        ax.xaxis.set_major_locator(figuras.MaxNLocator(integer=True, min_n_ticks=1))
        figuras.usar_virgula(ax.yaxis)
        ax.grid(axis="y")
        ax.set_xlabel("número de tópicos (k)")
        ax.set_ylabel("medida de 0 a 1 (maior = melhor)")
        fig.get_layout_engine().set(rect=(0, 0, 1 - ESPACO_DOS_NOMES, 1))
        nota = ("Medidas do pacote ldatuning do R, com o autor e o ano no nome. Cada "
                "uma vai de 0, o pior k testado, a 1, o melhor. A linha grossa é a "
                "média das quatro, e o k sugerido é o maior valor dela.")
        if len(ks) > 1 and k_sugerido == ks[-1]:
            nota += (" O k sugerido é o maior testado, e o melhor pode estar acima "
                     "dele.")
        elif len(ks) > 1 and k_sugerido == ks[0] > K_MINIMO_DO_R:
            nota += (" O k sugerido é o menor testado, e o melhor pode estar abaixo "
                     "dele.")
        figuras.anotar(fig, nota)
        figuras.parar_arranjo(fig)
        nomes = [(m, figuras.cor_do_traco(figuras.cor(i)))
                 for i, m in enumerate(medidas)]
        pontas = [(norm[coluna].iloc[-1], nome, tinta) for coluna, nome, tinta in
                  [*((m, m, tinta) for m, tinta in nomes),
                   ("suporte_medio", "média das quatro", figuras.TINTA)]]
        figuras.escrever_nas_pontas(
            ax, ks[-1], [p for p in pontas if np.isfinite(p[0])])
        figuras.salvar(fig, caminho)


def main() -> int:
    """Lê os argumentos, roda a LDA e registra a etapa no manifesto.

    Returns:
        0 com sucesso, ``EXIT_PIPELINE_ERROR`` (2) quando a etapa para numa
        ``PipelineError``, inclusive pasta preparada inválida, com "ERRO: ..."
        no stderr e sem traceback, ou o código do manifesto.
    """
    parser = argparse.ArgumentParser(description="LDA (Python x R topicmodels)")
    parser.add_argument("--prepared", required=True)
    parser.add_argument("--k", type=_dois_ou_mais, default=3, help="número de tópicos")
    parser.add_argument("--level", choices=["uci", "uce"], default="uci")
    parser.add_argument("--n-terms", type=_dois_ou_mais, default=10)
    parser.add_argument("--seed", type=non_negative_int, default=0)
    parser.add_argument("--stability", action="store_true",
                        help="mede estabilidade dos tópicos entre várias sementes")
    parser.add_argument("--ktuning", action="store_true",
                        help="escolhe k via ldatuning (Griffiths/CaoJuan/Arun/Deveaud)")
    parser.add_argument("--k-min", type=positive_int, default=2)
    parser.add_argument("--k-max", type=positive_int, default=10)
    args = parser.parse_args()

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "lda", args, Path(args.prepared), avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Roda a LDA.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos que vão ao manifesto, já
        escritos no console. O manifesto só é gravado com código 0.

    Raises:
        PastaPreparadaError: pasta inexistente, sem ``prepared.json`` ou sem
            ``forms.csv``, conferida antes de criar a subpasta ``lda/``.
        PipelineError: dicionário ou corpus de origem que não podem ser lidos,
            também antes de criar o ``lda/``.
    """
    prepared = Path(args.prepared)
    info = ler_pasta_preparada(prepared, exigidos=(NOME_FORMS,))

    avisos: list[str] = []

    # a forma é texto: "nan" e "null" não são valor ausente
    forms = pd.read_csv(prepared / NOME_FORMS, sep=";", encoding="utf-8",
                        dtype=str, keep_default_na=False)["forme"].tolist()
    lexique = Lexique.load(Path(info["dictionaries"]), lang=info.get("lang", "pt"))
    processor = load_preprocessor(info, lexique)
    ucis = import_prepared(info)
    for linha in manifesto.formatar_avisos(manifesto.avisos_corpus(info)):
        print(linha)
    # o mesmo estado do lema da preparação, para casar com o forms.csv (RN-11)
    processor.set_lemma_states(build_lemma_states(ucis, processor))
    all_uces = []
    for uci in ucis:
        all_uces.extend(segment_uces(uci, processor, uce_size=info.get("uce_size_target", 40)))
    counts, doc_ids = build_count_matrix(all_uces, forms, level=args.level)
    keep_doc = counts.sum(axis=1) > 0
    counts, doc_ids = counts[keep_doc], [d for d, k in zip(doc_ids, keep_doc) if k]
    print(f"LDA: {counts.shape[0]} documentos ({args.level}) x {counts.shape[1]} formas, k={args.k}.")
    if args.n_terms >= len(forms):
        _avisar(avisos, MSG_TERMOS_DEMAIS.format(
            n_terms=args.n_terms, formas=len(forms)))
    if args.k >= counts.shape[0]:
        _avisar(avisos, MSG_K_DEMAIS.format(k=args.k, documentos=counts.shape[0]))

    # ----- Python: sklearn -----
    from sklearn.decomposition import LatentDirichletAllocation
    lda = LatentDirichletAllocation(
        n_components=args.k, random_state=args.seed, learning_method="batch", max_iter=50,
    )
    doc_topic = lda.fit_transform(counts)
    topic_term = lda.components_
    py_topics: dict[int, list[str]] = {}
    rows = []
    for t in range(args.k):
        top_idx = np.argsort(topic_term[t])[::-1][: args.n_terms]
        words = [forms[i] for i in top_idx]
        py_topics[t] = words
        for rank, i in enumerate(top_idx, 1):
            rows.append({"topico": t + 1, "rank": rank, "forma": forms[i],
                         "peso": round(float(topic_term[t][i]), 3)})
    # só aqui a pasta muda: o erro de antes não deixa lda/ vazio nem sem manifesto
    out_dir = abrir_etapa("lda", prepared)
    # a comparação antiga não fica ao lado dos tópicos novos, se a etapa quebrar
    (out_dir / NOME_COMPARACAO).unlink(missing_ok=True)
    pd.DataFrame(rows).to_csv(out_dir / "lda_topics_py.csv", sep=";", index=False, encoding="utf-8")
    dominant = doc_topic.argmax(axis=1) + 1
    pd.DataFrame({"doc_id": doc_ids, "topico_dominante": dominant}).to_csv(
        out_dir / "lda_doc_topics.csv", sep=";", index=False, encoding="utf-8")
    # phi e theta completos, só números e identificadores, para o mapa (B5-5)
    phi = topic_term / topic_term.sum(axis=1, keepdims=True)
    _gravar_longo(out_dir / NOME_PHI, COLUNAS_PHI, forms, phi)
    _gravar_longo(out_dir / NOME_THETA, COLUNAS_THETA, doc_ids, doc_topic)
    if sem_figura := desenhar_palavras_dos_topicos(
            out_dir / FIGURA_DOS_TOPICOS, rows):
        _avisar(avisos, sem_figura)
    _gravar_por_grupo(prepared, out_dir, doc_topic, doc_ids, args.level, avisos)

    # ----- R: topicmodels -----
    counts_path = out_dir / "_counts.csv"
    pd.DataFrame(counts, index=doc_ids, columns=forms).to_csv(counts_path, sep=";", encoding="utf-8")
    r_out = out_dir / "lda_topics_r.csv"
    r_out.unlink(missing_ok=True)  # nunca ler os tópicos de uma rodada anterior
    proc = run_rscript(R_DIR / "lda_reference.R", counts_path, str(args.k),
                       r_out, str(args.seed + 1), str(args.n_terms))
    print(proc.stdout.strip() or proc.stderr.strip()[:300])
    r_ok = _r_gravou(proc, r_out, avisos)

    comparison: dict = {"k": args.k, "level": args.level, "n_docs": int(counts.shape[0])}
    print("\nTópicos (Python / sklearn):")
    for t in range(args.k):
        print(f"  Tópico {t+1}: {', '.join(py_topics[t])}")

    if r_ok:
        r_df = pd.read_csv(r_out, sep=";", dtype={"forma": str},
                           keep_default_na=False)
        r_topics = {t: r_df[r_df["topico"] == t]["forma"].tolist()
                    for t in sorted(r_df["topico"].unique())}
        print("\nTópicos (R / topicmodels):")
        for t, words in r_topics.items():
            print(f"  Tópico {t}: {', '.join(words)}")
        # pareia os tópicos Python e R um a um (algoritmo húngaro, Jaccard)
        media, _pares = parear_topicos(
            [set(w) for w in py_topics.values()],
            [set(w) for w in r_topics.values()],
        )
        comparison["mean_topic_top_terms_jaccard"] = round(media, 4)
        print(f"\n>>> Sobreposição média das palavras por tópico (Python x R): "
              f"{comparison['mean_topic_top_terms_jaccard']} "
              f"(LDA é estocástica; ~1.0 indica tópicos equivalentes)")
    if args.stability:
        print("\n[estabilidade] Repetindo a LDA com várias sementes ...")
        ref = [set(py_topics[t]) for t in py_topics]
        jacc = []
        for s in range(1, 6):
            other = LatentDirichletAllocation(
                n_components=args.k, random_state=args.seed + s,
                learning_method="batch", max_iter=50).fit(counts).components_
            other_topics = [set(forms[i] for i in np.argsort(other[t])[::-1][: args.n_terms])
                            for t in range(args.k)]
            # pareia os tópicos de referência e os da nova semente um a um
            jacc.append(parear_topicos(ref, other_topics)[0])
        comparison["topic_stability_jaccard"] = round(float(np.mean(jacc)), 4)
        print(f">>> Estabilidade dos tópicos entre sementes: "
              f"{comparison['topic_stability_jaccard']} (perto de 1 = tópicos reprodutíveis)")

    # a rodada sem k-tuning também não deixa o da anterior
    kt_out, kt_png = out_dir / "lda_ktuning.csv", out_dir / "lda_ktuning.png"
    for velho in (kt_out, kt_png):
        velho.unlink(missing_ok=True)
    if args.ktuning:
        print(f"\n[k-tuning] ldatuning (Gibbs), k={args.k_min}..{args.k_max} ...")
        kp = run_rscript(R_DIR / "lda_ktuning.R", counts_path, str(args.k_min),
                         str(args.k_max), kt_out, str(args.seed + 1), "Gibbs")
        print(kp.stdout.strip() or kp.stderr.strip()[:300])
        if _r_gravou(kp, kt_out, avisos, MSG_KTUNING_SEM_SAIDA):
            kt = pd.read_csv(kt_out, sep=";").sort_values("topics")
            maximize = ["Griffiths2004", "Deveaud2014"]   # maior = melhor
            minimize = ["CaoJuan2009", "Arun2010"]        # menor = melhor
            norm = pd.DataFrame({"k": kt["topics"].astype(int)})
            for col in maximize + minimize:
                v = kt[col].to_numpy(dtype=float)
                rng = np.nanmax(v) - np.nanmin(v)
                z = (v - np.nanmin(v)) / rng if rng > 0 else np.zeros_like(v)
                norm[col] = z if col in maximize else 1.0 - z
            norm["suporte_medio"] = norm[maximize + minimize].mean(axis=1)
            best_k = int(norm.loc[norm["suporte_medio"].idxmax(), "k"])
            per_metric = {}
            for col in maximize:
                per_metric[col] = int(kt.loc[kt[col].idxmax(), "topics"])
            for col in minimize:
                per_metric[col] = int(kt.loc[kt[col].idxmin(), "topics"])
            comparison["ktuning"] = {"k_min": args.k_min, "k_max": args.k_max,
                                     "k_otimo_por_metrica": per_metric,
                                     "k_sugerido_combinado": best_k}
            print("  k ótimo por métrica:", per_metric)
            print(f"  >>> k sugerido (suporte combinado das 4 métricas): {best_k}")
            borda = aviso_de_borda(
                best_k, int(norm["k"].min()), int(norm["k"].max()),
                counts.shape[0], args)
            if borda is not None:
                _avisar(avisos, borda)
            _desenhar_escolha_de_k(norm, best_k, kt_png)

    (out_dir / NOME_COMPARACAO).write_text(
        json.dumps(comparison, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResultados em {out_dir}/")
    return 0, avisos


def _gravar_por_grupo(
    prepared: Path, out_dir: Path, pesos: np.ndarray, doc_ids: list[str],
    nivel: str, avisos: list[str],
) -> None:
    """Grava a tabela e a figura do peso médio dos tópicos por grupo.

    O documento sem valor na variável fica fora (``uces_com_valor``). A variável
    com um grupo só não tem arquivo, nem a que o import cria sem o metadata.csv.
    Os da rodada anterior saem antes.

    Args:
        prepared: pasta preparada, com o ``uce_meta.csv``.
        out_dir: pasta ``lda``.
        pesos: um documento por linha e um tópico por coluna.
        doc_ids: documentos, na ordem das linhas.
        nivel: ``uci`` ou ``uce``.
        avisos: recebe o aviso da tabela que falta.
    """
    for velho in [*out_dir.glob(f"{PREFIXO_LDA}*.csv"),
                  *out_dir.glob(f"{PREFIXO_LDA}*.png")]:
        velho.unlink()
    if not (prepared / NOME_UCE_META).is_file():
        _avisar(avisos, MSG_SEM_META.format(arquivo=NOME_UCE_META))
        return
    coluna, unidade = DOCUMENTO_DO_NIVEL[nivel]
    meta = pd.read_csv(prepared / NOME_UCE_META, sep=";", dtype=str,
                       encoding="utf-8")
    do_import = VARIAVEL_DO_IMPORT in meta and bool(
        (meta[VARIAVEL_DO_IMPORT] == meta["uci_id"]).all())
    meta = meta.drop_duplicates(coluna).set_index(coluna).reindex(doc_ids)
    nomes = nomear_nas_emocoes(ler_variaveis(prepared) or [])
    for variavel, trecho in nomes.items():
        if do_import and variavel == VARIAVEL_DO_IMPORT:
            continue
        com_valor, valores = uces_com_valor(meta[variavel])
        medias = calcular_media_por_grupo(pesos[com_valor], valores)
        if len(medias) < MIN_GRUPOS:
            continue
        pd.DataFrame(
            [(grupo, n, topico, round(float(peso), CASAS_DA_MEDIA))
             for grupo, n, linha in medias
             for topico, peso in enumerate(linha, start=1)],
            columns=COLUNAS_POR_GRUPO,
        ).to_csv(out_dir / f"{PREFIXO_LDA}{trecho}.csv", sep=";", index=False,
                 encoding="utf-8")
        desenhar_topicos_por_grupo(
            out_dir / f"{PREFIXO_LDA}{trecho}.png", medias, unidade,
            int((~com_valor).sum()))


if __name__ == "__main__":
    raise SystemExit(main())
