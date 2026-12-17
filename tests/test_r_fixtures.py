# Requisitos: RNF-05, RN-41, RN-42
"""Testes que refazem, com o R, os fixtures gerados pelos scripts de ``r/``.

Cada caso roda um script de referência no padrão
``Rscript r/<script>.R <pasta_do_fixture>`` sobre uma cópia da pasta do
fixture em diretório temporário. Antes de rodar, as saídas versionadas (as que
casam com a expressão regular do caso) são apagadas da cópia, para que o teste
prove que o script as gerou de novo. Depois todos os arquivos da cópia são
comparados com os versionados, para que a cobertura não dependa da expressão
regular: arquivo a mais ou a menos é acusado, e cada CSV é comparado célula a
célula, número com tolerância absoluta de 1e-10 (a mesma dos testes Python dos
fixtures), texto exato, ``NaN`` igual a ``NaN``. O fim de linha (``\\n`` ou
``\\r\\n``) e a quebra no fim do arquivo também contam.

Sem o R ou sem o pacote que o script carrega, o caso é pulado. Com
``AQS_EXIGIR_R=1``, que o workflow ``referencia-r.yml`` define, a falta vira
falha, para que um R mal instalado não passe como pulado.

Todo script de ``r/`` está em ``CASOS`` ou em ``SCRIPTS_FORA``, com o motivo, e
o teste de inventário, que roda sem R, falha com script novo não classificado.

No ``simi_centralidades_reference.R``, o autovetor dos grafos com empate do
maior autovalor depende do vetor inicial que o ARPACK sorteia, e a resposta
muda com a semente (README de ``tests/fixtures/similitude``). Por isso a coluna
``autovetor`` dos ``cent_empate_*_centralidades.csv`` e as colunas
``semente_*`` dos ``cent_empate_*_autovetor_sementes.csv`` não são comparadas.
O resto desses arquivos (formas, grau, força, intermediação, proximidade e
número de linhas) é.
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
#: Extensão dos arquivos comparados célula a célula. Os demais, byte a byte.
EXTENSAO_CSV = ".csv"
#: Fim de linha que os scripts gravam.
FIM_DE_LINHA = "\n"
#: Retorno de carro, que não pode aparecer nas saídas.
RETORNO = "\r"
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
            o script grava na pasta. Serve para apagá-los antes de rodar.
        pacotes: Pacotes do R que o script carrega.
        colunas_sorteadas: Pares (expressão regular do arquivo, expressão
            regular da coluna) cujos valores dependem de sorteio e não são
            comparados.
    """

    script: str
    pasta: str
    saidas: str
    pacotes: tuple[str, ...] = ()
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
                colunas_sorteadas=(
                    (r"cent_empate_.+_centralidades\.csv", r"autovetor"),
                    (r"cent_empate_.+_autovetor_sementes\.csv",
                     r"semente_\d+"),
                )),
    CasoFixture("simi_janela_reference.R", "similitude", r"janela_n.+\.csv"),
    CasoFixture("simi_arvore_reference.R", "similitude", r"arv_.+_arestas\.csv",
                pacotes=("igraph",)),
    CasoFixture("resumo_reference.R", "resumo", r"resumo_r\.csv"),
    CasoFixture("conceitos_reference.R", "conceitos", r"conceitos_r_j\d+\.csv"),
    CasoFixture("keyness_reference.R", "keyness", r"keyness_.+\.csv",
                pacotes=("quanteda", "quanteda.textstats")),
    CasoFixture("ppmi_reference.R", "ppmi", r"ppmi_r_a.+\.csv",
                pacotes=("quanteda",)),
    CasoFixture("mapa_topicos_reference.R", "mapa_topicos",
                r"(mapa_topicos|distancias)_r\.csv"),
    CasoFixture("mapa_tematico_reference.R", "mapa_tematico",
                r"(arestas|comunidades|nos|medianas)_r\.csv"),
    CasoFixture("embeddings_kmeans_reference.R", "embeddings",
                r"kmeans_r_(particao|centroides|resumo)\.csv"),
    CasoFixture("janela_reference.R", "janela",
                r"(janela_r_(por_uci|global)|cobertura_r)\.csv"),
)

