# Requisitos: RNF-06, RN-10, RN-11, RNF-07, RNF-08, RN-30, RN-45
"""Testes do run_prepare.py: as saídas, o prepared.json e o manifesto.

Usa o dicionário e o corpus sintéticos de ``tests/fixtures/lema``, copiados
para ``tmp_path``, para o teste não depender do dicionário do IRaMuTeQ.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import report
import run_all
import run_extras
import run_kwic
import run_prepare
import run_sentiment
from labiialex_pipeline import auditoria_preparo, manifesto, situacao_etapas
from labiialex_pipeline.errors import (
    ManifestoError,
    PastaPreparadaError,
    PipelineError,
)
from labiialex_pipeline.matrix import NOME_DTM_CONTAGENS
from labiialex_pipeline.pasta_preparada import ler_pasta_preparada

FIXTURE_LEMA = Path(__file__).resolve().parent / "fixtures" / "lema"
#: Corpus sintético do repositório: 12 documentos e o metadata.csv.
CORPUS_SYNTH = Path(__file__).resolve().parents[1] / "corpus_synth"
N_ARQUIVOS_DO_CORPUS = 13
#: shasum -a 256 de tests/fixtures/lema/lexique_pt.txt, normalizado como o
#: manifesto (tr -d '\r' | grep -v '^$' | LC_ALL=C sort -u).
LEXIQUE_NORMALIZADO = (
    "b51c1f6a28b1d6121c72dbf53af9ddae923e1f4da977fccee90e52746e135184"
)


def _rodar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *extras: str,
    codigo_esperado: int = 0,
) -> Path:
    """Roda a preparação sobre o fixture de lema e devolve a pasta de saída."""
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir(exist_ok=True)
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    corpus = tmp_path / "corpus"
    if not corpus.exists():
        shutil.copytree(CORPUS_SYNTH, corpus)
    saida = tmp_path / "saida"
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(saida),
        "--dictionaries", str(dicionario), "--min-freq", "1", *extras,
    ])
    assert run_prepare.main() == codigo_esperado
    return saida


def test_run_prepare_grava_o_manifesto_na_raiz_da_saida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    dados = json.loads(
        (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    )
    assert dados["etapa"] == "prepare"
    assert dados["dicionario"]["lexique"]["sha256_normalizado"] == LEXIQUE_NORMALIZADO
    assert dados["corpus"]["n_arquivos"] == N_ARQUIVOS_DO_CORPUS
    assert dados["corpus"]["sha256_agregado"] == manifesto.sha256_pasta(
        tmp_path / "corpus"
    )
    assert dados["avisos"] == []


def test_run_prepare_grava_os_parametros_efetivos_sem_caminhos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--uce-size", "30")

    # Assert
    texto = (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    parametros = json.loads(texto)["parametros"]
    assert parametros["uce_size"] == 30
    assert parametros["min_freq"] == 1
    assert parametros["lang"] == "pt"
    assert parametros["drop_speakers"] == manifesto.resumir_lista(
        list(run_prepare.DEFAULT_DROP_SPEAKERS)
    )
    assert parametros["drop_speakers"]["quantidade"] == len(
        run_prepare.DEFAULT_DROP_SPEAKERS
    )
    assert not {"corpus", "out", "dictionaries"} & set(parametros)
    assert str(tmp_path) not in texto


def test_run_prepare_nao_poe_texto_do_corpus_no_manifesto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _rodar(tmp_path, monkeypatch)

    texto = (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    assert "nutricionista" not in texto  # palavra do corpus_synth
    assert "fome" not in texto


def test_run_prepare_registra_o_arquivo_de_stopwords_por_nome_e_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    stopwords = tmp_path / "minhas_stopwords.txt"
    stopwords.write_text("uma\n", encoding="utf-8")

    # Act
    saida = _rodar(tmp_path, monkeypatch, "--stopwords", str(stopwords))

    # Assert
    dados = json.loads(
        (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    )
    assert dados["configuracao"]["stopwords"] == {
        "nome": "minhas_stopwords.txt",
        "tamanho": 4,
        "sha256": manifesto.sha256_arquivo(stopwords),
    }
    assert dados["configuracao"]["synonyms"] is None


def test_run_prepare_com_falha_no_manifesto_sai_com_codigo_4(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06: a preparação já gravou as saídas, só o manifesto falhou."""
    # Arrange
    def falha(*args: object, **kwargs: object) -> None:
        raise ManifestoError("disco cheio")

    monkeypatch.setattr(manifesto, "registrar_etapa", falha)

    # Act
    saida_dir = _rodar(tmp_path, monkeypatch, codigo_esperado=4)

    # Assert
    saida = capsys.readouterr().out
    assert (saida_dir / "prepared.json").is_file()
    assert ">>> [FALHOU] manifesto" in saida
    assert "disco cheio" in saida
    assert "saídas da etapa estão gravadas" in saida


def test_run_prepare_aceita_o_falante_digitado_com_dois_pontos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-47 Quem copia o rótulo da transcrição ("E:") retira o mesmo falante."""
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--drop-speakers", "E:, Enf : ,:")

    # Assert
    assert json.loads((saida / "prepared.json").read_text(encoding="utf-8"))[
        "turn_filter"
    ] == ["E", "Enf"]


def test_run_prepare_nao_grava_os_rotulos_dos_falantes_no_manifesto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-10: o rótulo de falante que o usuário passa pode ser um nome."""
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--drop-speakers", "Ana Souza,Dr Pedro")

    # Assert
    texto = (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    parametros = json.loads(texto)["parametros"]
    assert "Ana" not in texto and "Pedro" not in texto
    assert "moderador" not in texto
    assert parametros["drop_speakers"] == manifesto.resumir_lista(
        ["Ana Souza", "Dr Pedro"]
    )
    # o prepared.json segue com a lista, como antes (arquivo de trabalho)
    assert json.loads((saida / "prepared.json").read_text(encoding="utf-8"))[
        "turn_filter"
    ] == ["Ana Souza", "Dr Pedro"]


def test_run_prepare_com_todos_os_falantes_grava_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _rodar(tmp_path, monkeypatch, "--keep-all-speakers")

    dados = json.loads(
        (saida / manifesto.NOME_MANIFESTO_PREPARACAO).read_text(encoding="utf-8")
    )
    assert dados["parametros"]["drop_speakers"] is None


# ------------------------------------- saídas iguais às do código da base

#: Saídas da preparação gravadas pelo código da base (ver o README da pasta).
SAIDAS_BASE: Path = (
    Path(__file__).resolve().parent / "fixtures" / "auditoria_preparo"
    / "saidas_base.json"
)
#: Opções de cada rodada congelada, além do ``--min-freq 1`` do ``_rodar``.
RODADAS_DA_BASE: dict[str, tuple[str, ...]] = {
    "padrao": (),
    "config_med": ("--min-freq", "3", "--stopwords", "{raiz}/config_med/stopwords.txt",
                   "--synonyms", "{raiz}/config_med/synonyms.csv"),
}
#: Campos do manifesto que não dependem da máquina, da data nem do commit.
CAMPOS_ESTAVEIS_DO_MANIFESTO: tuple[str, ...] = (
    "avisos", "configuracao", "corpus", "dicionario", "etapa", "parametros",
)
#: Saída que a matriz de ocorrências (RN-09, v1.39) acrescenta à base: a chave
#: do ``outputs`` e o caminho, com a pasta trocada por ``<raiz>``.
CHAVE_DAS_CONTAGENS: str = "dtm_contagens"
CAMINHO_DAS_CONTAGENS: str = "<raiz>/saida/dtm_contagens.csv"
#: A lista de fábrica depois de sair com dois nomes próprios, que a base trazia.
#: Eles não estão no corpus_synth, então as saídas seguem iguais.
LISTA_SEM_NOMES: dict[str, str | int] = {
    "nome": "stopwords.txt",
    "sha256": "01c62523933449265a2ff167d12101ba9be01a5734c28940b2f9646142d97fc6",
    "tamanho": 732,
}


def _prepared_esperado(prepared_da_base: dict[str, Any]) -> dict[str, Any]:
    """Monta o ``prepared.json`` esperado a partir do da base.

    A base é anterior ao ``dtm_contagens.csv``. O resto do arquivo não muda.

    Args:
        prepared_da_base: ``prepared.json`` congelado, com a pasta trocada
            por ``<raiz>``.

    Returns:
        Uma cópia com a chave ``dtm_contagens`` no ``outputs``.
    """
    saidas = dict(prepared_da_base["outputs"])
    saidas[CHAVE_DAS_CONTAGENS] = CAMINHO_DAS_CONTAGENS
    return {**prepared_da_base, "outputs": saidas}


def _trocar_raiz(valor: object, raizes: list[str]) -> object:
    """Troca a pasta temporária por ``<raiz>`` em todo texto do JSON.

    Args:
        valor: valor lido do JSON (texto, lista, dicionário ou escalar).
        raizes: caminhos da pasta temporária, resolvido ou não.

    Returns:
        O mesmo valor, com cada caminho trocado por ``<raiz>`` nos textos.
    """
    if isinstance(valor, str):
        for raiz in raizes:
            valor = valor.replace(raiz, "<raiz>")
        return valor
    if isinstance(valor, list):
        return [_trocar_raiz(v, raizes) for v in valor]
    if isinstance(valor, dict):
        return {k: _trocar_raiz(v, raizes) for k, v in valor.items()}
    return valor


@pytest.mark.parametrize("rodada", sorted(RODADAS_DA_BASE))
def test_run_prepare_keeps_the_base_outputs_byte_for_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, rodada: str,
) -> None:
    """RN-30 A matriz, o prepared.json e o manifesto ficam iguais aos da base."""
    # Arrange
    base = _json(SAIDAS_BASE)[rodada]
    shutil.copytree(CORPUS_SYNTH.parent / "config_med", tmp_path / "config_med")
    raiz = str(tmp_path.resolve())
    extras = [opcao.format(raiz=raiz) for opcao in RODADAS_DA_BASE[rodada]]

    # Act
    saida = _rodar(tmp_path, monkeypatch, *extras)

    # Assert
    hashes = {
        nome: hashlib.sha256((saida / nome).read_bytes()).hexdigest()
        for nome in base["sha256"]
    }
    assert hashes == base["sha256"]
    raizes = [raiz, str(tmp_path)]
    assert _trocar_raiz(_json(saida / "prepared.json"), raizes) == (
        _prepared_esperado(base["prepared"]))
    dados = _json(saida / manifesto.NOME_MANIFESTO_PREPARACAO)
    assert sorted(dados) == sorted(
        [*base["campos_do_manifesto"], manifesto.CHAVE_IMPRESSAO])
    esperado = base["manifesto"]
    if rodada == "config_med":
        esperado["configuracao"]["stopwords"] = LISTA_SEM_NOMES
    assert {c: dados[c] for c in CAMPOS_ESTAVEIS_DO_MANIFESTO} == esperado
    assert {p.name for p in saida.iterdir()} == {
        *base["arquivos"], auditoria_preparo.NOME_ARQUIVO_AUDITORIA,
        NOME_DTM_CONTAGENS}


