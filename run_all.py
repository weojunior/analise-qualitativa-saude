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

Cada etapa grava o manifesto_<etapa>.json na pasta da sua saída, e o run_all
grava o manifesto.json na raiz da saída, com a lista das etapas e o manifesto de
cada uma. O manifesto registra parâmetros, versões, commit e SHA-256 do corpus,
do dicionário e da configuração, para citar no método do artigo.

Exemplo:
    python run_all.py --corpus meu_corpus --out pipeline/output/estudo8 \
        --stopwords pipeline/config_med/stopwords.txt --n-classes 4 \
        --kwic sonda,querer,suplemento

Com --selecao iramuteq, a CHD usa a seleção de classes do modo padrão do
IRaMuTeQ no lugar das classes de --n-classes.

Com --pseudonimizar --chave CAMINHO, o nome de cada arquivo do corpus vira um
código (E01, E02...) em todas as saídas, e a tabela de reidentificação vai para
o arquivo da chave, fora da saída, do corpus e de repositório Git (RN-45). A
chave é conferida antes da checagem do ambiente. O texto do corpus não muda.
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
from labiialex_pipeline import doctor, manifesto, pseudonimos
from labiialex_pipeline.argtypes import positive_int
from labiialex_pipeline.errors import (
    EXIT_PIPELINE_ERROR,
    ConfigError,
    ManifestoError,
    PipelineError,
)
from labiialex_pipeline.kwic import DEFAULT_KWIC_MODE, kwic_variant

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
#: Etapa e variante do manifesto de cada passo do run_all (RNF-06). A variante
#: dos n-gramas e do YAKE segue o nome que o run_extras.py grava.
MANIFESTO_DO_PASSO: dict[str, tuple[str, str | None]] = {
    "preparacao": ("prepare", None),
    "chd": ("chd", None),
    "afc_especificidades": ("afc_spec", None),
    "similitude": ("simi", None),
    "lda": ("lda", None),
    "labbe": ("labbe", None),
    "emocoes": ("emotions", None),
    "extras_wordcloud": ("extras", "wordcloud"),
    "extras_ngrams": ("extras", "ngrams_n2"),
    "extras_ngrams3": ("extras", "ngrams_n3"),
    "extras_heatmap": ("extras", "heatmap"),
    "extras_yake": ("extras", "yake_n3"),
}
PREFIXO_KWIC = "kwic_"
MSG_SAIDA_NAO_E_PASTA = (
    "--out não pode ser usado como pasta de saída: {out} ({motivo}). Dê o caminho "
    "de uma pasta."
)
MSG_MANIFESTO_FALHOU = "  [FALHOU] manifesto da rodada: {erro}"
MSG_NO_R = (
    "  Aviso: sem o R, o ca ou o textometry, a paridade não foi conferida. O "
    "estudo segue só em Python nas etapas que usam o R."
)


def nome_do_log(passo: str) -> str:
    """Nome do log de um passo, sem a extensão.

    No KWIC, o termo passa pela mesma função que dá nome ao CSV, para que a
    barra e o espaço não virem pasta.

    Args:
        passo: nome do passo, como em ``passos_do_estudo``.

    Returns:
        O nome, em minúsculas.
    """
    if passo.startswith(PREFIXO_KWIC):
        variante = kwic_variant(passo.removeprefix(PREFIXO_KWIC), DEFAULT_KWIC_MODE)
        passo = PREFIXO_KWIC + variante.removesuffix(f"_{DEFAULT_KWIC_MODE}")
    return passo.replace(" ", "_").lower()


def run_step(name: str, script: str, script_args: list[str], log_dir: Path) -> bool:
    print(f"\n=== {name} ===", flush=True)
    log = log_dir / f"{nome_do_log(name)}.log"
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


