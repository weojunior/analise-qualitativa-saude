#!/usr/bin/env python3
"""Orquestrador: roda o pipeline inteiro sobre uma pasta de corpus e gera o relatório.

Antes de abrir o corpus, confere o ambiente: o diagnóstico do run_doctor.py e
a paridade com o R local, que refaz as saídas do ca e do textometry gravadas em
tests/fixtures/synth. Para sem rodar nenhuma etapa quando há FALHA fora do
grupo R, quando o R dá números diferentes dos gravados ou quando o R não roda
os scripts de referência. Sem o R, avisa e segue só em Python. O resultado fica
em checagem_ambiente.json, na pasta de saída. A opção --sem-checagem pula a
checagem, e o registro diz que ela foi pulada.

Depois executa, em sequência: preparação, CHD, AFC + especificidades,
similitude, LDA, emoções, complementares (nuvem, n-gramas, heatmap, YAKE), KWIC
(opcional) e o relatório HTML consolidado. Cada etapa que falhar é registrada e
o fluxo continua. Termina com código 1 se a checagem parar o estudo ou se
alguma etapa falhar, para que quem chama o script perceba.

Exemplo:
    python run_all.py --corpus meu_corpus --out pipeline/output/estudo8 \
        --stopwords pipeline/config_med/stopwords.txt --n-classes 4 \
        --kwic sonda,querer,suplemento

Com --selecao iramuteq, a CHD usa a seleção de classes do modo padrão do
IRaMuTeQ no lugar das classes de --n-classes.
"""

from __future__ import annotations

import argparse
import platform
import shlex
import subprocess
import sys
import tempfile
import textwrap
from datetime import datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import run_doctor

HERE = Path(__file__).resolve().parent
PY = sys.executable

#: Modos de escolha das classes da CHD, repassados ao run_chd.py.
SELECTION_MODES = ("k", "iramuteq")
DEFAULT_SELECTION = "k"

CHECK_TITLE = "checagem do ambiente"
INDENT = "  "
MSG_BLOCKED = (
    "\nA checagem encontrou FALHA que impede o estudo (itens acima). Nenhuma "
    "etapa rodou. Corrija e rode de novo. O diagnóstico completo, com a "
    "evidência de cada item, sai com:\n  {command}"
)
MSG_DIVERGENT = (
    "\nO R deste computador deu números diferentes dos gravados em "
    "tests/fixtures/synth (itens acima). Nenhuma etapa rodou. Não rode o "
    "estudo com este R. Instale as versões que geraram os fixtures, listadas "
    "em tests/fixtures/synth/README.md. Para adotar o R novo, a paridade do "
    "Python com ele precisa ser revista antes, como diz o mesmo README."
)
MSG_R_ERROR = (
    "\nO R está no PATH, mas não rodou os scripts de referência (erro acima). "
    "Nenhuma etapa rodou. Para repetir só a conferência do R:\n  {command}"
)
MSG_NO_R = (
    "  Aviso: sem o R, o ca ou o textometry, a paridade não foi conferida. O "
    "estudo segue só em Python nas etapas que usam o R."
)


