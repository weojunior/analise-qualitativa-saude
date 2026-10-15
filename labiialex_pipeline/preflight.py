"""Checagem do ambiente antes de cada estudo: paridade com o R e registro.

O ``run_all.py`` roda esta checagem no início, junto com o diagnóstico do
``doctor.py``. Ela tem duas partes:

* Paridade: refaz com o R deste computador as saídas do pacote ca e do
  textometry gravadas em ``tests/fixtures/synth`` e compara com os CSVs, com a
  mesma regra do ``tests/test_r_reference.py``: eixo, forma e parte iguais, e
  os números dentro de um dígito do arredondamento de cada script.
* Registro: monta o ``checagem_ambiente.json`` gravado na pasta do estudo, com
  a data, as versões e o resultado, e a frase que o ``report.py`` mostra.

Usa só a biblioteca padrão. O ``run_all.py`` e o ``run_doctor.py`` carregam
este arquivo pelo caminho, sem o ``__init__`` do pacote, que importa numpy e
scipy. Assim a checagem roda mesmo quando essas dependências faltam.
"""

from __future__ import annotations

import csv
import json
import math
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
R_DIR = REPO_ROOT / "r"
SYNTH_DIR = REPO_ROOT / "tests" / "fixtures" / "synth"

RSCRIPT = "Rscript"
#: Códigos de saída do shell para comando não encontrado e para tempo esgotado.
RC_NOT_FOUND = 127
RC_TIMEOUT = 124
MSG_NOT_FOUND = "Rscript não encontrado no PATH."
SUBPROCESS_TIMEOUT_S = 120
CSV_SEPARATOR = ";"
ENCODING = "utf-8"
NA_TEXT = "NA"

#: O R e os dois pacotes chamados pelos scripts de referência.
R_LABEL = "R"
R_PACKAGES: tuple[str, ...] = ("ca", "textometry")
PARITY_TITLE = "Paridade com o R local"

#: Registro gravado na raiz da pasta de saída de cada estudo.
RECORD_NAME = "checagem_ambiente.json"
CHECK_DONE = "feita"
CHECK_SKIPPED = "pulada"
SKIP_OPTION = "--sem-checagem"
PYTHON_LABEL = "Python"
#: Rótulo da FALHA no doctor.py (Level.FAIL.value).
FAIL_LABEL = "FALHA"
DATE_FORMAT = "%d/%m/%Y %H:%M"
JSON_INDENT = 2

#: Colunas que identificam a linha e precisam ser iguais nas duas saídas.
KEY_COLUMNS: dict[str, tuple[str, ...]] = {
    "afc_reference.R": ("eixo",),
    "specif_reference.R": ("forma", "parte"),
}

#: Tolerância de um dígito do arredondamento de cada script (8 casas no
#: autovalor, 4 na inércia e no escore), com folga para o erro de ponto
#: flutuante. Um valor na fronteira do arredondamento pode mudar um dígito
#: entre plataformas.
TOLERANCES: dict[str, float] = {
    "autovalor": 1.5e-8, "inercia_pct": 1.5e-4, "score": 1.5e-4,
}

Runner = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class ParityCase:
    """Um script de referência, a tabela de entrada e a saída gravada.

    Attributes:
        script: nome do script em ``r/``.
        table: tabela de entrada em ``tests/fixtures/synth``.
        recorded: saída gravada em ``tests/fixtures/synth``.
    """

    script: str
    table: str
    recorded: str


#: Os quatro casos do README de tests/fixtures/synth.
CASES: tuple[ParityCase, ...] = (
    ParityCase("afc_reference.R", "table_classes_k3.csv", "afc_classes_k3_r.csv"),
    ParityCase("afc_reference.R", "table_uci.csv", "afc_uci_r.csv"),
    ParityCase("specif_reference.R", "table_tema.csv", "spec_tema_r.csv"),
    ParityCase("specif_reference.R", "table_uci.csv", "spec_uci_r.csv"),
)