def manifesto_da_etapa(passo: str) -> tuple[str, str | None] | None:
    """Diz qual manifesto um passo do run_all grava.

    Args:
        passo: nome do passo, como em ``results``.

    Returns:
        A etapa e a variante do ``manifesto_<etapa>.json`` do passo, ou None
        quando o passo não grava manifesto (o relatório).
    """
    if passo.startswith(PREFIXO_KWIC):
        termo = passo.removeprefix(PREFIXO_KWIC)
        return "kwic", kwic_variant(termo, DEFAULT_KWIC_MODE)
    return MANIFESTO_DO_PASSO.get(passo)


def gravar_manifesto_da_rodada(
    args: argparse.Namespace, out: Path, results: dict[str, bool],
    record: dict[str, Any],
) -> bool:
    """Grava o ``manifesto.json`` da raiz da saída e conta o resultado.

    Args:
        args: argumentos do run_all.
        out: pasta de saída.
        results: resultado de cada passo, na ordem em que rodaram.
        record: registro da checagem do ambiente.

    Returns:
        True se gravou. Se não deu, escreve a mensagem e devolve False.
    """
    etapas = []
    for passo, ok in results.items():
        destino = manifesto_da_etapa(passo)
        caminho = manifesto.caminho_relativo_manifesto(*destino) if destino else None
        etapas.append({"etapa": passo, "ok": ok, "manifesto": caminho})
    try:
        gravado = manifesto.registrar_rodada(args, out, etapas, registro=record)
    except ManifestoError as exc:
        print(MSG_MANIFESTO_FALHOU.format(erro=exc))
        return False
    print(f"Manifesto: {gravado}")
    return True


def run_preflight(
    corpus: str, out: str, doctor: ModuleType, preflight: ModuleType,
    config_files: dict[str, str] | None = None,
) -> tuple[bool, dict[str, Any]]:
    """Confere o ambiente antes do estudo: diagnóstico e paridade com o R.

    Args:
        corpus: pasta do corpus.
        out: pasta de saída do estudo.
        doctor: módulo labiialex_pipeline/doctor.py.
        preflight: módulo labiialex_pipeline/preflight.py.
        config_files: arquivos de configuração do estudo (stopwords,
            sinônimos, expressões), pela opção sem os hifens.

    Returns:
        Se o estudo pode começar e o registro da checagem. O estudo para com
        FALHA fora do grupo R, paridade divergente, erro do R ou diagnóstico
        que não terminou.
    """
    print(f"\n=== {CHECK_TITLE} ===", flush=True)
    try:
        checks = doctor.run_checks(corpus=corpus, out=out, **(config_files or {}))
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


#: Passo que, se falha, encerra a rodada sem as etapas seguintes.
PASSO_PREPARACAO = "preparacao"
#: Último passo: o relatório HTML que junta as saídas.
PASSO_RELATORIO = "relatorio"
#: Complementares do run_extras.py, na ordem do run_all: passo, --what e extras.
PASSOS_EXTRAS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("wordcloud", "wordcloud", ()),
    ("ngrams", "ngrams", ("--n", "2")),
    ("ngrams3", "ngrams", ("--n", "3")),
    ("heatmap", "heatmap", ()),
    ("yake", "yake", ("--n", "3")),
)