#: Linha que a auditoria acrescenta ao console da base, com a pasta trocada.
LINHA_DA_AUDITORIA: str = (
    "  Auditoria da preparação: <raiz>/saida/auditoria_preparo.json"
)
#: Separador do log de cada etapa do run_all entre o stdout e o stderr.
SEPARADOR_DO_LOG: str = "\n--- stderr ---\n"


#: Linha do ``outputs`` da base depois da qual entra a das contagens.
LINHA_DO_DTM_NO_RESUMO: str = '    "dtm": "<raiz>/saida/dtm.csv",'
#: Linha que a matriz de ocorrências acrescenta ao ``outputs`` do Resumo.
LINHA_DAS_CONTAGENS: str = (
    f'    "{CHAVE_DAS_CONTAGENS}": "{CAMINHO_DAS_CONTAGENS}",')


#: Linha do console da base antes da qual entra a contagem dos turnos.
LINHA_DAS_UCIS: str = "      12 UCIs (documentos)."
#: Contagem dos turnos retirados, que o corpus_synth não tem.
LINHA_DOS_TURNOS: str = (
    "      turnos retirados: 0, em 0 de 12 documentos (0% das palavras)."
)


#: Linha do corpus limpo, que a base imprime antes da segmentação.
LINHA_DO_CORPUS_LIMPO: str = (
    "      corpus limpo exportado p/ IRaMuTeQ: <raiz>/saida/corpus_iramuteq.txt"
)
#: Linha do léxico, depois da qual entra o resumo de cada lista do estudo.
LINHA_DO_LEXICO: str = "      11 formas no léxico."
#: Resumo das listas de cada rodada congelada.
LINHAS_DAS_LISTAS: dict[str, list[str]] = {
    "padrao": [],
    "config_med": ["      stopwords: 110 lidos, 0 linhas de fora.",
                   "      sinônimos: 100 lidos, 0 linhas de fora."],
}


def _console_esperado(console_da_base: str, rodada: str) -> str:
    """Console da base com as linhas que a ponta acrescenta.

    A linha da auditoria entra antes da linha vazia do Resumo, a do
    ``dtm_contagens`` logo depois da do ``dtm`` no ``outputs``, e a dos turnos
    retirados antes da contagem de UCIs. O resumo das listas vem depois do léxico.
    """
    linhas = console_da_base.split("\n")
    # o corpus limpo é gravado com as outras saídas, depois da matriz
    linhas.remove(LINHA_DO_CORPUS_LIMPO)
    posicao = linhas.index("--- Diagnóstico da preparação ---") - 1
    linhas.insert(posicao, LINHA_DO_CORPUS_LIMPO)
    posicao = linhas.index("Resumo:") - 1
    linhas = [*linhas[:posicao], LINHA_DA_AUDITORIA, *linhas[posicao:]]
    posicao = linhas.index(LINHA_DAS_UCIS)
    linhas = [*linhas[:posicao], LINHA_DOS_TURNOS, *linhas[posicao:]]
    posicao = linhas.index(LINHA_DO_LEXICO) + 1
    linhas = [*linhas[:posicao], *LINHAS_DAS_LISTAS[rodada], *linhas[posicao:]]
    posicao = linhas.index(LINHA_DO_DTM_NO_RESUMO) + 1
    return "\n".join([*linhas[:posicao], LINHA_DAS_CONTAGENS, *linhas[posicao:]])


def _sem_a_raiz(texto: str, tmp_path: Path) -> str:
    """Troca a pasta temporária, resolvida ou não, por ``<raiz>``."""
    for raiz in (str(tmp_path.resolve()), str(tmp_path)):
        texto = texto.replace(raiz, "<raiz>")
    return texto


@pytest.mark.parametrize("rodada", sorted(RODADAS_DA_BASE))
def test_run_prepare_console_is_the_base_plus_the_audit_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], rodada: str,
) -> None:
    """RN-30 O console é o da base mais a linha do caminho, e nada da contagem."""
    # Arrange
    base = _json(SAIDAS_BASE)[rodada]
    shutil.copytree(CORPUS_SYNTH.parent / "config_med", tmp_path / "config_med")
    raiz = str(tmp_path.resolve())
    extras = [opcao.format(raiz=raiz) for opcao in RODADAS_DA_BASE[rodada]]

    # Act
    _rodar(tmp_path, monkeypatch, *extras)
    console = capsys.readouterr().out

    # Assert
    assert _sem_a_raiz(console, tmp_path) == _console_esperado(base["stdout"], rodada)


@pytest.mark.parametrize("rodada", sorted(RODADAS_DA_BASE))
def test_run_all_preparation_log_is_the_base_plus_the_audit_line(
    tmp_path: Path, rodada: str,
) -> None:
    """RN-30 O log da preparação no run_all é o da base mais a linha do caminho."""
    # Arrange
    base = _json(SAIDAS_BASE)[rodada]
    shutil.copytree(CORPUS_SYNTH.parent / "config_med", tmp_path / "config_med")
    shutil.copytree(CORPUS_SYNTH, tmp_path / "corpus")
    raiz = str(tmp_path.resolve())
    argumentos = [
        "--corpus", f"{raiz}/corpus", "--out", f"{raiz}/saida",
        "--dictionaries", str(_copiar_dicionario(tmp_path)), "--min-freq", "1",
        *[opcao.format(raiz=raiz) for opcao in RODADAS_DA_BASE[rodada]],
    ]
    logs = tmp_path / "logs"
    logs.mkdir()

    # Act
    ok = run_all.run_step("preparacao", "run_prepare.py", argumentos, logs)

    # Assert
    log = (logs / "preparacao.log").read_text(encoding="utf-8")
    console = log.split(SEPARADOR_DO_LOG, 1)[0]
    assert ok
    assert _sem_a_raiz(console, tmp_path) == _console_esperado(base["stdout"], rodada)


#: Marca única que a stopword leva à lista ``mais_frequentes`` da auditoria.
MARCA_DA_LISTA: str = "zqxmarcadalista"
#: Tamanho mínimo das formas da lista procuradas como palavra inteira no stderr.
#: Formas menores ("a", "de") aparecem em aviso de biblioteca em inglês.
TAMANHO_MINIMO_NO_STDERR: int = 4


def _rodar_com_a_marca_na_lista(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], via: str,
) -> tuple[str, dict]:
    """Prepara o synth com a marca como stopword e devolve o stderr e o JSON."""
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_SYNTH, corpus)
    (corpus / "ZZZ01.txt").write_text(
        f"A comida {MARCA_DA_LISTA} era boa. {MARCA_DA_LISTA} de novo.\n",
        encoding="utf-8")
    stopwords = tmp_path / "stopwords.txt"
    stopwords.write_text(f"{MARCA_DA_LISTA}\n", encoding="utf-8")
    argumentos = [
        "--corpus", str(corpus), "--out", str(tmp_path / "saida"),
        "--dictionaries", str(_copiar_dicionario(tmp_path)), "--min-freq", "1",
        "--stopwords", str(stopwords),
    ]
    if via == "console":
        monkeypatch.setattr(sys, "argv", ["run_prepare.py", *argumentos])
        assert run_prepare.main() == 0
        stderr = capsys.readouterr().err
    else:
        logs = tmp_path / "logs"
        logs.mkdir()
        assert run_all.run_step("preparacao", "run_prepare.py", argumentos, logs)
        log = (logs / "preparacao.log").read_text(encoding="utf-8")
        stderr = log.split(SEPARADOR_DO_LOG, 1)[1]
    auditoria = _json(tmp_path / "saida" / auditoria_preparo.NOME_ARQUIVO_AUDITORIA)
    return stderr, auditoria