class ParityStatus(Enum):
    """Resultado da paridade, com o rótulo exibido."""

    OK = "OK"
    DIVERGENT = "DIVERGENTE"
    ERROR = "ERRO DO R"
    UNAVAILABLE = "NÃO CONFERIDA"


@dataclass(frozen=True)
class Table:
    """Uma saída dos scripts R, lida como texto.

    Attributes:
        columns: nomes das colunas.
        rows: linhas de dados, sem o cabeçalho.
    """

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class RQuery:
    """O que o R respondeu sobre a própria versão e a dos pacotes.

    Attributes:
        found: se o Rscript existe no PATH.
        versions: versão do R e de cada pacote, None quando ausente.
        error: motivo quando o Rscript não respondeu.
    """

    found: bool
    versions: dict[str, str | None]
    error: str = ""


@dataclass(frozen=True)
class ParityResult:
    """Resultado da paridade com o R local.

    Attributes:
        status: OK, divergente, erro do R ou não conferida.
        versions: versão do R e dos pacotes, None quando ausente.
        problems: divergências ou erros, um por saída.
        reason: por que a paridade não foi conferida.
    """

    status: ParityStatus
    versions: dict[str, str | None]
    problems: tuple[str, ...] = ()
    reason: str = ""

    @property
    def blocks(self) -> bool:
        """Se o resultado impede o estudo: R instalado com números ou erro."""
        return self.status in (ParityStatus.DIVERGENT, ParityStatus.ERROR)


# --------------------------------------------------------------- funções puras


def compare_tables(
    fresh: Table,
    recorded: Table,
    keys: Sequence[str],
    tolerances: Mapping[str, float] = TOLERANCES,
) -> list[str]:
    """Compara uma saída refeita com a gravada.

    Args:
        fresh: saída que o R acabou de gravar.
        recorded: saída gravada em ``tests/fixtures/synth``.
        keys: colunas que precisam ser iguais.
        tolerances: diferença máxima de cada coluna numérica. Coluna fora
            do mapa precisa ser igual.

    Returns:
        As divergências, em português. Lista vazia quando as saídas batem.
        Colunas ou número de linhas diferentes encerram a comparação.
    """
    if fresh.columns != recorded.columns:
        return [
            f"colunas {', '.join(fresh.columns)} contra "
            f"{', '.join(recorded.columns)} gravadas"
        ]
    if len(fresh.rows) != len(recorded.rows):
        return [f"{len(fresh.rows)} linha(s) contra {len(recorded.rows)} gravada(s)"]
    problems: list[str] = []
    for index, column in enumerate(fresh.columns):
        new = [row[index] for row in fresh.rows]
        old = [row[index] for row in recorded.rows]
        if column in keys:
            problems += _compare_keys(column, new, old)
        else:
            problems += _compare_numbers(column, new, old, tolerances.get(column, 0.0))
    return problems


def parse_r_versions(output: str) -> dict[str, str | None]:
    """Lê as linhas ``nome<TAB>versão`` da consulta ao R.

    Args:
        output: saída da expressão ``VERSIONS_EXPRESSION``.

    Returns:
        A versão do R e de cada pacote. None quando falta a linha ou quando
        o R respondeu ``NA``.
    """
    versions: dict[str, str | None] = dict.fromkeys((R_LABEL, *R_PACKAGES))
    for line in output.splitlines():
        name, _, version = line.strip().partition("\t")
        if name in versions and version and version != NA_TEXT:
            versions[name] = version
    return versions


def missing_r_reason(query: RQuery) -> str:
    """Diz o que falta para conferir a paridade.

    Args:
        query: resposta do R.

    Returns:
        Texto vazio quando o R e os dois pacotes estão instalados. Senão, o
        motivo, em português.
    """
    if query.error:
        return query.error
    missing = [
        name for name in (R_LABEL, *R_PACKAGES) if query.versions.get(name) is None
    ]
    if missing:
        return f"Ausente(s) no R: {', '.join(missing)}."
    return ""