def run_step(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
    print(f"\n=== {name} ===", flush=True)
    log = log_dir / f"{name.replace(' ', '_').lower()}.log"
    proc = subprocess.run([PY, str(HERE / script), *script_args],
                          capture_output=True, text=True, encoding="utf-8")
    log.write_text((proc.stdout or "") + "\n--- stderr ---\n" + (proc.stderr or ""),
                   encoding="utf-8")
    # mostra as linhas-chave do passo
    for line in (proc.stdout or "").splitlines():
        if any(t in line for t in (">>>", "classes:", "OK", "->", "Inércia", "Estabilidade",
                                   "correlação", "Comunidades", "Tópico", "Emoções médias")):
            print("  " + line)
    if proc.returncode != 0:
        print(f"  [FALHOU] ver {log}")
        if proc.stderr.strip():
            print("  " + proc.stderr.strip().splitlines()[-1][:200])
        return False
    print(f"  [ok] log: {log.name}")
    return True


def run_preflight(
    corpus: str, out: str, doctor: ModuleType, preflight: ModuleType,
) -> tuple[bool, dict[str, Any]]:
    """Confere o ambiente antes do estudo: diagnóstico e paridade com o R.

    Args:
        corpus: pasta do corpus.
        out: pasta de saída do estudo.
        doctor: módulo labiialex_pipeline/doctor.py.
        preflight: módulo labiialex_pipeline/preflight.py.

    Returns:
        Se o estudo pode começar e o registro da checagem. O estudo para com
        FALHA fora do grupo R, paridade divergente, erro do R ou diagnóstico
        que não terminou.
    """
    print(f"\n=== {CHECK_TITLE} ===", flush=True)
    try:
        checks = doctor.run_checks(corpus=corpus, out=out)
        with tempfile.TemporaryDirectory() as work_dir:
            parity = preflight.run_parity(Path(work_dir))
    except OSError as exc:
        print(f"{INDENT}[FALHA] O diagnóstico não terminou: {exc}")
        return False, {}
    summary = doctor.record_summary(checks)
    for item in summary["itens"]:
        print(f"{INDENT}[{item['nivel']}] {item['mensagem']}")
    totals = ", ".join(f"{n} {label}" for label, n in summary["totais"].items())
    print(f"{INDENT}Diagnóstico: {totals}.")
    print(textwrap.indent(preflight.format_parity(parity), INDENT))
    record = preflight.build_record(
        datetime.now().astimezone(), platform.python_version(), summary, parity,
    )
    doctor_command = [PY, str(HERE / "run_doctor.py")]
    blocked = bool(doctor.blocking_checks(checks))
    if blocked:
        print(MSG_BLOCKED.format(command=shlex.join(
            [*doctor_command, "--corpus", corpus, "--out", out],
        )))
    if parity.status is preflight.ParityStatus.DIVERGENT:
        print(MSG_DIVERGENT)
    elif parity.status is preflight.ParityStatus.ERROR:
        print(MSG_R_ERROR.format(command=shlex.join([*doctor_command, "--paridade"])))
    elif parity.status is preflight.ParityStatus.UNAVAILABLE:
        print(MSG_NO_R)
    return not blocked and not parity.blocks, record


def main() -> int:
    p = argparse.ArgumentParser(description="Pipeline completo + relatório")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--lang", default="pt")
    p.add_argument("--uce-size", type=int, default=40)
    p.add_argument("--min-freq", type=int, default=3)
    p.add_argument("--stopwords", default=None)
    p.add_argument("--synonyms", default=None)
    p.add_argument("--expressions", default=None)
    p.add_argument("--n-classes", type=int, default=4)
    p.add_argument("--selecao", choices=SELECTION_MODES, default=DEFAULT_SELECTION,
                   help="classes da CHD: k (as de --n-classes, padrão) ou iramuteq "
                        "(seleção do modo padrão do IRaMuTeQ)")
    p.add_argument("--top", type=int, default=60, help="formas na similitude")
    p.add_argument("--k", type=int, default=4, help="tópicos do LDA")
    p.add_argument("--kwic", default="", help="termos para KWIC, separados por vírgula")
    p.add_argument("--anon-prefix", default=None,
                   help="prefixo dos marcadores de anonimização a ignorar (ex.: anon)")
    p.add_argument("--drop-speakers", default=None,
                   help="falantes a remover, separados por vírgula (começo do "
                        "rótulo, sem caixa); padrão do run_prepare se omitido")
    p.add_argument("--sem-checagem", action="store_true",
                   help="pula a checagem do ambiente (diagnóstico e paridade com o "
                        "R). O registro diz que ela foi pulada")
    args = p.parse_args()

    preflight = run_doctor.load_preflight()
    if args.sem_checagem:
        print(f"\n=== {CHECK_TITLE}: pulada (--sem-checagem) ===", flush=True)
        record = preflight.build_skipped_record(
            datetime.now().astimezone(), platform.python_version(),
        )
    else:
        ok, record = run_preflight(
            args.corpus, args.out, run_doctor.load_doctor(), preflight,
        )
        if not ok:
            return 1

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    logs = out / "logs"
    logs.mkdir(exist_ok=True)
    print(f"{INDENT}Registro: {preflight.write_record(out, record)}")

    prep_args = ["--corpus", args.corpus, "--out", args.out, "--lang", args.lang,
                 "--uce-size", str(args.uce_size), "--min-freq", str(args.min_freq)]
    for flag, val in (("--stopwords", args.stopwords), ("--synonyms", args.synonyms),
                      ("--expressions", args.expressions), ("--anon-prefix", args.anon_prefix),
                      ("--drop-speakers", args.drop_speakers)):
        if val:
            prep_args += [flag, val]

    results: dict[str, bool] = {}
    results["preparacao"] = run_step("preparacao", "run_prepare.py", prep_args, logs)
    if not results["preparacao"]:
        print("\nPreparação falhou; abortando."); return 1

    results["chd"] = run_step("chd", "run_chd.py",
        ["--prepared", args.out, "--n-classes", str(args.n_classes),
         "--selecao", args.selecao, "--stability"], logs)
    results["afc_especificidades"] = run_step("afc_especificidades", "run_afc_spec.py",
        ["--prepared", args.out], logs)
    results["similitude"] = run_step("similitude", "run_simi.py",
        ["--prepared", args.out, "--index", "cooccurrence", "--top", str(args.top),
         "--layout", "fa2"], logs)
    results["lda"] = run_step("lda", "run_lda.py",
        ["--prepared", args.out, "--k", str(args.k), "--level", "uce",
         "--stability", "--ktuning"], logs)
    results["labbe"] = run_step("labbe", "run_labbe.py", ["--prepared", args.out], logs)
    results["emocoes"] = run_step("emocoes", "run_emotions.py", ["--prepared", args.out], logs)

    for what, extra in (("wordcloud", []), ("ngrams", ["--n", "2"]),
                        ("ngrams3", ["--n", "3"]), ("heatmap", []), ("yake", ["--n", "3"])):
        base_what = "ngrams" if what == "ngrams3" else what
        results[f"extras_{what}"] = run_step(f"extras_{what}", "run_extras.py",
            ["--prepared", args.out, "--what", base_what, *extra], logs)

    for term in [t.strip() for t in args.kwic.split(",") if t.strip()]:
        results[f"kwic_{term}"] = run_step(f"kwic_{term}", "run_kwic.py",
            ["--prepared", args.out, "--query", term], logs)

    print("\n=== relatorio ===")
    results["relatorio"] = run_step("relatorio", "report.py", ["--prepared", args.out], logs)

    ok = sum(1 for v in results.values() if v)
    print(f"\nConcluído: {ok}/{len(results)} etapas com sucesso.")
    print(f"Relatório: {out / 'report.html'}")
    falhas = [k for k, v in results.items() if not v]
    if falhas:
        print(f"Falhas (ver {logs}/): {', '.join(falhas)}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
