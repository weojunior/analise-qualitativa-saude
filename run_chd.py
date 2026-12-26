#!/usr/bin/env python3
"""Parte 2: CHD de Reinert com cruzamento Python x R canônico (IRaMuTeQ).

Uso:
    python run_chd.py --prepared OUT_DIR_DA_PARTE1 --n-classes 3 \
        [--rscripts EXTRACTED/internal/Rscripts] [--min-class-size 5]
    python run_chd.py --prepared OUT_DIR_DA_PARTE1 --selecao iramuteq \
        [--nbcl-p1 10] [--mincl 0]

Lê dtm.csv/uce_meta.csv da Parte 1, roda a CHD em Python (motor canônico limpo)
e roda o CHD.R original do IRaMuTeQ como referência, comparando as partições.

Com --selecao k (padrão), a CHD forma as K classes pedidas em --n-classes. Com
--selecao iramuteq, faz a seleção do modo padrão do IRaMuTeQ: nbcl_p1 - 1
divisões, mínimo de mincl UCEs por classe (0 = automático, n / nbcl_p1 sobre
todas as UCEs do corpus) e classe 0 para a UCE que sai. Nos dois modos, o
console, o comparison.json (bloco selecao) e o relatório trazem quantas UCEs
do corpus ficaram classificadas.

Saídas em OUT_DIR/chd/:
    chd_classes.csv          uce_id, uci_id, variáveis, classe_py, classe_r
    characteristic_terms.csv classe, forma, qui2, sinal, n_classe, n_total: perfil
                             (+) e antiperfil (-), inclusive a forma ausente da
                             classe (motor Python)
    rotulos_classes.csv      classe, n_uce, rótulo sugerido e termos principais
    perfil_oficial.csv       classe, tipo, n_classe, n_total, percentual, qui2,
                             forma, p_valor: perfil e antiperfil como o
                             new.build.prof do IRaMuTeQ 0.8a7 (lim = 2, formas
                             em pelo menos 3 UCEs classificadas, empate pela
                             frequência do forms.csv)
    divisoes.csv             ordem, qui2, lado_a, lado_b, n_a, n_b: as divisões
                             do dendrograma, com as classes de cada lado
    estabilidade_pares.csv   classe_a, classe_b, proporcao: vezes em que trechos
                             do par de classes caíram juntos (só com --stability)
    palavras_das_classes.png formas de maior qui-quadrado de cada classe
    estabilidade_pares.png   mapa de calor do estabilidade_pares.csv
    comparison.json          concordância Python x R (Rand ajustado) e resumo
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import manifesto  # noqa: E402
from labiialex_pipeline.argtypes import non_negative_int, positive_int  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    ChdError,
    PipelineError,
)
from labiialex_pipeline.reinert import (  # noqa: E402
    MINCL_AUTO, NBCL_P1, CharacteristicTerm, measure_stability, mincl_auto,
    run_chd, select_classes,
)
from labiialex_pipeline.chd_tabelas import (  # noqa: E402
    NOME_DIVISOES, NOME_PARES, gravar_divisoes, gravar_pares,
)
from labiialex_pipeline.dendrogram import render_dendrogram  # noqa: E402
from labiialex_pipeline.figuras_classes import (  # noqa: E402
    FIGURA_DAS_PALAVRAS, FIGURA_DOS_PARES, desenhar_palavras_das_classes,
    desenhar_pares,
)
from labiialex_pipeline.pasta_preparada import (  # noqa: E402
    NOME_DTM, NOME_UCE_META, ler_pasta_preparada,
)
from labiialex_pipeline.perfil_oficial import (  # noqa: E402
    COLUNAS_PERFIL_OFICIAL, LinhaPerfil, calcular_perfil_oficial,
    formatar_linhas, ordenar_formas_oficial,
)
from labiialex_pipeline.rotulos import (  # noqa: E402
    COLUNAS_ROTULOS, RotuloClasse, rotular_classes,
)
from labiialex_pipeline.rscript import run_rscript  # noqa: E402
from labiialex_pipeline.saida_etapa import (  # noqa: E402
    abrir_etapa, apagar_saidas_anteriores, avisar, aviso_de_apagados, ler_tabela_do_r,
    motivo_sem_r, texto_json,
)

#: Rscripts do IRaMuTeQ (CHD.R e anacor.R). Não redistribuídos; defina o caminho
#: por LABIIALEX_RSCRIPTS ou --rscripts. O fallback só serve com a extração local.
_FALLBACK_RSCRIPTS = (
    Path(__file__).resolve().parents[1] / "extracted" / "internal" / "Rscripts"
)
DEFAULT_RSCRIPTS = Path(os.environ.get("LABIIALEX_RSCRIPTS", str(_FALLBACK_RSCRIPTS)))
R_DRIVER = Path(__file__).resolve().parent / "r" / "chd_reference.R"
#: O CHD.R do IRaMuTeQ faz ao menos uma divisão: não devolve menos de 2 classes.
MIN_CLASSES_R_REFERENCE = 2
#: Aviso do comparison.json quando a referência do R devia rodar e não rodou.
R_FAILED_WARNING = ("Conferência com o CHD.R de fora: o R não rodou ou falhou, e "
                    "a concordância não foi medida.")
#: Arquivos que a etapa grava em chd/, apagados antes de cada rodada. O manifesto
#: sai primeiro, para a rodada interrompida não passar por pronta.
SAIDAS = ("manifesto_chd.json",
          "chd_classes.csv", "chd_classes_r.csv", "chd_reference_R.log",
          "characteristic_terms.csv", "perfil_oficial.csv", "rotulos_classes.csv",
          "typical_segments.csv", "dendrogram.png", NOME_DIVISOES, NOME_PARES,
          FIGURA_DAS_PALAVRAS, FIGURA_DOS_PARES, "comparison.json")
#: A estabilidade compara pares de UCEs de classes diferentes: precisa de 2.
MIN_CLASSES_STABILITY = 2
#: Menor matriz em que 85% das UCEs chegam ao piso da subamostra
#: (``MIN_SUBSAMPLE_UCES`` do motor, 11).
MIN_UCES_STABILITY = 13
#: Modos de escolha das classes: K pedido ou seleção do padrão do IRaMuTeQ.
SELECTION_K = "k"
SELECTION_IRAMUTEQ = "iramuteq"
#: A janela do IRaMuTeQ aceita classes terminais da fase 1 a partir de 2.
MIN_NBCL_P1 = 2
#: Casas decimais do percentual de UCEs classificadas.
PERCENT_DIGITS = 1
#: Sem divisão da CHD não há perfil de classe, e o rótulo sai só com o cabeçalho.
MIN_CLASSES_ROTULO = 2
#: Célula esperada abaixo da qual o qui-quadrado da forma é frágil.
FRAGILE_MIN_EXPECTED = 5
#: Formas ativas da Parte 1, com a frequência de ocorrência.
FORMS_FILE = "forms.csv"
#: Colunas do ``forms.csv`` que o perfil oficial lê: a forma e a frequência.
FORMS_COLUMNS = ("forme", "frequencia")
#: Perfil e antiperfil das classes como o IRaMuTeQ 0.8a7 (lim = 2).
PERFIL_OFICIAL_FILE = "perfil_oficial.csv"
#: Formas sem frequência mostradas no erro.
MAX_MISSING_SHOWN = 5


def load_dtm(dtm_path: Path) -> tuple[sparse.csr_matrix, list[str], list[str]]:
    """Carrega dtm.csv (uce_id;forma1;...) como matriz esparsa binária."""
    frame = pd.read_csv(dtm_path, sep=";", dtype=str, encoding="utf-8")
    uce_ids = frame.iloc[:, 0].astype(str).tolist()
    forms = list(frame.columns[1:])
    values = frame.iloc[:, 1:].to_numpy(dtype=np.int8)
    return sparse.csr_matrix(values), forms, uce_ids


def fragile_counts(
    characteristic_terms: dict[int, list[CharacteristicTerm]],
) -> dict[int, int]:
    """Formas características de qui-quadrado frágil em cada classe.

    Conta a forma com célula esperada abaixo de ``FRAGILE_MIN_EXPECTED`` e
    presente na classe. A forma ausente da classe (antiperfil, ``n_classe`` 0)
    fica fora para manter a contagem de antes da inclusão dessas formas.
    Incluí-las é decisão pendente do Dr. Wilson.

    Args:
        characteristic_terms: formas características de cada classe.

    Returns:
        O número de formas frágeis de cada classe.
    """
    return {
        class_id: sum(1 for t in terms
                      if t.min_expected < FRAGILE_MIN_EXPECTED and t.n_in_class > 0)
        for class_id, terms in characteristic_terms.items()
    }


def frequencias_das_formas(
    prepared: Path, forms: list[str], dtm: sparse.csr_matrix,
) -> dict[str, int]:
    """Frequência de ocorrência de cada forma, que ordena o perfil oficial.

    Lê a coluna ``frequencia`` do ``forms.csv`` da Parte 1, que soma as
    ocorrências da forma em todas as UCEs. Sem o arquivo, usa o número de
    UCEs com a forma (soma da matriz binária) e avisa no console.

    Args:
        prepared: pasta da Parte 1.
        forms: formas da matriz, na ordem das colunas.
        dtm: matriz binária UCE x forma.

    Returns:
        A frequência de cada forma da matriz.

    Raises:
        ChdError: ``forms.csv`` ilegível, sem as colunas ``forme`` e
            ``frequencia``, com frequência que não é inteira, ou sem uma forma
            da matriz.
    """
    forms_path = prepared / FORMS_FILE
    if not forms_path.exists():
        print(f"  [aviso] {FORMS_FILE} ausente: o empate do perfil oficial usa o "
              "número de UCEs com a forma, e não a frequência de ocorrência.")
        presence = np.asarray(dtm.sum(axis=0)).ravel()
        return {form: int(n) for form, n in zip(forms, presence)}
    try:
        table = pd.read_csv(forms_path, sep=";", dtype=str, keep_default_na=False,
                            encoding="utf-8")
    except (pd.errors.EmptyDataError, pd.errors.ParserError,
            UnicodeDecodeError) as exc:
        raise ChdError(f"{forms_path} ilegível ({exc}). Refaça a Parte 1.") from exc
    absent = [col for col in FORMS_COLUMNS if col not in table.columns]
    if absent:
        raise ChdError(f"{forms_path} sem a(s) coluna(s) {', '.join(absent)}. "
                       "Refaça a Parte 1.")
    known = dict(zip(table[FORMS_COLUMNS[0]], table[FORMS_COLUMNS[1]]))
    missing = [form for form in forms if form not in known]
    if missing:
        raise ChdError(
            f"{len(missing)} forma(s) da matriz sem frequência no {forms_path}: "
            f"{', '.join(missing[:MAX_MISSING_SHOWN])}. Refaça a Parte 1.")
    try:
        return {form: int(known[form]) for form in forms}
    except ValueError as exc:
        raise ChdError(f"{forms_path} com frequência que não é inteira ({exc}). "
                       "Refaça a Parte 1.") from exc


def write_perfil_oficial(linhas: list[LinhaPerfil], out_dir: Path) -> Path:
    """Grava o ``chd/perfil_oficial.csv`` (``;``, UTF-8, ponto decimal).

    Args:
        linhas: saída de ``calcular_perfil_oficial``.
        out_dir: pasta ``chd`` da rodada.

    Returns:
        O caminho gravado. Sem linha, o arquivo traz só o cabeçalho.
    """
    path = out_dir / PERFIL_OFICIAL_FILE
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter=";", lineterminator="\n")
        writer.writerow(COLUNAS_PERFIL_OFICIAL)
        writer.writerows(formatar_linhas(linhas))
    return path


def write_class_labels(
    result_terms: dict[int, list[CharacteristicTerm]],
    n_classes: int,
    classes_py: pd.Series,
    out_dir: Path,
) -> list[RotuloClasse]:
    """Grava o ``rotulos_classes.csv`` com o rótulo sugerido de cada classe.

    Args:
        result_terms: formas características de cada classe, da CHD em Python.
        n_classes: número de classes que a CHD formou.
        classes_py: coluna ``classe_py`` do ``chd_classes.csv``, de onde sai o
            número de UCEs de cada classe.
        out_dir: pasta ``chd`` da rodada.

    Returns:
        Os rótulos gravados, vazio quando a CHD não dividiu o corpus.

    Raises:
        ChdError: uma classe da CHD não tem UCE no ``classes_py``.
    """
    rotulos: list[RotuloClasse] = []
    if n_classes >= MIN_CLASSES_ROTULO:
        n_uce = {int(c): int(n) for c, n in classes_py.value_counts().items()}
        rotulos = rotular_classes(result_terms, n_uce)
    pd.DataFrame(
        [[r.classe, r.n_uce, r.rotulo, r.termos] for r in rotulos],
        columns=list(COLUNAS_ROTULOS),
    ).to_csv(out_dir / "rotulos_classes.csv", sep=";", index=False, encoding="utf-8")
    return rotulos


def r_reference_skip_reason(n_classes: int) -> str | None:
    """Diz por que a CHD de referência do R não serve para o alvo pedido.

    Args:
        n_classes: número de classes pedido em ``--n-classes``.

    Returns:
        O motivo, quando o alvo tem menos de ``MIN_CLASSES_R_REFERENCE``
        classes; senão None.
    """
    if n_classes >= MIN_CLASSES_R_REFERENCE:
        return None
    return (f"o alvo é {n_classes} classe, e o CHD.R do IRaMuTeQ divide o corpus "
            f"em pelo menos {MIN_CLASSES_R_REFERENCE}")


def stability_skip_reason(n_classes: int, n_uces: int) -> str | None:
    """Diz por que a estabilidade da CHD não pode ser medida.

    Args:
        n_classes: número de classes que a CHD em Python formou.
        n_uces: número de UCEs da matriz.

    Returns:
        O motivo, quando há menos de ``MIN_CLASSES_STABILITY`` classes ou menos
        de ``MIN_UCES_STABILITY`` UCEs; senão None.
    """
    if n_classes < MIN_CLASSES_STABILITY:
        return (f"a CHD tem {n_classes} classe, e a estabilidade compara pares de "
                f"classes diferentes, o que pede pelo menos {MIN_CLASSES_STABILITY}")
    if n_uces < MIN_UCES_STABILITY:
        return (f"a matriz tem {n_uces} UCEs, e a subamostra de 85% pede pelo menos "
                f"{MIN_UCES_STABILITY}. Com menos, ela é quase o corpus inteiro, e o "
                "índice sai alto por construção")
    return None


def selection_summary(
    n_uce_total: int,
    assignments: np.ndarray,
    phase1_assignments: np.ndarray | None = None,
) -> dict:
    """Conta as UCEs do corpus classificadas e as que ficaram fora da CHD.

    Args:
        n_uce_total: UCEs do corpus, inclusive as sem forma ativa, que a
            matriz não tem.
        assignments: classe de cada UCE da matriz, 0 para a que saiu.
        phase1_assignments: na seleção do IRaMuTeQ, as classes da fase 1;
            None no modo K.

    Returns:
        ``n_uce_total``, ``classificadas``, ``percentual`` (uma casa),
        ``fora_mincl`` (classificadas na fase 1 que a seleção tirou) e
        ``fora_falta_de_forma`` (sem forma na matriz ou no subconjunto da CHD).
    """
    classified = int((assignments > 0).sum())
    before = (classified if phase1_assignments is None
              else int((phase1_assignments > 0).sum()))
    percent = (round(100 * classified / n_uce_total, PERCENT_DIGITS)
               if n_uce_total else 0.0)
    return {
        "n_uce_total": n_uce_total,
        "classificadas": classified,
        "percentual": percent,
        "fora_mincl": before - classified,
        "fora_falta_de_forma": n_uce_total - before,
    }


def classified_line(summary: dict, mode: str) -> str:
    """Frase das UCEs classificadas para o console.

    Args:
        summary: saída de ``selection_summary``.
        mode: ``SELECTION_K`` ou ``SELECTION_IRAMUTEQ``.

    Returns:
        "N de M UCEs classificadas (P%)." e, na seleção do IRaMuTeQ, quantas
        saíram pelo mincl e quantas por falta de forma.
    """
    percent = f"{summary['percentual']:.{PERCENT_DIGITS}f}".replace(".", ",")
    line = (f"{summary['classificadas']} de {summary['n_uce_total']} UCEs "
            f"classificadas ({percent}%).")
    if mode == SELECTION_IRAMUTEQ:
        line += (f" {summary['fora_mincl']} saíram pelo mincl e "
                 f"{summary['fora_falta_de_forma']} por falta de forma.")
    return line


def run_r_reference(
    rscripts_dir: Path, dtm_path: Path, n_classes: int, out_dir: Path,
    mincl: int | None = None,
) -> dict[str, str] | None:
    """Roda o CHD.R canônico; retorna {uce_id: classe} ou None se falhar.

    Com ``mincl``, ``n_classes`` é o ``nbcl_p1`` e o driver faz a seleção do
    IRaMuTeQ (``find.terminales``) com esse mínimo de UCEs por classe. A saída
    de uma rodada anterior é apagada antes da chamada, e a de uma chamada que
    falhou também, para que a pasta só tenha as classes do R desta rodada.
    """
    out_csv = out_dir / "chd_classes_r.csv"
    out_csv.unlink(missing_ok=True)
    log = out_dir / "chd_reference_R.log"
    extra = [] if mincl is None else [str(mincl)]
    proc = run_rscript(
        R_DRIVER, rscripts_dir, dtm_path, str(n_classes), out_csv, log, *extra,
    )
    print(proc.stdout.strip())
    r_frame = ler_tabela_do_r(proc, out_csv, ("uce_id", "classe"), ("classe",),
                              dtype=str)
    if r_frame is None:
        out_csv.unlink(missing_ok=True)
        print(f">>> AVISO: a conferência com o CHD.R ficou de fora, seguindo só com "
              f"Python. {motivo_sem_r(proc)} Log: {log}")
        if proc.stderr.strip():
            print(proc.stderr.strip()[:500])
        return None
    return dict(zip(r_frame["uce_id"], r_frame["classe"]))


def main() -> int:
    parser = argparse.ArgumentParser(description="CHD de Reinert (Python x R)")
    parser.add_argument("--prepared", required=True, help="diretório da Parte 1")
    parser.add_argument("--n-classes", type=positive_int, default=3,
                        help="classes pedidas no modo k (ignorado no modo iramuteq)")
    parser.add_argument("--selecao", choices=(SELECTION_K, SELECTION_IRAMUTEQ),
                        default=SELECTION_K,
                        help="k: as K classes de --n-classes (padrão). iramuteq: "
                             "seleção do modo padrão do IRaMuTeQ")
    parser.add_argument("--nbcl-p1", type=positive_int, default=NBCL_P1,
                        help="classes terminais da fase 1 no modo iramuteq "
                             "(nbcl_p1 - 1 divisões)")
    parser.add_argument("--mincl", type=non_negative_int, default=MINCL_AUTO,
                        help="mínimo de UCEs por classe no modo iramuteq "
                             "(0 = automático, n / nbcl_p1 sobre todas as UCEs)")
    parser.add_argument("--min-class-size", type=non_negative_int, default=5,
                        help="limiar do aviso de classe pequena (a CHD aceita "
                             "classes de qualquer tamanho, como o CHD.R)")
    parser.add_argument("--no-relocate", action="store_true",
                        help="desliga a fase de realocação (mais rápido, menos fiel)")
    parser.add_argument("--stability", action="store_true",
                        help="estima estabilidade das classes por subamostragem")
    parser.add_argument("--rscripts", default=str(DEFAULT_RSCRIPTS))
    args = parser.parse_args()
    if args.nbcl_p1 < MIN_NBCL_P1:
        parser.error(f"--nbcl-p1 precisa ser pelo menos {MIN_NBCL_P1}")
    if args.mincl < MINCL_AUTO:
        parser.error("--mincl precisa ser 0 (automático) ou positivo")

    try:
        codigo, avisos = _executar(args)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    if codigo == 0:
        codigo, linhas = manifesto.registrar_etapa_cli(
            "chd", args, Path(args.prepared),
            le_dicionario=False, avisos_da_etapa=avisos,
        )
        for linha in linhas:
            print(linha)
    return codigo


def _executar(args: argparse.Namespace) -> tuple[int, list[str]]:
    """Roda a CHD sobre a pasta preparada.

    Args:
        args: argumentos da linha de comando, já com os padrões.

    Returns:
        O código de saída da etapa e os avisos dela, sem o marcador. O manifesto
        só é gravado com código 0.
    """
    iramuteq = args.selecao == SELECTION_IRAMUTEQ
    avisos: list[str] = []

    prepared = Path(args.prepared)
    ler_pasta_preparada(prepared, exigidos=(NOME_DTM, NOME_UCE_META))
    out_dir = prepared / "chd"
    dtm_path = prepared / NOME_DTM
    dtm, forms, uce_ids = load_dtm(dtm_path)
    print(f"Matriz: {dtm.shape[0]} UCEs x {dtm.shape[1]} formas ativas.")
    official_order = ordenar_formas_oficial(
        frequencias_das_formas(prepared, forms, dtm))

    meta_path = prepared / NOME_UCE_META
    meta = pd.read_csv(meta_path, sep=";", dtype=str, encoding="utf-8")
    n_uce_total = len(meta)
    if aviso := aviso_de_apagados(out_dir, apagar_saidas_anteriores(out_dir, SAIDAS)):
        avisar(avisos, aviso)
    abrir_etapa("chd", prepared)
    relocation = ", sem realocação" if args.no_relocate else ""

    if iramuteq:
        mincl = args.mincl or mincl_auto(n_uce_total, args.nbcl_p1)
        kind = "automático " if args.mincl == MINCL_AUTO else ""
        print(f"[Python] CHD de Reinert, seleção do IRaMuTeQ ({args.nbcl_p1} "
              f"classes terminais na fase 1, mincl {kind}{mincl}{relocation}) ...")
        try:
            selection = select_classes(
                dtm, forms, uce_ids, n_uce_total=n_uce_total,
                nbcl_p1=args.nbcl_p1, mincl=mincl, relocate=not args.no_relocate,
            )
        except ChdError as exc:
            print(f"[erro] {exc}")
            return 1, avisos
        result = selection.result
        summary = selection_summary(n_uce_total, result.assignments,
                                    selection.phase1.assignments)
        selection_block = {
            "modo": SELECTION_IRAMUTEQ, "nbcl_p1": args.nbcl_p1, "mincl": mincl,
            "mincl_automatico": args.mincl == MINCL_AUTO, **summary,
            "classes_fase1": selection.phase1.class_sizes,
        }
        r_target, r_mincl = args.nbcl_p1, mincl
    else:
        print(f"[Python] CHD de Reinert (alvo {args.n_classes} classes"
              f"{relocation}) ...")
        result = run_chd(
            dtm, forms, uce_ids,
            n_classes=args.n_classes, relocate=not args.no_relocate,
        )
        summary = selection_summary(n_uce_total, result.assignments)
        selection_block = {"modo": SELECTION_K, "n_classes_pedido": args.n_classes,
                           **summary}
        r_target, r_mincl = args.n_classes, None
    print(f"[Python] {result.n_classes} classes: {result.class_sizes}")
    print(f"[Python] {classified_line(summary, args.selecao)}")

    r_skip = r_reference_skip_reason(r_target)
    r_map = None
    if r_skip is None:
        print("[R] CHD.R canônico do IRaMuTeQ (referência) ...")
        r_args = [Path(args.rscripts), dtm_path, r_target, out_dir]
        if r_mincl is not None:
            r_args.append(r_mincl)
        r_map = run_r_reference(*r_args)
        if r_map is None:
            # o motivo e o caminho do log já saíram no console
            avisos.append(R_FAILED_WARNING)

    # ----- tabela de classes (join com metadados) -----
    py_map = {uid: int(c) for uid, c in zip(result.uce_ids, result.assignments)}
    meta = meta[meta["uce_id"].isin(py_map)].copy()
    meta["classe_py"] = meta["uce_id"].map(py_map)
    if r_map is not None:
        # 0 é a classe 0 do CHD.R; a UCE ausente da saída do R fica vazia
        meta["classe_r"] = pd.to_numeric(meta["uce_id"].map(r_map)).astype("Int64")
    meta.to_csv(out_dir / "chd_classes.csv", sep=";", index=False, encoding="utf-8")

    # ----- formas características (Python) -----
    rows = []
    for class_id, terms in result.characteristic_terms.items():
        for term in terms:
            rows.append(
                {"classe": class_id, "forma": term.form,
                 "qui2": round(term.chi2, 3), "sinal": term.sign,
                 "n_classe": term.n_in_class, "n_total": term.n_total}
            )
    # Sem divisão da CHD não há termo, e as colunas explícitas mantêm o cabeçalho.
    term_columns = ["classe", "forma", "qui2", "sinal", "n_classe", "n_total"]
    pd.DataFrame(rows, columns=term_columns).to_csv(
        out_dir / "characteristic_terms.csv", sep=";", index=False, encoding="utf-8"
    )
    if sem_figura := desenhar_palavras_das_classes(
            out_dir / FIGURA_DAS_PALAVRAS, rows, result.n_classes):
        avisar(avisos, sem_figura)

    # ----- perfil e antiperfil como o IRaMuTeQ 0.8a7 (lim = 2) -----
    write_perfil_oficial(
        calcular_perfil_oficial(dtm, forms, result.assignments, result.n_classes,
                                official_order),
        out_dir)

    # ----- rótulo sugerido das classes (a revisar pelo pesquisador) -----
    rotulos = write_class_labels(
        result.characteristic_terms, result.n_classes, meta["classe_py"], out_dir)
    for rotulo in rotulos:
        if not rotulo.rotulo:
            print()
            avisar(avisos, f"classe {rotulo.classe} sem forma positiva que entre no "
                           "rótulo; o rótulo ficou vazio.")

    # ----- segmentos típicos por classe (trechos reais para interpretar) -----
    texts_path = prepared / "uce_texts.csv"
    if texts_path.exists():
        texts = pd.read_csv(texts_path, sep=";", dtype=str, encoding="utf-8")
        text_map = dict(zip(texts["uce_id"], texts["texto"].fillna("")))
        dense = dtm.toarray()
        form_idx = {f: j for j, f in enumerate(forms)}
        seg_rows = []
        for class_id, terms in result.characteristic_terms.items():
            weight = {t.form: t.chi2 for t in terms if t.sign == "+"}
            cols = [(form_idx[f], w) for f, w in weight.items() if f in form_idx]
            members = [i for i, c in enumerate(result.assignments) if c == class_id]
            scored = []
            for i in members:
                score = sum(w for j, w in cols if dense[i, j] > 0)
                scored.append((score, result.uce_ids[i]))
            scored.sort(reverse=True)
            for rank, (score, uid) in enumerate(scored[:5], 1):
                seg_rows.append({"classe": class_id, "rank": rank, "uce_id": uid,
                                 "score": round(float(score), 2),
                                 "texto": text_map.get(uid, "")})
        pd.DataFrame(seg_rows).to_csv(
            out_dir / "typical_segments.csv", sep=";", index=False, encoding="utf-8")
        # o console vai para o logs/chd.log: só código e pontuação, sem a fala
        print("\nSegmentos típicos por classe (motor Python, top 2):")
        for row in sorted(seg_rows, key=lambda r: (r["classe"], r["rank"])):
            if row["rank"] <= 2:
                print(f"  C{row['classe']} ({row['score']}): {row['uce_id']}")
        print(f"Os textos estão em {out_dir / 'typical_segments.csv'}")

    # ----- dendrograma da árvore de divisões -----
    gravar_divisoes(result.tree, out_dir / NOME_DIVISOES)
    try:
        dendro_path = render_dendrogram(result, out_dir / "dendrogram.png")
        print(f"\nDendrograma -> {dendro_path}")
    except Exception as exc:  # noqa: BLE001
        print(f"[aviso] dendrograma não gerado: {exc}")

    # ----- comparação Python x R -----
    # ----- avisos estatísticos -----
    warnings: list[str] = list(result.warnings)
    if r_skip is not None:
        warnings.append(f"Referência R pulada: {r_skip}.")
    elif r_map is None:
        warnings.append(R_FAILED_WARNING)
    stab_skip = (stability_skip_reason(result.n_classes, dtm.shape[0])
                 if args.stability else None)
    if stab_skip is not None:
        warnings.append(f"Estabilidade pulada: {stab_skip}.")
    if not iramuteq and result.n_classes < args.n_classes:
        warnings.append(f"Atingiu {result.n_classes} de {args.n_classes} classes pedidas "
                        "(as demais classes não puderam ser divididas).")
    small = [c for c, s in result.class_sizes.items() if s < 2 * args.min_class_size]
    if small:
        warnings.append(f"Classes pequenas (<{2*args.min_class_size} UCEs): {small}.")
    # Sem as formas ausentes da classe: decisão pendente do Dr. Wilson.
    fragile = fragile_counts(result.characteristic_terms)
    total_fragile = sum(fragile.values())
    if total_fragile:
        warnings.append(f"{total_fragile} formas características têm célula esperada <5 "
                        "(χ² frágil; interprete com cautela). Por classe: "
                        + ", ".join(f"C{c}:{n}" for c, n in fragile.items() if n))
    for w in warnings:
        print(f"  [aviso] {w}")

    comparison: dict = {
        "n_uce": int(dtm.shape[0]),
        "n_forms": int(dtm.shape[1]),
        "python": {"n_classes": result.n_classes, "class_sizes": result.class_sizes},
        "selecao": selection_block,
        "warnings": warnings,
    }
    if r_map is not None:
        from sklearn.metrics import adjusted_rand_score
        common = meta.dropna(subset=["classe_py", "classe_r"])
        ari = adjusted_rand_score(common["classe_py"], common["classe_r"].astype(int))
        comparison["r_reference"] = {
            "n_classes": int(common.loc[common["classe_r"] > 0, "classe_r"].nunique()),
            "adjusted_rand_index_vs_python": round(float(ari), 4),
            "n_compared": int(len(common)),
        }
        print(f"\n>>> Concordância Python x R (Rand ajustado): {ari:.4f} "
              f"(1.0 = partições idênticas)")
    else:
        comparison["r_reference"] = None

    if stab_skip is not None:
        comparison["stability"] = None
    elif args.stability:
        print("[Python] Estimando estabilidade das classes por subamostragem ...")
        stab, stab_pairs = measure_stability(
            dtm, forms, uce_ids, result.assignments, n_classes=args.n_classes,
            selection=iramuteq, nbcl_p1=args.nbcl_p1, mincl=args.mincl,
            relocate=not args.no_relocate)
        gravar_pares(stab_pairs, out_dir / NOME_PARES)
        if sem_figura := desenhar_pares(
                out_dir / FIGURA_DOS_PARES, stab_pairs, stab["n_runs"]):
            avisar(avisos, sem_figura)
        comparison["stability"] = stab
        print(f">>> Estabilidade: within={stab['within_class_coassoc']} "
              f"between={stab['between_class_coassoc']} (índice {stab['stability']}; "
              "perto de 1 = classes muito estáveis)")
        if iramuteq:
            print(f">>> Classes da seleção em cada subamostra: "
                  f"{stab['n_classes_by_run']}")

    (out_dir / "comparison.json").write_text(
        texto_json(comparison), encoding="utf-8"
    )
    print(f"\nResultados em {out_dir}/")

    # imprime as formas características mais fortes por classe (Python)
    print("\nFormas características por classe (motor Python, top 8):")
    for class_id in sorted(result.characteristic_terms):
        top = [t.form for t in result.characteristic_terms[class_id] if t.sign == "+"][:8]
        print(f"  Classe {class_id} (n={result.class_sizes[class_id]}): {', '.join(top)}")
    return 0, avisos


if __name__ == "__main__":
    raise SystemExit(main())