def format_parity(result: ParityResult) -> str:
    """Monta o resultado da paridade para a tela.

    Args:
        result: resultado de ``run_parity``.

    Returns:
        Uma linha com o resultado e as versões, seguida do motivo ou de uma
        linha por divergência.
    """
    lines = [
        f"{PARITY_TITLE}: {result.status.value} "
        f"({format_versions(result.versions)})"
    ]
    if result.reason:
        lines.append(f"  {result.reason}")
    lines += [f"  {problem}" for problem in result.problems]
    return "\n".join(lines)


def format_versions(versions: Mapping[str, str | None]) -> str:
    """Escreve as versões como ``R 4.4.3, ca 0.71.1, textometry ausente``.

    Args:
        versions: versão de cada programa, None quando ausente.

    Returns:
        As versões na ordem do mapa.
    """
    return ", ".join(
        f"{name} {version or 'ausente'}" for name, version in versions.items()
    )


def build_record(
    now: datetime,
    python_version: str,
    diagnosis: Mapping[str, Any],
    parity: ParityResult,
) -> dict[str, Any]:
    """Monta o registro de uma checagem feita.

    Args:
        now: data e hora da checagem, com fuso.
        python_version: versão do Python que roda o estudo.
        diagnosis: resumo do doctor (``doctor.record_summary``).
        parity: resultado de ``run_parity``.

    Returns:
        O registro, pronto para ``write_record``.
    """
    return {
        "checagem": CHECK_DONE,
        "data": now.isoformat(timespec="seconds"),
        "versoes": {PYTHON_LABEL: python_version, **parity.versions},
        "diagnostico": dict(diagnosis),
        "paridade_r": {
            "resultado": parity.status.value,
            "motivo": parity.reason,
            "divergencias": list(parity.problems),
        },
    }


def build_skipped_record(now: datetime, python_version: str) -> dict[str, Any]:
    """Monta o registro de um estudo rodado com ``--sem-checagem``.

    Args:
        now: data e hora do início do estudo, com fuso.
        python_version: versão do Python que roda o estudo.

    Returns:
        O registro, só com a data e a versão do Python.
    """
    return {
        "checagem": CHECK_SKIPPED,
        "data": now.isoformat(timespec="seconds"),
        "versoes": {PYTHON_LABEL: python_version},
    }


def describe_record(record: Mapping[str, Any]) -> str:
    """Escreve a frase do relatório sobre a checagem do ambiente.

    Args:
        record: registro lido do ``checagem_ambiente.json``.

    Returns:
        A data, as versões, o resultado da paridade e os totais do
        diagnóstico, ou o aviso de que a checagem foi pulada.
    """
    when = _format_date(str(record.get("data", "")))
    versions = record.get("versoes", {})
    if record.get("checagem") == CHECK_SKIPPED:
        return (
            f"Checagem do ambiente pulada ({SKIP_OPTION}) em {when}, com "
            f"Python {versions.get(PYTHON_LABEL, '?')}. Registro em {RECORD_NAME}."
        )
    parity = record.get("paridade_r", {})
    result = parity.get("resultado", "?")
    if parity.get("motivo"):
        result += f" ({parity['motivo']})"
    totals = record.get("diagnostico", {}).get("totais", {})
    counts = ", ".join(f"{count} {label}" for label, count in totals.items())
    return (
        f"Ambiente conferido em {when}: {format_versions(versions)}. "
        f"Paridade com o R: {result}. Diagnóstico: {counts}. "
        f"Detalhes em {RECORD_NAME}."
    )