#: Scripts de ``r/`` que ficam fora da regeneração, com o motivo.
SCRIPTS_FORA = {
    "chd_reference.R": "depende dos Rscripts do IRaMuTeQ, não redistribuídos",
    "chd_perfil_reference.R": (
        "depende do chdfunct.R do IRaMuTeQ, não redistribuído"),
    "chd_perfil_oficial_reference.R": (
        "depende do chdfunct.R do IRaMuTeQ, não redistribuído"),
    "chd_perfil_oficial_gerar_entradas.R": (
        "gera as entradas congeladas do fixture do perfil oficial; a saída "
        "de referência depende do chdfunct.R, não redistribuído"),
    "labbe_reference.R": (
        "depende do distance-labbe.R do IRaMuTeQ, não redistribuído"),
    "afc_reference.R": "conferido pelo tests/test_r_reference.py",
    "specif_reference.R": "conferido pelo tests/test_r_reference.py",
    "emotions_reference.R": "conferido pelo tests/test_emotions.py",
    "emotions_count_reference.R": "conferido pelo tests/test_emotions.py",
    "lda_reference.R": (
        "chamado pelo run_lda.py sobre a matriz do estudo, sem fixture "
        "versionado, e depende de sorteio"),
    "lda_ktuning.R": (
        "chamado pelo run_lda.py sobre a matriz do estudo, sem fixture "
        "versionado, e depende de sorteio"),
    "simi_reference.R": (
        "chamado pelo run_simi.py sobre a matriz do estudo, sem fixture "
        "versionado"),
    "simi_exportacao_reference.R": (
        "imprime na saída padrão a leitura do Pajek e do GraphML, sem fixture "
        "versionado"),
}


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


def _ler_numero(texto: str) -> float | None:
    """Lê a célula como número.

    Args:
        texto: Conteúdo da célula.

    Returns:
        O número, ou ``None`` quando a célula é texto.
    """
    try:
        return float(texto)
    except ValueError:
        return None


def _celulas_iguais(obtida: str, esperada: str) -> bool:
    """Compara duas células: texto exato, número com ``TOLERANCIA``.

    Args:
        obtida: Célula do arquivo gerado.
        esperada: Célula do arquivo versionado.

    Returns:
        ``True`` quando as duas batem. ``NaN`` bate com ``NaN``, e infinito só
        com infinito do mesmo sinal.
    """
    if obtida == esperada:
        return True
    a, b = _ler_numero(obtida), _ler_numero(esperada)
    if a is None or b is None:
        return False
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isinf(a) or math.isinf(b):
        return a == b
    return abs(a - b) <= TOLERANCIA


def _diferencas_de_quebra(obtido: str, esperado: str) -> list[str]:
    """Compara o fim de linha e a quebra no fim do arquivo.

    Args:
        obtido: Texto do arquivo gerado.
        esperado: Texto do arquivo versionado.

    Returns:
        As diferenças de quebra de linha, vazia quando batem.
    """
    diferencas = []
    if (RETORNO in obtido) != (RETORNO in esperado):
        diferencas.append("fim de linha diferente (\\r\\n contra \\n)")
    if obtido.endswith(FIM_DE_LINHA) != esperado.endswith(FIM_DE_LINHA):
        diferencas.append("quebra de linha no fim do arquivo diferente")
    return diferencas


def comparar_csv(
    obtido: str, esperado: str, ignorar: str | None = None,
) -> list[str]:
    """Compara dois CSVs com separador ``;`` célula a célula.

    Args:
        obtido: Texto do arquivo que o script gerou.
        esperado: Texto do arquivo versionado.
        ignorar: Expressão regular das colunas (pelo nome do cabeçalho) que
            não são comparadas, ou ``None``.

    Returns:
        As diferenças encontradas, vazia quando os dois batem.
    """
    diferencas = _diferencas_de_quebra(obtido, esperado)
    linhas_obtidas = obtido.split(FIM_DE_LINHA)
    linhas_esperadas = esperado.split(FIM_DE_LINHA)
    if len(linhas_obtidas) != len(linhas_esperadas):
        return [*diferencas, f"{len(linhas_obtidas)} linhas, esperadas "
                f"{len(linhas_esperadas)}"]
    cabecalho = linhas_esperadas[0].split(SEPARADOR)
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
            if ignorar and re.fullmatch(ignorar, nome):
                continue
            if not _celulas_iguais(cel_o, cel_e):
                diferencas.append(f"linha {numero}, coluna {nome}: {cel_o!r}, "
                                  f"esperado {cel_e!r}")
    return diferencas


def _saidas(pasta: Path, caso: CasoFixture) -> set[str]:
    """Nomes dos arquivos da pasta que casam com as saídas do caso.

    Args:
        pasta: Pasta do fixture, original ou cópia.
        caso: Caso com a expressão regular das saídas.

    Returns:
        Os nomes dos arquivos que o script grava.
    """
    return {caminho.name for caminho in pasta.iterdir()
            if caminho.is_file() and re.fullmatch(caso.saidas, caminho.name)}


def _colunas_ignoradas(nome: str, caso: CasoFixture) -> str | None:
    """Junta as colunas sorteadas do arquivo numa expressão regular.

    Args:
        nome: Nome do arquivo.
        caso: Caso com as colunas sorteadas.

    Returns:
        A expressão regular das colunas que não são comparadas, ou ``None``
        quando o arquivo não tem coluna sorteada.
    """
    padroes = [coluna for padrao, coluna in caso.colunas_sorteadas
               if re.fullmatch(padrao, nome)]
    return "|".join(f"(?:{p})" for p in padroes) or None