def criar_parser() -> argparse.ArgumentParser:
    """Monta o parser da linha de comando do run_all.

    O caderno ``notebooks/analise_passo_a_passo.ipynb`` usa o mesmo parser,
    para que os argumentos, com os padrões, sejam os do run_all.

    Returns:
        O parser, com as opções e os padrões do run_all.
    """
    p = argparse.ArgumentParser(description="Pipeline completo + relatório")
    p.add_argument("--corpus", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--lang", default="pt")
    p.add_argument("--uce-size", type=positive_int, default=40)
    p.add_argument("--min-freq", type=positive_int, default=3)
    p.add_argument("--text-column", default=None,
                   help="coluna de texto das planilhas (.csv/.xlsx); automática "
                        "se omitida")
    p.add_argument("--stopwords", default=None)
    p.add_argument("--synonyms", default=None)
    p.add_argument("--expressions", default=None)
    p.add_argument("--n-classes", type=positive_int, default=4)
    p.add_argument("--selecao", choices=SELECTION_MODES, default=DEFAULT_SELECTION,
                   help="classes da CHD: k (as de --n-classes, padrão) ou iramuteq "
                        "(seleção do modo padrão do IRaMuTeQ)")
    p.add_argument("--top", type=positive_int, default=60, help="formas na similitude")
    p.add_argument("--k", type=positive_int, default=4, help="tópicos do LDA")
    p.add_argument("--kwic", default="", help="termos para KWIC, separados por vírgula")
    p.add_argument("--anon-prefix", default=None,
                   help="prefixo dos marcadores de anonimização a ignorar (ex.: anon)")
    p.add_argument("--drop-speakers", default=None,
                   help="falantes a remover, separados por vírgula (começo do "
                        "rótulo, sem caixa); padrão do run_prepare se omitido")
    p.add_argument("--sem-checagem", action="store_true",
                   help="pula a checagem do ambiente (diagnóstico e paridade com o "
                        "R). O registro diz que ela foi pulada")
    p.add_argument("--pseudonimizar", action="store_true",
                   help="troca o nome de cada arquivo do corpus por um código "
                        "(E01, E02...) nas saídas. O texto não muda. Exige --chave")
    p.add_argument("--chave", default=None,
                   help="arquivo da tabela código e nome real, fora da saída, do "
                        "corpus e de repositório Git (dado sensível)")
    return p


def passos_do_estudo(
    args: argparse.Namespace, saida: str,
) -> list[tuple[str, str, list[str]]]:
    """Lista os passos do estudo, na ordem em que o run_all os roda.

    Função pura: não roda nada e não toca o disco. O run_all e o caderno
    passo a passo rodam cada passo com ``run_step``.

    Args:
        args: argumentos do run_all, já com os padrões.
        saida: pasta de saída, repassada a cada etapa como foi escrita.

    Returns:
        Um item por passo: o nome (o do log e do manifesto da rodada), o
        script e os argumentos da linha de comando.
    """
    prep_args = ["--corpus", args.corpus, "--out", saida, "--lang", args.lang,
                 "--uce-size", str(args.uce_size), "--min-freq", str(args.min_freq)]
    for flag, val in (("--text-column", args.text_column),
                      ("--stopwords", args.stopwords), ("--synonyms", args.synonyms),
                      ("--expressions", args.expressions), ("--anon-prefix", args.anon_prefix),
                      ("--drop-speakers", args.drop_speakers)):
        if val:
            prep_args += [flag, val]
    # só a preparação recebe a opção, as etapas leem do prepared.json (RN-45)
    if args.pseudonimizar:
        prep_args.append("--pseudonimizar")
    if args.chave:
        prep_args += ["--chave", args.chave]

    passos: list[tuple[str, str, list[str]]] = [
        (PASSO_PREPARACAO, "run_prepare.py", prep_args),
        ("chd", "run_chd.py",
         ["--prepared", saida, "--n-classes", str(args.n_classes),
          "--selecao", args.selecao, "--stability"]),
        ("afc_especificidades", "run_afc_spec.py", ["--prepared", saida]),
        ("similitude", "run_simi.py",
         ["--prepared", saida, "--index", "cooccurrence", "--top", str(args.top),
          "--layout", "fa2"]),
        ("lda", "run_lda.py",
         ["--prepared", saida, "--k", str(args.k), "--level", "uce",
          "--stability", "--ktuning"]),
        ("labbe", "run_labbe.py", ["--prepared", saida]),
        ("emocoes", "run_emotions.py", ["--prepared", saida]),
    ]
    for passo, what, extra in PASSOS_EXTRAS:
        passos.append((f"extras_{passo}", "run_extras.py",
                       ["--prepared", saida, "--what", what, *extra]))
    for term in [t.strip() for t in args.kwic.split(",") if t.strip()]:
        passos.append((f"{PREFIXO_KWIC}{term}", "run_kwic.py",
                       ["--prepared", saida, "--query", term]))
    passos.append((PASSO_RELATORIO, "report.py", ["--prepared", saida]))
    return passos


def checar_ambiente(args: argparse.Namespace) -> tuple[bool, dict[str, Any]]:
    """Faz a checagem do ambiente, ou registra que ela foi pulada.

    Args:
        args: argumentos do run_all. Com ``sem_checagem``, a checagem não roda.

    Returns:
        Se o estudo pode começar e o registro da checagem.
    """
    preflight = run_doctor.load_preflight()
    if args.sem_checagem:
        print(f"\n=== {CHECK_TITLE}: pulada (--sem-checagem) ===", flush=True)
        record = preflight.build_skipped_record(
            datetime.now().astimezone(), platform.python_version(),
        )
        return True, record
    config_files = {
        option: getattr(args, option)
        for option, _ in run_doctor.CONFIG_FILE_OPTIONS
        if getattr(args, option)
    }
    return run_preflight(
        args.corpus, args.out, run_doctor.load_doctor(), preflight, config_files,
    )


def conferir_saida(corpus: str, saida: str) -> None:
    """Recusa a saída que é a pasta do corpus ou que não é uma pasta.

    Roda antes da checagem do ambiente e não grava nada.

    Args:
        corpus: pasta do corpus.
        saida: pasta de saída.

    Raises:
        ConfigError: a saída é a própria pasta do corpus, é um arquivo ou fica
            dentro de um arquivo.
    """
    if doctor.comparar_saida_com_corpus(corpus, saida) == doctor.SAIDA_E_O_CORPUS:
        raise ConfigError(doctor.MSG_SAIDA_E_O_CORPUS)
    out = Path(saida)
    existente = next((p for p in (out, *out.parents) if p.exists()), None)
    if existente is not None and not existente.is_dir():
        raise ConfigError(MSG_SAIDA_NAO_E_PASTA.format(
            out=out, motivo=f"{existente} é um arquivo"))


def preparar_saida(args: argparse.Namespace, record: dict[str, Any]) -> Path:
    """Cria a pasta de saída e a de logs e grava o registro da checagem.

    Args:
        args: argumentos do run_all.
        record: registro da checagem do ambiente.

    Returns:
        A pasta dos logs das etapas.

    Raises:
        ConfigError: a pasta não pode ser criada.
    """
    out = Path(args.out)
    logs = out / "logs"
    try:
        out.mkdir(parents=True, exist_ok=True)
        logs.mkdir(exist_ok=True)
    except OSError as erro:
        raise ConfigError(MSG_SAIDA_NAO_E_PASTA.format(
            out=out, motivo=erro.strerror)) from erro
    preflight = run_doctor.load_preflight()
    print(f"{INDENT}Registro: {preflight.write_record(out, record)}")
    return logs


def main() -> int:
    args = criar_parser().parse_args()
    try:
        # antes da checagem e da pasta de saída (RN-45)
        pseudonimos.conferir_caminho_da_chave(
            args.chave, pseudonimizar=args.pseudonimizar,
            saida=args.out, corpus=args.corpus,
        )
        conferir_saida(args.corpus, args.out)
        ok, record = checar_ambiente(args)
        if not ok:
            return 1
        logs = preparar_saida(args, record)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR

    out = Path(args.out)

    results: dict[str, bool] = {}
    for name, script, script_args in passos_do_estudo(args, args.out):
        if name == PASSO_RELATORIO:
            print(f"\n=== {PASSO_RELATORIO} ===")
        results[name] = run_step(name, script, script_args, logs)
        if name == PASSO_PREPARACAO and not results[name]:
            print("\nPreparação falhou; abortando.")
            gravar_manifesto_da_rodada(args, out, results, record)
            return 1

    ok = sum(1 for v in results.values() if v)
    print(f"\nConcluído: {ok}/{len(results)} etapas com sucesso.")
    print(f"Relatório: {out / 'report.html'}")
    manifesto_gravado = gravar_manifesto_da_rodada(args, out, results, record)
    falhas = [k for k, v in results.items() if not v]
    if falhas:
        print(f"Falhas (ver {logs}/): {', '.join(falhas)}")
        return 1
    return 0 if manifesto_gravado else 1


if __name__ == "__main__":
    raise SystemExit(main())