def record_is_clean(record: Mapping[str, Any]) -> bool:
    """Diz se a checagem passou sem ressalva.

    Args:
        record: registro lido do ``checagem_ambiente.json``.

    Returns:
        Verdadeiro quando a checagem foi feita, a paridade deu OK e o
        diagnóstico não tem FALHA.
    """
    totals = record.get("diagnostico", {}).get("totais", {})
    return (
        record.get("checagem") == CHECK_DONE
        and record.get("paridade_r", {}).get("resultado") == ParityStatus.OK.value
        and not totals.get(FAIL_LABEL)
    )


# ------------------------------------------------------------------ execução


def read_table(path: Path) -> Table:
    """Lê uma saída dos scripts R sem converter formas como ``na`` em nulo.

    Args:
        path: CSV separado por ponto e vírgula, em UTF-8.

    Returns:
        O cabeçalho e as linhas não vazias, como texto.
    """
    with path.open(encoding=ENCODING, newline="") as handle:
        rows = [row for row in csv.reader(handle, delimiter=CSV_SEPARATOR) if row]
    if not rows:
        return Table((), ())
    return Table(tuple(rows[0]), tuple(tuple(row) for row in rows[1:]))


def query_r(runner: Runner | None = None) -> RQuery:
    """Pergunta ao R a versão dele e a do ca e do textometry.

    Args:
        runner: função que roda o Rscript com os argumentos. Padrão: o
            Rscript do PATH.

    Returns:
        A resposta do R. Sem Rscript, ``found`` falso.
    """
    proc = (runner or _run_rscript)("-e", VERSIONS_EXPRESSION)
    empty: dict[str, str | None] = dict.fromkeys((R_LABEL, *R_PACKAGES))
    if proc.returncode == RC_NOT_FOUND:
        return RQuery(False, empty, MSG_NOT_FOUND)
    if proc.returncode != 0:
        return RQuery(
            True, empty,
            f"Rscript terminou com código {proc.returncode}: "
            f"{_last_line(proc.stderr)}",
        )
    return RQuery(True, parse_r_versions(proc.stdout))


def check_case(
    case: ParityCase, work_dir: Path, runner: Runner | None = None,
) -> list[str]:
    """Refaz uma saída do R em ``work_dir`` e compara com a gravada.

    Args:
        case: script, tabela e saída gravada.
        work_dir: pasta onde o R grava a saída refeita.
        runner: função que roda o Rscript. Padrão: o Rscript do PATH.

    Returns:
        O erro do R ou as divergências, com o nome da saída na frente.
        Lista vazia quando bate.
    """
    error, problems = _run_case(case, work_dir, runner or _run_rscript)
    return [error] if error else problems


def run_parity(work_dir: Path, runner: Runner | None = None) -> ParityResult:
    """Confere os quatro casos com o R local.

    Args:
        work_dir: pasta temporária onde o R grava as saídas refeitas.
        runner: função que roda o Rscript. Padrão: o Rscript do PATH.

    Returns:
        NÃO CONFERIDA sem Rscript ou sem um dos pacotes. ERRO DO R quando o
        R está no PATH e não responde ou um script termina com erro.
        DIVERGENTE quando algum número sai da tolerância. OK nos demais.
    """
    run = runner or _run_rscript
    query = query_r(run)
    reason = missing_r_reason(query)
    if reason:
        broken = query.found and bool(query.error)
        status = ParityStatus.ERROR if broken else ParityStatus.UNAVAILABLE
        return ParityResult(status, query.versions, reason=reason)
    errors: list[str] = []
    problems: list[str] = []
    for case in CASES:
        error, case_problems = _run_case(case, work_dir, run)
        if error:
            errors.append(error)
        problems += case_problems
    if errors:
        return ParityResult(ParityStatus.ERROR, query.versions, tuple(errors))
    if problems:
        return ParityResult(ParityStatus.DIVERGENT, query.versions, tuple(problems))
    return ParityResult(ParityStatus.OK, query.versions)