def _formas_das_listas(auditoria: dict) -> set[str]:
    """Formas, variantes e canônicos de todas as listas ``mais_frequentes``."""
    chave = auditoria_preparo.CHAVE_MAIS_FREQUENTES
    blocos = [*auditoria[auditoria_preparo.CHAVE_MOTIVOS].values(),
              auditoria[auditoria_preparo.CHAVE_SINONIMOS],
              *auditoria[auditoria_preparo.CHAVE_EXPRESSOES].values()]
    itens = [item for bloco in blocos if isinstance(bloco, dict)
             for item in bloco.get(chave, [])]
    return {str(valor) for item in itens for campo, valor in item.items()
            if campo != auditoria_preparo.CHAVE_OCORRENCIAS}


@pytest.mark.parametrize("via", ["console", "log"])
def test_run_prepare_stderr_has_no_form_of_the_audit_lists(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], via: str,
) -> None:
    """RN-30 O stderr do console e do log não traz forma das listas da auditoria."""
    # Act
    stderr, auditoria = _rodar_com_a_marca_na_lista(
        tmp_path, monkeypatch, capsys, via)

    # Assert: a marca está na lista, e o stderr é procurado, não comparado
    formas = _formas_das_listas(auditoria)
    palavras = set(re.findall(r"\w+", stderr))
    longas = {f for f in formas if len(f) >= TAMANHO_MINIMO_NO_STDERR}
    assert MARCA_DA_LISTA in formas
    assert MARCA_DA_LISTA not in stderr
    assert auditoria_preparo.CHAVE_MAIS_FREQUENTES not in stderr
    assert not longas & palavras


# ------------------------------------------------- auditoria da preparação

#: Marca única que não pode sair da preparação a não ser no texto das UCEs.
MARCA_LGPD: str = "zqxmarcaunica"


def test_run_prepare_grava_a_auditoria_que_bate_com_o_diagnostico(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-30 Total, ativos, UCEs e formas batem com o diagnóstico e a matriz."""
    # Arrange
    shutil.copytree(CORPUS_SYNTH.parent / "config_med", tmp_path / "config_med")
    config = tmp_path / "config_med"

    # Act
    saida = _rodar(tmp_path, monkeypatch, "--min-freq", "3",
                   "--stopwords", str(config / "stopwords.txt"),
                   "--synonyms", str(config / "synonyms.csv"))

    # Assert
    auditoria = _json(saida / auditoria_preparo.NOME_ARQUIVO_AUDITORIA)
    diag = _json(saida / "prepared_diagnostics.json")
    info = _json(saida / "prepared.json")
    motivos = auditoria["motivos"]
    assert auditoria["tokens"] == {
        "total": diag["tokens_totais"], "ativos": diag["tokens_ativos"]}
    assert sum(m["ocorrencias"] for m in motivos.values()) == (
        diag["tokens_totais"] - diag["tokens_ativos"])
    assert motivos["stopword"]["ocorrencias"] > 0
    assert auditoria["sinonimos"]["ocorrencias"] > 0
    assert auditoria["uces"] == {
        "total": info["n_uce_total"],
        "sem_forma_retida": info["n_uce_total"] - info["n_uce_retained"]}
    assert auditoria["abaixo_do_min_freq"]["formas"] == (
        diag["vocabulario_ativo"] - info["n_active_forms"])
    assert auditoria["abaixo_do_min_freq"]["min_freq"] == 3


def _corpus_com_a_marca(tmp_path: Path) -> Path:
    """Corpus do fixture do lema com a marca num marcador e numa forma nova."""
    corpus = tmp_path / "corpus_marca"
    corpus.mkdir()
    for i in range(5):
        (corpus / f"doc{i}.txt").write_text(
            f"faum fadez fadezum faquatro. faum {MARCA_LGPD} fadez "
            f"anon{MARCA_LGPD} faquatro.\n", encoding="utf-8")
    return corpus


@pytest.mark.parametrize(
    "opcoes", [(), ("--unknown-supplementary",)], ids=["desconhecida-ativa",
                                                       "desconhecida-fora"])
def test_run_prepare_nao_poe_a_marca_na_auditoria_no_relatorio_nem_no_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], opcoes: tuple[str, ...],
) -> None:
    """RN-30 A marca do marcador e da forma desconhecida fica fora da auditoria."""
    # Arrange
    corpus = _corpus_com_a_marca(tmp_path)

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus, *opcoes)
    relatorio = report.build_report(tmp_path / "saida").read_text(encoding="utf-8")
    console = capsys.readouterr()

    # Assert
    saida = tmp_path / "saida"
    texto = (saida / auditoria_preparo.NOME_ARQUIVO_AUDITORIA).read_text(
        encoding="utf-8")
    auditoria = json.loads(texto)
    assert codigo == 0
    assert auditoria["motivos"]["anon"]["ocorrencias"] == 5
    assert MARCA_LGPD in (saida / "uce_texts.csv").read_text(encoding="utf-8")
    assert MARCA_LGPD not in texto
    assert MARCA_LGPD not in console.out + console.err
    assert "Auditoria da preparação" in relatorio
    assert MARCA_LGPD not in relatorio
    assert str(tmp_path) not in texto
    assert str(tmp_path.resolve()) not in texto


#: Nome curto fora do dicionário, abaixo do --min-token-len 4.
NOME_CURTO: str = "zqk"


def test_run_prepare_nao_poe_o_nome_curto_na_auditoria_no_relatorio_nem_no_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 Forma curta fora do dicionário fica só na contagem do tamanho."""
    # Arrange
    corpus = tmp_path / "corpus_curto"
    corpus.mkdir()
    for i in range(5):
        (corpus / f"doc{i}.txt").write_text(
            f"faum fadez fadezum faquatro. faum {NOME_CURTO} fadez faquatro.\n",
            encoding="utf-8")

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus, "--min-token-len", "4")
    relatorio = report.build_report(tmp_path / "saida").read_text(encoding="utf-8")
    console = capsys.readouterr()

    # Assert
    saida = tmp_path / "saida"
    texto = (saida / auditoria_preparo.NOME_ARQUIVO_AUDITORIA).read_text(
        encoding="utf-8")
    tamanho = json.loads(texto)["motivos"]["tamanho_minimo"]
    assert codigo == 0
    assert tamanho["fora_do_dicionario"] == {"formas": 1, "ocorrencias": 5}
    assert NOME_CURTO in (saida / "uce_texts.csv").read_text(encoding="utf-8")
    assert NOME_CURTO not in texto
    assert NOME_CURTO not in relatorio
    assert NOME_CURTO not in console.out + console.err


