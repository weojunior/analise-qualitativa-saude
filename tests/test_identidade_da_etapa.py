# Requisitos: RNF-06, RNF-02, RNF-08
"""Testes da identidade da etapa: de que preparação ela é e se terminou.

Cada etapa do ``PASTA_DA_ETAPA`` roda sobre a cópia da pasta preparada (fixture
``preparada`` do ``conftest.py``), sem o R. As emoções usam um R falso, e os
embeddings, o codificador falso.
"""

from __future__ import annotations

import csv
import importlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import pytest

import report
import run_afc_spec
import run_embeddings
import run_emotions
import run_extras
import run_lda
import run_prepare
from conftest import CORPUS_SYNTH, CodificadorFalso
from labiialex_pipeline import manifesto, situacao_etapas
from labiialex_pipeline.situacao_etapas import ATUAL, DESATUALIZADA, INCOMPLETA

LEXICO_NRC_FALSO = "palavra;sentimento\nnáusea;disgust\n"


class Caso(NamedTuple):
    """Uma etapa: o que a roda, o que ela recusa e a variante do manifesto."""

    certo: str
    recusado: str
    variante: str | None = None


CASOS: dict[str, Caso] = {
    "chd": Caso("--n-classes 3", "--mincl -1"),
    "afc_spec": Caso("", "--variables nao_existe"),
    "simi": Caso("--top 20 --layout spring", "--top 20 --palavra nao_existe"),
    "lda": Caso("--k 2 --level uce", "--k 0"),
    "labbe": Caso("--by tema", "--by nao_existe"),
    "emotions": Caso("", "--variables nao_existe"),
    "extras": Caso("--what conceitos --conceitos {conceitos}",
                   "--what conceitos --conceitos nao_existe.csv", "conceitos"),
    "kwic": Caso("--query comida", "--query comida --mode nao_existe",
                 "comida_lemma"),
    "saturation": Caso("--runs 1 --n-classes 2", "--runs 1 --thematic-k 99"),
    "sentiment": Caso("", "--lexicon nao_existe.csv"),
    "embeddings": Caso("--k 2", "--k 0"),
    "janela": Caso("--termos comida --tamanho 20 --passo 10",
                   "--termos comida --tamanho 10 --passo 20"),
    "explorador": Caso("", "--opcao-que-nao-existe"),
}
#: Uma chamada de cada subcomando do extras e a variante do manifesto dela.
SUBCOMANDOS: dict[str, tuple[str, str]] = {
    "wordcloud": ("--what wordcloud", "wordcloud"),
    "ngrams": ("--what ngrams", "ngrams_n2"),
    "ngram_net": ("--what ngram_net", "ngram_net_n2_frequencia"),
    "wordtree": ("--what wordtree --query comida", "wordtree_comida_both"),
    "wordtree_right": ("--what wordtree --query comida --direction right",
                       "wordtree_comida_right"),
    "heatmap": ("--what heatmap", "heatmap"),
    "yake": ("--what yake", "yake_n2"),
    "corpus_colorido": ("--what corpus_colorido", "corpus_colorido"),
    "associacoes": ("--what associacoes --query comida", "associacoes_comida"),
    "expressoes": ("--what expressoes", "expressoes_candidatas"),
    "resumo": ("--what resumo", "resumo"),
    "keyness": ("--what keyness --classe 1", "keyness_classe_1"),
    "ppmi": ("--what ppmi", "ppmi_pares"),
    "mapa_tematico": ("--what mapa_tematico", "mapa_tematico"),
    "nuvem_classes": ("--what nuvem_classes", "nuvem_classes"),
}