def write_record(out_dir: Path, record: Mapping[str, Any]) -> Path:
    """Grava o registro na raiz da pasta de saída do estudo.

    Args:
        out_dir: pasta de saída, já criada.
        record: registro de ``build_record`` ou ``build_skipped_record``.

    Returns:
        O caminho do ``checagem_ambiente.json``.
    """
    path = Path(out_dir) / RECORD_NAME
    path.write_text(
        json.dumps(record, ensure_ascii=False, indent=JSON_INDENT) + "\n",
        encoding=ENCODING,
    )
    return path


# ------------------------------------------------------------------ auxiliares


def _versions_expression() -> str:
    quoted = ", ".join(f'"{name}"' for name in R_PACKAGES)
    return (
        f'cat("{R_LABEL}\\t", as.character(getRversion()), "\\n", sep = ""); '
        f"for (p in c({quoted})) {{ "
        "v <- tryCatch(as.character(utils::packageVersion(p)), "
        "error = function(e) NA_character_); "
        f'cat(p, "\\t", ifelse(is.na(v), "{NA_TEXT}", v), "\\n", sep = "") }}'
    )


#: Expressão do R que imprime ``nome<TAB>versão`` do R e de cada pacote.
VERSIONS_EXPRESSION = _versions_expression()


def _run_rscript(*args: str | Path) -> subprocess.CompletedProcess[str]:
    # Mesmo contrato do rscript.run_rscript, que não dá para importar aqui sem
    # o __init__ do pacote, mais o limite de tempo.
    command = [RSCRIPT, *map(str, args)]
    try:
        return subprocess.run(
            command, capture_output=True, text=True, encoding=ENCODING,
            timeout=SUBPROCESS_TIMEOUT_S, check=False,
        )
    except FileNotFoundError:
        return subprocess.CompletedProcess(command, RC_NOT_FOUND, "", MSG_NOT_FOUND)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(
            command, RC_TIMEOUT, "", f"Passou de {SUBPROCESS_TIMEOUT_S} s.",
        )


def _run_case(
    case: ParityCase, work_dir: Path, run: Runner,
) -> tuple[str, list[str]]:
    out_path = work_dir / case.recorded
    proc = run(R_DIR / case.script, SYNTH_DIR / case.table, out_path)
    if proc.returncode != 0:
        return (
            f"{case.recorded}: {case.script} sobre {case.table} terminou com "
            f"código {proc.returncode}: {_last_line(proc.stderr)}",
            [],
        )
    if not out_path.is_file():
        return f"{case.recorded}: {case.script} não gravou a saída.", []
    problems = compare_tables(
        read_table(out_path), read_table(SYNTH_DIR / case.recorded),
        KEY_COLUMNS[case.script],
    )
    return "", [f"{case.recorded}: {problem}" for problem in problems]


def _compare_keys(column: str, new: list[str], old: list[str]) -> list[str]:
    different = [i for i, (a, b) in enumerate(zip(new, old)) if a != b]
    if not different:
        return []
    first = different[0]
    return [
        f"coluna {column}: {len(different)} linha(s) diferente(s), a primeira "
        f"na linha {first + 1} ({new[first]!r} contra {old[first]!r})"
    ]


def _compare_numbers(
    column: str, new: list[str], old: list[str], tolerance: float,
) -> list[str]:
    largest = 0.0
    for line, (a, b) in enumerate(zip(new, old), start=1):
        try:
            diff = abs(_finite(a) - _finite(b))
        except ValueError:
            return [f"coluna {column}: valor não numérico na linha {line} "
                    f"({a!r} contra {b!r})"]
        largest = max(largest, diff)
    if largest > tolerance:
        return [
            f"coluna {column}: diferença máxima {largest:.2e} "
            f"(tolerância {tolerance:.1e})"
        ]
    return []


def _finite(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(text)
    return value


def _format_date(text: str) -> str:
    try:
        return datetime.fromisoformat(text).strftime(DATE_FORMAT)
    except ValueError:
        return text


def _last_line(text: str | None) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else ""
