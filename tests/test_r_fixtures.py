# Requisitos: RNF-05
"""Testes que refazem, com o R, os fixtures gerados pelos scripts de ``r/``.

Cada caso roda um script de referência no padrão
``Rscript r/<script>.R <pasta_do_fixture>`` sobre uma cópia da pasta do
fixture em diretório temporário. Antes de rodar, as saídas versionadas são
apagadas da cópia, para que o teste prove que o script as gerou de novo. Depois
cada arquivo gerado é comparado com o versionado: célula a célula, número com
tolerância absoluta de 1e-10 (a mesma dos testes Python dos fixtures), texto
exato, ``NaN`` igual a ``NaN``.

Sem o R ou sem o pacote que o script carrega, o caso é pulado. Com
``AQS_EXIGIR_R=1``, que o workflow ``referencia-r.yml`` define, a falta vira
falha, para que um R mal instalado não passe como pulado.

Scripts de ``r/`` que ficam fora, conferidos um a um:

- ``chd_reference.R``, ``chd_perfil_reference.R`` e ``labbe_reference.R``:
  dependem dos Rscripts do IRaMuTeQ, que não são redistribuídos.
- ``afc_reference.R`` e ``specif_reference.R``: conferidos pelo
  ``tests/test_r_reference.py``. ``emotions_reference.R`` e
  ``emotions_count_reference.R``: conferidos pelo ``tests/test_emotions.py``.
- ``lda_reference.R``, ``lda_ktuning.R`` e ``simi_reference.R``: são chamados
  pelo pipeline (``run_lda.py`` e ``run_simi.py``) sobre a matriz do estudo e
  não geram fixture versionado. A LDA depende ainda de sorteio.
- ``simi_exportacao_reference.R``: imprime na saída padrão a leitura de
  arquivos Pajek e GraphML e não grava fixture versionado.

No ``simi_centralidades_reference.R``, o autovetor dos grafos com empate do
maior autovalor depende do vetor inicial que o ARPACK sorteia, e a resposta
muda com a semente (README de ``tests/fixtures/similitude``). Por isso a coluna
``autovetor`` dos ``cent_empate_*_centralidades.csv`` e os arquivos de
diagnóstico ``cent_empate_*_autovetor_sementes.csv`` são gerados, mas não
comparados.
"""

from __future__ import annotations

import functools
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

#: Variável de ambiente que transforma o pulo por falta do R em falha.
REQUIRE_R_ENV = "AQS_EXIGIR_R"
#: Raiz do repositório e pastas dos scripts e dos fixtures.
REPO_ROOT = Path(__file__).resolve().parents[1]
R_DIR = REPO_ROOT / "r"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
#: Tolerância absoluta das células numéricas, a dos testes Python dos fixtures.
TOLERANCIA = 1e-10
#: Separador dos CSVs que os scripts gravam.
SEPARADOR = ";"
#: Locale com que os scripts rodam (alguns param fora de UTF-8).
LOCALE = "en_US.UTF-8"
#: Tempo máximo de cada script, em segundos.
TEMPO_MAXIMO = 600
#: Quantas diferenças entram na mensagem de falha de um arquivo.
MAX_DIFERENCAS = 5


@dataclass(frozen=True)
class CasoFixture:
    """Um script de ``r/`` e a pasta de fixture que ele regenera.

    Attributes:
        script: Nome do arquivo em ``r/``.
        pasta: Nome da pasta em ``tests/fixtures``.
        saidas: Expressão regular (casada com o nome inteiro) dos arquivos que
            o script grava na pasta.
        pacotes: Pacotes do R que o script carrega.
        nao_comparar: Expressão regular dos arquivos gerados que não são
            comparados, ou ``None``.
        colunas_sorteadas: Pares (expressão regular do arquivo, coluna) cujos
            valores dependem de sorteio e não são comparados.
    """

    script: str
    pasta: str
    saidas: str
    pacotes: tuple[str, ...] = ()
    nao_comparar: str | None = None
    colunas_sorteadas: tuple[tuple[str, str], ...] = ()