@pytest.fixture()
def pasta(preparada: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta preparada, com o R das emoções e o codificador trocados."""

    def r_das_emocoes(_script: Path, lexico: Path, versao: Path) -> object:
        Path(lexico).write_text(LEXICO_NRC_FALSO, encoding="utf-8")
        Path(versao).write_text("1.0.7\n", encoding="utf-8")
        return subprocess.CompletedProcess(["Rscript"], 0, "ok", "")

    monkeypatch.setattr(run_emotions, "run_rscript", r_das_emocoes)
    monkeypatch.setattr(run_embeddings, "carregar_codificador",
                        lambda pasta, threads: CodificadorFalso(12))
    return preparada


@pytest.fixture()
def conceitos(tmp_path: Path) -> Path:
    """Dicionário de conceitos com duas formas do corpus sintético."""
    caminho = tmp_path / "conceitos.csv"
    caminho.write_text("conceito;termo\nalimento;comida\nsintoma;dor\n",
                       encoding="utf-8")
    return caminho


def _rodar(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, etapa: str, opcoes: str,
) -> int:
    """Roda o ``main()`` da etapa e devolve o código, também o do argparse."""
    modulo = importlib.import_module(f"run_{etapa}")
    monkeypatch.setattr(sys, "argv", [
        f"run_{etapa}.py", "--prepared", str(pasta), *opcoes.split()])
    try:
        return modulo.main()
    except SystemExit as fim:
        return int(fim.code or 0)


def _situacao(pasta: Path, etapa: str, variante: str | None = None) -> str:
    """Situação da etapa e variante na pasta."""
    return next(s.situacao for s in situacao_etapas.situar_etapas(pasta)
                if (s.etapa, s.variante) == (etapa, variante))


def _interromper(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, etapa: str, opcoes: str,
) -> None:
    """Roda a etapa com um Ctrl+C logo antes de gravar o manifesto."""

    def parar(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as contexto, pytest.raises(KeyboardInterrupt):
        contexto.setattr(manifesto, "registrar_etapa_cli", parar)
        _rodar(pasta, contexto, etapa, opcoes)


def _preparar(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, corpus: Path = CORPUS_SYNTH,
) -> int:
    """Refaz a preparação na mesma pasta, com o dicionário dos testes."""
    info = json.loads((pasta / "prepared.json").read_text(encoding="utf-8"))
    monkeypatch.setattr(sys, "argv", [
        "run_prepare.py", "--corpus", str(corpus), "--out", str(pasta),
        "--dictionaries", info["dictionaries"]])
    return run_prepare.main()


def _envelhecer(pasta: Path) -> None:
    """Põe os manifestos num dia passado, antes de qualquer nova preparação."""
    for caminho in pasta.rglob("manifesto_*.json"):
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        dados["data"] = "2026-01-02T03:04:05-03:00"
        caminho.write_text(json.dumps(dados), encoding="utf-8")


def _arquivos(pasta: Path) -> dict[str, bytes]:
    return {p.relative_to(pasta).as_posix(): p.read_bytes()
            for p in pasta.rglob("*") if p.is_file()}


def test_every_step_has_a_case() -> None:
    """Etapa nova sem caso aqui ficaria sem conferência."""
    assert set(CASOS) == set(manifesto.PASTA_DA_ETAPA) - {
        manifesto.ETAPA_PREPARACAO}


@pytest.mark.parametrize("etapa", CASOS)
def test_step_knows_if_it_finished_and_from_which_preparation(
    pasta: Path, conceitos: Path, monkeypatch: pytest.MonkeyPatch, etapa: str,
) -> None:
    """Roda, é recusada, volta a valer depois de preparar igual, é interrompida."""
    # Arrange
    caso = CASOS[etapa]
    certo = caso.certo.format(conceitos=conceitos)

    # Act and assert: roda
    assert _rodar(pasta, monkeypatch, etapa, certo) == 0
    assert _situacao(pasta, etapa, caso.variante) == ATUAL

    # Act and assert: recusada, não toca em nada
    antes = _arquivos(pasta)
    assert _rodar(pasta, monkeypatch, etapa, caso.recusado) == 2
    assert _arquivos(pasta) == antes

    # Act and assert: preparação refeita igual
    _envelhecer(pasta)
    assert _preparar(pasta, monkeypatch) == 0
    assert _situacao(pasta, etapa, caso.variante) == ATUAL

    # Act and assert: interrompida logo antes do manifesto
    _interromper(pasta, monkeypatch, etapa, certo)
    assert _situacao(pasta, etapa, caso.variante) == INCOMPLETA


@pytest.mark.parametrize("subcomando", SUBCOMANDOS)
def test_extras_subcommand_interrupted_is_incomplete(
    pasta: Path, monkeypatch: pytest.MonkeyPatch, subcomando: str,
) -> None:
    """Cada subcomando apaga o manifesto da própria variante."""
    # Arrange
    opcoes, variante = SUBCOMANDOS[subcomando]
    assert _rodar(pasta, monkeypatch, "extras", opcoes) == 0
    assert _situacao(pasta, "extras", variante) == ATUAL

    # Act
    _interromper(pasta, monkeypatch, "extras", opcoes)

    # Assert: sem o manifesto, o CSV do YAKE não diz de que --n é
    sem_manifesto = "yake" if subcomando == "yake" else variante
    assert _situacao(pasta, "extras", sem_manifesto) == INCOMPLETA


@pytest.mark.parametrize("etapa", CASOS)
def test_no_step_runs_on_an_interrupted_preparation(
    pasta: Path, conceitos: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], etapa: str,
) -> None:
    """A pasta interrompida logo antes do manifesto tem todos os CSV."""
    # Arrange
    (pasta / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()
    antes = _arquivos(pasta)

    # Act
    codigo = _rodar(pasta, monkeypatch, etapa,
                    CASOS[etapa].certo.format(conceitos=conceitos))

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ") and "run_prepare.py" in erro
    assert _arquivos(pasta) == antes


def test_report_stops_on_an_interrupted_preparation(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Arrange
    (pasta / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(pasta)])

    # Act
    codigo = report.main()

    # Assert
    assert codigo == 2
    assert "não chegou ao fim" in capsys.readouterr().err
    assert not (pasta / "report.html").exists()


def _trocar_texto(monkeypatch: pytest.MonkeyPatch, pasta: Path, raiz: Path) -> None:
    """Refaz a preparação com duas palavras trocadas entre duas UCEs.

    As duas estão na matriz e são de mesma classe gramatical, e as contagens de
    UCE, de tokens e de formas ficam iguais.
    """
    corpus = raiz / "corpus_corrigido"
    shutil.copytree(CORPUS_SYNTH, corpus)
    documento = sorted(corpus.glob("*.txt"))[0]
    texto = documento.read_text(encoding="utf-8")
    assert " comida " in texto
    documento.write_text(texto.replace(" comida ", " dor ", 1), encoding="utf-8")
    assert _preparar(pasta, monkeypatch, corpus) == 0


def _metadados(pasta: Path) -> list[list[str]]:
    with (pasta / "uce_meta.csv").open(encoding="utf-8", newline="") as arquivo:
        return list(csv.reader(arquivo, delimiter=";"))


def test_afc_stops_when_a_word_changed_without_changing_the_counts(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A AFC saía da matriz nova com as classes do texto antigo, sem aviso."""
    # Arrange
    antes, matriz = _metadados(pasta), (pasta / "dtm.csv").read_bytes()
    _trocar_texto(monkeypatch, pasta, tmp_path)
    capsys.readouterr()

    # Act
    codigo = _rodar(pasta, monkeypatch, "afc_spec", "")

    # Assert
    erro = capsys.readouterr().err
    assert _metadados(pasta) == antes
    assert (pasta / "dtm.csv").read_bytes() != matriz
    assert codigo == 2
    assert erro.startswith("ERRO: ") and "sem mudar as contagens" in erro
    assert _situacao(pasta, "chd") == DESATUALIZADA


@pytest.mark.parametrize("subcomando", [
    "heatmap", "corpus_colorido", "resumo", "keyness", "nuvem_classes"])
def test_extras_that_reads_the_classes_stops_when_only_the_text_changed(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], subcomando: str,
) -> None:
    """RN-27 O corpus colorido pintava o texto novo com as classes antigas."""
    # Arrange
    _trocar_texto(monkeypatch, pasta, tmp_path)
    capsys.readouterr()

    # Act
    codigo = _rodar(pasta, monkeypatch, "extras", SUBCOMANDOS[subcomando][0])

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ") and "run_chd.py" in erro
    assert not (pasta / "extras").exists()