def _comparar_pastas(
    copia: Path, original: Path, caso: CasoFixture,
) -> dict[str, list[str]]:
    """Compara todos os arquivos da cópia com os da pasta versionada.

    Args:
        copia: Pasta em que o script rodou.
        original: Pasta versionada do fixture.
        caso: Caso com as colunas sorteadas.

    Returns:
        As diferenças por arquivo, vazio quando as pastas batem. Arquivo a
        mais ou a menos entra como diferença.
    """
    nomes_copia = {c.name for c in copia.iterdir() if c.is_file()}
    nomes_original = {c.name for c in original.iterdir() if c.is_file()}
    problemas: dict[str, list[str]] = {}
    for nome in sorted(nomes_copia - nomes_original):
        problemas[nome] = ["arquivo a mais, gravado pelo script"]
    for nome in sorted(nomes_original - nomes_copia):
        problemas[nome] = ["arquivo a menos, o script não o gravou"]
    for nome in sorted(nomes_copia & nomes_original):
        if not nome.endswith(EXTENSAO_CSV):
            if (copia / nome).read_bytes() != (original / nome).read_bytes():
                problemas[nome] = ["bytes diferentes"]
            continue
        diferencas = comparar_csv(
            (copia / nome).read_text(encoding="utf-8"),
            (original / nome).read_text(encoding="utf-8"),
            _colunas_ignoradas(nome, caso),
        )
        if diferencas:
            problemas[nome] = diferencas[:MAX_DIFERENCAS]
    return problemas


def _exigir_r(caso: CasoFixture) -> None:
    """Pula o caso sem o R ou o pacote, ou falha com ``AQS_EXIGIR_R=1``.

    Args:
        caso: Caso com os pacotes que o script carrega.

    Raises:
        pytest.skip.Exception: Sem o R ou o pacote, no modo local.
        pytest.fail.Exception: Sem o R ou o pacote, com ``AQS_EXIGIR_R=1``.
    """
    motivo = _motivo_sem_r(caso.pacotes)
    if motivo is None:
        return
    if os.environ.get(REQUIRE_R_ENV) == "1":
        pytest.fail(motivo)
    pytest.skip(motivo)


def test_r_scripts_are_all_classified() -> None:
    """Todo script de ``r/`` está em ``CASOS`` ou em ``SCRIPTS_FORA``."""
    # Arrange
    scripts = {caminho.name for caminho in R_DIR.glob("*.R")}
    cobertos = {caso.script for caso in CASOS}

    # Act
    sem_classe = scripts - cobertos - SCRIPTS_FORA.keys()
    inexistentes = (cobertos | SCRIPTS_FORA.keys()) - scripts

    # Assert
    assert sem_classe == set(), "script de r/ sem classe em CASOS ou SCRIPTS_FORA"
    assert inexistentes == set()
    assert cobertos & SCRIPTS_FORA.keys() == set()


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
    ("forma;valor\r\nabc;0.5\r\n", "forma;valor\nabc;0.5\n"),
    ("forma;valor\nabc;0.5", "forma;valor\nabc;0.5\n"),
])
def test_comparar_csv_reports_difference(obtido: str, esperado: str) -> None:
    """A comparação acusa número, texto, NaN, formato e fim de linha."""
    # Act
    diferencas = comparar_csv(obtido, esperado)

    # Assert
    assert diferencas != []


def test_comparar_csv_skips_ignored_column() -> None:
    """A coluna sorteada não entra na comparação, e as demais entram."""
    # Arrange
    esperado = "forma;semente_1;semente_7\nabc;0.5;0.1\n"
    obtido = "forma;semente_1;semente_7\nabc;0.9;0.2\n"
    trocada = "forma;semente_1;semente_7\nabd;0.9;0.2\n"

    # Act
    diferencas = comparar_csv(obtido, esperado, r"semente_\d+")
    diferencas_forma = comparar_csv(trocada, esperado, r"semente_\d+")

    # Assert
    assert diferencas == []
    assert len(diferencas_forma) == 1


def test_comparar_pastas_reports_extra_and_missing_file(tmp_path: Path) -> None:
    """A comparação das pastas acusa arquivo a mais e a menos."""
    # Arrange
    original = tmp_path / "original"
    copia = tmp_path / "copia"
    for pasta in (original, copia):
        pasta.mkdir()
        (pasta / "comum.csv").write_text("a\n1\n", encoding="utf-8")
    (original / "so_original.csv").write_text("a\n", encoding="utf-8")
    (copia / "so_copia.csv").write_text("a\n", encoding="utf-8")

    # Act
    problemas = _comparar_pastas(copia, original, CASOS[0])

    # Assert
    assert set(problemas) == {"so_original.csv", "so_copia.csv"}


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
    assert _comparar_pastas(copia, original, caso) == {}