CASOS = (
    CasoFixture("assoc_g2_reference.R", "associacoes", r"assoc_r\.csv"),
    CasoFixture("expressoes_reference.R", "expressoes", r"candidatos_r\.csv"),
    CasoFixture("ngram_assoc_reference.R", "ngramas",
                r"(bigramas|trigramas)\.csv"),
    CasoFixture("simi_indices_reference.R", "similitude",
                r"(pequena|saturacao|grande)_(?!dtm\.csv$).+\.csv",
                pacotes=("proxy",)),
    CasoFixture("simi_edge_betweenness_reference.R", "similitude",
                r"eb_.+_(particao|remocao|modularidade)\.csv"
                r"|ds_.+_(arestas|particao)\.csv",
                pacotes=("igraph",)),
    CasoFixture("simi_sensibilidade_reference.R", "similitude",
                r"sens_.+_(modularidade|comparacao)\.csv",
                pacotes=("igraph",)),
    CasoFixture("simi_palavra_reference.R", "similitude", r"pal_.+\.csv",
                pacotes=("igraph",)),
    CasoFixture("simi_centralidades_reference.R", "similitude",
                r"cent_.+_(centralidades|autovetor_sementes)\.csv",
                pacotes=("igraph",),
                nao_comparar=r"cent_empate_.+_autovetor_sementes\.csv",
                colunas_sorteadas=((r"cent_empate_.+_centralidades\.csv",
                                    "autovetor"),)),
    CasoFixture("simi_janela_reference.R", "similitude", r"janela_n.+\.csv"),
)


@functools.cache
def _motivo_sem_r(pacotes: tuple[str, ...]) -> str | None:
    """Diz por que o R não serve para o caso, ou ``None`` quando serve.

    Args:
        pacotes: Pacotes do R que o script carrega.

    Returns:
        O motivo da falta, ou ``None`` com o Rscript no PATH e os pacotes.
    """
    if shutil.which("Rscript") is None:
        return "sem o Rscript no PATH"
    for pacote in pacotes:
        check = subprocess.run(
            ["Rscript", "-e",
             f"quit(status = !requireNamespace('{pacote}', quietly = TRUE))"],
            capture_output=True, text=True, check=False,
        )
        if check.returncode != 0:
            return f"sem o pacote {pacote} do R"
    return None


def _e_numero(texto: str) -> float | None:
    """Lê a célula como número, ou devolve ``None`` quando é texto."""
    try:
        return float(texto)
    except ValueError:
        return None


def _celulas_iguais(obtida: str, esperada: str) -> bool:
    """Compara duas células: texto exato, número com ``TOLERANCIA``."""
    if obtida == esperada:
        return True
    a, b = _e_numero(obtida), _e_numero(esperada)
    if a is None or b is None:
        return False
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= TOLERANCIA


def comparar_csv(
    obtido: str, esperado: str, ignorar: frozenset[str] = frozenset(),
) -> list[str]:
    """Compara dois CSVs com separador ``;`` célula a célula.

    Args:
        obtido: Texto do arquivo que o script gerou.
        esperado: Texto do arquivo versionado.
        ignorar: Colunas (pelo nome do cabeçalho) que não são comparadas.

    Returns:
        As diferenças encontradas, vazia quando os dois batem.
    """
    linhas_obtidas = obtido.splitlines()
    linhas_esperadas = esperado.splitlines()
    if len(linhas_obtidas) != len(linhas_esperadas):
        return [f"{len(linhas_obtidas)} linhas, esperadas "
                f"{len(linhas_esperadas)}"]
    if not linhas_esperadas:
        return []
    cabecalho = linhas_esperadas[0].split(SEPARADOR)
    diferencas = []
    for numero, (linha_o, linha_e) in enumerate(
            zip(linhas_obtidas, linhas_esperadas, strict=True), start=1):
        celulas_o = linha_o.split(SEPARADOR)
        celulas_e = linha_e.split(SEPARADOR)
        if len(celulas_o) != len(celulas_e):
            diferencas.append(f"linha {numero}: {len(celulas_o)} colunas, "
                              f"esperadas {len(celulas_e)}")
            continue
        for coluna, (cel_o, cel_e) in enumerate(
                zip(celulas_o, celulas_e, strict=True)):
            nome = cabecalho[coluna] if coluna < len(cabecalho) else str(coluna)
            if nome in ignorar or _celulas_iguais(cel_o, cel_e):
                continue
            diferencas.append(f"linha {numero}, coluna {nome}: {cel_o!r}, "
                              f"esperado {cel_e!r}")
    return diferencas