@pytest.mark.parametrize("caso", ["texto trocado", "CHD interrompida"])
def test_embeddings_leave_out_the_comparison_with_a_stale_chd(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], caso: str,
) -> None:
    """RN-41 O resto da análise segue, com aviso no console e no manifesto."""
    # Arrange
    if caso == "texto trocado":
        _trocar_texto(monkeypatch, pasta, tmp_path)
    else:
        _interromper(pasta, monkeypatch, "chd", CASOS["chd"].certo)
    capsys.readouterr()

    # Act
    codigo = _rodar(pasta, monkeypatch, "embeddings", "--k 2")

    # Assert
    dados = json.loads((pasta / "embeddings" / "topicos_embeddings.json").read_text(
        encoding="utf-8"))
    registrado = json.loads((
        pasta / "embeddings" / "manifesto_embeddings.json").read_text(encoding="utf-8"))
    (aviso,) = [a for a in registrado["avisos"] if "comparados com a CHD" in a]
    assert codigo == 0
    assert dados["rand_ajustado_chd"] is None and dados["n_uce_comparadas_chd"] == 0
    assert "run_chd.py" in aviso
    assert "rode de novo o run_embeddings.py" in aviso
    assert f">>> AVISO: {aviso}" in capsys.readouterr().out
    assert _situacao(pasta, "embeddings") == ATUAL


