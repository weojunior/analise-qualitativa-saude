# Requisitos: RN-44, RNF-03, RN-45
"""Testes do caderno ``notebooks/analise_passo_a_passo.ipynb``.

Dois grupos. A estrutura é conferida sem Jupyter, lendo o JSON pela
biblioteca padrão: caderno sem saídas e com ``execution_count`` nulo, ids
de célula fixos, metadado mínimo, parâmetros no ``corpus_synth``, nenhum
travessão nem caminho absoluto, e as células obrigatórias cobrindo os
passos do ``run_all.py`` na ordem dele. Só a validação pelo ``nbformat``
pede o pacote, e é pulada sem ele.

A execução (marca ``notebook``) roda o caderno inteiro com o ``nbclient``
no ``corpus_synth`` e compara, arquivo a arquivo, o hash das saídas com as
de um ``run_all.py`` nas mesmas opções, com o caminho da pasta de saída, as
datas e o commit normalizados. Pula sem o ``nbclient``, o ``nbformat`` ou o
``ipykernel``, e falha com ``AQS_EXIGIR_NOTEBOOK=1``, que o job do caderno
no CI define. O dicionário é o de ``LABIIALEX_DICT`` quando definido, e o
mini dicionário sintético de ``tests/fixtures/lema`` quando não.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import run_all
from labiialex_pipeline import manifesto
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.interpretacao import AVISO_DA_INTERPRETACAO
from labiialex_pipeline.interpretacao_relatorio import TITULO_DO_BLOCO

REPO_ROOT = Path(__file__).resolve().parents[1]
CADERNO = REPO_ROOT / "notebooks" / "analise_passo_a_passo.ipynb"
FIXTURE_LEMA = REPO_ROOT / "tests" / "fixtures" / "lema"
GITIGNORE = REPO_ROOT / ".gitignore"
REQUISITOS_NOTEBOOK = REPO_ROOT / "requirements_notebook.txt"
LOCK_NOTEBOOK = REPO_ROOT / "requirements_notebook.lock.txt"
WORKFLOW_TESTES = REPO_ROOT / ".github" / "workflows" / "testes.yml"

#: Variável que transforma o pulo por falta do Jupyter em falha.
EXIGIR_NOTEBOOK_ENV = "AQS_EXIGIR_NOTEBOOK"
PACOTES_JUPYTER = ("nbclient", "nbformat", "ipykernel")
TRAVESSAO = "—"

#: Ids das células, na ordem do caderno.
IDS_DAS_CELULAS = [
    "texto-introducao",
    "texto-parametros", "parametros",
    "texto-checagem", "etapa-00-checagem",
    "texto-preparacao", "etapa-01-preparacao",
    "texto-chd", "etapa-02-chd",
    "texto-afc", "etapa-03-afc",
    "texto-similitude", "etapa-04-similitude",
    "texto-lda", "etapa-05-lda",
    "texto-labbe", "etapa-06-labbe",
    "texto-emocoes", "etapa-07-emocoes",
    "texto-extras", "etapa-08-extras",
    "texto-kwic", "etapa-09-kwic",
    "texto-relatorio", "etapa-10-relatorio",
    "texto-manifesto", "etapa-11-manifesto",
    "texto-opcionais",
    "texto-sentimento", "opcional-sentimento",
    "texto-saturacao", "opcional-saturacao",
    "texto-janela", "opcional-janela",
    "texto-explorador", "opcional-explorador",
    "texto-embeddings", "opcional-embeddings",
    "texto-outros-extras", "opcional-outros-extras",
]
#: Células que rodam passos do run_all, na ordem dele.
CELULAS_DE_PASSO = [
    "etapa-01-preparacao", "etapa-02-chd", "etapa-03-afc",
    "etapa-04-similitude", "etapa-05-lda", "etapa-06-labbe",
    "etapa-07-emocoes", "etapa-08-extras", "etapa-09-kwic",
    "etapa-10-relatorio",
]
#: Etapa que cada célula interpreta logo depois de rodar.
INTERPRETACAO_DA_CELULA = {
    "etapa-01-preparacao": "prepare", "etapa-02-chd": "chd",
    "etapa-03-afc": "afc_spec", "etapa-04-similitude": "simi",
    "etapa-05-lda": "lda", "etapa-06-labbe": "labbe",
    "etapa-07-emocoes": "emotions", "etapa-08-extras": "extras",
    "etapa-09-kwic": "kwic", "opcional-sentimento": "sentiment",
    "opcional-saturacao": "saturation", "opcional-janela": "janela",
    "opcional-embeddings": "embeddings", "opcional-outros-extras": "extras",
}
#: Opções do caderno com os parâmetros padrão (as do portão do synth).
OPCOES_PADRAO = ["--n-classes", "4", "--k", "4", "--top", "80",
                 "--kwic", "comida,enjoo"]

RE_EXECUTAR = re.compile(r"\bexecutar\(([^)]*)\)")
RE_EXECUTAR_PREFIXO = re.compile(r"\bexecutar_prefixo\(([^)]*)\)")
RE_INTERPRETACAO = re.compile(r'^\s*mostrar_interpretacao\("(\w+)"\)$', re.MULTILINE)
RE_RAISE = re.compile(r"\braise (\w+)\(")
RE_OPCIONAL_DESLIGADA = re.compile(r"^RODAR_[A-Z_]+ = False$", re.MULTILINE)
RE_CAMINHO_ABSOLUTO = re.compile(
    r"(/Users/|/home/|/private/|/tmp/|/var/folders/|[A-Za-z]:\\\\)"
)
#: Partes das saídas que mudam entre rodadas iguais (como no portão).
SUFIXOS_DE_TEXTO = {".json", ".log", ".html", ".csv", ".txt", ".md", ".gexf",
                    ".tsv"}
NORMALIZACOES = [
    (re.compile(rb'"(data|preparacao_desde)": "[^"]*"'), rb'"\1": "<DATA>"'),
    (re.compile(rb'"commit": "[^"]*"'), b'"commit": "<COMMIT>"'),
    (re.compile(rb'"commit_sujo": (true|false)'), b'"commit_sujo": <SUJO>'),
    (re.compile(rb"em \d{2}/\d{2}/\d{4} \d{2}:\d{2}"), b"em <DATA>"),
]


# ------------------------------------------------------------- utilitários


def _caderno() -> dict[str, Any]:
    return json.loads(CADERNO.read_text(encoding="utf-8"))


def _celulas() -> dict[str, dict[str, Any]]:
    return {celula["id"]: celula for celula in _caderno()["cells"]}


def _fonte(celula: dict[str, Any]) -> str:
    fonte = celula["source"]
    return fonte if isinstance(fonte, str) else "".join(fonte)


def _resolver(token: str) -> str:
    """Lê o argumento de ``executar``: texto entre aspas ou ``run_all.NOME``."""
    token = token.strip()
    if token.startswith("run_all."):
        return getattr(run_all, token.removeprefix("run_all."))
    return token.strip("\"'")


def _passos_da_celula(fonte: str, nomes: list[str]) -> list[str]:
    """Nomes dos passos que a célula roda, na ordem de ``nomes``."""
    rodados = [_resolver(t) for t in RE_EXECUTAR.findall(fonte)]
    for prefixo in (_resolver(t) for t in RE_EXECUTAR_PREFIXO.findall(fonte)):
        rodados += [nome for nome in nomes if nome.startswith(prefixo)]
    return rodados


def _args_padrao() -> argparse.Namespace:
    return run_all.criar_parser().parse_args(
        ["--corpus", "corpus_synth", "--out", "saida", *OPCOES_PADRAO],
    )


# --------------------------------------------------------------- estrutura


def test_notebook_is_nbformat_4_5_json() -> None:
    # Act
    caderno = _caderno()

    # Assert
    assert (caderno["nbformat"], caderno["nbformat_minor"]) == (4, 5)


def test_notebook_validates_with_nbformat() -> None:
    # Arrange
    nbformat = pytest.importorskip("nbformat")

    # Act
    caderno = nbformat.read(CADERNO, as_version=4)

    # Assert
    nbformat.validate(caderno)


def test_notebook_code_cells_have_no_outputs_and_null_execution_count() -> None:
    """RN-44 O caderno versionado não tem saídas."""
    # Act
    codigo = [c for c in _caderno()["cells"] if c["cell_type"] == "code"]

    # Assert
    assert codigo
    for celula in codigo:
        assert celula["outputs"] == [], celula["id"]
        assert celula["execution_count"] is None, celula["id"]


def test_notebook_cells_have_no_metadata_or_attachments() -> None:
    # Act
    celulas = _caderno()["cells"]

    # Assert
    for celula in celulas:
        assert celula["metadata"] == {}, celula["id"]
        assert "attachments" not in celula, celula["id"]


def test_notebook_cell_ids_are_the_fixed_ones_in_order() -> None:
    # Act
    ids = [celula["id"] for celula in _caderno()["cells"]]

    # Assert
    assert ids == IDS_DAS_CELULAS


def test_notebook_metadata_has_only_kernelspec_and_language_info() -> None:
    # Act
    metadado = _caderno()["metadata"]

    # Assert
    assert set(metadado) == {"kernelspec", "language_info"}
    assert metadado["kernelspec"]["name"] == "python3"
    assert metadado["language_info"] == {"name": "python"}


def test_notebook_has_no_em_dash() -> None:
    # Act
    texto = CADERNO.read_text(encoding="utf-8")

    # Assert
    assert TRAVESSAO not in texto
    assert "\\u2014" not in texto


def test_notebook_has_no_absolute_path() -> None:
    # Act
    texto = CADERNO.read_text(encoding="utf-8")

    # Assert
    assert RE_CAMINHO_ABSOLUTO.search(texto) is None


def test_notebook_parameters_default_to_corpus_synth() -> None:
    # Act
    fonte = _fonte(_celulas()["parametros"])

    # Assert
    assert '"AQS_NB_CORPUS", str(REPO / "corpus_synth")' in fonte
    assert '"output" / "notebook_exemplo"' in fonte
    assert '"AQS_NB_KWIC", "comida,enjoo"' in fonte
    assert "run_all.criar_parser().parse_args(" in fonte
    assert "run_all.passos_do_estudo(args, args.out)" in fonte


def test_notebook_first_cell_warns_to_copy_before_real_corpus() -> None:
    # Act
    fonte = _fonte(_celulas()["texto-introducao"])

    # Assert
    assert "corpus real" in fonte
    assert "fora do repositório" in fonte
    assert "ROTEIRO.md" in fonte


def test_notebook_mandatory_cells_cover_the_run_all_steps_in_order() -> None:
    """RN-44 As células obrigatórias rodam os passos do run_all, na ordem."""
    # Arrange
    nomes = [nome for nome, _, _ in run_all.passos_do_estudo(_args_padrao(), "saida")]
    celulas = _celulas()

    # Act
    rodados = [
        nome
        for id_celula in CELULAS_DE_PASSO
        for nome in _passos_da_celula(_fonte(celulas[id_celula]), nomes)
    ]

    # Assert
    assert rodados == nomes


def test_notebook_steps_run_only_in_step_cells() -> None:
    # Arrange
    nomes = [nome for nome, _, _ in run_all.passos_do_estudo(_args_padrao(), "saida")]

    # Act
    fora = {
        celula["id"]
        for celula in _caderno()["cells"]
        if celula["cell_type"] == "code" and celula["id"] not in CELULAS_DE_PASSO
        and set(_passos_da_celula(_fonte(celula), nomes)) & set(nomes)
    }

    # Assert
    assert fora == set()


def test_notebook_optional_cells_are_off_by_default() -> None:
    # Act
    opcionais = {
        id_celula: _fonte(celula) for id_celula, celula in _celulas().items()
        if id_celula.startswith("opcional-")
    }

    # Assert
    assert len(opcionais) == 6
    for id_celula, fonte in opcionais.items():
        assert len(RE_OPCIONAL_DESLIGADA.findall(fonte)) == 1, id_celula


def test_notebook_interprets_each_step_in_the_last_line_of_its_cell() -> None:
    # Act
    achadas = {
        celula["id"]: (RE_INTERPRETACAO.findall(_fonte(celula)),
                       _fonte(celula).splitlines()[-1])
        for celula in _caderno()["cells"] if celula["cell_type"] == "code"
        and RE_INTERPRETACAO.search(_fonte(celula))
    }

    # Assert
    assert {i: etapas for i, (etapas, _) in achadas.items()} == {
        i: [etapa] for i, etapa in INTERPRETACAO_DA_CELULA.items()}
    assert all(RE_INTERPRETACAO.search(ultima) for _, ultima in achadas.values())
    assert set(INTERPRETACAO_DA_CELULA.values()) <= set(manifesto.PASTA_DA_ETAPA)


def test_notebook_first_cell_says_the_reading_is_automatic() -> None:
    assert AVISO_DA_INTERPRETACAO.split(", ", 1)[1] in _fonte(
        _celulas()["texto-introducao"])


def test_notebook_raises_only_pipeline_error_after_finding_the_repository() -> None:
    """Erro do usuário no caderno é PipelineError (revisão 1, m3)."""
    # Act
    levantadas = {
        (celula["id"], nome)
        for celula in _caderno()["cells"] if celula["cell_type"] == "code"
        for nome in RE_RAISE.findall(_fonte(celula))
    }

    # Assert: só a busca do repositório, antes do import do pacote, foge
    assert ("parametros", "FileNotFoundError") in levantadas
    outras = levantadas - {("parametros", "FileNotFoundError")}
    assert outras
    assert {nome for _, nome in outras} == {"PipelineError"}


def _rodar_manifesto(tmp_path: Path, gravado: bool) -> None:
    """Roda a célula do manifesto com um run_all falso que grava ou não."""
    falso = SimpleNamespace(gravar_manifesto_da_rodada=lambda *args: gravado)
    escopo: dict[str, Any] = {
        "run_all": falso, "args": argparse.Namespace(out=str(tmp_path)),
        "Path": Path, "resultados": {"chd": True, "lda": False}, "registro": {},
        "LOGS": tmp_path, "PipelineError": PipelineError,
    }
    fonte = _fonte(_celulas()["etapa-11-manifesto"])
    exec(compile(fonte, "etapa-11-manifesto", "exec"), escopo)


def test_manifest_cell_raises_when_the_round_manifest_is_not_written(
    tmp_path: Path,
) -> None:
    """A célula do manifesto não engole a falha da gravação (revisão 1, m4)."""
    # Act / Assert
    with pytest.raises(PipelineError, match="manifesto"):
        _rodar_manifesto(tmp_path, gravado=False)


def test_manifest_cell_reports_failed_steps_without_raising(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    # Act
    _rodar_manifesto(tmp_path, gravado=True)

    # Assert
    saida = capsys.readouterr().out
    assert "Concluído: 1/2 etapas com sucesso." in saida
    assert "lda" in saida



def test_gitignore_ignores_notebooks_but_the_official_one() -> None:
    # Act
    linhas = GITIGNORE.read_text(encoding="utf-8").splitlines()

    # Assert
    assert "*.ipynb" in linhas
    assert "!notebooks/analise_passo_a_passo.ipynb" in linhas
    assert ".ipynb_checkpoints/" in linhas
    assert linhas.index("*.ipynb") < linhas.index(
        "!notebooks/analise_passo_a_passo.ipynb"
    )


@pytest.mark.parametrize(
    ("caminho", "ignorado"),
    [
        ("notebooks/analise_passo_a_passo.ipynb", False),
        ("notebooks/copia.ipynb", True),
        ("copia.ipynb", True),
        ("notebooks/sub/copia.ipynb", True),
        ("output/estudo/caderno.ipynb", True),
        ("notebooks/.ipynb_checkpoints/x-checkpoint.ipynb", True),
    ],
)
def test_gitignore_covers_copies_anywhere_in_the_clone(
    caminho: str, ignorado: bool,
) -> None:
    """Cópia do caderno em qualquer pasta do clone fica fora do Git (m2)."""
    # Arrange
    if not (REPO_ROOT / ".git").exists():
        pytest.skip("fora de um clone do Git")

    # Act
    resultado = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", caminho],
        cwd=REPO_ROOT, capture_output=True, check=False,
    )

    # Assert
    assert (resultado.returncode == 0) is ignorado


def test_requirements_notebook_pins_the_three_direct_packages() -> None:
    # Act
    linhas = [
        linha.strip()
        for linha in REQUISITOS_NOTEBOOK.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]

    # Assert
    assert linhas == ["nbclient==0.11.0", "nbformat==5.11.1", "ipykernel==7.4.0"]


def test_lock_notebook_pins_every_package_with_hash() -> None:
    # Act
    requisitos = [
        linha for linha in LOCK_NOTEBOOK.read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]

    # Assert
    assert len(requisitos) == 34
    assert all("==" in linha and "--hash=sha256:" in linha for linha in requisitos)
    for direto in ("nbclient==0.11.0 ", "nbformat==5.11.1 ", "ipykernel==7.4.0 "):
        assert any(linha.startswith(direto) for linha in requisitos), direto


def test_workflow_runs_the_notebook_job_from_the_lock() -> None:
    # Act
    texto = WORKFLOW_TESTES.read_text(encoding="utf-8")

    # Assert
    assert (
        "--require-hashes --only-binary :all: --no-deps "
        "-r requirements_notebook.lock.txt"
    ) in texto
    assert f"{EXIGIR_NOTEBOOK_ENV}: \"1\"" in texto
    assert "python -m pytest -ra tests/test_notebook.py" in texto


# ------------------------------------------- trava do corpus real (revisão 1)


def _rodar_parametros(
    monkeypatch: pytest.MonkeyPatch, pasta: Path, **ambiente: str,
) -> dict[str, Any]:
    """Roda a célula ``parametros`` sem Jupyter, com a pasta e o ambiente dados."""
    for nome in ("AQS_NB_REPO", "AQS_NB_CORPUS", "AQS_NB_OUT", "AQS_NB_OPCOES",
                 "AQS_NB_PSEUDONIMIZAR", "AQS_NB_CHAVE"):
        monkeypatch.delenv(nome, raising=False)
    for nome, valor in ambiente.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.chdir(pasta)
    escopo: dict[str, Any] = {"__name__": "caderno"}
    exec(compile(_fonte(_celulas()["parametros"]), "parametros", "exec"), escopo)
    return escopo


def test_parameters_cell_blocks_other_corpus_inside_the_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-44 Corpus que não é o synth, com o caderno no clone, para."""
    # Arrange
    corpus = tmp_path / "corpus_real"
    corpus.mkdir()

    # Act / Assert
    with pytest.raises(PipelineError, match="fora do repositório"):
        _rodar_parametros(
            monkeypatch, REPO_ROOT / "notebooks", AQS_NB_CORPUS=str(corpus),
        )


