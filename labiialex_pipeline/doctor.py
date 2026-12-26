"""Diagnóstico somente leitura do ambiente do pipeline (``doctor``).

Confere, antes da primeira análise, se o Python, os pacotes, o R, os recursos
do IRaMuTeQ, a configuração, o corpus e a pasta de saída estão prontos, e diz
quais etapas do ``run_all.py`` cada problema alcança.

Garantias:
    * Não grava arquivo e não sai para a rede.
    * Não importa os pacotes que confere. As versões vêm de
      ``importlib.metadata``.
    * As únicas execuções externas são ``Rscript --version``,
      ``packageVersion()`` no R e ``git check-ignore``.
    * Usa só a biblioteca padrão. O ``run_doctor.py`` carrega este arquivo pelo
      caminho, sem executar o ``__init__`` do pacote, que importa numpy e
      scipy. Assim o diagnóstico roda justamente quando essas dependências
      faltam.

As funções ``check_*`` são puras: recebem fatos já coletados e devolvem
verificações. A coleta (arquivos, subprocessos, metadados de pacotes) fica nas
funções auxiliares com underscore, chamadas por ``run_checks``.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.metadata
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
LANG = "pt"

MIN_PYTHON: tuple[int, int] = (3, 12)
MIN_R: tuple[int, int] = (4, 4)
SHORT_HASH_LEN = 12
HASH_CHUNK_BYTES = 1 << 20
SUBPROCESS_TIMEOUT_S = 60
EVIDENCE_MAX_CHARS = 160

ENV_DICT = "LABIIALEX_DICT"
ENV_RSCRIPTS = "LABIIALEX_RSCRIPTS"
FLAG_DICT = "--dictionaries"
FLAG_RSCRIPTS = "--rscripts"
ORIGIN_FALLBACK = "padrão relativo"

#: Mesmos fallbacks de run_prepare.py e run_chd.py.
FALLBACK_DICT_DIR = REPO_ROOT.parent / "extracted" / "internal" / "dictionaries"
FALLBACK_RSCRIPTS_DIR = REPO_ROOT.parent / "extracted" / "internal" / "Rscripts"

REQUIREMENTS_FILE = REPO_ROOT / "requirements.txt"
CONFIG_DIR = REPO_ROOT / "config_med"

#: Cópia dos sufixos de readers.py, que não pode ser importado aqui sem numpy.
#: O teste test_suffixes_match_readers impede que as duas listas divirjam.
SINGLE_DOC_SUFFIXES: tuple[str, ...] = (
    ".txt", ".text", ".md", ".markdown", ".pdf", ".docx", ".odt",
)
SPREADSHEET_SUFFIXES: tuple[str, ...] = (".csv", ".tsv", ".xlsx")
OLD_EXCEL_SUFFIX = ".xls"
ARCHIVE_SUFFIXES: tuple[str, ...] = (".zip",)
ACCEPTED_SUFFIXES = SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES + ARCHIVE_SUFFIXES
#: Cópias dos critérios de readers.py (test_corpus_file_criteria_match_readers).
SYSTEM_FILE_PREFIXES: tuple[str, ...] = (".", "~$")
METADATA_PREFIX = "metadata"
#: Único arquivo de variáveis que a preparação lê (corpus.py).
METADATA_FILE = "metadata.csv"

#: Resultados de ``comparar_saida_com_corpus``.
SAIDA_E_O_CORPUS = "igual"
SAIDA_NO_CORPUS = "dentro"
MSG_SAIDA_E_O_CORPUS = (
    "A saída é a própria pasta do corpus. Os arquivos da análise virariam "
    "documentos na rodada seguinte. Escolha outra pasta em --out."
)

RTF_MAGIC = b"{\\rtf"

#: Arquivo de sinônimos de config_med, o único dela em que se procuram ciclos.
SYNONYMS_FILE = "synonyms.csv"
#: Opção do arquivo de sinônimos do estudo, em que também se procuram ciclos.
STUDY_SYNONYMS_OPTION = "synonyms"
#: Cópias de preprocess.py e tokenize.py, que não podem ser importados aqui sem
#: numpy. O teste test_parse_synonyms_matches_preprocess impede que divirjam.
CONFIG_ENCODING = "utf-8-sig"
NORMAL_FORM = "NFKC"
COMMENT_MARK = "#"
WORD_RE = re.compile(r"[^\W\d_]+(?:_[^\W\d_]+)*")
SYNONYM_DELIMITERS: tuple[str, ...] = ("\t", ";", ",")
DEFAULT_SYNONYM_DELIMITER = ","
SYNONYM_HEADERS: frozenset[str] = frozenset(
    {"variante", "canonico", "canônico", "from", "to"},
)
#: Ciclo de uma forma só (a -> a) não muda nada e não gera aviso.
MIN_CYCLE_LEN = 2
CYCLE_ARROW = " → "

GROUP_PYTHON = "Python"
GROUP_PACKAGES = "Pacotes Python"
GROUP_R = "R"
GROUP_RESOURCES = "Recursos do IRaMuTeQ"
GROUP_CONFIG = "Configuração (config_med)"
GROUP_STUDY_CONFIG = "Configuração do estudo"
GROUP_CORPUS = "Corpus"
GROUP_OUTPUT = "Saída"

REPORT_TITLE = "Diagnóstico do ambiente (somente leitura)"
SUMMARY_TITLE = "Resumo por etapa"
NO_STEP_LABEL = "fora das etapas"
ALL_STEPS_LABEL = "todas"
LABEL_WIDTH = 16
STEP_WIDTH = 22
EXIT_OK = 0
EXIT_FAIL = 1


class Level(Enum):
    """Resultado de uma verificação, com o rótulo exibido no relatório."""

    FAIL = "FALHA"
    WARN = "AVISO"
    NOT_VERIFIED = "NÃO VERIFICADO"
    OK = "OK"


#: Ordem de exibição dos níveis, do mais grave ao OK.
LEVEL_ORDER: tuple[Level, ...] = (
    Level.FAIL, Level.WARN, Level.NOT_VERIFIED, Level.OK,
)

#: Etapas do run_all.py, na ordem em que rodam. "kwic" agrupa os termos.
ALL_STEPS: tuple[str, ...] = (
    "preparacao", "chd", "afc_especificidades", "similitude", "lda", "labbe",
    "emocoes", "extras_wordcloud", "extras_ngrams", "extras_ngrams3",
    "extras_heatmap", "extras_yake", "kwic", "relatorio",
)
_EXTRAS_STEPS: tuple[str, ...] = tuple(s for s in ALL_STEPS if s.startswith("extras_"))
_PLOT_STEPS: tuple[str, ...] = (
    "preparacao", "chd", "afc_especificidades", "similitude", "lda", "labbe",
    "emocoes", *_EXTRAS_STEPS, "kwic",
)
_R_OPTIONAL_STEPS: tuple[str, ...] = ("chd", "afc_especificidades", "similitude", "lda")
_R_REQUIRED_STEPS: tuple[str, ...] = ("emocoes",)

#: Etapas que param sem cada pacote do requirements.txt. Pacote novo no
#: requirements e ainda fora deste mapa conta como necessário a todas.
PYTHON_PACKAGE_STEPS: dict[str, tuple[str, ...]] = {
    "numpy": ALL_STEPS,
    "scipy": ALL_STEPS,
    "pandas": ALL_STEPS,
    "scikit-learn": ("chd", "lda"),
    "matplotlib": _PLOT_STEPS,
    "networkx": ("similitude", *_EXTRAS_STEPS),
    "python-docx": ("preparacao",),
    "yake": ("extras_yake",),
    "wordcloud": ("extras_wordcloud",),
    "pillow": (*_PLOT_STEPS, "relatorio"),   # o matplotlib não abre sem ele
}
#: Formatos do corpus em que a preparação precisa do pacote. Sem nenhum deles na
#: pasta, ela roda sem o pacote. O .zip conta porque o conteúdo não é aberto.
PREPARATION_FORMATS: dict[str, tuple[str, ...]] = {
    "pandas": (*SPREADSHEET_SUFFIXES, *ARCHIVE_SUFFIXES),
    "python-docx": (".docx", *ARCHIVE_SUFFIXES),
}
#: Comando que instala os pacotes do pipeline (README, "Instalação").
PIP_INSTALL = "./.venv/bin/pip install"
IGRAPH_DISTS: tuple[str, ...] = ("igraph", "python-igraph")
#: Versão do python-igraph fixada no requirements.txt. Com outra
#: versão, as comunidades de Louvain podem mudar mesmo com a semente fixa.
IGRAPH_TESTED_VERSION = "1.0.0"

#: Leitor opcional exigido por cada formato de entrada (readers.py).
READER_PACKAGES: dict[str, str] = {
    ".pdf": "pdfminer.six",
    ".odt": "odfpy",
    ".xlsx": "openpyxl",
}
#: Pacotes do requirements.txt que não param etapa por si. O ``check_extras`` e
#: o ``check_readers`` os conferem, e a falta deles não é FALHA de instalação.
CHECKED_APART: frozenset[str] = frozenset(
    {*IGRAPH_DISTS, *READER_PACKAGES.values()},
)


@dataclass(frozen=True)
class Dependency:
    """Recurso externo de que uma etapa depende.

    Attributes:
        name: nome do arquivo ou do pacote.
        level_if_missing: nível da verificação quando o recurso falta.
        steps: etapas do run_all.py alcançadas pela falta.
        consequence: o que acontece sem o recurso, em português.
    """

    name: str
    level_if_missing: Level
    steps: tuple[str, ...]
    consequence: str


@dataclass(frozen=True)
class TestedVersion:
    """Versão de um pacote obrigatório com que as saídas foram conferidas.

    Attributes:
        version: versão testada, anotada em comentário no requirements.txt.
        steps: etapas cuja saída pode mudar com outra versão.
        consequence: o que pode mudar com outra versão, em português.
    """

    version: str
    steps: tuple[str, ...]
    consequence: str


#: Pacotes obrigatórios cuja saída depende da versão, mesmo com a semente fixa.
#: O requirements.txt mantém o piso e anota a versão testada em comentário. No
#: scikit-learn só o LDA conta: a CHD usa apenas o Rand ajustado.
TESTED_VERSIONS: dict[str, TestedVersion] = {
    "scikit-learn": TestedVersion(
        "1.9.0", ("lda",),
        "Os tópicos do LDA podem sair diferentes dos de outra máquina, mesmo "
        "com a semente fixa.",
    ),
    "wordcloud": TestedVersion(
        "1.9.6", ("extras_wordcloud",),
        "A nuvem de palavras pode sair diferente da de outra máquina, mesmo "
        "com a semente fixa.",
    ),
}

_NO_R_REFERENCE = "A etapa segue sem a referência R canônica."

#: Os 7 pacotes R chamados pelos drivers em r/.
R_PACKAGES: tuple[Dependency, ...] = (
    Dependency("ca", Level.WARN, ("afc_especificidades",), _NO_R_REFERENCE),
    Dependency("textometry", Level.WARN, ("afc_especificidades",), _NO_R_REFERENCE),
    Dependency("igraph", Level.WARN, ("similitude",), _NO_R_REFERENCE),
    Dependency("topicmodels", Level.WARN, ("lda",), _NO_R_REFERENCE),
    Dependency("slam", Level.WARN, ("lda",), _NO_R_REFERENCE),
    Dependency("ldatuning", Level.WARN, ("lda",), _NO_R_REFERENCE),
    Dependency(
        "syuzhet", Level.FAIL, ("emocoes",),
        "A etapa de emoções termina com código 3. Instale no R com "
        'install.packages("syuzhet").',
    ),
)

DICT_RESOURCES: tuple[Dependency, ...] = (
    Dependency(
        f"lexique_{LANG}.txt", Level.FAIL, ALL_STEPS,
        "A preparação para com LexiqueError e o run_all.py aborta. "
        "Ver SETUP_DICIONARIOS.md.",
    ),
    Dependency(
        "key.cfg", Level.FAIL, ALL_STEPS,
        "A preparação para com LexiqueError e o run_all.py aborta. O key.cfg "
        "separa as formas ativas das suplementares. Ver SETUP_DICIONARIOS.md.",
    ),
    Dependency(
        f"expression_{LANG}.txt", Level.WARN, ("preparacao",),
        "As expressões multipalavra do IRaMuTeQ não são aplicadas.",
    ),
)

_CHD_ONLY_PYTHON = "A CHD roda só em Python, sem a referência canônica."

# Rfunct.R fica de fora: o driver r/chd_reference.R o carrega só se existir, e o
# CHD.R e o anacor.R não chamam nenhuma das quatro funções que ele define.
RSCRIPT_RESOURCES: tuple[Dependency, ...] = (
    Dependency("CHD.R", Level.WARN, ("chd",), _CHD_ONLY_PYTHON),
    Dependency("anacor.R", Level.WARN, ("chd",), _CHD_ONLY_PYTHON),
)

_REQUIREMENT_RE = re.compile(
    r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*"
    r"(?:>=\s*(?P<minimum>[0-9][0-9A-Za-z.]*))?"
)
_VERSION_RE = re.compile(r"\d+(?:\.\d+)*")
_R_VERSION_RE = re.compile(r"version (\d+\.\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class Check:
    """Uma verificação do diagnóstico.

    Attributes:
        group: grupo exibido no relatório, por exemplo "Pacotes Python".
        level: resultado da verificação.
        message: o que foi encontrado e a consequência, em português.
        evidence: de onde vem a conclusão (caminho, versão, comando, hash).
        steps: etapas do run_all.py alcançadas. Vazio quando nenhuma.
    """

    group: str
    level: Level
    message: str
    evidence: str = ""
    steps: tuple[str, ...] = ()


@dataclass(frozen=True)
class ResolvedDir:
    """Pasta de recurso externo e de onde veio o caminho.

    Attributes:
        path: caminho resolvido.
        origin: flag da linha de comando, variável de ambiente ou fallback.
    """

    path: Path
    origin: str


@dataclass(frozen=True)
class RFacts:
    """O que foi coletado sobre o R.

    Attributes:
        rscript: caminho do Rscript, ou None se ausente do PATH.
        version_output: saída de ``Rscript --version``.
        packages: versão de cada pacote, None quando ausente. O próprio campo
            é None quando a consulta ao R falhou.
        error: motivo da falha de alguma consulta.
    """

    rscript: str | None
    version_output: str | None
    packages: dict[str, str | None] | None
    error: str = ""


@dataclass(frozen=True)
class CorpusFacts:
    """Contagem de arquivos do corpus, sem leitura do conteúdo.

    Attributes:
        path: pasta informada.
        exists: se o caminho existe.
        is_dir: se o caminho é pasta.
        suffix_counts: número de arquivos por sufixo aceito.
        unsupported: arquivos visíveis em formato não aceito.
        system_accepted: arquivos do sistema com sufixo aceito (ocultos, como
            os ._nome do macOS, e a trava ~$ do Word), que o import_directory
            ignora.
        subdirs: subpastas, que o import_directory não lê.
        has_metadata: se há o metadata.csv na pasta.
        other_metadata: outros arquivos metadata*, que a preparação não lê.
        old_excel: arquivos .xls, em que a preparação para com erro.
    """

    path: Path
    exists: bool
    is_dir: bool
    suffix_counts: dict[str, int] = field(default_factory=dict)
    unsupported: int = 0
    system_accepted: int = 0
    subdirs: int = 0
    has_metadata: bool = False
    other_metadata: int = 0
    old_excel: int = 0


@dataclass(frozen=True)
class OutputFacts:
    """O que foi coletado sobre a pasta de saída.

    Attributes:
        path: caminho resolvido.
        exists: se o caminho existe.
        is_dir: se o caminho é pasta.
        n_entries: itens já presentes na pasta.
        inside_repo: se fica dentro do repositório.
        git_ignored: resultado do ``git check-ignore``. None quando não deu
            para conferir.
        git_detail: código de saída ou motivo da falha do git.
        corpus_relation: o que ``comparar_saida_com_corpus`` devolve.
    """

    path: Path
    exists: bool
    is_dir: bool
    n_entries: int
    inside_repo: bool
    git_ignored: bool | None
    git_detail: str = ""
    corpus_relation: str | None = None


# --------------------------------------------------------------- funções puras


def parse_requirements(text: str) -> list[tuple[str, str | None]]:
    """Lê o requirements.txt e devolve nome e versão mínima de cada pacote.

    Args:
        text: conteúdo do requirements.txt.

    Returns:
        Pares (nome, versão mínima). A versão é None quando a linha não usa
        ``>=``. Linhas comentadas ficam de fora.
    """
    requirements: list[tuple[str, str | None]] = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        match = _REQUIREMENT_RE.match(line)
        if match:
            requirements.append((match["name"], match["minimum"]))
    return requirements


def version_tuple(version: str) -> tuple[int, ...]:
    """Converte uma versão em tupla comparável, ignorando sufixos.

    Args:
        version: texto da versão, por exemplo "2.0.0rc1".

    Returns:
        Os números iniciais, por exemplo (2, 0, 0). Tupla vazia se não houver
        número no início.
    """
    match = _VERSION_RE.match(version.strip())
    if match is None:
        return ()
    return tuple(int(part) for part in match.group().split("."))


def parse_r_version(output: str) -> tuple[int, ...]:
    """Extrai a versão do R da saída de ``Rscript --version``.

    Args:
        output: saída do comando, no formato novo ("Rscript (R) version 4.4.3")
            ou antigo ("R scripting front-end version 3.6.3").

    Returns:
        A versão como tupla, ou tupla vazia se não reconhecida.
    """
    match = _R_VERSION_RE.search(output)
    return version_tuple(match.group(1)) if match else ()


def parse_r_packages(output: str, names: Iterable[str]) -> dict[str, str | None]:
    """Lê a saída da consulta ``packageVersion()``, uma linha por pacote.

    Args:
        output: linhas "pacote<TAB>versão", com "NA" para pacote ausente.
        names: pacotes consultados.

    Returns:
        Versão de cada pacote, None quando ausente ou fora da saída.
    """
    found: dict[str, str] = {}
    for line in output.splitlines():
        name, _, version = line.strip().partition("\t")
        if name and version and version != "NA":
            found[name] = version
    return {name: found.get(name) for name in names}


def resolve_dir(
    cli_value: str | None,
    env_value: str | None,
    fallback: Path,
    cli_flag: str,
    env_name: str,
) -> ResolvedDir:
    """Escolhe a pasta de um recurso na mesma ordem dos scripts.

    Args:
        cli_value: valor passado na linha de comando, se houver.
        env_value: valor da variável de ambiente, se houver.
        fallback: caminho padrão relativo ao repositório.
        cli_flag: nome da flag, para registrar a origem.
        env_name: nome da variável, para registrar a origem.

    Returns:
        A pasta escolhida (flag, depois variável, depois fallback) e a origem.
    """
    if cli_value:
        return ResolvedDir(Path(cli_value).expanduser(), cli_flag)
    if env_value:
        return ResolvedDir(Path(env_value).expanduser(), env_name)
    return ResolvedDir(fallback, ORIGIN_FALLBACK)


def check_python(
    version: tuple[int, ...], executable: str, in_venv: bool
) -> list[Check]:
    """Confere a versão do Python e o uso de ambiente virtual.

    Args:
        version: versão do interpretador, por exemplo (3, 12, 4).
        executable: caminho do interpretador.
        in_venv: se o interpretador roda dentro de um venv.

    Returns:
        Uma verificação de versão e uma de ambiente virtual.
    """
    shown = _format_version(version)
    evidence = f"{executable} ({shown})"
    if version[:2] < MIN_PYTHON:
        version_check = Check(
            GROUP_PYTHON, Level.FAIL,
            f"Python {shown} abaixo do piso {_format_version(MIN_PYTHON)} do README. "
            f"Instale o Python {_format_version(MIN_PYTHON)} e refaça o ambiente "
            "virtual (README, Instalação).",
            evidence, ALL_STEPS,
        )
    else:
        version_check = Check(GROUP_PYTHON, Level.OK, f"Python {shown}", evidence)
    if in_venv:
        venv_check = Check(
            GROUP_PYTHON, Level.OK, "Rodando dentro de um ambiente virtual.",
            executable,
        )
    else:
        venv_check = Check(
            GROUP_PYTHON, Level.WARN,
            "Rodando fora de um ambiente virtual. O README usa ./.venv/bin/python.",
            executable,
        )
    return [version_check, venv_check]


def check_requirements(
    requirements: Iterable[tuple[str, str | None]],
    installed: Mapping[str, str | None],
    suffix_counts: Mapping[str, int] | None = None,
) -> list[Check]:
    """Confere os pacotes obrigatórios do requirements.txt.

    O igraph e os leitores de formato ficam fora (``CHECKED_APART``).

    Args:
        requirements: pares (nome, versão mínima) de ``parse_requirements``.
        installed: versão instalada de cada pacote, None quando ausente.
        suffix_counts: arquivos por sufixo no corpus, ou None sem --corpus. Diz
            se a preparação precisa do pandas e do python-docx.

    Returns:
        Uma verificação por pacote: FALHA se ausente, AVISO se abaixo da
        versão mínima ou fora da versão testada (``TESTED_VERSIONS``), OK nos
        demais casos.
    """
    checks: list[Check] = []
    for name, minimum in requirements:
        if name in CHECKED_APART:
            continue
        steps = _package_steps(name, suffix_counts)
        version = installed.get(name)
        tested = TESTED_VERSIONS.get(name)
        wanted = f"requirements.txt pede >={minimum}" if minimum else "requirements.txt"
        if version is None:
            checks.append(Check(
                GROUP_PACKAGES, Level.FAIL,
                f"{name} não instalado. É obrigatório no requirements.txt. "
                f"Instale com: {PIP_INSTALL} -r requirements.txt",
                wanted, steps,
            ))
        elif minimum and version_tuple(version) < version_tuple(minimum):
            checks.append(Check(
                GROUP_PACKAGES, Level.WARN,
                f"{name} {version} abaixo da versão mínima {minimum}.",
                wanted, steps,
            ))
        elif tested is not None and version != tested.version:
            checks.append(Check(
                GROUP_PACKAGES, Level.WARN,
                f"{name} {version} instalado, mas a versão testada é "
                f"{tested.version}. {tested.consequence}",
                f"requirements.txt anota a versão testada {tested.version}",
                tested.steps,
            ))
        else:
            checks.append(Check(GROUP_PACKAGES, Level.OK, f"{name} {version}", wanted))
    return checks


def _package_steps(
    name: str, suffix_counts: Mapping[str, int] | None,
) -> tuple[str, ...]:
    """Etapas que param sem o pacote, dado o formato dos arquivos do corpus."""
    steps = PYTHON_PACKAGE_STEPS.get(name, ALL_STEPS)
    formats = PREPARATION_FORMATS.get(name)
    if formats is None or suffix_counts is None:
        return steps
    if any(suffix_counts.get(suffix, 0) for suffix in formats):
        return steps
    return tuple(step for step in steps if step != "preparacao")


def check_extras(installed: Mapping[str, str | None]) -> list[Check]:
    """Confere o python-igraph, sem o qual a similitude perde as comunidades.

    Args:
        installed: versão instalada de cada pacote, None quando ausente.

    Returns:
        Verificação do python-igraph (AVISO se ausente ou fora da versão
        testada).
    """
    checks: list[Check] = []
    igraph = next((installed.get(d) for d in IGRAPH_DISTS if installed.get(d)), None)
    if igraph is None:
        checks.append(Check(
            GROUP_PACKAGES, Level.WARN,
            "python-igraph não instalado. A similitude roda sem as comunidades "
            "de Louvain e as marca como ausentes. Instale com: "
            f"{PIP_INSTALL} igraph=={IGRAPH_TESTED_VERSION}",
            "similitude.py, detect_communities", ("similitude",),
        ))
    elif igraph != IGRAPH_TESTED_VERSION:
        checks.append(Check(
            GROUP_PACKAGES, Level.WARN,
            f"python-igraph {igraph} instalado, mas a versão testada é "
            f"{IGRAPH_TESTED_VERSION}. As comunidades de Louvain podem sair "
            "diferentes das de outra máquina, mesmo com a semente fixa.",
            f"requirements.txt pede igraph=={IGRAPH_TESTED_VERSION}",
            ("similitude",),
        ))
    else:
        checks.append(Check(GROUP_PACKAGES, Level.OK, f"python-igraph {igraph}"))
    return checks


def check_readers(
    suffix_counts: Mapping[str, int] | None,
    installed: Mapping[str, str | None],
) -> list[Check]:
    """Confere os leitores opcionais contra os formatos presentes no corpus.

    Args:
        suffix_counts: arquivos por sufixo no corpus, ou None sem --corpus.
        installed: versão instalada de cada pacote, None quando ausente.

    Returns:
        Sem corpus, uma verificação NÃO VERIFICADO se faltar algum leitor.
        Com corpus, FALHA para cada formato presente sem o leitor, e NÃO
        VERIFICADO quando há .zip e falta algum leitor.
    """
    missing = [pkg for pkg in READER_PACKAGES.values() if installed.get(pkg) is None]
    if suffix_counts is None:
        if not missing:
            return [Check(GROUP_PACKAGES, Level.OK, "Leitores opcionais instalados.")]
        return [Check(
            GROUP_PACKAGES, Level.NOT_VERIFIED,
            f"Leitores opcionais ausentes: {', '.join(missing)}. Só fazem falta "
            "se o corpus tiver .pdf, .odt ou .xlsx.",
            "Rode com --corpus para conferir.",
        )]
    checks: list[Check] = []
    for suffix, package in READER_PACKAGES.items():
        count = suffix_counts.get(suffix, 0)
        if not count:
            continue
        version = installed.get(package)
        if version is None:
            checks.append(Check(
                GROUP_PACKAGES, Level.FAIL,
                f"{count} arquivo(s) {suffix} no corpus e {package} não "
                f"instalado. Instale com: {PIP_INSTALL} {package}",
                "readers.py", ("preparacao",),
            ))
        else:
            checks.append(Check(
                GROUP_PACKAGES, Level.OK, f"{package} {version} para os {suffix}",
            ))
    if suffix_counts.get(".zip", 0) and missing:
        checks.append(Check(
            GROUP_PACKAGES, Level.NOT_VERIFIED,
            f"O conteúdo dos .zip não foi aberto. Leitores ausentes: "
            f"{', '.join(missing)}.",
            "O doctor só conta arquivos.", ("preparacao",),
        ))
    return checks


def check_r(facts: RFacts) -> list[Check]:
    """Confere o Rscript, a versão do R e os 7 pacotes dos drivers em r/.

    Args:
        facts: dados coletados sobre o R.

    Returns:
        Sem Rscript, FALHA para emoções e AVISO para as etapas que
        perdem a referência R. Com Rscript, uma verificação de versão e uma
        por pacote, no nível previsto em ``R_PACKAGES``.
    """
    r_steps = (*_R_OPTIONAL_STEPS, *_R_REQUIRED_STEPS)
    if facts.rscript is None:
        evidence = "Rscript ausente do PATH"
        return [
            Check(
                GROUP_R, Level.FAIL,
                "Rscript não encontrado. A etapa de emoções depende do R. "
                f"Instale o R {_format_version(MIN_R)} ou mais novo (README, "
                "Instalação).",
                evidence, _R_REQUIRED_STEPS,
            ),
            Check(
                GROUP_R, Level.WARN,
                "Sem R, CHD, AFC, similitude e LDA rodam só em Python, sem a "
                "referência canônica.",
                evidence, _R_OPTIONAL_STEPS,
            ),
            Check(
                GROUP_R, Level.NOT_VERIFIED, "Pacotes R não conferidos sem Rscript.",
            ),
        ]
    checks: list[Check] = []
    version = parse_r_version(facts.version_output or "")
    if not version:
        checks.append(Check(
            GROUP_R, Level.NOT_VERIFIED, "Versão do R não identificada.",
            _truncate(facts.error or facts.version_output or ""), r_steps,
        ))
    elif version[:2] < MIN_R:
        checks.append(Check(
            GROUP_R, Level.WARN,
            f"R {_format_version(version)} abaixo do piso "
            f"{_format_version(MIN_R)} do README.",
            facts.rscript, r_steps,
        ))
    else:
        checks.append(Check(
            GROUP_R, Level.OK, f"R {_format_version(version)}", facts.rscript,
        ))
    if facts.packages is None:
        steps = tuple(dict.fromkeys(s for dep in R_PACKAGES for s in dep.steps))
        checks.append(Check(
            GROUP_R, Level.NOT_VERIFIED,
            "Pacotes R não conferidos. A consulta ao R falhou.",
            _truncate(facts.error), steps,
        ))
        return checks
    for dep in R_PACKAGES:
        version_text = facts.packages.get(dep.name)
        if version_text is None:
            checks.append(Check(
                GROUP_R, dep.level_if_missing,
                f"Pacote R {dep.name} não instalado. {dep.consequence}",
                "packageVersion() sem resultado", dep.steps,
            ))
        else:
            checks.append(Check(
                GROUP_R, Level.OK, f"Pacote R {dep.name} {version_text}",
            ))
    return checks


def check_resources(
    dictionaries: ResolvedDir,
    dictionary_hashes: Mapping[str, str | None] | None,
    rscripts: ResolvedDir,
    rscript_hashes: Mapping[str, str | None] | None,
) -> list[Check]:
    """Confere os dicionários e os Rscripts do IRaMuTeQ.

    Args:
        dictionaries: pasta dos dicionários e a origem do caminho.
        dictionary_hashes: sha256 curto de cada dicionário, None no arquivo
            ausente. None no lugar do dicionário inteiro quando a pasta não
            existe.
        rscripts: pasta dos Rscripts e a origem do caminho.
        rscript_hashes: sha256 curto de cada Rscript, com a mesma convenção.

    Returns:
        Uma verificação por arquivo.
    """
    checks = _check_dependency_files(dictionaries, dictionary_hashes, DICT_RESOURCES)
    checks += _check_dependency_files(rscripts, rscript_hashes, RSCRIPT_RESOURCES)
    # A CHD não pede pacote R. O CHD.R e o anacor.R não chamam library(), e com o
    # svd.method = "svdR" do r/chd_reference.R a SVD do anacor.R é a do R base. O
    # irlba só entra com svd.method = "irlba".
    return checks


def check_config(contents: Mapping[str, bytes]) -> list[Check]:
    """Confere os arquivos de config_med: UTF-8, fora do RTF e sinônimos sem ciclo.

    Args:
        contents: bytes de cada arquivo, pelo nome.

    Returns:
        FALHA para RTF ou bytes fora do UTF-8, OK nos demais. O BOM passa,
        porque o preprocess.py lê a configuração com utf-8-sig. No
        synonyms.csv em UTF-8, também um AVISO por ciclo de sinônimos.
    """
    if not contents:
        return [Check(
            GROUP_CONFIG, Level.WARN, "Nenhum arquivo em config_med.",
            str(CONFIG_DIR),
        )]
    checks: list[Check] = []
    for name, data in sorted(contents.items()):
        checks += _check_config_file(
            name, data, f"config_med/{name}", name == SYNONYMS_FILE, GROUP_CONFIG,
        )
    return checks


def check_study_config(files: Mapping[str, Path]) -> list[Check]:
    """Confere os arquivos de configuração que o estudo passa à preparação.

    São os de ``--stopwords``, ``--synonyms`` e ``--expressions``, que podem
    estar fora de config_med. As conferências são as de ``check_config``, e o
    ciclo de sinônimos é procurado no arquivo de ``--synonyms``.

    Args:
        files: caminho de cada arquivo, pela opção sem os hifens
            (``stopwords``, ``synonyms`` ou ``expressions``).

    Returns:
        FALHA para arquivo ausente, em RTF ou fora do UTF-8, OK nos demais, um
        AVISO por ciclo no arquivo de sinônimos e o que ``check_list_effect``
        achar.
    """
    checks: list[Check] = []
    for option, path in files.items():
        evidence = f"--{option} {path}"
        if not path.is_file():
            checks.append(Check(
                GROUP_STUDY_CONFIG, Level.FAIL,
                f"{path.name} não encontrado. A preparação para com erro. "
                f"Confira o caminho dado em --{option}.",
                evidence, ("preparacao",),
            ))
            continue
        checks += _check_config_file(
            path.name, path.read_bytes(), evidence,
            option == STUDY_SYNONYMS_OPTION, GROUP_STUDY_CONFIG,
        )
        if checks[-1].level is not Level.FAIL:
            checks += check_list_effect(
                option, path.name, path.read_bytes(), evidence,
            )
    return checks


def _check_config_file(
    name: str, data: bytes, evidence: str, is_synonyms: bool, group: str,
) -> list[Check]:
    """Confere RTF e UTF-8 de um arquivo e, se for o de sinônimos, os ciclos."""
    if data.startswith(RTF_MAGIC):
        return [Check(
            group, Level.FAIL,
            f"{name} está em RTF, o formato do TextEdit. As linhas chegam ao "
            "pipeline com os códigos do RTF e deixam de bater com as formas. "
            "Salve de novo como texto puro, em UTF-8, pelo VS Code.",
            evidence, ("preparacao",),
        )]
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        return [Check(
            group, Level.FAIL,
            f"{name} não está em UTF-8 (byte inválido na posição "
            f"{exc.start}). O preprocess.py lê em UTF-8 e para com erro. "
            "Salve em UTF-8 pelo VS Code.",
            evidence, ("preparacao",),
        )]
    checks = [Check(group, Level.OK, f"{name} em UTF-8", evidence)]
    if is_synonyms:
        checks += check_synonym_cycles(
            name, parse_synonyms(data), evidence, group,
        )
    return checks


def _content_lines(data: bytes) -> list[str]:
    """Linhas de uma lista do estudo, sem as vazias e as de comentário."""
    text = unicodedata.normalize(NORMAL_FORM, data.decode(CONFIG_ENCODING))
    return [
        line for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith(COMMENT_MARK)
    ]


def parse_synonyms(data: bytes) -> dict[str, str]:
    """Lê o arquivo de sinônimos como o ``PreprocessConfig.load_synonyms``.

    Args:
        data: bytes do arquivo, em UTF-8, com ou sem BOM.

    Returns:
        Forma canônica de cada variante, em minúsculas e em NFKC. O separador
        (tab, ponto e vírgula ou vírgula) sai da primeira linha que não é vazia
        nem comentário, e o cabeçalho é pulado quando traz um dos nomes de
        coluna aceitos.
    """
    lines = _content_lines(data)
    if not lines:
        return {}
    delimiter = next(
        (d for d in SYNONYM_DELIMITERS if d in lines[0]), DEFAULT_SYNONYM_DELIMITER,
    )
    rows = list(csv.reader(lines, delimiter=delimiter))
    header = {cell.strip().lower() for cell in rows[0]} if rows else set()
    start = 1 if header & SYNONYM_HEADERS else 0
    synonyms: dict[str, str] = {}
    for row in rows[start:]:
        if len(row) >= 2 and row[0].strip() and row[1].strip():
            synonyms[row[0].strip().lower()] = row[1].strip().lower()
    return synonyms


def _count_words(text: str) -> int:
    """Número de palavras do texto, pelo critério do tokenizador."""
    return len(WORD_RE.findall(text))


def check_list_effect(
    option: str, name: str, data: bytes, evidence: str,
) -> list[Check]:
    """Confere se a lista do estudo tem efeito, como o ``resumir_lista``.

    Args:
        option: ``stopwords``, ``synonyms`` ou ``expressions``.
        name: nome do arquivo, para a mensagem.
        data: bytes do arquivo, em UTF-8.
        evidence: caminho exibido como evidência.

    Returns:
        FALHA para forma final com ponto e vírgula, que para a preparação. AVISO
        para lista sem nenhum item e para variante ou stopword que o tokenizador
        nunca forma. As mensagens dão contagens, sem as formas.
    """
    lines = _content_lines(data)
    warnings: list[str] = []
    finals: list[str] = []
    if option == STUDY_SYNONYMS_OPTION:
        synonyms = parse_synonyms(data)
        finals, n_items = list(synonyms.values()), len(synonyms)
        composed = sum(not WORD_RE.fullmatch(variant) for variant in synonyms)
        n_items -= composed
        if composed:
            warnings.append(
                f"{composed} variantes com mais de uma palavra ou com número, que "
                "nunca casam com o texto. Ponha a frase em --expressions"
            )
    elif option == "stopwords":
        inert = sum(not WORD_RE.fullmatch(line.strip()) for line in lines)
        n_items = len(lines) - inert
        if inert:
            warnings.append(
                f"{inert} linhas com mais de uma palavra, vírgula, hífen ou "
                "número, que não têm efeito. Escreva uma palavra por linha"
            )
    else:
        pairs = [line.strip().split("\t", 1) for line in lines]
        pairs = [pair for pair in pairs if _count_words(pair[0]) >= 2]
        finals, n_items = [p[1] for p in pairs if len(p) == 2], len(pairs)
    if not n_items:
        warnings.append(
            "nenhum item lido. A lista não tem efeito. Confira o separador e o "
            "formato das linhas"
        )
    checks = [
        Check(GROUP_STUDY_CONFIG, Level.WARN, f"{name}: {text}.", evidence,
              ("preparacao",))
        for text in warnings
    ]
    if any(char in form for form in finals for char in ";\n\r"):
        checks.append(Check(
            GROUP_STUDY_CONFIG, Level.FAIL,
            f"{name}: forma final com ponto e vírgula, que separa as colunas do "
            "dtm.csv. A preparação para com erro.",
            evidence, ("preparacao",),
        ))
    return checks


def find_synonym_cycles(synonyms: Mapping[str, str]) -> list[tuple[str, ...]]:
    """Acha os ciclos de sinônimos, como medicamento -> remédio -> medicamento.

    O ``Preprocessor`` segue cada cadeia até repetir uma forma. Num ciclo, cada
    forma volta a si mesma e fica com o próprio lema, sem unificação.

    Args:
        synonyms: forma canônica de cada variante.

    Returns:
        Cada ciclo uma vez, a partir da menor forma e na ordem das setas. A
        forma que aponta para si mesma não conta.
    """
    cycles: list[tuple[str, ...]] = []
    in_cycle: set[str] = set()
    for start in sorted(synonyms):
        path: list[str] = []
        position: dict[str, int] = {}
        current = start
        while (
            current in synonyms and current not in position
            and current not in in_cycle
        ):
            position[current] = len(path)
            path.append(current)
            current = synonyms[current]
        if current not in position:
            continue
        cycle = path[position[current]:]
        in_cycle.update(cycle)
        if len(cycle) >= MIN_CYCLE_LEN:
            first = cycle.index(min(cycle))
            cycles.append(tuple(cycle[first:] + cycle[:first]))
    return sorted(cycles)


def check_synonym_cycles(
    name: str, synonyms: Mapping[str, str], evidence: str,
    group: str = GROUP_CONFIG,
) -> list[Check]:
    """Avisa quando os sinônimos formam ciclo, que o pipeline não unifica.

    Args:
        name: nome do arquivo de sinônimos, para a mensagem.
        synonyms: forma canônica de cada variante, como em ``parse_synonyms``.
        evidence: caminho exibido como evidência.
        group: grupo do relatório (config_med ou configuração do estudo).

    Returns:
        Um AVISO por ciclo. Lista vazia quando não há ciclo.
    """
    return [
        Check(
            group, Level.WARN,
            f"{name}: os sinônimos formam ciclo "
            f"({CYCLE_ARROW.join((*cycle, cycle[0]))}). O pipeline não unifica "
            "as formas do ciclo. Escolha uma forma canônica e aponte as outras "
            "para ela.",
            evidence, ("preparacao",),
        )
        for cycle in find_synonym_cycles(synonyms)
    ]


def check_corpus(facts: CorpusFacts | None) -> list[Check]:
    """Confere a pasta do corpus pela contagem de arquivos.

    Args:
        facts: contagem coletada, ou None sem --corpus.

    Returns:
        Lista vazia sem corpus. FALHA se a pasta não existe ou não tem arquivo
        aceito, ou se há .xls. AVISO para arquivos ignorados, do sistema ou em
        subpastas.
    """
    if facts is None:
        return []
    evidence = str(facts.path)
    if not facts.exists:
        return [Check(
            GROUP_CORPUS, Level.FAIL,
            "A pasta do corpus não existe. Confira o caminho dado em --corpus.",
            evidence, ALL_STEPS,
        )]
    if not facts.is_dir:
        return [Check(
            GROUP_CORPUS, Level.FAIL,
            "O caminho do corpus não é uma pasta. Informe a pasta em que os "
            "arquivos estão.",
            evidence, ALL_STEPS,
        )]
    checks: list[Check] = []
    total = sum(facts.suffix_counts.values())
    if total == 0:
        checks.append(Check(
            GROUP_CORPUS, Level.FAIL,
            "Nenhum arquivo em formato aceito. O import_directory para com "
            f"CorpusImportError. Formatos aceitos: {', '.join(ACCEPTED_SUFFIXES)}.",
            evidence, ALL_STEPS,
        ))
    else:
        counts = ", ".join(
            f"{suffix}: {n}" for suffix, n in sorted(facts.suffix_counts.items())
        )
        metadata = "sim" if facts.has_metadata else "não"
        checks.append(Check(
            GROUP_CORPUS, Level.OK,
            f"{total} arquivo(s) em formato aceito ({counts}). metadata: {metadata}.",
            evidence,
        ))
    if facts.other_metadata:
        checks.append(Check(
            GROUP_CORPUS, Level.WARN,
            f"{facts.other_metadata} arquivo(s) com nome metadata* que a "
            f"preparação não lê. As variáveis só saem do {METADATA_FILE}. Salve a "
            "planilha como CSV, com esse nome.",
            evidence, ("preparacao",),
        ))
    if facts.old_excel:
        checks.append(Check(
            GROUP_CORPUS, Level.FAIL,
            f"{facts.old_excel} arquivo(s) .xls, o formato antigo do Excel. A "
            "preparação para com erro. Salve como .xlsx e tire o .xls da pasta.",
            evidence, ("preparacao",),
        ))
    if facts.unsupported:
        checks.append(Check(
            GROUP_CORPUS, Level.WARN,
            f"{facts.unsupported} arquivo(s) em formato não aceito serão ignorados.",
            evidence, ("preparacao",),
        ))
    if facts.system_accepted:
        checks.append(Check(
            GROUP_CORPUS, Level.WARN,
            f"{facts.system_accepted} arquivo(s) do sistema com formato aceito "
            "serão ignorados, por exemplo os ._nome.txt que o macOS cria em "
            "pendrive e o ~$nome.docx do Word aberto.",
            evidence, ("preparacao",),
        ))
    if facts.subdirs:
        checks.append(Check(
            GROUP_CORPUS, Level.WARN,
            f"{facts.subdirs} subpasta(s) não serão lidas. O import_directory lê "
            "só o primeiro nível.",
            f"{evidence} (corpus.py, import_directory)", ("preparacao",),
        ))
    return checks


def comparar_saida_com_corpus(corpus: str | Path, out: str | Path) -> str | None:
    """Diz se a pasta de saída é a do corpus ou fica dentro dela.

    Compara as pastas no disco, e não o texto do caminho: atalho e, no Mac, a
    diferença de maiúscula apontam para a mesma pasta.

    Args:
        corpus: pasta do corpus.
        out: pasta de saída, que pode não existir.

    Returns:
        ``SAIDA_E_O_CORPUS``, ``SAIDA_NO_CORPUS`` ou None.
    """
    pasta = Path(corpus).expanduser().resolve()
    saida = Path(out).expanduser().resolve()
    if not pasta.is_dir():
        return None
    for candidata in (saida, *saida.parents):
        if candidata.exists() and candidata.samefile(pasta):
            return SAIDA_E_O_CORPUS if candidata == saida else SAIDA_NO_CORPUS
    return None


def check_output(facts: OutputFacts | None) -> list[Check]:
    """Confere a pasta de saída: sobrescrita e cobertura do .gitignore.

    Args:
        facts: dados coletados, ou None sem --out.

    Returns:
        Lista vazia sem saída. FALHA se o caminho é arquivo, se é a pasta do
        corpus ou se a pasta fica no repositório sem cobertura do .gitignore,
        porque os resultados trazem trechos do corpus. AVISO se a pasta já tem
        conteúdo ou fica dentro da do corpus.
    """
    if facts is None:
        return []
    evidence = str(facts.path)
    checks: list[Check] = []
    if facts.exists and not facts.is_dir:
        checks.append(Check(
            GROUP_OUTPUT, Level.FAIL,
            "A saída existe e não é uma pasta. Escolha outra pasta em --out.",
            evidence, ALL_STEPS,
        ))
    elif facts.exists and facts.n_entries:
        checks.append(Check(
            GROUP_OUTPUT, Level.WARN,
            f"A pasta já tem {facts.n_entries} item(ns). As etapas sobrescrevem "
            "os arquivos de mesmo nome.",
            evidence,
        ))
    elif facts.exists:
        checks.append(Check(GROUP_OUTPUT, Level.OK, "Pasta de saída vazia.", evidence))
    else:
        checks.append(Check(
            GROUP_OUTPUT, Level.OK, "Pasta de saída será criada.", evidence,
        ))
    if facts.corpus_relation == SAIDA_E_O_CORPUS:
        checks.append(Check(
            GROUP_OUTPUT, Level.FAIL, MSG_SAIDA_E_O_CORPUS, evidence, ALL_STEPS,
        ))
    elif facts.corpus_relation == SAIDA_NO_CORPUS:
        checks.append(Check(
            GROUP_OUTPUT, Level.WARN,
            "A saída fica dentro da pasta do corpus. A preparação não lê "
            "subpastas, mas os resultados ficam misturados com os documentos. "
            "Prefira uma pasta à parte.",
            evidence,
        ))
    if not facts.inside_repo:
        checks.append(Check(
            GROUP_OUTPUT, Level.OK,
            "Fora do repositório. O .gitignore do projeto não se aplica.", evidence,
        ))
    elif facts.git_ignored is True:
        checks.append(Check(
            GROUP_OUTPUT, Level.OK, "Coberta pelo .gitignore.", facts.git_detail,
        ))
    elif facts.git_ignored is False:
        checks.append(Check(
            GROUP_OUTPUT, Level.FAIL,
            "Dentro do repositório e fora do .gitignore. Os resultados trazem "
            "texto do corpus (chd/typical_segments.csv e, quando pedidos, "
            "kwic/kwic_*.csv, extras/corpus_colorido.html, "
            "extras/resumo_classes.csv, extras/mapa_topicos_frases.csv e "
            "extras/wordtree_*) ou dado derivado dele (embeddings/vetores.npy, "
            "dos tópicos por embeddings, e explorador/explorador.html, com as "
            "formas do corpus) e o git passaria a vê-los. Escolha uma pasta "
            "fora do repositório.",
            facts.git_detail,
        ))
    else:
        checks.append(Check(
            GROUP_OUTPUT, Level.NOT_VERIFIED,
            "Não deu para conferir o .gitignore.", facts.git_detail,
        ))
    return checks


def summarize_steps(checks: Iterable[Check]) -> dict[str, list[Level]]:
    """Agrupa os níveis diferentes de OK por etapa do run_all.py.

    Args:
        checks: verificações do diagnóstico.

    Returns:
        Para cada etapa, na ordem do run_all.py, os níveis encontrados, do
        mais grave ao menos grave. Lista vazia significa etapa sem problema.
    """
    summary: dict[str, list[Level]] = {step: [] for step in ALL_STEPS}
    for check in checks:
        if check.level is Level.OK:
            continue
        for step in check.steps:
            levels = summary.setdefault(step, [])
            if check.level not in levels:
                levels.append(check.level)
    return {step: _sort_levels(levels) for step, levels in summary.items()}


def exit_code(checks: Iterable[Check]) -> int:
    """Define o código de saída do diagnóstico.

    Args:
        checks: verificações do diagnóstico.

    Returns:
        1 se houver alguma FALHA, 0 caso contrário.
    """
    return EXIT_FAIL if any(c.level is Level.FAIL for c in checks) else EXIT_OK


def blocking_checks(checks: Iterable[Check]) -> list[Check]:
    """Separa as FALHAs que impedem o run_all.py de começar o estudo.

    As FALHAs do grupo R (Rscript ausente, syuzhet ausente) não entram: sem
    o R, o run_all.py segue só em Python e as etapas que dependem do R
    terminam com a própria mensagem, como sem a checagem.

    Args:
        checks: verificações do diagnóstico.

    Returns:
        As FALHAs fora do grupo R, na ordem recebida.
    """
    return [c for c in checks if c.level is Level.FAIL and c.group != GROUP_R]


def record_summary(checks: list[Check]) -> dict[str, object]:
    """Resume o diagnóstico para o registro gravado na pasta do estudo.

    Args:
        checks: verificações do diagnóstico.

    Returns:
        ``totais`` com a contagem por nível, do mais grave ao OK, e ``itens``
        com cada verificação diferente de OK (nível, grupo, mensagem,
        evidência e etapas).
    """
    return {
        "totais": {
            level.value: sum(1 for c in checks if c.level is level)
            for level in LEVEL_ORDER
        },
        "itens": [
            {
                "nivel": c.level.value, "grupo": c.group, "mensagem": c.message,
                "evidencia": c.evidence, "etapas": list(c.steps),
            }
            for c in checks if c.level is not Level.OK
        ],
    }


def format_report(checks: list[Check]) -> str:
    """Monta o relatório em texto, por grupo, com o resumo por etapa no fim.

    Args:
        checks: verificações na ordem em que foram produzidas.

    Returns:
        O relatório pronto para imprimir.
    """
    lines = [REPORT_TITLE]
    pad = " " * LABEL_WIDTH
    for group, group_checks in _group_checks(checks).items():
        lines += ["", group]
        for check in group_checks:
            label = f"[{check.level.value}]"
            lines.append(f"  {label:<{LABEL_WIDTH}} {check.message}")
            if check.evidence:
                lines.append(f"  {pad} evidência: {check.evidence}")
            if check.steps and check.level is not Level.OK:
                lines.append(f"  {pad} etapas: {_format_steps(check.steps)}")
    lines += ["", SUMMARY_TITLE]
    for step, levels in summarize_steps(checks).items():
        lines.append(f"  {step:<{STEP_WIDTH}} {_format_levels(levels)}")
    outside = _sort_levels(list({
        c.level for c in checks if not c.steps and c.level is not Level.OK
    }))
    if outside:
        lines.append(f"  {NO_STEP_LABEL:<{STEP_WIDTH}} {_format_levels(outside)}")
    lines += ["", _format_totals(checks)]
    return "\n".join(lines)


# ------------------------------------------------------------------ orquestração


def run_checks(
    corpus: str | None = None,
    out: str | None = None,
    dictionaries: str | None = None,
    rscripts: str | None = None,
    environ: Mapping[str, str] | None = None,
    stopwords: str | None = None,
    synonyms: str | None = None,
    expressions: str | None = None,
) -> list[Check]:
    """Coleta os fatos do ambiente e roda todas as verificações.

    Args:
        corpus: pasta do corpus, opcional.
        out: pasta de saída, opcional.
        dictionaries: pasta dos dicionários, opcional (vale sobre
            LABIIALEX_DICT).
        rscripts: pasta dos Rscripts, opcional (vale sobre LABIIALEX_RSCRIPTS).
        environ: variáveis de ambiente. Padrão: ``os.environ``.
        stopwords: arquivo de stopwords do estudo, opcional.
        synonyms: arquivo de sinônimos do estudo, opcional.
        expressions: arquivo de expressões do estudo, opcional.

    Returns:
        As verificações, na ordem dos grupos do relatório.
    """
    env = os.environ if environ is None else environ
    checks = check_python(
        sys.version_info[:3], sys.executable, sys.prefix != sys.base_prefix,
    )

    requirements, requirements_check = _read_requirements()
    if requirements_check is not None:
        checks.append(requirements_check)
    reader_names = list(READER_PACKAGES.values())
    installed = _installed_versions([
        *(name for name, _ in requirements), *IGRAPH_DISTS,
        *reader_names,
    ])
    corpus_facts = _collect_corpus(Path(corpus).expanduser()) if corpus else None
    suffix_counts = (
        corpus_facts.suffix_counts if corpus_facts and corpus_facts.is_dir else None
    )
    checks += check_requirements(requirements, installed, suffix_counts)
    checks += check_extras(installed)
    checks += check_readers(suffix_counts, installed)

    checks += check_r(_collect_r())

    dict_dir = resolve_dir(
        dictionaries, env.get(ENV_DICT), FALLBACK_DICT_DIR, FLAG_DICT, ENV_DICT,
    )
    rscripts_dir = resolve_dir(
        rscripts, env.get(ENV_RSCRIPTS), FALLBACK_RSCRIPTS_DIR, FLAG_RSCRIPTS,
        ENV_RSCRIPTS,
    )
    checks += check_resources(
        dict_dir, _hash_files(dict_dir.path, DICT_RESOURCES),
        rscripts_dir, _hash_files(rscripts_dir.path, RSCRIPT_RESOURCES),
    )

    checks += check_config(_read_config(CONFIG_DIR))
    study_files = {
        option: Path(value).expanduser()
        for option, value in (
            ("stopwords", stopwords), ("synonyms", synonyms),
            ("expressions", expressions),
        )
        if value
    }
    checks += check_study_config(study_files)
    checks += check_corpus(corpus_facts)
    checks += check_output(_collect_output(Path(out), corpus) if out else None)
    return checks


# -------------------------------------------------------------------- coleta


def _read_requirements() -> tuple[list[tuple[str, str | None]], Check | None]:
    if not REQUIREMENTS_FILE.is_file():
        return [], Check(
            GROUP_PACKAGES, Level.NOT_VERIFIED,
            "requirements.txt não encontrado. Pacotes obrigatórios não conferidos.",
            str(REQUIREMENTS_FILE), ALL_STEPS,
        )
    return parse_requirements(REQUIREMENTS_FILE.read_text(encoding="utf-8")), None


def _installed_versions(names: Iterable[str]) -> dict[str, str | None]:
    versions: dict[str, str | None] = {}
    for name in names:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command, capture_output=True, text=True, encoding="utf-8",
        timeout=SUBPROCESS_TIMEOUT_S, check=False,
    )


def _r_package_query(names: Iterable[str]) -> str:
    quoted = ", ".join(f'"{name}"' for name in names)
    return (
        f"for (p in c({quoted})) {{ "
        "v <- tryCatch(as.character(utils::packageVersion(p)), "
        "error = function(e) NA_character_); "
        'cat(p, "\\t", ifelse(is.na(v), "NA", v), "\\n", sep = "") }'
    )


def _collect_r() -> RFacts:
    # Sem --vanilla, como os scripts do pipeline: o .Renviron do usuário pode
    # apontar a biblioteca de pacotes, e o diagnóstico precisa ver a mesma.
    rscript = shutil.which("Rscript")
    if rscript is None:
        return RFacts(rscript=None, version_output=None, packages=None)
    names = [dep.name for dep in R_PACKAGES]
    try:
        version_proc = _run([rscript, "--version"])
        packages_proc = _run([rscript, "-e", _r_package_query(names)])
    except (OSError, subprocess.SubprocessError) as exc:
        return RFacts(rscript, None, None, error=str(exc))
    version_output = (version_proc.stdout or "") + (version_proc.stderr or "")
    if packages_proc.returncode != 0:
        return RFacts(
            rscript, version_output, None,
            error=f"código {packages_proc.returncode}: "
                  f"{_last_line(packages_proc.stderr)}",
        )
    return RFacts(
        rscript, version_output, parse_r_packages(packages_proc.stdout, names),
    )


def _short_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(HASH_CHUNK_BYTES), b""):
            digest.update(chunk)
    return digest.hexdigest()[:SHORT_HASH_LEN]


def _hash_files(
    directory: Path, deps: Iterable[Dependency]
) -> dict[str, str | None] | None:
    if not directory.is_dir():
        return None
    return {dep.name: _short_sha256(directory / dep.name) for dep in deps}


def _read_config(directory: Path) -> dict[str, bytes]:
    if not directory.is_dir():
        return {}
    return {
        entry.name: entry.read_bytes()
        for entry in sorted(directory.iterdir())
        if entry.is_file() and not entry.name.startswith(".")
    }


def _collect_corpus(path: Path) -> CorpusFacts:
    # Mesmo critério do import_directory: só o primeiro nível, arquivos
    # metadata* e do sistema fora, sufixo decide o leitor. O conteúdo não é lido.
    if not path.exists():
        return CorpusFacts(path, exists=False, is_dir=False)
    if not path.is_dir():
        return CorpusFacts(path, exists=True, is_dir=False)
    counts: dict[str, int] = {}
    unsupported = system_accepted = subdirs = 0
    old_excel = 0
    has_metadata = False
    other_metadata = 0
    for entry in path.iterdir():
        name = entry.name
        if entry.is_dir():
            subdirs += 0 if name.startswith(".") else 1
            continue
        if name.lower().startswith(METADATA_PREFIX):
            if name.lower() == METADATA_FILE:
                has_metadata = True
            else:
                other_metadata += 1
            continue
        suffix = entry.suffix.lower()
        system = name.startswith(SYSTEM_FILE_PREFIXES)
        if suffix in ACCEPTED_SUFFIXES and system:
            system_accepted += 1
        elif suffix in ACCEPTED_SUFFIXES:
            counts[suffix] = counts.get(suffix, 0) + 1
        elif suffix == OLD_EXCEL_SUFFIX and not system:
            old_excel += 1
        elif not system:
            unsupported += 1
    return CorpusFacts(
        path, True, True, counts, unsupported, system_accepted, subdirs, has_metadata,
        other_metadata, old_excel,
    )


def _git_check_ignore(repo: Path, path: Path) -> tuple[bool | None, str]:
    git = shutil.which("git")
    if git is None:
        return None, "git ausente do PATH"
    try:
        proc = _run([git, "-C", str(repo), "check-ignore", "-q", str(path)])
    except (OSError, subprocess.SubprocessError) as exc:
        return None, str(exc)
    detail = f"git check-ignore: código {proc.returncode}"
    if proc.returncode == 0:
        return True, detail
    if proc.returncode == 1:
        return False, detail
    return None, f"{detail}. {_last_line(proc.stderr)}"


def _collect_output(path: Path, corpus: str | Path | None = None) -> OutputFacts:
    resolved = path.expanduser().resolve()
    is_dir = resolved.is_dir()
    n_entries = sum(1 for _ in resolved.iterdir()) if is_dir else 0
    inside_repo = resolved.is_relative_to(REPO_ROOT)
    ignored, detail = (
        _git_check_ignore(REPO_ROOT, resolved) if inside_repo else (None, "")
    )
    return OutputFacts(
        resolved, resolved.exists(), is_dir, n_entries, inside_repo, ignored, detail,
        comparar_saida_com_corpus(corpus, resolved) if corpus else None,
    )


# -------------------------------------------------------------- formatação


def _check_dependency_files(
    resolved: ResolvedDir,
    hashes: Mapping[str, str | None] | None,
    deps: Iterable[Dependency],
) -> list[Check]:
    location = f"{resolved.path} (origem: {resolved.origin})"
    if hashes is None:
        location += ". A pasta não existe"
    checks: list[Check] = []
    for dep in deps:
        digest = (hashes or {}).get(dep.name)
        if digest is None:
            checks.append(Check(
                GROUP_RESOURCES, dep.level_if_missing,
                f"{dep.name} não encontrado. {dep.consequence}", location, dep.steps,
            ))
        else:
            checks.append(Check(
                GROUP_RESOURCES, Level.OK, dep.name, f"sha256 {digest} em {location}",
            ))
    return checks


def _group_checks(checks: Iterable[Check]) -> dict[str, list[Check]]:
    groups: dict[str, list[Check]] = {}
    for check in checks:
        groups.setdefault(check.group, []).append(check)
    return groups


def _sort_levels(levels: Iterable[Level]) -> list[Level]:
    return sorted(levels, key=LEVEL_ORDER.index)


def _format_levels(levels: list[Level]) -> str:
    return ", ".join(level.value for level in levels) if levels else Level.OK.value


def _format_steps(steps: tuple[str, ...]) -> str:
    return ALL_STEPS_LABEL if steps == ALL_STEPS else ", ".join(steps)


def _format_totals(checks: list[Check]) -> str:
    counts = ", ".join(
        f"{sum(1 for c in checks if c.level is level)} {level.value}"
        for level in LEVEL_ORDER
    )
    return f"Total: {counts}. Código de saída {exit_code(checks)}."


def _format_version(version: tuple[int, ...]) -> str:
    return ".".join(str(part) for part in version)


def _truncate(text: str) -> str:
    text = " ".join(text.split())
    if len(text) <= EVIDENCE_MAX_CHARS:
        return text
    return text[: EVIDENCE_MAX_CHARS - 3] + "..."


def _last_line(text: str | None) -> str:
    lines = [line for line in (text or "").splitlines() if line.strip()]
    return _truncate(lines[-1]) if lines else ""