def test_run_prepare_mostra_so_o_caminho_da_auditoria_no_console(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 O console ganha uma linha com o caminho do arquivo e nada da contagem."""
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    linhas = [linha for linha in capsys.readouterr().out.splitlines()
              if auditoria_preparo.NOME_ARQUIVO_AUDITORIA in linha]
    caminho = saida / auditoria_preparo.NOME_ARQUIVO_AUDITORIA
    assert linhas == [f"  Auditoria da preparação: {caminho}"]


# ---------------------------------------------- caracterização das saídas


def _copiar_dicionario(tmp_path: Path) -> Path:
    """Copia o dicionário sintético (lexique e key.cfg) para ``tmp_path``."""
    dicionario = tmp_path / "dicionario"
    dicionario.mkdir(exist_ok=True)
    for nome in ("lexique_pt.txt", "key.cfg"):
        shutil.copy(FIXTURE_LEMA / nome, dicionario / nome)
    return dicionario


def _preparar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, corpus: Path, *extras: str,
) -> int:
    """Roda o ``main()`` do run_prepare sobre o corpus e devolve o código."""
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(tmp_path / "saida"),
        "--dictionaries", str(_copiar_dicionario(tmp_path)), "--min-freq", "1",
        *extras,
    ])
    return run_prepare.main()


def _json(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def test_run_prepare_grava_os_arquivos_da_preparacao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    nomes = {p.name for p in saida.iterdir()}
    assert {
        "dtm.csv", NOME_DTM_CONTAGENS, "forms.csv", "uce_meta.csv", "uce_texts.csv",
        "corpus_iramuteq.txt", "prepared.json", "prepared_diagnostics.json",
        "uce_sizes.png", manifesto.NOME_MANIFESTO_PREPARACAO,
    } <= nomes


def test_run_prepare_grava_o_resumo_no_prepared_json(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--uce-size", "30")

    # Assert
    info = _json(saida / "prepared.json")
    assert info["n_uci"] == 12
    assert info["uce_size_target"] == 30
    assert info["min_freq"] == 1
    assert info["lang"] == "pt"
    assert info["corpus_dir"] == str((tmp_path / "corpus").resolve())
    assert info["dictionaries"] == str((tmp_path / "dicionario").resolve())
    assert set(info["outputs"]) == {"dtm", "dtm_contagens", "forms", "uce_meta"}
    assert info["outputs"]["dtm_contagens"] == str(saida / NOME_DTM_CONTAGENS)
    assert info["turn_filter"] == list(run_prepare.DEFAULT_DROP_SPEAKERS)


def test_run_prepare_grava_a_configuracao_do_pre_processamento(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(
        tmp_path, monkeypatch, "--no-adverbs", "--min-token-len", "3",
        "--anon-prefix", "anonmae",
    )

    # Assert
    assert _json(saida / "prepared.json")["preprocess"] == {
        "stopwords": None, "synonyms": None, "expressions": None,
        "adverbs_active": False, "unknown_active": True, "min_token_len": 3,
        "anon_prefix": "anonmae",
    }


def test_run_prepare_grava_o_uce_meta_com_a_variavel_do_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    with (saida / "uce_meta.csv").open(encoding="utf-8", newline="") as handle:
        linhas = list(csv.reader(handle, delimiter=";"))
    assert linhas[0] == ["uce_id", "uci_id", "tema", "n_tokens", "n_active"]
    assert len(linhas) - 1 == _json(saida / "prepared.json")["n_uce_total"]


def test_run_prepare_a_matriz_tem_uma_coluna_por_forma_retida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    cabecalho = (saida / "dtm.csv").read_text(encoding="utf-8").splitlines()[0]
    assert cabecalho.split(";")[0] == "uce_id"
    assert len(cabecalho.split(";")) - 1 == _json(
        saida / "prepared.json")["n_active_forms"]


def _matriz(caminho: Path) -> tuple[list[str], list[str], list[list[int]]]:
    """Lê uma matriz UCE x forma gravada pela preparação.

    Args:
        caminho: CSV com ``;``, primeira coluna ``uce_id``.

    Returns:
        O cabeçalho, os ids das UCEs e os valores de cada linha.
    """
    linhas = caminho.read_text(encoding="utf-8").splitlines()
    cabecalho = linhas[0].split(";")
    ids = [linha.split(";")[0] for linha in linhas[1:]]
    valores = [[int(v) for v in linha.split(";")[1:]] for linha in linhas[1:]]
    return cabecalho, ids, valores


def test_run_prepare_grava_as_ocorrencias_com_o_formato_da_binaria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-09 O dtm_contagens.csv tem as UCEs e as formas do dtm.csv."""
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    cab_bin, ids_bin, binaria = _matriz(saida / "dtm.csv")
    cab_occ, ids_occ, contagens = _matriz(saida / NOME_DTM_CONTAGENS)
    assert (cab_occ, ids_occ) == (cab_bin, ids_bin)
    assert [[int(v > 0) for v in linha] for linha in contagens] == binaria
    assert any(v > 1 for linha in contagens for v in linha)


def test_run_prepare_as_ocorrencias_somam_a_frequencia_do_forms_csv(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-09 A soma de cada coluna de ocorrências é a frequência da forma."""
    # Act
    saida = _rodar(tmp_path, monkeypatch, "--min-freq", "3")

    # Assert
    cabecalho, _, contagens = _matriz(saida / NOME_DTM_CONTAGENS)
    somas = dict(zip(cabecalho[1:], map(sum, zip(*contagens))))
    with (saida / "forms.csv").open(encoding="utf-8", newline="") as handle:
        frequencias = {linha["forme"]: int(linha["frequencia"])
                       for linha in csv.DictReader(handle, delimiter=";")}
    assert somas == frequencias


# ------------------------------------------ planilha com a coluna de texto


def _planilha(tmp_path: Path) -> Path:
    """Corpus de uma planilha com duas colunas longas: depoimento e observação."""
    corpus = tmp_path / "corpus_planilha"
    corpus.mkdir()
    linhas = ["id,grupo,depoimento,observacao_longa"]
    for i in range(1, 9):
        grupo = "g1" if i % 2 else "g2"
        linhas.append(
            f"P{i},{grupo},comida fome comida casa. comida fome comida casa.,"
            + "barulho barulho ruído silêncio vento chuva trovão " * 8
        )
    (corpus / "planilha.csv").write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return corpus


def _ocorrencias(saida: str) -> int:
    """Número de ocorrências que o KWIC imprimiu na primeira linha."""
    return int(re.search(r"(\d+) ocorrências", saida).group(1))


def test_run_prepare_text_column_escolhe_a_coluna_de_texto_da_planilha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    corpus = _planilha(tmp_path)

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus, "--text-column", "depoimento")

    # Assert
    formas = (tmp_path / "saida" / "forms.csv").read_text(encoding="utf-8")
    assert codigo == 0
    assert "comida" in formas
    assert "barulho" not in formas


@pytest.mark.parametrize(
    ("termo", "esperado"), [("comida", True), ("barulho", False)],
    ids=["palavra-do-depoimento", "palavra-da-observacao"],
)
def test_kwic_depois_da_preparacao_le_a_coluna_de_texto_escolhida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], termo: str, esperado: bool,
) -> None:
    """RNF-07 o KWIC relê a planilha pela coluna da preparação."""
    # Arrange
    _preparar(tmp_path, monkeypatch, _planilha(tmp_path),
              "--text-column", "depoimento")
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", [
        "run_kwic.py", "--prepared", str(tmp_path / "saida"), "--query", termo,
        "--mode", "exact",
    ])

    # Act
    codigo = run_kwic.main()

    # Assert
    assert codigo == 0
    assert (_ocorrencias(capsys.readouterr().out) > 0) is esperado


def test_kwic_avisa_quando_um_arquivo_do_corpus_mudou_depois_da_preparacao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-07 o KWIC avisa o arquivo mudado e segue."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    corpus = tmp_path / "corpus"
    arquivo = next(corpus.glob("*.txt"))
    arquivo.write_text("outra coisa inteira\n", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", [
        "run_kwic.py", "--prepared", str(saida), "--query", "comida",
    ])

    # Act
    codigo = run_kwic.main()

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in linha and arquivo.name in linha]
    assert codigo == 0
    assert len(avisos) == 1


# --------------------------------------------- D17: erro esperado sem traceback


@pytest.mark.parametrize(
    "caso", ["corpus-inexistente", "dicionario-sem-lexico", "expressoes-inexistente"],
)
def test_run_prepare_com_entrada_invalida_sai_com_erro_e_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], caso: str,
) -> None:
    """RNF-08 entrada inválida sai com ERRO e código 2."""
    # Arrange
    dicionario = _copiar_dicionario(tmp_path)
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_SYNTH, corpus)
    extras: list[str] = []
    if caso == "corpus-inexistente":
        corpus = tmp_path / "nao_existe"
    elif caso == "dicionario-sem-lexico":
        dicionario = tmp_path / "vazio"
        dicionario.mkdir()
    else:
        extras = ["--expressions", str(tmp_path / "nao_existe.txt")]
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(tmp_path / "saida"),
        "--dictionaries", str(dicionario), *extras,
    ])

    # Act
    codigo = run_prepare.main()

    # Assert
    captured = capsys.readouterr()
    assert codigo == 2
    assert "ERRO:" in captured.err
    assert "Traceback" not in captured.err + captured.out


def test_kwic_com_o_corpus_apagado_sai_com_erro_e_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 corpus apagado sai com ERRO e código 2."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    shutil.rmtree(tmp_path / "corpus")
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", [
        "run_kwic.py", "--prepared", str(saida), "--query", "comida",
    ])

    # Act
    codigo = run_kwic.main()

    # Assert
    captured = capsys.readouterr()
    assert codigo == 2
    assert "ERRO:" in captured.err
    assert "Traceback" not in captured.err + captured.out


# ------------------------------------------------- D18: argumento inválido


@pytest.mark.parametrize(
    ("opcao", "valor"),
    [
        ("--uce-size", "0"), ("--uce-size", "-5"),
        ("--min-freq", "0"), ("--min-freq", "-1"),
        ("--min-token-len", "-1"),
    ],
)
def test_run_prepare_com_numero_invalido_para_no_argparse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], opcao: str, valor: str,
) -> None:
    """RNF-08 número inválido para no argparse."""
    # Act
    with pytest.raises(SystemExit) as parada:
        _rodar(tmp_path, monkeypatch, opcao, valor)

    # Assert
    assert parada.value.code == 2
    assert opcao in capsys.readouterr().err


def test_run_prepare_grava_a_coluna_de_texto_e_o_hash_de_cada_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-07 o prepared.json grava a coluna e os hashes."""
    # Arrange
    corpus = _planilha(tmp_path)

    # Act
    _preparar(tmp_path, monkeypatch, corpus, "--text-column", "depoimento")

    # Assert
    info = _json(tmp_path / "saida" / "prepared.json")
    assert info["text_column"] == "depoimento"
    assert info["corpus_sha256"] == {
        "planilha.csv": manifesto.sha256_arquivo(corpus / "planilha.csv"),
    }


def test_run_prepare_sem_text_column_grava_null(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-07 sem --text-column a coluna fica null."""
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    info = _json(saida / "prepared.json")
    assert info["text_column"] is None
    assert len(info["corpus_sha256"]) == N_ARQUIVOS_DO_CORPUS


@pytest.mark.parametrize("script", [run_sentiment, run_extras],
                         ids=["sentimento", "complementares"])
def test_etapas_que_releem_o_corpus_avisam_quando_ele_mudou(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], script: ModuleType,
) -> None:
    """RNF-07 sentimento e complementares avisam o corpus mudado."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    arquivo = next((tmp_path / "corpus").glob("*.txt"))
    arquivo.write_text("outra coisa inteira\n", encoding="utf-8")
    capsys.readouterr()
    extras = ["--what", "ngrams"] if script is run_extras else []
    monkeypatch.setattr(sys, "argv", [
        f"{script.__name__}.py", "--prepared", str(saida), *extras,
    ])

    # Act
    codigo = script.main()

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in linha and arquivo.name in linha]
    assert codigo == 0
    assert len(avisos) == 1


# ------------------------------------------------ pseudonimização (RN-45)

#: Nomes base dos documentos do corpus_synth.
STEMS_DO_SYNTH: tuple[str, ...] = tuple(
    sorted(p.stem for p in CORPUS_SYNTH.glob("*.txt"))
)


def _chave(tmp_path: Path) -> Path:
    """Caminho da chave fora da saída, do corpus e de qualquer repositório."""
    return tmp_path / "guarda" / "chave_do_estudo.csv"


def test_run_prepare_pseudonimizado_grava_a_chave_e_troca_os_nomes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 Com a opção, nenhum arquivo da saída traz o nome de um documento."""
    # Arrange
    chave = _chave(tmp_path)

    # Act
    saida = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))

    # Assert
    console = capsys.readouterr().out
    texto_da_chave = chave.read_text(encoding="utf-8")
    assert texto_da_chave.startswith("# >>> AVISO: dado sensível.")
    assert "E01;ALI01.txt;\n" in texto_da_chave
    assert "O01;metadata.csv;\n" in texto_da_chave
    assert any(">>> AVISO: dado sensível" in linha and "--chave" in linha
               for linha in console.splitlines())
    # o console do run_all vira logs/ dentro da saída: o caminho fica fora
    assert "chave_do_estudo" not in console
    info = _json(saida / "prepared.json")
    assert info["pseudonimizar"] is True
    assert sorted(info["corpus_sha256"]) == [
        *(f"E{i:02d}" for i in range(1, 13)), "O01",
    ]
    for arquivo in saida.rglob("*"):
        if arquivo.is_file():
            conteudo = arquivo.read_bytes().decode("utf-8", errors="replace")
            assert not [s for s in STEMS_DO_SYNTH if s in conteudo], arquivo.name
            assert "chave_do_estudo" not in conteudo, arquivo.name


def test_run_prepare_pseudonimizado_e_reprodutivel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-45 Duas rodadas com a opção gravam a mesma matriz e a mesma chave."""
    # Arrange
    chave = _chave(tmp_path)
    primeira = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))
    dtm = (primeira / "dtm.csv").read_bytes()
    shutil.rmtree(primeira)

    # Act: a chave já existe com o mesmo conteúdo e a rodada segue
    segunda = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))

    # Assert
    assert (segunda / "dtm.csv").read_bytes() == dtm