def _saidas(pasta: Path, caso: CasoFixture) -> set[str]:
    """Nomes dos arquivos da pasta que casam com as saídas do caso."""
    return {caminho.name for caminho in pasta.iterdir()
            if caminho.is_file() and re.fullmatch(caso.saidas, caminho.name)}


def _colunas_ignoradas(nome: str, caso: CasoFixture) -> frozenset[str]:
    """Colunas do arquivo que dependem de sorteio no caso."""
    return frozenset(coluna for padrao, coluna in caso.colunas_sorteadas
                     if re.fullmatch(padrao, nome))


def _exigir_r(caso: CasoFixture) -> None:
    """Pula o caso sem o R ou o pacote, ou falha com ``AQS_EXIGIR_R=1``."""
    motivo = _motivo_sem_r(caso.pacotes)
    if motivo is None:
        return
    if os.environ.get(REQUIRE_R_ENV) == "1":
        pytest.fail(motivo)
    pytest.skip(motivo)


def test_comparar_csv_accepts_difference_within_tolerance() -> None:
    """A comparação aceita diferença numérica dentro da tolerância."""
    # Arrange
    esperado = "forma;valor\nabc;0.5\nxyz;NaN\n"
    obtido = "forma;valor\nabc;0.50000000000001\nxyz;NaN\n"

    # Act
    diferencas = comparar_csv(obtido, esperado)

    # Assert
    assert diferencas == []


@pytest.mark.parametrize(("obtido", "esperado"), [
    ("forma;valor\nabc;0.5001\n", "forma;valor\nabc;0.5\n"),
    ("forma;valor\nabd;0.5\n", "forma;valor\nabc;0.5\n"),
    ("forma;valor\nabc;NaN\n", "forma;valor\nabc;0.5\n"),
    ("forma;valor\n", "forma;valor\nabc;0.5\n"),
    ("forma;valor\nabc;0.5;1\n", "forma;valor\nabc;0.5\n"),
])
def test_comparar_csv_reports_difference(obtido: str, esperado: str) -> None:
    """A comparação acusa número fora da tolerância, texto, NaN e formato."""
    # Act
    diferencas = comparar_csv(obtido, esperado)

    # Assert
    assert len(diferencas) == 1


def test_comparar_csv_skips_ignored_column() -> None:
    """A coluna sorteada não entra na comparação."""
    # Arrange
    esperado = "forma;autovetor\nabc;0.5\n"
    obtido = "forma;autovetor\nabc;0.9\n"

    # Act
    diferencas = comparar_csv(obtido, esperado, frozenset({"autovetor"}))

    # Assert
    assert diferencas == []


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: c.script)
def test_r_script_regenerates_recorded_fixture(
    caso: CasoFixture, tmp_path: Path,
) -> None:
    """RNF-05 O script de ``r/`` refaz os arquivos versionados do fixture."""
    # Arrange
    _exigir_r(caso)
    original = FIXTURES_DIR / caso.pasta
    copia = tmp_path / caso.pasta
    shutil.copytree(original, copia)
    esperadas = _saidas(original, caso)
    assert esperadas, f"nenhuma saída de {caso.script} em {original}"
    for nome in esperadas:
        (copia / nome).unlink()
    ambiente = {**os.environ, "LC_ALL": LOCALE}

    # Act
    proc = subprocess.run(
        ["Rscript", str(R_DIR / caso.script), str(copia)],
        cwd=REPO_ROOT, env=ambiente, capture_output=True, text=True,
        timeout=TEMPO_MAXIMO, check=False,
    )

    # Assert
    assert proc.returncode == 0, proc.stderr
    assert _saidas(copia, caso) == esperadas
    assert {c.name for c in copia.iterdir()} == {
        c.name for c in original.iterdir()}
    problemas = {}
    for nome in sorted(esperadas):
        if caso.nao_comparar and re.fullmatch(caso.nao_comparar, nome):
            continue
        diferencas = comparar_csv(
            (copia / nome).read_text(encoding="utf-8"),
            (original / nome).read_text(encoding="utf-8"),
            _colunas_ignoradas(nome, caso),
        )
        if diferencas:
            problemas[nome] = diferencas[:MAX_DIFERENCAS]
    assert problemas == {}