@pytest.mark.parametrize(("etapa", "opcoes", "script"), [
    ("chd", "--what heatmap", "run_chd.py"),
    ("chd", "--what corpus_colorido", "run_chd.py"),
    ("lda", "--what mapa_topicos", "run_lda.py"),
])
def test_step_that_reads_an_interrupted_result_stops(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], etapa: str, opcoes: str, script: str,
) -> None:
    """A CHD refeita e interrompida tem tabelas de duas rodadas."""
    # Arrange
    assert _rodar(pasta, monkeypatch, etapa, CASOS[etapa].certo) == 0
    _interromper(pasta, monkeypatch, etapa, CASOS[etapa].certo)
    capsys.readouterr()

    # Act
    codigo = _rodar(pasta, monkeypatch, "extras", opcoes)

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert "não chegou ao fim" in erro and script in erro


def _recuar(pasta: Path, horas: int = 1) -> None:
    """Põe a pasta inteira horas atrás: as datas dos manifestos e as do disco."""
    for caminho in [p for p in pasta.rglob("*") if p.is_file()]:
        do_disco = caminho.stat().st_mtime - 3600 * horas
        if caminho.name.startswith("manifesto_"):
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            for chave in {"data", "impressao_desde", "preparacao_desde"} & set(dados):
                dados[chave] = (datetime.fromisoformat(dados[chave])
                                - timedelta(hours=horas)).isoformat()
            caminho.write_text(json.dumps(dados), encoding="utf-8")
        os.utime(caminho, (do_disco, do_disco))