@pytest.mark.parametrize(
    "extras",
    [
        ["--pseudonimizar"],
        ["--chave", "{raiz}/guarda/chave.csv"],
        ["--pseudonimizar", "--chave", "{raiz}/saida/chave.csv"],
        ["--pseudonimizar", "--chave", "{raiz}/corpus/chave.csv"],
        ["--pseudonimizar", "--chave", "{raiz}/repo/chave.csv"],
    ],
    ids=["sem-chave", "chave-sem-opcao", "na-saida", "no-corpus", "no-git"],
)
def test_run_prepare_recusa_a_chave_antes_de_gravar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], extras: list[str],
) -> None:
    """RN-45 RNF-08 Chave ausente ou em lugar proibido para com ERRO e código 2."""
    # Arrange
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    argumentos = [a.format(raiz=tmp_path) for a in extras]

    # Act
    saida = _rodar(tmp_path, monkeypatch, *argumentos, codigo_esperado=2)

    # Assert
    erro = capsys.readouterr().err
    assert erro.startswith("ERRO: ")
    assert "--chave" in erro
    assert not saida.exists()
    assert not list(tmp_path.rglob("chave.csv"))


def test_run_prepare_nao_sobrescreve_a_chave_de_outro_estudo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 Chave existente com outro conteúdo para a rodada antes das saídas."""
    # Arrange
    chave = _chave(tmp_path)
    chave.parent.mkdir(parents=True)
    chave.write_text("chave de outro estudo\n", encoding="utf-8")

    # Act
    saida = _rodar(
        tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave),
        codigo_esperado=2,
    )

    # Assert
    erro = capsys.readouterr().err
    assert erro.startswith("ERRO: ")
    assert "chave_do_estudo" not in erro
    assert chave.read_text(encoding="utf-8") == "chave de outro estudo\n"
    assert not (saida / "prepared.json").exists()
    assert not (saida / "corpus_iramuteq.txt").exists()


def test_etapa_que_rele_o_corpus_pseudonimizado_recebe_os_codigos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-45 O sentimento relê o corpus e grava os códigos, sem os nomes."""
    # Arrange
    chave = _chave(tmp_path)
    saida = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))
    monkeypatch.setattr(sys, "argv", ["run_sentiment.py", "--prepared", str(saida)])

    # Act
    codigo = run_sentiment.main()

    # Assert
    assert codigo == 0
    textos = [a.read_text(encoding="utf-8") for a in (saida / "sentiment").rglob("*")
              if a.is_file() and a.suffix in (".csv", ".json")]
    assert any("E01" in texto for texto in textos)
    assert not [s for texto in textos for s in STEMS_DO_SYNTH if s in texto]


def test_etapa_pseudonimizada_avisa_o_corpus_mudado_pelo_codigo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 RNF-07 O aviso de corpus mudado continua, citando o código."""
    # Arrange
    chave = _chave(tmp_path)
    saida = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))
    (tmp_path / "corpus" / "ALI01.txt").write_text("outra coisa\n", encoding="utf-8")
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["run_sentiment.py", "--prepared", str(saida)])

    # Act
    codigo = run_sentiment.main()

    # Assert
    avisos = [linha for linha in capsys.readouterr().out.splitlines()
              if ">>> AVISO" in linha and "corpus mudou" in linha]
    assert codigo == 0
    assert len(avisos) == 1
    assert "alterados: E01" in avisos[0]
    assert "ALI01" not in avisos[0]


@pytest.mark.parametrize(
    "script", [run_sentiment, run_kwic, run_extras],
    ids=["sentimento", "kwic", "complementares"],
)
def test_etapa_pseudonimizada_para_quando_o_corpus_ganha_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], script: ModuleType,
) -> None:
    """RN-45 RNF-08 Arquivo novo desloca os códigos: ERRO e código 2, sem saída."""
    # Arrange
    chave = _chave(tmp_path)
    saida = _rodar(tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave))
    antes = {p for p in saida.rglob("*")}
    (tmp_path / "corpus" / "AAA_novo.txt").write_text("comida nova\n", encoding="utf-8")
    capsys.readouterr()
    extras = {run_extras: ["--what", "ngrams"], run_kwic: ["--query", "comida"]}
    monkeypatch.setattr(sys, "argv", [
        f"{script.__name__}.py", "--prepared", str(saida),
        *extras.get(script, []),
    ])

    # Act
    codigo = script.main()

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ")
    assert "Refaça a preparação" in erro
    assert "AAA_novo" not in erro
    novos = {p for p in saida.rglob("*")} - antes
    assert not [p for p in novos if p.is_file()]


def test_run_prepare_sem_permissao_na_pasta_da_chave_sai_com_erro_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 RNF-08 OSError ao gravar a chave sai com ERRO, sem o caminho."""
    # Arrange
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        pytest.skip("como root, a permissão da pasta não impede a gravação")
    trancada = tmp_path / "trancada"
    trancada.mkdir()
    trancada.chmod(0o555)
    chave = trancada / "segredo_chave.csv"

    # Act
    try:
        saida = _rodar(
            tmp_path, monkeypatch, "--pseudonimizar", "--chave", str(chave),
            codigo_esperado=2,
        )
    finally:
        trancada.chmod(0o755)

    # Assert
    capturado = capsys.readouterr()
    assert capturado.err.startswith("ERRO: ")
    assert "segredo_chave" not in capturado.err + capturado.out
    assert not (saida / "prepared.json").exists()


# ------------------------------------------- o que entrou e o que ficou de fora


def _corpus_de_textos(tmp_path: Path, textos: dict[str, str | bytes]) -> Path:
    """Grava uma pasta de corpus com os arquivos dados."""
    corpus = tmp_path / "corpus_de_textos"
    corpus.mkdir()
    for nome, texto in textos.items():
        dados = texto if isinstance(texto, bytes) else texto.encode("utf-8")
        (corpus / nome).write_bytes(dados)
    return corpus


def _avisos_do_console(console: str) -> list[str]:
    """Avisos do console, sem o marcador."""
    return [linha.strip().removeprefix(">>> AVISO: ")
            for linha in console.splitlines() if ">>> AVISO" in linha]


def _avisos_do_manifesto(tmp_path: Path) -> list[str]:
    caminho = tmp_path / "saida" / manifesto.NOME_MANIFESTO_PREPARACAO
    return _json(caminho)["avisos"]