def test_parameters_cell_accepts_corpus_synth_inside_the_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    escopo = _rodar_parametros(monkeypatch, REPO_ROOT / "notebooks")

    # Assert
    assert Path(escopo["args"].corpus) == REPO_ROOT / "corpus_synth"
    assert escopo["REPO"] == REPO_ROOT


def test_parameters_cell_accepts_other_corpus_outside_the_repository(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    # Arrange
    corpus = tmp_path / "corpus_real"
    corpus.mkdir()

    # Act
    escopo = _rodar_parametros(
        monkeypatch, tmp_path, AQS_NB_REPO=str(REPO_ROOT),
        AQS_NB_CORPUS=str(corpus),
    )

    # Assert
    assert escopo["args"].corpus == str(corpus)



def test_parameters_cell_runs_repeated_kwic_terms_like_run_all(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Termo de KWIC repetido roda duas vezes, como no run_all (revisão 1, m5)."""
    # Arrange
    chamadas: list[str] = []

    def passo(nome: str, script: str, argv: list[str], logs: Path) -> bool:
        chamadas.append(nome)
        return True

    escopo = _rodar_parametros(
        monkeypatch, REPO_ROOT / "notebooks", AQS_NB_KWIC="comida,comida",
    )
    monkeypatch.setattr(run_all, "run_step", passo)
    escopo["LOGS"] = tmp_path

    # Act
    escopo["executar_prefixo"](run_all.PREFIXO_KWIC)
    escopo["executar"]("chd")

    # Assert
    assert chamadas == ["kwic_comida", "kwic_comida", "chd"]


def test_parameters_cell_leaves_pseudonymization_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-45 O caderno, como o run_all, não troca nomes sem a opção."""
    # Act
    escopo = _rodar_parametros(monkeypatch, REPO_ROOT / "notebooks")

    # Assert
    assert escopo["args"].pseudonimizar is False
    assert escopo["args"].chave is None


def test_parameters_cell_passes_pseudonymization_to_the_preparation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-45 AQS_NB_PSEUDONIMIZAR=1 e AQS_NB_CHAVE chegam à preparação."""
    # Arrange
    chave = tmp_path / "guarda" / "chave.csv"

    # Act
    escopo = _rodar_parametros(
        monkeypatch, REPO_ROOT / "notebooks", AQS_NB_PSEUDONIMIZAR="1",
        AQS_NB_CHAVE=str(chave), AQS_NB_OUT=str(tmp_path / "saida"),
    )

    # Assert
    prep = escopo["PASSOS"][0][2]
    assert prep[-3:] == ["--pseudonimizar", "--chave", str(chave)]


def test_parameters_cell_refuses_the_key_before_any_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """RN-45 Sem --chave, a célula de parâmetros para antes de gravar."""
    # Act / Assert
    with pytest.raises(PipelineError, match="--chave"):
        _rodar_parametros(
            monkeypatch, REPO_ROOT / "notebooks", AQS_NB_PSEUDONIMIZAR="1",
            AQS_NB_OUT=str(tmp_path / "saida"),
        )
    assert not (tmp_path / "saida").exists()


# ---------------------------------------------------------------- execução


def _hashes(pasta: Path, pai: Path) -> dict[str, str]:
    """Hash de cada arquivo da saída, com o pai, as datas e o commit trocados."""
    trocas = [(str(pai).encode(), b"<PAI>"), (str(REPO_ROOT).encode(), b"<REPO>")]
    hashes = {}
    for arquivo in sorted(p for p in pasta.rglob("*") if p.is_file()):
        dados = arquivo.read_bytes()
        if arquivo.suffix in SUFIXOS_DE_TEXTO:
            for antes, depois in trocas:
                dados = dados.replace(antes, depois)
            for regex, troca in NORMALIZACOES:
                dados = regex.sub(troca, dados)
        relativo = arquivo.relative_to(pasta).as_posix()
        hashes[relativo] = hashlib.sha256(dados).hexdigest()
    return hashes


def _falhas_permitidas() -> set[str]:
    """Etapas que podem falhar no ambiente: as emoções, sem o Rscript no PATH."""
    return set() if shutil.which("Rscript") else {"emocoes"}


def _escrito_pela_celula(caderno: Any, id_celula: str) -> str:
    """Texto que a célula escreveu no console ao rodar."""
    celula = next(c for c in caderno["cells"] if c["id"] == id_celula)
    return "".join(saida.get("text", "") for saida in celula["outputs"])


def _etapas_da_rodada(saida: Path) -> list[tuple[str, bool]]:
    """Nome e resultado de cada etapa do manifesto.json da rodada."""
    dados = json.loads((saida / "manifesto.json").read_text(encoding="utf-8"))
    return [(etapa["etapa"], etapa["ok"]) for etapa in dados["etapas"]]


@pytest.fixture
def jupyter() -> None:
    """Pula sem os pacotes do caderno, ou falha com ``AQS_EXIGIR_NOTEBOOK=1``."""
    faltam = [p for p in PACOTES_JUPYTER if importlib.util.find_spec(p) is None]
    if faltam:
        motivo = "sem " + ", ".join(faltam) + " (instale requirements_notebook.txt)"
        if os.environ.get(EXIGIR_NOTEBOOK_ENV) == "1":
            pytest.fail(motivo)
        pytest.skip(motivo)


@pytest.mark.notebook
def test_notebook_execution_matches_run_all_byte_for_byte(
    jupyter: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-44 O caderno inteiro grava as mesmas saídas que o run_all.py."""
    import nbformat
    from nbclient import NotebookClient

    # Arrange: mesmo nome de saída sob pais de mesmo tamanho
    pasta_run_all, pasta_caderno = tmp_path / "a", tmp_path / "b"
    pasta_notebooks = REPO_ROOT / "notebooks"
    if not os.environ.get("LABIIALEX_DICT"):
        monkeypatch.setenv("LABIIALEX_DICT", str(FIXTURE_LEMA))
    for nome in ("AQS_NB_REPO", "AQS_NB_CORPUS", "AQS_NB_STOPWORDS",
                 "AQS_NB_N_CLASSES", "AQS_NB_K", "AQS_NB_TOP", "AQS_NB_KWIC",
                 "AQS_NB_OPCOES"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("AQS_NB_OUT", str(pasta_caderno / "saida"))
    monkeypatch.setenv("AQS_NB_SEM_CHECAGEM", "1")
    referencia = subprocess.run(
        [sys.executable, str(REPO_ROOT / "run_all.py"),
         "--corpus", str(REPO_ROOT / "corpus_synth"),
         "--out", str(pasta_run_all / "saida"),
         "--stopwords", str(REPO_ROOT / "config_med" / "stopwords.txt"),
         *OPCOES_PADRAO, "--sem-checagem"],
        cwd=pasta_notebooks, capture_output=True, text=True, check=False,
    )
    caderno = nbformat.read(CADERNO, as_version=4)
    cliente = NotebookClient(
        caderno, timeout=900, kernel_name="python3",
        resources={"metadata": {"path": str(pasta_notebooks)}},
    )

    # Act
    cliente.execute()

    # Assert
    esperado = _hashes(pasta_run_all / "saida", pasta_run_all)
    obtido = _hashes(pasta_caderno / "saida", pasta_caderno)
    assert "manifesto.json" in esperado
    assert obtido == esperado
    nomes = [nome for nome, _, _ in run_all.passos_do_estudo(_args_padrao(), "saida")]
    permitidas = _falhas_permitidas()
    for pasta in (pasta_run_all, pasta_caderno):
        etapas = _etapas_da_rodada(pasta / "saida")
        falhas = {nome for nome, ok in etapas if not ok}
        assert [nome for nome, _ in etapas] == nomes
        assert falhas <= permitidas, falhas
    assert referencia.returncode == (1 if falhas else 0), referencia.stderr[-500:]
    mudas = {"etapa-07-emocoes"} if "emocoes" in falhas else set()
    for id_celula in CELULAS_DE_PASSO[:-1]:
        linhas = _escrito_pela_celula(caderno, id_celula).splitlines()
        lida = any(linha.startswith(TITULO_DO_BLOCO) for linha in linhas)
        assert lida is (id_celula not in mudas), id_celula