@pytest.mark.parametrize("volta_ao_primeiro", [False, True])
def test_word_network_of_another_corpus_does_not_come_back_with_the_step(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    volta_ao_primeiro: bool,
) -> None:
    """RNF-06 A sobra de antes da etapa voltava depois da preparação interrompida."""
    # Arrange: a rede da palavra e, depois de trocar o texto, a similitude sem ela
    opcoes = "--top 40 --layout spring"
    assert _rodar(pasta, monkeypatch, "simi", f"{opcoes} --palavra comida") == 0
    _recuar(pasta)
    _trocar_texto(monkeypatch, pasta, tmp_path)
    if volta_ao_primeiro:
        _recuar(pasta)
        assert _preparar(pasta, monkeypatch) == 0
    assert _rodar(pasta, monkeypatch, "simi", opcoes) == 0
    _recuar(pasta)

    # Act: a preparação interrompida e refeita igual
    (pasta / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()
    corpus = CORPUS_SYNTH if volta_ao_primeiro else tmp_path / "corpus_corrigido"
    assert _preparar(pasta, monkeypatch, corpus) == 0
    monkeypatch.setattr(sys, "argv", ["report.py", "--prepared", str(pasta)])
    assert report.main() == 0

    # Assert
    html = (pasta / "report.html").read_text(encoding="utf-8")
    assert _situacao(pasta, "simi") == ATUAL
    assert "Rede da palavra" not in html
    assert not situacao_etapas.e_de_preparacao_anterior(
        pasta / "simi" / "simi_nodes.csv", pasta)
    assert situacao_etapas.e_de_preparacao_anterior(
        pasta / "simi" / "simi_palavra_comida.json", pasta)


@pytest.mark.parametrize("interrompida", [False, True])
def test_file_of_a_variant_comes_back_only_with_its_own_preparation(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    interrompida: bool,
) -> None:
    """RNF-06 Cada chamada do KWIC tem a impressão dela."""
    # Arrange: um termo no primeiro texto e outro no corrigido
    assert _rodar(pasta, monkeypatch, "kwic", "--query comida") == 0
    _recuar(pasta)
    _trocar_texto(monkeypatch, pasta, tmp_path)
    assert _rodar(pasta, monkeypatch, "kwic", "--query dor") == 0
    _recuar(pasta)

    # Act
    if interrompida:
        (pasta / manifesto.NOME_MANIFESTO_PREPARACAO).unlink()
    assert _preparar(pasta, monkeypatch, tmp_path / "corpus_corrigido") == 0

    # Assert
    antigo, atual = (pasta / "kwic" / f"kwic_{termo}_lemma.csv"
                     for termo in ("comida", "dor"))
    assert situacao_etapas.e_de_preparacao_anterior(antigo, pasta)
    assert not situacao_etapas.e_de_preparacao_anterior(atual, pasta)


def _tirar_chaves(caminho: Path) -> None:
    """Deixa o manifesto como o da versão anterior à impressão."""
    dados = json.loads(caminho.read_text(encoding="utf-8"))
    for chave in [c for c in dados if c.startswith(("impressao", "preparacao"))]:
        del dados[chave]
    caminho.write_text(json.dumps(dados), encoding="utf-8")


@pytest.mark.parametrize("preparacao_antiga", [False, True])
@pytest.mark.parametrize(("lida", "etapa", "opcoes"), [
    ("chd", "afc_spec", ""),
    ("chd", "extras", "--what resumo"),
    ("lda", "extras", "--what mapa_topicos"),
])
def test_step_stops_when_the_base_without_fingerprint_is_older(
    pasta: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], lida: str, etapa: str, opcoes: str,
    preparacao_antiga: bool,
) -> None:
    """RNF-06 Estudo de versão anterior com uma palavra corrigida."""
    # Arrange: a etapa lida, da versão anterior e só a preparação refeita
    assert _rodar(pasta, monkeypatch, lida, CASOS[lida].certo) == 0
    _envelhecer(pasta)
    for caminho in pasta.rglob("manifesto_*.json"):
        _tirar_chaves(caminho)
    _preparar(pasta, monkeypatch)
    if preparacao_antiga:
        _tirar_chaves(pasta / manifesto.NOME_MANIFESTO_PREPARACAO)
    antes = _arquivos(pasta)
    capsys.readouterr()

    # Act
    codigo = _rodar(pasta, monkeypatch, etapa, opcoes)

    # Assert
    erro = capsys.readouterr().err
    assert codigo == 2
    assert erro.startswith("ERRO: ") and f"run_{lida}.py" in erro
    assert "é de antes desta preparação" in erro
    assert _situacao(pasta, lida) == DESATUALIZADA
    assert _arquivos(pasta) == antes


def test_folder_without_the_new_keys_goes_by_the_date(
    pasta: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A pasta gravada pela versão anterior continua como era."""
    # Arrange: a etapa e a preparação sem as chaves da impressão
    assert _rodar(pasta, monkeypatch, "labbe", "--by tema") == 0
    for caminho in pasta.rglob("manifesto_*.json"):
        _tirar_chaves(caminho)

    # Act and assert
    assert _situacao(pasta, "labbe") == ATUAL
    assert _rodar(pasta, monkeypatch, "afc_spec", "") == 0
    da_etapa = pasta / "labbe" / "manifesto_labbe.json"
    dados = json.loads(da_etapa.read_text(encoding="utf-8"))
    da_etapa.write_text(json.dumps(
        {**dados, "data": "2026-01-02T03:04:05-03:00"}), encoding="utf-8")
    assert _situacao(pasta, "labbe") == DESATUALIZADA