def test_run_prepare_conta_os_turnos_retirados(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 O console diz quantos turnos saíram e de quantos documentos."""
    # Arrange
    textos = {f"e{i}.txt": "Moderador:\nPergunta.\nMãe 1:\nA comida é boa.\n"
              for i in range(4)}
    corpus = _corpus_de_textos(tmp_path, {**textos, "e9.txt": "A comida é boa.\n"})

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    console = capsys.readouterr().out
    assert codigo == 0
    assert "turnos retirados: 4, em 4 de 5 documentos" in console
    assert _avisos_do_console(console) == []
    textos_das_uces = (tmp_path / "saida" / "uce_texts.csv").read_text("utf-8")
    assert "Pergunta" not in textos_das_uces


def test_run_prepare_avisa_o_rotulo_que_nao_foi_reconhecido(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 A fala que ficou vai ao console e ao manifesto, sem nome nem texto."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, {
        f"zqdoc{i}.txt": "[00:01] Moderador: zqpergunta.\nMãe: A comida é boa.\n"
        for i in range(4)
    })

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    avisos = _avisos_do_console(capsys.readouterr().out)
    assert len(avisos) == 1
    assert "4 linhas em 4 documentos" in avisos[0]
    assert "zq" not in avisos[0]
    assert _avisos_do_manifesto(tmp_path) == avisos


def test_run_prepare_diz_que_o_filtro_de_turnos_nao_vale_em_planilha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 A planilha não passa pelo filtro, e o rótulo que ficou é avisado."""
    # Arrange
    linhas = "".join(f"r{i};A comida é boa.\n" for i in range(4))
    corpus = _corpus_de_textos(tmp_path, {
        "r.csv": f"id;texto\n{linhas}r9;Moderador: a comida é boa?\n"})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    console = capsys.readouterr().out
    assert "o filtro de turnos não se aplica" in console
    assert "turnos retirados" not in console
    (aviso,) = _avisos_do_console(console)
    assert "1 linha em 1 documento" in aviso


def test_run_prepare_com_saida_que_e_arquivo_sai_com_erro_e_codigo_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --out que já é um arquivo para sem traceback."""
    # Arrange
    (tmp_path / "saida").write_text("nota", encoding="utf-8")

    # Act
    codigo = _preparar(tmp_path, monkeypatch, CORPUS_SYNTH)

    # Assert
    assert codigo == 2
    assert "ERRO: --out" in capsys.readouterr().err
    assert (tmp_path / "saida").read_text(encoding="utf-8") == "nota"


def test_run_prepare_avisa_o_documento_sem_texto(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 O arquivo vazio e o que ficou vazio no filtro são contados."""
    # Arrange
    textos = {f"e{i}.txt": "A comida é boa.\n" for i in range(4)}
    corpus = _corpus_de_textos(
        tmp_path, {**textos, "zq1.txt": "", "zq2.txt": "Moderador: Pergunta.\n"})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    perda, aviso = _avisos_do_console(capsys.readouterr().out)
    assert "metade" in perda
    assert "2 de 6 documentos" in aviso
    assert "zq" not in perda + aviso
    assert _avisos_do_manifesto(tmp_path) == [perda, aviso]


def test_run_prepare_grava_a_coluna_detectada_so_com_planilha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 O prepared.json diz a coluna escolhida, e o console não."""
    # Arrange
    linhas = "".join(f"r{i};A comida é boa.\n" for i in range(4))
    corpus = _corpus_de_textos(tmp_path, {"r.csv": f"cod;zqrelato\n{linhas}"})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    info = _json(tmp_path / "saida" / "prepared.json")
    assert info["text_column"] is None
    assert info["text_columns_detected"] == ["zqrelato"]
    assert "zqrelato" not in capsys.readouterr().out


def test_run_prepare_sem_planilha_nao_grava_a_coluna_detectada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _rodar(tmp_path, monkeypatch)

    assert "text_columns_detected" not in _json(saida / "prepared.json")


def test_run_prepare_conta_a_limpeza_na_auditoria(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-30 A auditoria conta os turnos e o que a limpeza tirou da fala."""
    # Arrange
    texto = "Moderador: Oi.\nMãe: Fui participante. A comida (de casa) é boa.\n"
    corpus = _corpus_de_textos(tmp_path, {f"e{i}.txt": texto for i in range(4)})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    auditoria = _json(tmp_path / "saida" / auditoria_preparo.NOME_ARQUIVO_AUDITORIA)
    assert auditoria["limpeza"] == {
        "documentos_de_texto": 4, "turnos_retirados": 4,
        "palavras_do_texto": 36, "palavras_retiradas": 4,
        "documentos_com_perda_grande": 0,
        "rotulos_que_ficaram": 0, "rotulos_que_sairam": 0,
        "rotulos_em_duvida": 0, "linhas_curtas_que_ficaram": 0,
        "turnos_com_mais_de_um_paragrafo": 0,
        "trechos_entre_parenteses": 4, "palavras_entre_parenteses": 8,
        "marcas_de_transcricao": 0, "rotulos_no_texto": 4,
    }


def _turnos_gravados(tmp_path: Path) -> list[list[str]]:
    """Linhas do ``turnos_retirados.csv``, com o cabeçalho."""
    caminho = tmp_path / "saida" / run_prepare.ARQUIVO_DOS_TURNOS
    with caminho.open(encoding="utf-8", newline="") as arquivo:
        return list(csv.reader(arquivo, delimiter=";"))


#: Documentos com turno retirado, com fala em várias linhas, ``;`` e aspas.
TEXTOS_COM_TURNOS: dict[str, str] = {
    "b.txt": 'Moderador:\nE a zqcomida;\n\n"boa" ou ruim?\nMãe 1:\nA comida é boa.\n',
    "a.txt": "Moderador: Vamos zqfalar.\nMãe: Ela come.\nModeradora 2:\nSó?\n",
    "c.txt": "A comida é boa e ela come.\n",
    "d.txt": "A comida é boa.\n",
}


def test_run_prepare_grava_o_texto_dos_turnos_retirados(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 O pesquisador lê o que saiu, e o texto fica só nesse arquivo."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, TEXTOS_COM_TURNOS)

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    assert codigo == 0
    assert _turnos_gravados(tmp_path) == [
        ["documento", "rotulo", "texto"],
        ["a", "Moderador", "Vamos zqfalar."],
        ["a", "Moderadora 2", "Só?"],
        ["b", "Moderador", 'E a zqcomida; "boa" ou ruim?'],
    ]
    console = capsys.readouterr().out
    assert "das palavras). Leia o que saiu em turnos_retirados.csv." in console
    linha = ("      1 turno tem mais de um parágrafo. Se um participante responde "
             "sem rótulo, a fala dele saiu junto: confira no arquivo.")
    assert linha in console.splitlines()
    saida = tmp_path / "saida"
    auditoria = _json(saida / auditoria_preparo.NOME_ARQUIVO_AUDITORIA)
    assert auditoria["limpeza"]["turnos_com_mais_de_um_paragrafo"] == 1
    assert "zq" not in console
    com_texto = [arquivo.name for arquivo in saida.iterdir()
                 if b"zqcomida" in arquivo.read_bytes()]
    assert com_texto == [run_prepare.ARQUIVO_DOS_TURNOS]


def test_run_prepare_sem_turno_apaga_o_arquivo_anterior(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 O arquivo é sempre da preparação que está na pasta."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, TEXTOS_COM_TURNOS)
    _preparar(tmp_path, monkeypatch, corpus)
    antigo = tmp_path / "saida" / run_prepare.ARQUIVO_DOS_TURNOS
    assert antigo.exists()
    capsys.readouterr()

    # Act
    _preparar(tmp_path, monkeypatch, corpus, "--keep-all-speakers")

    # Assert
    assert not antigo.exists()
    assert run_prepare.ARQUIVO_DOS_TURNOS not in capsys.readouterr().out


def test_run_prepare_sem_turno_retirado_nao_cita_o_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 Sem turno retirado, não há arquivo nem convite para ler."""
    # Act
    saida = _rodar(tmp_path, monkeypatch)

    # Assert
    assert not (saida / run_prepare.ARQUIVO_DOS_TURNOS).exists()
    assert run_prepare.ARQUIVO_DOS_TURNOS not in capsys.readouterr().out


def test_run_prepare_que_falha_mantem_os_turnos_anteriores(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-47 A preparação que para não muda a pasta, nem esse arquivo."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, TEXTOS_COM_TURNOS)
    _preparar(tmp_path, monkeypatch, corpus)
    antes = _turnos_gravados(tmp_path)

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus, "--min-freq", "999")

    # Assert
    assert codigo == 2
    assert _turnos_gravados(tmp_path) == antes


def test_run_prepare_pseudonimizado_grava_o_codigo_nos_turnos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RN-45 A coluna do documento traz o código, não o nome do arquivo."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, TEXTOS_COM_TURNOS)

    # Act
    _preparar(tmp_path, monkeypatch, corpus, "--pseudonimizar",
              "--chave", str(_chave(tmp_path)))

    # Assert
    documentos = [linha[0] for linha in _turnos_gravados(tmp_path)[1:]]
    ucis = _json(tmp_path / "saida" / "prepared.json")["n_uci"]
    assert ucis == 4
    assert documentos == ["E01", "E01", "E02"]


def _gravar_analise(saida: Path) -> None:
    """Põe na saída a CHD da preparação que está nela, com o manifesto."""
    (saida / "chd").mkdir(exist_ok=True)
    (saida / "chd" / "chd_classes.csv").write_text("x\n", encoding="utf-8")
    preparacao = _json(saida / "manifesto_prepare.json")
    (saida / "chd" / "manifesto_chd.json").write_text(json.dumps({
        "data": preparacao["data"],
        manifesto.CHAVE_PREPARACAO: preparacao[manifesto.CHAVE_IMPRESSAO],
        manifesto.CHAVE_PREPARACAO_DESDE: preparacao["data"],
    }), encoding="utf-8")


def _tirar_impressao(saida: Path) -> None:
    """Deixa os manifestos da saída como os da versão anterior à impressão."""
    for caminho in saida.rglob("manifesto_*.json"):
        conteudo = _json(caminho)
        for chave in (manifesto.CHAVE_IMPRESSAO, manifesto.CHAVE_IMPRESSAO_DESDE,
                      manifesto.CHAVE_PREPARACAO, manifesto.CHAVE_PREPARACAO_DESDE):
            conteudo.pop(chave, None)
        caminho.write_text(json.dumps(conteudo), encoding="utf-8")


def _envelhecer(saida: Path, segundos: int = 60) -> None:
    """Recua a data dos manifestos da saída, porque eles guardam até o segundo."""
    for caminho in saida.rglob("manifesto_*.json"):
        conteudo = _json(caminho)
        for chave in {"data", manifesto.CHAVE_PREPARACAO_DESDE} & set(conteudo):
            data = datetime.fromisoformat(conteudo[chave])
            conteudo[chave] = (data - timedelta(seconds=segundos)).isoformat()
        caminho.write_text(json.dumps(conteudo), encoding="utf-8")


def test_run_prepare_avisa_as_etapas_de_outra_preparacao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-07 A análise que ficou velha é avisada pelo nome da etapa."""
    # Arrange
    _gravar_analise(_rodar(tmp_path, monkeypatch))
    capsys.readouterr()

    # Act
    _rodar(tmp_path, monkeypatch, "--uce-size", "15")

    # Assert
    (aviso,) = _avisos_do_console(capsys.readouterr().out)
    assert "conferir: chd." in aviso
    assert _avisos_do_manifesto(tmp_path) == [aviso]


def test_run_prepare_repete_o_aviso_enquanto_a_etapa_for_velha(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 A segunda preparação igual não esconde a CHD da matriz antiga."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    _envelhecer(saida)
    _rodar(tmp_path, monkeypatch, "--uce-size", "15")
    _envelhecer(saida, 30)
    capsys.readouterr()

    # Act
    _rodar(tmp_path, monkeypatch, "--uce-size", "15")

    # Assert
    (aviso,) = _avisos_do_console(capsys.readouterr().out)
    assert "conferir: chd." in aviso
    assert _avisos_do_manifesto(tmp_path) == [aviso]


def test_run_prepare_igual_mantem_a_etapa_e_o_relatorio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Preparar de novo sem mudar nada não tira a etapa nem o relatório."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    (saida / "report.html").write_text("x", encoding="utf-8")
    _envelhecer(saida)
    os.utime(saida / "report.html", (time.time() - 30,) * 2)
    primeira = _json(saida / manifesto.NOME_MANIFESTO_PREPARACAO)
    capsys.readouterr()

    # Act: duas vezes, porque a data da primeira tem de seguir para a terceira
    _rodar(tmp_path, monkeypatch)
    console = capsys.readouterr().out
    _rodar(tmp_path, monkeypatch)

    # Assert
    ultima = _json(saida / manifesto.NOME_MANIFESTO_PREPARACAO)
    (chd,) = situacao_etapas.situar_etapas(saida)
    assert _avisos_do_console(console) == []
    assert "continuam valendo: chd, report." in console
    assert _avisos_do_manifesto(tmp_path) == []
    assert chd.situacao == situacao_etapas.ATUAL
    assert not situacao_etapas.e_de_preparacao_anterior(saida / "report.html", saida)
    assert ultima[manifesto.CHAVE_IMPRESSAO] == primeira[manifesto.CHAVE_IMPRESSAO]
    assert ultima[manifesto.CHAVE_IMPRESSAO_DESDE] == primeira["data"]


def test_run_prepare_igual_sobre_pasta_sem_impressao_vai_pela_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 Na pasta de versão anterior, a etapa precisa rodar de novo."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    _envelhecer(saida)
    _tirar_impressao(saida)
    capsys.readouterr()

    # Act
    _rodar(tmp_path, monkeypatch)

    # Assert
    console = capsys.readouterr().out
    (chd,) = situacao_etapas.situar_etapas(saida)
    assert _avisos_do_console(console) == []
    assert "deixa de fora as etapas de antes até rodarem de novo: chd." in console
    assert chd.situacao == situacao_etapas.DESATUALIZADA


def test_run_prepare_muda_a_impressao_com_a_lista_sem_mudar_a_matriz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-06 A stopword que não está no corpus muda a lista, e a etapa sai."""
    # Arrange
    lista = tmp_path / "vazias.txt"
    lista.write_text("zzsonda\n", encoding="utf-8")
    saida = _rodar(tmp_path, monkeypatch, "--stopwords", str(lista))
    _gravar_analise(saida)
    matriz = (saida / "dtm.csv").read_bytes()
    lista.write_text("zzsonda\nzzoutra\n", encoding="utf-8")
    capsys.readouterr()

    # Act
    _rodar(tmp_path, monkeypatch, "--stopwords", str(lista))

    # Assert
    (aviso,) = [a for a in _avisos_do_console(capsys.readouterr().out)
                if "outra preparação" in a]
    assert "conferir: chd." in aviso
    assert (saida / "dtm.csv").read_bytes() == matriz


def test_run_prepare_muda_a_impressao_com_o_lexique_sem_mudar_a_matriz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A palavra nova que não está no corpus muda só o dicionário."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    primeira = _json(saida / manifesto.NOME_MANIFESTO_PREPARACAO)
    info = _json(saida / "prepared.json")
    lexique = Path(info["dictionaries"]) / "lexique_pt.txt"
    conteudo = lexique.read_text(encoding="utf-8")
    matriz = (saida / "dtm.csv").read_bytes()
    campos = conteudo.splitlines()[-1].split("\t")
    lexique.write_text(conteudo + "\t".join(["zzsonda", *campos[1:]]) + "\n",
                       encoding="utf-8")

    # Act: a mesma linha de comando, porque o _rodar copia o dicionário de novo
    assert run_prepare.main() == 0

    # Assert
    ultima = _json(saida / manifesto.NOME_MANIFESTO_PREPARACAO)
    assert (saida / "dtm.csv").read_bytes() == matriz
    assert ultima[manifesto.CHAVE_IMPRESSAO] != primeira[manifesto.CHAVE_IMPRESSAO]


def test_run_prepare_da_a_mesma_impressao_em_pastas_diferentes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-02 A impressão não depende da pasta, e a data da primeira não entra."""
    # Act
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    dados = [_json(_rodar(tmp_path / nome, monkeypatch)
                   / manifesto.NOME_MANIFESTO_PREPARACAO) for nome in "ab"]

    # Assert
    impressoes = {d[manifesto.CHAVE_IMPRESSAO] for d in dados}
    assert len(impressoes) == 1 and len(impressoes.pop()) == 64
    assert all(manifesto.CHAVE_IMPRESSAO_DESDE not in d for d in dados)


@pytest.mark.parametrize("onde", ["export_for_r", "registrar_etapa_cli"])
def test_run_prepare_interrompida_nao_deixa_pasta_que_pareca_pronta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, onde: str,
) -> None:
    """RNF-06 Parada no meio da gravação ou logo antes do manifesto."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    relatorio = saida / "report.html"
    relatorio.write_text("x", encoding="utf-8")

    def parar(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    # Act
    with monkeypatch.context() as contexto, pytest.raises(KeyboardInterrupt):
        contexto.setattr(
            run_prepare if onde == "export_for_r" else manifesto, onde, parar)
        _rodar(tmp_path, contexto)

    # Assert
    assert (saida / "prepared.json").exists() is (onde != "export_for_r")
    (chd,) = situacao_etapas.situar_etapas(saida)
    assert chd.situacao == situacao_etapas.DESATUALIZADA
    assert "Rode de novo o run_prepare.py" in situacao_etapas.descrever(chd)
    assert situacao_etapas.e_de_preparacao_anterior(relatorio, saida)
    with pytest.raises(PastaPreparadaError, match=r"run_prepare\.py"):
        ler_pasta_preparada(saida)

    # Act: a mesma preparação, agora até o fim
    _rodar(tmp_path, monkeypatch)

    # Assert
    (chd,) = situacao_etapas.situar_etapas(saida)
    assert chd.situacao == situacao_etapas.ATUAL


def test_run_prepare_igual_a_antes_da_interrompida_nao_tira_arquivo_da_etapa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 A etapa volta a valer inteira, e o que é de antes dela não volta."""
    # Arrange: a CHD de uma hora atrás e a preparação que se perdeu no meio
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    _envelhecer(saida, 3600)
    tabela = saida / "chd" / "chd_classes.csv"
    os.utime(tabela, (time.time() - 3500,) * 2)
    sobra = saida / "chd" / "chd_dendrogram_afc.png"
    sobra.write_bytes(b"x")
    os.utime(sobra, (time.time() - 3700,) * 2)
    solto = saida / "simi" / "simi_graph.png"
    solto.parent.mkdir()
    solto.write_bytes(b"x")
    os.utime(solto, (time.time() - 3700,) * 2)
    (saida / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()

    # Act
    _rodar(tmp_path, monkeypatch)

    # Assert
    assert not situacao_etapas.e_de_preparacao_anterior(tabela, saida)
    assert situacao_etapas.e_de_preparacao_anterior(sobra, saida)
    assert situacao_etapas.e_de_preparacao_anterior(solto, saida)


def test_run_prepare_que_falha_antes_de_gravar_nao_toca_na_pasta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-06 O erro no corpus ou na lista vem antes da primeira gravação."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    antes = {p: p.read_bytes() for p in saida.rglob("*") if p.is_file()}

    # Act
    _rodar(tmp_path, monkeypatch, "--stopwords", str(tmp_path / "nao_existe.txt"),
           codigo_esperado=2)

    # Assert
    assert {p: p.read_bytes() for p in saida.rglob("*") if p.is_file()} == antes


@pytest.mark.parametrize("com_codigo", [True, False])
def test_run_prepare_pseudonimizada_depois_de_interrompida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, com_codigo: bool,
) -> None:
    """RN-45 Sem o prepared.json, vale o que a análise registrou do corpus."""
    # Arrange
    opcoes = ("--pseudonimizar", "--chave", str(tmp_path / "chave.csv"))
    saida = _rodar(tmp_path, monkeypatch, *opcoes)
    _gravar_analise(saida)
    da_chd = saida / "chd" / "manifesto_chd.json"
    da_chd.write_text(json.dumps({
        **_json(da_chd), "corpus": {"pseudonimizar": com_codigo}}), encoding="utf-8")
    (saida / "prepared.json").unlink()
    (saida / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()

    # Act and assert
    _rodar(tmp_path, monkeypatch, *opcoes, codigo_esperado=0 if com_codigo else 2)


def test_run_prepare_pseudonimizada_recusa_pasta_com_analise_de_nome_real(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-45 O nome real ficaria nos arquivos antigos, então a preparação para."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    antes = (saida / "prepared.json").read_bytes()
    opcoes = ("--pseudonimizar", "--chave", str(tmp_path / "chave.csv"))
    capsys.readouterr()

    # Act
    _rodar(tmp_path, monkeypatch, *opcoes, codigo_esperado=2)

    # Assert
    assert "chd" in capsys.readouterr().err
    assert (saida / "prepared.json").read_bytes() == antes
    assert not (tmp_path / "chave.csv").exists()


def test_run_prepare_pseudonimizada_aceita_pasta_ja_pseudonimizada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    opcoes = ("--pseudonimizar", "--chave", str(tmp_path / "chave.csv"))
    _gravar_analise(_rodar(tmp_path, monkeypatch, *opcoes))

    _rodar(tmp_path, monkeypatch, *opcoes)


def test_run_prepare_recusa_a_saida_na_pasta_do_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 --out igual ao corpus para antes de gravar."""
    # Arrange
    corpus = tmp_path / "saida"
    shutil.copytree(CORPUS_SYNTH, corpus)
    antes = {p.name for p in corpus.iterdir()}

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    assert codigo == 2
    assert "ERRO: --out" in capsys.readouterr().err
    assert {p.name for p in corpus.iterdir()} == antes


@pytest.mark.parametrize("opcao", ["stopwords", "synonyms", "expressions"])
def test_run_prepare_recusa_lista_na_pasta_do_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], opcao: str,
) -> None:
    """RNF-08 A lista dentro do corpus viraria documento."""
    # Arrange
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_SYNTH, corpus)
    (corpus / "lista.txt").write_text("a;b\n", encoding="utf-8")

    # Act
    codigo = _preparar(
        tmp_path, monkeypatch, corpus, f"--{opcao}", str(corpus / "lista.txt"))

    # Assert
    assert codigo == 2
    assert f"ERRO: --{opcao}" in capsys.readouterr().err
    assert not (tmp_path / "saida").exists()


def test_run_prepare_aceita_lista_em_subpasta_do_corpus(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RNF-08 A subpasta não é lida, então a lista não vira documento."""
    # Arrange
    corpus = tmp_path / "corpus"
    shutil.copytree(CORPUS_SYNTH, corpus)
    (corpus / "cfg").mkdir()
    (corpus / "cfg" / "stop.txt").write_text("muito\n", encoding="utf-8")

    # Act / Assert
    assert _preparar(
        tmp_path, monkeypatch, corpus, "--stopwords", str(corpus / "cfg" / "stop.txt"),
    ) == 0


def test_run_prepare_recusa_a_saida_no_corpus_com_outra_caixa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 No disco sem diferença de caixa, SAIDA e saida são a mesma pasta."""
    # Arrange
    corpus = tmp_path / "SAIDA"
    shutil.copytree(CORPUS_SYNTH, corpus)
    if not (tmp_path / "saida").exists():
        pytest.skip("o disco diferencia maiúscula de minúscula")

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    assert codigo == 2
    assert "ERRO: --out" in capsys.readouterr().err


def test_run_prepare_recusa_variavel_com_nome_reservado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RNF-08 A coluna do metadata.csv com nome do pipeline para."""
    # Arrange
    corpus = _corpus_de_textos(tmp_path, {
        "a.txt": "A comida é boa.", "metadata.csv": "file;n_tokens\na.txt;3\n"})

    # Act / Assert
    assert _preparar(tmp_path, monkeypatch, corpus) == 2
    assert "n_tokens" in capsys.readouterr().err


def test_run_prepare_avisa_a_lista_sem_efeito(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-30 O arquivo de sinônimos sem nenhum par vai ao console e ao manifesto."""
    # Arrange
    lista = tmp_path / "sinonimos.csv"
    lista.write_text("variante,canonico\nzqa;zqb\n", encoding="utf-8")

    # Act
    _rodar(tmp_path, monkeypatch, "--synonyms", str(lista))

    # Assert
    console = capsys.readouterr().out
    (aviso,) = _avisos_do_console(console)
    assert "sinônimos: 0 lidos, 1 linha de fora." in console
    assert "--synonyms" in aviso
    assert "zq" not in aviso
    assert _avisos_do_manifesto(tmp_path) == [aviso]


def test_run_prepare_grava_o_prefixo_em_minusculas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _rodar(tmp_path, monkeypatch, "--anon-prefix", "ANON")

    assert _json(saida / "prepared.json")["preprocess"]["anon_prefix"] == "anon"


def test_run_prepare_guarda_a_fala_depois_da_frase_com_dois_pontos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 A fala do participante fica, com aviso e contagem na auditoria."""
    # Arrange
    texto = ("Moderador:\nComo foi?\nMãe do paciente:\nO enjoo atrapalha.\n"
             "Coordenadora do setor: E a comida?\nMãe: A comida é boa.\n")
    corpus = _corpus_de_textos(tmp_path, {f"e{i}.txt": texto for i in range(4)})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    avisos = _avisos_do_console(capsys.readouterr().out)
    assert any("4 linhas em 4 documentos" in a and "ficaram no texto" in a
               for a in avisos)
    assert any("4 turnos em 4 documentos" in a for a in avisos)
    assert not any("paciente" in a or "setor" in a for a in avisos)
    assert avisos == _avisos_do_manifesto(tmp_path)
    limpeza = _json(
        tmp_path / "saida" / auditoria_preparo.NOME_ARQUIVO_AUDITORIA)["limpeza"]
    assert limpeza["linhas_curtas_que_ficaram"] == 4
    assert limpeza["rotulos_em_duvida"] == 4
    assert "enjoo" in (tmp_path / "saida" / "uce_texts.csv").read_text("utf-8")


def test_run_prepare_avisa_o_documento_que_perde_mais_da_metade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 A parte das palavras retiradas sai no console, com o limite."""
    # Arrange: metade exata das palavras não passa do limite
    meio = "Moderador: um dois três quatro\nMãe: a comida é boa.\n"
    muito = "Moderador: um dois três quatro cinco seis\nMãe: comida boa.\n"
    corpus = _corpus_de_textos(
        tmp_path, {"a.txt": meio, "b.txt": meio, "c.txt": meio, "d.txt": muito})

    # Act
    _preparar(tmp_path, monkeypatch, corpus)

    # Assert: 18 de 32 palavras, sem contar os rótulos
    console = capsys.readouterr().out
    assert "turnos retirados: 4, em 4 de 4 documentos (56% das palavras). " in console
    (aviso,) = _avisos_do_console(console)
    assert "1 de 4 documentos" in aviso and "metade" in aviso


def test_run_prepare_que_para_nao_muda_a_pasta_com_resultados(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 O corpus pequeno demais para antes da primeira gravação."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)
    corpus = _corpus_de_textos(tmp_path, {"a.txt": "A comida é boa."})

    def hashes() -> dict[str, str]:
        return {
            str(p.relative_to(saida)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in saida.rglob("*") if p.is_file()
        }

    antes = hashes()

    # Act
    codigo = _preparar(tmp_path, monkeypatch, corpus)

    # Assert
    assert codigo == 2
    assert "ERRO: Apenas 1 UCEs" in capsys.readouterr().err
    assert hashes() == antes


def test_run_prepare_sem_manifesto_nao_deixa_a_etapa_antiga_como_atual(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """RN-47 O manifesto antigo sai antes da matriz nova, e a rodada seguinte avisa."""
    # Arrange
    saida = _rodar(tmp_path, monkeypatch)
    _gravar_analise(saida)

    def falha(*args: object, **kwargs: object) -> None:
        raise ManifestoError("disco cheio")

    with monkeypatch.context() as contexto:
        contexto.setattr(manifesto, "registrar_etapa", falha)
        _rodar(tmp_path, contexto, "--uce-size", "15", codigo_esperado=4)

    # Assert
    (chd,) = situacao_etapas.situar_etapas(saida)
    assert chd.situacao == situacao_etapas.DESATUALIZADA
    capsys.readouterr()

    # Act: a mesma preparação, agora com o manifesto
    _rodar(tmp_path, monkeypatch, "--uce-size", "15")

    # Assert
    (aviso,) = _avisos_do_console(capsys.readouterr().out)
    assert "conferir: chd." in aviso
