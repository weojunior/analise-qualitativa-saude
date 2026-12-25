# Requisitos: RF-03
"""Testes da fila de tarefas, com scripts de mentira no lugar dos do pipeline."""

from __future__ import annotations

import errno
import json
import os
import re
import shlex
import shutil
import textwrap
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from aqs_interface import (
    analises,
    busca,
    catalogo,
    conferencia,
    estudos,
    execucao,
    listas_da_rodada,
    nomes_do_relatorio,
    planos,
    processos,
    registros,
    rodadas,
    sigilo,
    teste_classes,
)
from aqs_interface.ambiente import Ambiente
from aqs_interface.conferencia import MSG_MUDOU_DE_LUGAR
from aqs_interface.configuracao import Configuracao
from aqs_interface.erros import (
    MSG_DISCO_CHEIO,
    Conflito,
    DadosInvalidos,
    ErroInterface,
    NaoEncontrado,
)
from aqs_interface.estudos import RAIZ, Estudo
from aqs_interface.execucao import Executor
from aqs_interface.rodadas import Rodada
from test_interface_apoio import (
    dar_nomes,
    gravar,
    gravar_chd,
    gravar_preparo,
    montar_estudo,
    preparar,
)

ESPERA = 20.0
#: Cada script de mentira usa o apoio dos testes para gravar o que o real grava.
CABECALHO = """
import sys, time, subprocess, os
from datetime import datetime
from pathlib import Path
sys.path[:0] = [{testes!r}, {raiz!r}]
from test_interface_apoio import gravar, gravar_chd, gravar_preparo
def opcao(nome, padrao=None):
    return sys.argv[sys.argv.index(nome) + 1] if nome in sys.argv else padrao
agora = datetime.now().astimezone().isoformat()
listas = dict((n, opcao("--" + n)) for n in ("stopwords", "synonyms", "expressions"))
def estragar(pasta, *some):
    for nome in some:
        (pasta / nome).unlink(missing_ok=True)
    gravar(pasta / "comparison.json", "pela metade")
    gravar(pasta / "typical_segments.csv", "a fala do participante")
    print("estragado", flush=True)
FALA = "dói quando eu ando"
def falar(saida):
    print("  AVISO: fala", FALA, "OK -> 2 classes: 3", flush=True)
    gravar(saida / "uce_texts.csv", "uce_id;texto\\nu1;" + FALA + "\\n")
"""
SCRIPTS = {
    "run_prepare.py": """
        if opcao("--min-freq") == "9":
            estragar(Path(opcao("--out")), "manifesto_prepare.json", "forms.csv")
            raise SystemExit(2)
        if opcao("--min-freq") == "8":
            estragar(Path(opcao("--out")), "manifesto_prepare.json", "forms.csv")
            time.sleep(60)
        if opcao("--min-freq") == "7":
            falar(Path(opcao("--out")))
            print("ERRO: em", FALA)
            raise SystemExit(2)
        if opcao("--min-freq") == "6":
            falar(Path(opcao("--out")))
        if opcao("--min-freq") == "5":
            time.sleep(1.5)
        gravar_preparo(Path(opcao("--out")), Path(opcao("--corpus")), data=agora,
                       formas=(("dor", 9, 4), ("novo", 2, 2)), **listas)
        print("  AVISO: poucos documentos.")
    """,
    "run_chd.py": """
        n = int(opcao("--n-classes", "3"))
        if n == 9:
            print("ERRO: O corpus não divide.", file=sys.stderr)
            raise SystemExit(2)
        if n == 8:
            raise RuntimeError("fala secreta do participante")
        if n in (10, 11):
            estragar(Path(opcao("--prepared"), "chd"), "manifesto_chd.json")
            if n == 11:
                time.sleep(60)
            raise SystemExit(2)
        if n == 6:
            print("  C1 (9.0): dói quando eu ando, disse")
            print("AVISO: fala dói quando eu ando")
            print("ERRO: na linha 'dói quando eu ando'")
            raise SystemExit(2)
        if n == 5:
            filho = subprocess.Popen(["sleep", "60"], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
            Path(opcao("--prepared"), "filho.txt").write_text(str(filho.pid))
            os.kill(os.getpid(), 9)
        if n == 12:
            raise OSError(28, "No space left on device")
        if n == 7:
            filho = subprocess.Popen(["sleep", "60"])
            Path(opcao("--prepared"), "filho.txt").write_text(str(filho.pid))
            print("esperando", flush=True)
            time.sleep(60)
        time.sleep(0.2)
        gravar_chd(Path(opcao("--prepared")), data=agora, classes=n)
        print("classes:", n)
    """,
    "run_all.py": """
        saida = Path(opcao("--out"))
        print("  [AVISO] A pasta já tem 11 item(ns).")
        print("  [AVISO] Falta um pacote.")
        print("  Diagnóstico: 0 FALHA, 2 AVISO")
        for nome in ("checagem do ambiente", "preparacao", "chd", "lda"):
            print(f"\\n=== {nome} ===", flush=True)
            if nome == "preparacao":
                if opcao("--min-freq") == "8":
                    estragar(saida, "manifesto_prepare.json", "forms.csv")
                    time.sleep(60)
                if opcao("--min-freq") == "6":
                    falar(saida)
                gravar_preparo(saida, Path(opcao("--corpus")), data=agora, **listas)
                (saida / "report.html").unlink(missing_ok=True)
            if nome == "chd":
                if opcao("--n-classes") == "11":
                    estragar(saida / "chd", "manifesto_chd.json")
                    time.sleep(60)
                if opcao("--min-freq") == "6":
                    print("  OK", FALA)
                gravar_chd(saida, data=agora)
            if nome == "lda":
                fim = FALA if opcao("--min-freq") == "6" else "Tópicos demais."
                gravar(saida / "logs" / "lda.log", f"ERRO: {fim}\\n")
                print("  [FALHOU] ver lda.log")
            elif nome != "checagem do ambiente":
                print("  [ok] log: x.log")
        raise SystemExit(1)
    """,
    "report.py": """
        nomes = opcao("--nomes-classes")
        texto = Path(nomes).read_text(encoding="utf-8") if nomes else "sem nomes"
        if "quebra" in texto:
            raise SystemExit(2)
        gravar(Path(opcao("--prepared")) / "report.html", texto)
    """,
    "run_kwic.py": """
        if opcao("--query") == "quebra":
            print("ERRO: Dicionário ausente."); raise SystemExit(2)
        if opcao("--query") == "sumiu":
            print("ERRO: [Errno 2] No such file or directory: '/x/y/stop.txt'")
            raise SystemExit(2)
        if opcao("--query") == "caminho":
            print("ERRO: Não abre: " + str(Path(opcao("--prepared"), "forms.csv")))
            raise SystemExit(2)
        if opcao("--query") == "lenta":
            pasta = Path(opcao("--prepared"), "kwic")
            gravar(pasta / "kwic_lenta_lemma.csv", "pela metade")
            gravar(pasta / "manifesto_kwic_lenta_lemma.json", "pela metade")
            print("gravou", flush=True)
            time.sleep(60)
        preparo = Path(opcao("--prepared"), "prepared.json").read_text()
        if opcao("--query") == "devagar":
            Path(opcao("--prepared"), "comecou.txt").write_text("x")
            time.sleep(1)
        texto = "uci_id;sexo;esquerda;palavra;direita\\nA1;F;na;dor;forte\\n"
        if opcao("--query") == "muitas":
            texto += "A2;M;a;dor;b\\nA3;M;a;dor;b\\n" * 1500 + "A4;;a;dor;b\\n"
        if '"n_active_forms": 3' in preparo:
            texto += "A2;M;a;dor;b\\n"
        gravar(Path(opcao("--prepared"), "kwic",
               f"kwic_{opcao('--query')}_lemma.csv"), texto)
    """,
}


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pasta com os scripts de mentira no lugar do clone."""
    pasta = tmp_path / "clone"
    testes = Path(__file__).resolve().parent
    cabecalho = CABECALHO.format(testes=str(testes), raiz=str(testes.parent))
    for nome, corpo in SCRIPTS.items():
        gravar(pasta / nome, cabecalho + textwrap.dedent(corpo))
    for modulo in (planos, execucao, busca):
        monkeypatch.setattr(modulo, "RAIZ", pasta)
    return pasta


@pytest.fixture
def ambiente(tmp_path: Path) -> Ambiente:
    """Ambiente com um dicionário de mentira."""
    dicionario = tmp_path / "dicionarios"
    gravar(dicionario / "lexique_pt.txt", "x")
    configuracao = Configuracao(tmp_path / "config.json")
    configuracao.gravar_pastas(str(dicionario), None)
    return Ambiente(configuracao)


@pytest.fixture
def executor(clone: Path, ambiente: Ambiente) -> Iterator[Executor]:
    """Fila de tarefas encerrada no fim do teste."""
    novo = Executor(ambiente)
    yield novo
    novo.encerrar()


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Estudo com espaço e acento no nome."""
    return montar_estudo(tmp_path, "Dor crônica 1")


@pytest.fixture
def rodada(estudo: Estudo) -> Rodada:
    """Rodada já preparada."""
    nova = rodadas.criar(estudo, "Um")
    preparar(nova, estudo)
    return nova


def _esperar(condicao: Callable[[], Any]) -> Any:
    limite = time.monotonic() + ESPERA
    while time.monotonic() < limite:
        valor = condicao()
        if valor:
            return valor
        time.sleep(0.02)
    raise AssertionError("a espera passou do limite")


def _terminar(executor: Executor, tarefa: dict[str, Any]) -> dict[str, Any]:
    def fechada() -> dict[str, Any] | None:
        atual = executor.descrever_tarefa(tarefa["id"])
        return atual if atual["fim"] else None
    return _esperar(fechada)


def _vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_enfileirar_runs_and_records(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A tarefa roda, grava o registro e devolve as linhas aos poucos."""
    criada = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4})
    assert criada["situacao"] in ("na_fila", "rodando")
    feita = _terminar(executor, criada)
    assert (feita["situacao"], feita["codigo"]) == ("concluida", 0)
    assert feita["linhas"] == ["classes: 4"] and feita["proxima"] == 1
    assert executor.descrever_tarefa(criada["id"], desde=1)["linhas"] == []
    assert feita["passos"][0]["situacao"] == "concluido"
    assert rodada.ficha()["opcoes"]["chd"] == {"n_classes": 4}
    assert (rodada.registros / f"{criada['id']}.json").is_file()


def test_failed_task_shows_the_pipeline_message(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """O erro do pipeline aparece, e o texto de uma exceção solta não."""
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 9}))
    assert (feita["situacao"], feita["codigo"]) == ("falhou", 2)
    assert feita["mensagem"] == "O corpus não divide."
    outra = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 8}))
    assert outra["situacao"] == "falhou" and "secreta" not in outra["mensagem"]


def test_two_tasks_run_in_order(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A segunda espera a primeira."""
    um = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4})
    dois = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 5})
    fila = executor.descrever_fila()
    assert dois["id"] in [t["id"] for t in fila["fila"]]
    dois = _terminar(executor, dois)
    um = executor.descrever_tarefa(um["id"])
    assert um["fim"] <= dois["fim"] and um["situacao"] == "concluida"
    assert executor.descrever_fila() == {"tarefa": None, "fila": []}


def test_same_task_twice_is_refused(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Dois cliques no mesmo botão dão uma tarefa só."""
    executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4})
    with pytest.raises(Conflito, match="já está na fila"):
        executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4})


def test_cancel_leaves_no_child_alive(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Cancelar encerra o processo e o filho que ele abriu."""
    criada = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 7})
    pid = int(_esperar(lambda: (
        (rodada.saida / "filho.txt").read_text()
        if (rodada.saida / "filho.txt").is_file() else "")))
    with pytest.raises(Conflito):
        executor.exigir_livre(estudo, rodada)
    executor.cancelar(criada["id"])
    feita = executor.descrever_tarefa(criada["id"])
    assert feita["situacao"] == "cancelada"
    assert feita["passos"][0]["situacao"] == "cancelado"
    _esperar(lambda: not _vivo(pid))
    executor.exigir_livre(estudo, rodada)


def test_cancel_in_queue_never_starts(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Tarefa cancelada na fila não roda."""
    executor.enfileirar(estudo, rodada, "chd", {"n_classes": 7})
    dois = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 5})
    executor.cancelar(dois["id"])
    feita = executor.descrever_tarefa(dois["id"])
    assert (feita["situacao"], feita["inicio"]) == ("cancelada", None)


def test_encerrar_stops_everything(
    clone: Path, ambiente: Ambiente, estudo: Estudo, rodada: Rodada,
) -> None:
    """Fechar a interface encerra a tarefa em curso e a fila."""
    proprio = Executor(ambiente)
    um = proprio.enfileirar(estudo, rodada, "chd", {"n_classes": 7})
    dois = proprio.enfileirar(estudo, rodada, "chd", {"n_classes": 5})
    _esperar(lambda: (rodada.saida / "filho.txt").is_file())
    proprio.encerrar()
    assert {proprio.descrever_tarefa(t["id"])["situacao"]
            for t in (um, dois)} == {"cancelada"}


def test_report_carries_the_names_of_the_classes(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """O relatório recebe os nomes de agora, e a rodada diz quando faltam."""
    def gerar() -> dict[str, Any]:
        return _terminar(executor, executor.enfileirar(estudo, rodada, "report", {}))

    gravar_chd(rodada.saida)
    relatorio = rodada.saida / "report.html"
    gerar()
    assert relatorio.read_text() == "sem nomes"
    assert not nomes_do_relatorio.conferir_faltando(rodada)
    dar_nomes(rodada, {"1": {"nome": "Família"}, "2": {"nota": "só nota"}})
    assert nomes_do_relatorio.conferir_faltando(rodada)
    assert gerar()["situacao"] == "concluida"
    assert json.loads(relatorio.read_text(encoding="utf-8")) == {
        "divisao": rodadas.identificar_divisao(rodada), "nomes": {"1": "Família"}}
    assert not nomes_do_relatorio.conferir_faltando(rodada)
    dar_nomes(rodada, {"1": {"nome": "quebra"}})
    assert gerar()["situacao"] == "falhou"
    assert nomes_do_relatorio.conferir_faltando(rodada)


def test_prepare_keeps_before_and_applied_lists(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Preparar de novo guarda os números anteriores e a lista usada."""
    listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": "medo"}])
    assert listas_da_rodada.conferir_mudanca(rodada)
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "prepare", {"min_freq": 2}))
    assert feita["situacao"] == "concluida", feita["mensagem"]
    assert feita["avisos"] == ["AVISO: poucos documentos."]
    assert not listas_da_rodada.conferir_mudanca(rodada)
    lado = rodadas.ler_preparacao(rodada)
    assert (lado["entraram"], lado["sairam"]) == (["novo"], ["medo"])
    assert "opcoes" in lado["atual"] and "opcoes" in lado["anterior"]
    assert rodada.ficha()["opcoes"]["run_all"] == {"min_freq": 2}


def test_missing_corpus_folder_has_its_own_code(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A busca diz que o corpus sumiu, e a análise que o relê não começa."""
    estudo.corpus.rename(estudo.pasta / "outra")
    with pytest.raises(NaoEncontrado) as erro:
        busca.Buscador(executor.ambiente).buscar(rodada, "dor")
    assert erro.value.para_json()["motivo"] == "corpus_ausente"
    with pytest.raises(Conflito, match="não existe mais"):
        executor.enfileirar(estudo, rodada, "kwic", {"query": "dor"})


def test_task_record_has_no_line_of_the_corpus(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Linha com quatro palavras seguidas de uma fala sai do registro."""
    gravar(rodada.saida / "uce_texts.csv", "uce_id;texto\nt1;Dói quando eu ando.\n")
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 6}))
    assert feita["mensagem"] == execucao.MSG_FALHOU and feita["avisos"] == []
    assert feita["linhas"] == ["  " + sigilo.LINHA_RETIRADA,
                               sigilo.LINHA_RETIRADA, sigilo.LINHA_RETIRADA]
    gravado = "".join(p.read_text() for p in rodada.registros.iterdir())
    assert "eu ando" not in gravado


def test_prepared_points_to_a_copy_that_never_changes(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Editar a lista, ou cancelar a preparação nova, não troca a usada."""
    def ler_citada() -> Path:
        info = json.loads((rodada.saida / "prepared.json").read_text())
        return Path(info["preprocess"]["stopwords"])

    # Arrange
    listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": "casa"}])
    _terminar(executor, executor.enfileirar(estudo, rodada, "prepare", {}))
    primeira = ler_citada()
    usada = primeira.read_bytes()

    # Act
    listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": "mesa"}])
    executor.descrever_comando(estudo, rodada, "prepare", {})
    assert ler_citada() == primeira and primeira.read_bytes() == usada
    _terminar(executor, executor.enfileirar(estudo, rodada, "prepare", {}))

    # Assert
    assert ler_citada() != primeira and primeira.read_bytes() == usada
    assert primeira.name == ler_citada().name == "stopwords.txt"
    assert primeira.parent.parent == rodada.pasta / "listas" / ".aplicadas"
    assert re.fullmatch(r"[0-9a-f]{12}", primeira.parent.name)


def test_comando_equivalente_of_prepare_uses_an_existing_copy(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A lista citada no comando existe antes de a tarefa rodar."""
    listas_da_rodada.gravar(rodada, "stopwords", [{"palavra": "casa"}])
    partes = shlex.split(executor.descrever_comando(
        estudo, rodada, "prepare", {})["comando_terminal"])
    copia = Path(partes[partes.index("--stopwords") + 1])
    assert copia.is_file() and ".aplicadas" in copia.parts


def test_copied_study_asks_for_a_new_preparation(
    tmp_path: Path, executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A cópia não lê o corpus nem as listas da pasta de origem."""
    # Arrange
    gravar_chd(rodada.saida)
    copia = estudos.abrir(shutil.copytree(estudo.pasta, tmp_path / "Cópia"))
    outra = rodadas.obter(copia, rodada.id)
    buscador = busca.Buscador(executor.ambiente)

    # Act e Assert
    antes = analises.calcular_situacoes(outra)["prepare"]
    assert (antes.situacao, antes.motivo) == ("desatualizada", MSG_MUDOU_DE_LUGAR)
    with pytest.raises(Conflito, match="mudou de lugar"):
        executor.enfileirar(copia, outra, "kwic", {"query": "dor"})
    with pytest.raises(Conflito, match="mudou de lugar") as erro:
        buscador.buscar(outra, "dor")
    assert erro.value.para_json()["motivo"] == "estudo_mudou"
    # a matriz está na própria pasta, então as classes continuam valendo
    assert executor.descrever_comando(copia, outra, "chd", {})["impedimento"] is None

    opcoes = {"drop_speakers": "moderador"}
    feita = _terminar(executor, executor.enfileirar(copia, outra, "prepare", opcoes))
    assert feita["situacao"] == "concluida", feita["mensagem"]
    assert analises.calcular_situacoes(outra)["prepare"].situacao == "pronta"
    assert buscador.buscar(outra, "dor")["total"] == 1
    assert analises.calcular_situacoes(rodada)["prepare"].situacao == "pronta"


def test_renamed_study_compares_the_corpus_it_has(
    tmp_path: Path, estudo: Estudo, rodada: Rodada,
) -> None:
    """Com a pasta renomeada, ainda se sabe se um documento mudou."""
    preparar(rodada, estudo, com_hashes=True)
    novo = estudos.abrir(estudo.pasta.rename(tmp_path / "Outro nome"))
    mesma = rodadas.obter(novo, rodada.id)
    assert conferencia.conferir_lugar(mesma) == MSG_MUDOU_DE_LUGAR
    assert not listas_da_rodada.conferir_mudanca(mesma)
    assert analises.conferir_corpus(mesma) == (False, None)
    (novo.corpus / "A1.txt").write_text("outra", encoding="utf-8")
    assert analises.conferir_corpus(mesma) == (True, None)


def test_changed_copy_of_the_list_asks_for_a_new_preparation(
    estudo: Estudo, rodada: Rodada,
) -> None:
    """Sem a cópia, ou com ela mexida, as outras análises leriam outra lista."""
    copia = listas_da_rodada.montar_copias(rodada)["stopwords"].caminho
    assert conferencia.conferir_lugar(rodada) is None
    copia.write_text("outra", encoding="utf-8")
    assert "stopwords.txt" in (conferencia.conferir_lugar(rodada) or "")
    copia.unlink()
    assert "stopwords.txt" in (conferencia.conferir_lugar(rodada) or "")


@pytest.mark.parametrize("script", sorted(RAIZ.glob("run_*.py")), ids=lambda p: p.name)
def test_commands_that_read_the_corpus_again_are_known(script: Path) -> None:
    """Script que relê o corpus tem os comandos na lista do catálogo."""
    texto = script.read_text(encoding="utf-8")
    comandos = {c["id"] for c in catalogo.listar_comandos()
                if c["script"] == script.name}
    if script.name == "run_extras.py":
        # aqui a leitura é por subcomando, pela função _load
        com_load = {"ngrams", "yake", "expressoes", "wordtree", "ngram_net",
                    "resumo", "conceitos", "keyness", "mapa_topicos"}
        assert comandos & catalogo.QUE_RELEEM_O_CORPUS == com_load
    elif comandos and script.name not in ("run_prepare.py", "run_all.py"):
        rele = "import_prepared(" in texto
        assert bool(comandos & catalogo.QUE_RELEEM_O_CORPUS) == rele


def test_run_all_follows_each_step(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Os passos seguem a saída, e o que falhou traz a mensagem dele."""
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "run_all", {"kwic": "dor"}))
    assert feita["avisos"] == ["Falta um pacote."]
    passos = {p["nome"]: p for p in feita["passos"]}
    assert passos["checagem do ambiente"]["situacao"] == "concluido"
    assert passos["chd"]["situacao"] == "concluido"
    assert passos["chd"]["inicio"] and passos["labbe"]["inicio"] is None
    assert passos["lda"]["mensagem"] == "Tópicos demais."
    assert passos["labbe"]["situacao"] == "nao_rodou"
    assert passos["kwic_dor"]["analise"] == "kwic"
    assert feita["situacao"] == "falhou" and "Tópicos (LDA)" in feita["mensagem"]


def test_dependency_in_the_queue_counts(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A AFC pode entrar na fila atrás da CHD, e não sem ela."""
    with pytest.raises(Conflito, match="CHD"):
        executor.enfileirar(estudo, rodada, "afc_spec", {})
    executor.enfileirar(estudo, rodada, "chd", {"n_classes": 9})
    atras = _terminar(executor, executor.enfileirar(estudo, rodada, "afc_spec", {}))
    assert atras["situacao"] == "falhou" and "Rode antes" in atras["mensagem"]


def test_analysis_needs_a_current_preparation(
    executor: Executor, estudo: Estudo,
) -> None:
    """Sem preparação, ou com lista mudada, a análise é recusada."""
    nova = rodadas.criar(estudo, "Nova")
    with pytest.raises(Conflito, match="Prepare o corpus"):
        executor.enfileirar(estudo, nova, "chd", {})
    preparar(nova, estudo)
    listas_da_rodada.gravar(nova, "stopwords", [{"palavra": "medo"}])
    with pytest.raises(Conflito, match="listas mudaram"):
        executor.enfileirar(estudo, nova, "chd", {})


def test_prepare_without_dictionary_or_documents(
    tmp_path: Path, executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Dicionário ausente aponta a tela Ambiente, e corpus vazio a pasta."""
    configuracao = executor.ambiente.configuracao
    configuracao.gravar_pastas(str(tmp_path / "nada"), None)
    with pytest.raises(Conflito, match="Ambiente"):
        executor.enfileirar(estudo, rodada, "prepare", {})
    for documento in estudo.corpus.iterdir():
        documento.unlink()
    with pytest.raises(Conflito, match="nenhum documento"):
        executor.enfileirar(estudo, rodada, "prepare", {})


def test_frozen_round_only_repeats_the_same_preparation(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Rodada com CHD aceita a mesma preparação e recusa outra."""
    gravar_chd(rodada.saida)
    iguais = {"drop_speakers": "moderador"}
    with pytest.raises(Conflito, match="Frequência mínima"):
        executor.enfileirar(estudo, rodada, "run_all", {**iguais, "min_freq": 5})
    visto = executor.descrever_comando(estudo, rodada, "run_all", iguais)
    assert visto["impedimento"] is None


def test_run_all_refuses_options_it_cannot_repeat(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Preparação sem advérbios não é trocada em silêncio pela completa."""
    preparar(rodada, estudo, adverbs_active=False)
    with pytest.raises(Conflito, match="advérbios"):
        executor.enfileirar(estudo, rodada, "run_all", {})


def test_terminal_round_refuses_tasks(executor: Executor, estudo: Estudo) -> None:
    """Rodada do terminal não recebe tarefa nem registro."""
    gravar_preparo(estudo.pasta / "run_1", estudo.corpus)
    antiga = rodadas.obter(estudo, "ext:run_1")
    with pytest.raises(Conflito, match="terminal"):
        executor.enfileirar(estudo, antiga, "chd", {})
    assert not (antiga.pasta / "registros").exists()


def test_study_moved_during_the_queue(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Pasta movida com tarefa na fila vira falha, e a fila continua."""
    executor.enfileirar(estudo, rodada, "chd", {"n_classes": 4})
    dois = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 5})
    estudo.pasta.rename(estudo.pasta.with_name("Mudou"))
    feita = _terminar(executor, dois)
    assert feita["situacao"] == "falhou"
    assert executor.descrever_fila()["tarefa"] is None


def test_clock_going_back_does_not_block(
    executor: Executor, estudo: Estudo, rodada: Rodada,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Com o relógio atrasado, a última tarefa ainda é a que vale."""
    falha = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 9}))
    monkeypatch.setattr(execucao, "agora_iso", lambda: "2020-01-01T00:00:00-03:00")
    monkeypatch.setattr(execucao, "_criar_id", lambda comando: f"2020-{comando}")
    certa = _terminar(executor, executor.enfileirar(estudo, rodada, "chd", {}))
    assert certa["situacao"] == "concluida" and certa["ordem"] > falha["ordem"]
    chd = analises.calcular_situacoes(rodada)["chd"]
    assert (chd.situacao, chd.ultima_falha) == ("pronta", None)


def test_preparation_in_the_future_asks_for_a_new_one(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Preparação com data no futuro tem saída, que é preparar de novo."""
    gravar_preparo(rodada.saida, estudo.corpus, data="2999-01-01T00:00:00-03:00")
    with pytest.raises(Conflito, match="relógio"):
        executor.enfileirar(estudo, rodada, "chd", {})
    feita = _terminar(executor, executor.enfileirar(estudo, rodada, "prepare", {}))
    assert feita["situacao"] == "concluida", feita["mensagem"]
    assert _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {}))["situacao"] == "concluida"


def test_comando_equivalente_is_ready_to_paste(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """O comando tem as aspas do caminho com espaço e o dicionário."""
    visto = executor.descrever_comando(estudo, rodada, "chd", {"n_classes": 4})
    partes = shlex.split(visto["comando_terminal"])
    assert partes[0] == "cd" and str(rodada.saida) in partes
    assert any(p.startswith("LABIIALEX_DICT=") for p in partes)
    assert partes[-2:] == ["--n-classes", "4"]


def test_testar_classes_runs_apart(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Cada número roda na sua pasta e a CHD da rodada não aparece."""
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "testar_classes", {"de": 2, "ate": 3}))
    assert feita["situacao"] == "concluida", feita["mensagem"]
    lido = teste_classes.descrever(rodada)
    assert [v["k"] for v in lido["valores"]] == [2, 3]
    primeiro = lido["valores"][0]
    assert (primeiro["tamanhos"], primeiro["menor_classe"]) == ([3, 1], 1)
    assert not primeiro["desatualizado"]
    assert not (rodada.saida / "chd").exists()
    assert rodadas.ler_motivo_congelada(rodada) is None
    gravar_preparo(rodada.saida, estudo.corpus, data="2026-12-25T10:00:00-03:00")
    assert teste_classes.descrever(rodada)["valores"][0]["desatualizado"]


@pytest.mark.parametrize("faixa", [{"de": 5, "ate": 3}, {"de": 2, "ate": 8}])
def test_testar_classes_limits(faixa: dict[str, int]) -> None:
    """Faixa invertida ou com mais de seis valores é recusada."""
    with pytest.raises(DadosInvalidos):
        teste_classes.listar_valores(faixa)


def test_complete_analysis_drops_old_options_of_each_analysis(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Depois da análise completa, valem as opções com que ela rodou."""
    rodadas.atualizar(rodada, {"opcoes": {"chd": {"n_classes": 6}}})
    _terminar(executor, executor.enfileirar(estudo, rodada, "run_all", {}))
    opcoes = rodada.ficha()["opcoes"]
    assert "chd" not in opcoes and opcoes["run_all"] == {}


def test_buscar_does_not_wait_for_the_queue(
    executor: Executor, ambiente: Ambiente, estudo: Estudo, rodada: Rodada,
) -> None:
    """A busca responde com uma análise longa em curso."""
    longa = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 7})
    achado = busca.Buscador(ambiente).buscar(rodada, "dor")
    assert (achado["total"], achado["documentos"]) == (1, 1)
    assert achado["linhas"] == [{
        "uci_id": "A1", "variaveis": {"sexo": "F"}, "esquerda": "na",
        "palavra": "dor", "direita": "forte"}]
    assert achado["arquivo"] == "kwic/kwic_dor_lemma.csv"
    assert executor.descrever_tarefa(longa["id"])["fim"] is None


def test_buscar_counts_every_occurrence_by_group(
    clone: Path, ambiente: Ambiente, rodada: Rodada,
) -> None:
    """As linhas param em 2.000, e a contagem por grupo não."""
    achado = busca.Buscador(ambiente).buscar(rodada, "muitas")
    assert (achado["total"], len(achado["linhas"])) == (3002, busca.MAX_LINHAS)
    assert achado["documentos"] == 4
    assert achado["grupos"] == {"sexo": {
        "F": {"vezes": 1, "documentos": 1}, "M": {"vezes": 3000, "documentos": 2}}}


def test_buscar_in_terminal_round_writes_nothing(
    clone: Path, ambiente: Ambiente, estudo: Estudo,
) -> None:
    """Na rodada do terminal, a busca não deixa arquivo."""
    gravar_preparo(estudo.pasta / "run_1", estudo.corpus)
    antiga = rodadas.obter(estudo, "ext:run_1")
    antes = sorted(antiga.pasta.rglob("*"))
    achado = busca.Buscador(ambiente).buscar(antiga, "dor")
    assert achado["total"] == 1 and achado["arquivo"] is None
    assert sorted(antiga.pasta.rglob("*")) == antes


def test_changed_document_blocks_what_reads_the_corpus(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Quem relê o corpus espera a preparação, e quem lê a matriz segue."""
    # Arrange
    preparar(rodada, estudo, com_hashes=True)
    gravar_preparo(estudo.pasta / "run_1", estudo.corpus, com_hashes=True)
    antiga = rodadas.obter(estudo, "ext:run_1")
    buscador = busca.Buscador(executor.ambiente)
    assert buscador.buscar(rodada, "dor")["avisos"] == []

    # Act
    (estudo.corpus / "A1.txt").write_text("outra", encoding="utf-8")

    # Assert
    for comando, opcoes in (("ngrams", {}), ("lda", {}), ("simi", {"janela": 5}),
                            ("kwic", {"query": "dor"})):
        with pytest.raises(Conflito, match="Um documento mudou"):
            executor.enfileirar(estudo, rodada, comando, opcoes)
    for comando in ("chd", "simi"):
        visto = executor.descrever_comando(estudo, rodada, comando, {})
        assert visto["impedimento"] is None
    with pytest.raises(Conflito, match="Um documento mudou"):
        buscador.buscar(rodada, "dor")
    achado = buscador.buscar(antiga, "dor")
    assert achado["total"] == 1 and "documento mudou" in achado["avisos"][0]


def test_buscar_errors(
    clone: Path, ambiente: Ambiente, estudo: Estudo, rodada: Rodada,
) -> None:
    """Consulta vazia, regex inválida, sem preparação e erro do script."""
    buscador = busca.Buscador(ambiente)
    for consulta in ("(", "dor)", "[a", "(?P<x"):
        with pytest.raises(DadosInvalidos) as recusa:
            buscador.buscar(rodada, consulta, "regex")
        assert str(recusa.value) == busca.MSG_SEM_PAR
    with pytest.raises(DadosInvalidos) as recusa:
        buscador.buscar(rodada, "*a", "regex")
    assert str(recusa.value) == busca.MSG_EXPRESSAO
    with pytest.raises(DadosInvalidos) as recusa:
        buscador.buscar(rodada, "a*", "regex")
    assert str(recusa.value) == busca.MSG_CASA_VAZIO
    for consulta, modo in (("", "lemma"), ("(", "regex"), ("dor", "outro")):
        with pytest.raises(DadosInvalidos):
            buscador.buscar(rodada, consulta, modo)
    with pytest.raises(Conflito):
        buscador.buscar(rodadas.criar(estudo, "Nova"), "dor")
    with pytest.raises(ErroInterface, match="Dicionário"):
        buscador.buscar(rodada, "quebra")
    buscador.encerrar()
    with pytest.raises(ErroInterface, match="encerrada"):
        buscador.buscar(rodada, "dor")


def test_buscar_error_has_no_code_and_no_path(
    clone: Path, ambiente: Ambiente, rodada: Rodada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O erro do sistema vira frase, e o caminho inteiro não aparece."""
    buscador = busca.Buscador(ambiente)
    with pytest.raises(ErroInterface) as erro:
        buscador.buscar(rodada, "caminho")
    assert str(erro.value) == "Não abre: forms.csv"
    with pytest.raises(ErroInterface) as erro:
        buscador.buscar(rodada, "sumiu")
    assert str(erro.value) == busca.MSG_FALHOU
    monkeypatch.setattr(busca, "conferir_perdida", lambda *_: True)
    with pytest.raises(ErroInterface) as erro:
        buscador.buscar(rodada, "sumiu")
    assert str(erro.value) == busca.MSG_SEM_A_LISTA


def test_child_does_not_outlive_the_leader(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Se o Python morre no meio, o R dele também é encerrado."""
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 5}))
    assert feita["situacao"] == "falhou"
    filho = int((rodada.saida / "filho.txt").read_text())
    _esperar(lambda: not _vivo(filho))


def test_full_disk_is_said(
    executor: Executor, estudo: Estudo, rodada: Rodada, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Disco cheio aparece como disco cheio, até quando o registro não grava."""
    feita = _terminar(executor, executor.enfileirar(
        estudo, rodada, "chd", {"n_classes": 12}))
    assert feita["mensagem"] == MSG_DISCO_CHEIO

    original, cheio = registros.gravar_json, [False]

    def gravar_json(destino: Path, dados: Any) -> Path:
        if cheio[0]:
            raise OSError(errno.ENOSPC, "No space left on device")
        return original(destino, dados)

    monkeypatch.setattr(registros, "gravar_json", gravar_json)
    tarefa = executor.enfileirar(estudo, rodada, "chd", {"n_classes": 12})
    cheio[0] = True
    feita = _terminar(executor, tarefa)
    assert feita["mensagem"] == MSG_DISCO_CHEIO
    assert registros.listar(rodada.registros)[0]["mensagem"] == MSG_DISCO_CHEIO
    cheio[0] = False
    registros.listar(rodada.registros)
    gravado = json.loads((rodada.registros / f"{tarefa['id']}.json").read_text())
    assert (gravado["situacao"], gravado["mensagem"]) == ("falhou", MSG_DISCO_CHEIO)


def test_cancelled_complete_run_says_the_report_is_gone(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Depois da preparação nova, o relatório antigo não existe mais."""
    gravar(rodada.saida / "report.html", "velho")
    tarefa = executor.enfileirar(estudo, rodada, "run_all", {"n_classes": 11})
    _esperar(lambda: "estragado" in executor.descrever_tarefa(tarefa["id"])["linhas"])
    executor.cancelar(tarefa["id"])
    mensagem = _terminar(executor, tarefa)["mensagem"]
    assert mensagem == f"{execucao.MSG_CANCELADA} {execucao.MSG_SEM_RELATORIO}"


def test_unknown_task(executor: Executor) -> None:
    """Id desconhecido dá 404."""
    with pytest.raises(NaoEncontrado):
        executor.descrever_tarefa("x")
    with pytest.raises(NaoEncontrado):
        executor.cancelar("x")


def test_encerrar_grupo_forces_a_stubborn_process(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    """Processo que ignora o pedido de término é forçado."""
    monkeypatch.setattr(processos, "ESPERA_DO_TERMINO", 0.3)
    teimoso = processos.abrir(
        ["/bin/sh", "-c", "trap '' TERM; echo pronto; while :; do sleep 1; done"],
        tmp_path, dict(os.environ))
    assert teimoso.stdout is not None and teimoso.stdout.readline() == "pronto\n"
    processos.encerrar_grupo(teimoso)
    assert teimoso.wait(timeout=5) == -9
    teimoso.stdout.close()


@pytest.mark.parametrize("comando, minimo", [("prepare", 8), ("run_all", 8)])
def test_buscar_waits_for_the_preparation(
    executor: Executor, estudo: Estudo, rodada: Rodada, comando: str, minimo: int,
) -> None:
    """Durante a preparação, a busca é recusada e não grava nada."""
    buscador = busca.Buscador(executor.ambiente, executor.contar_preparos)
    tarefa = executor.enfileirar(estudo, rodada, comando, {"min_freq": minimo})
    _esperar(lambda: "estragado" in executor.descrever_tarefa(tarefa["id"])["linhas"])
    with pytest.raises(Conflito) as recusa:
        buscador.buscar(rodada, "dor")
    assert str(recusa.value) == busca.MSG_PREPARANDO
    assert not (rodada.saida / "kwic").exists()
    executor.cancelar(tarefa["id"])
    assert buscador.buscar(rodada, "dor")["total"] == 1


def test_buscar_works_after_the_preparation_of_the_complete_run(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """Na análise completa, só a preparação impede a busca."""
    buscador = busca.Buscador(executor.ambiente, executor.contar_preparos)
    tarefa = executor.enfileirar(estudo, rodada, "run_all", {"n_classes": 11})
    _esperar(lambda: "estragado" in executor.descrever_tarefa(tarefa["id"])["linhas"])
    assert buscador.buscar(rodada, "dor")["total"] == 1


def test_buscar_repeats_when_the_preparation_changes_meanwhile(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A busca que atravessou uma preparação inteira é refeita com a nova."""
    buscador = busca.Buscador(executor.ambiente, executor.contar_preparos)
    with ThreadPoolExecutor(1) as linha:
        pedida = linha.submit(buscador.buscar, rodada, "devagar")
        _esperar(lambda: (rodada.saida / "comecou.txt").is_file())
        gravar_preparo(rodada.saida, estudo.corpus, data=execucao.agora_iso(),
                       formas=(("dor", 9, 4), ("medo", 5, 3), ("nova", 2, 2)))
        assert pedida.result()["total"] == 2


def test_buscar_caught_by_a_preparation_leaves_no_old_number(
    executor: Executor, estudo: Estudo, rodada: Rodada,
) -> None:
    """A preparação que começa no meio da busca invalida o que ela gravou."""
    buscador = busca.Buscador(executor.ambiente, executor.contar_preparos)
    with ThreadPoolExecutor(1) as linha:
        pedida = linha.submit(buscador.buscar, rodada, "devagar")
        _esperar(lambda: (rodada.saida / "comecou.txt").is_file())
        tarefa = executor.enfileirar(estudo, rodada, "prepare", {"min_freq": 5})
        with pytest.raises(Conflito, match="sendo preparado"):
            pedida.result()
    assert _terminar(executor, tarefa)["situacao"] == "concluida"
    assert not list((rodada.saida / "kwic").glob("*"))


@pytest.mark.parametrize("comando, minimo", [
    ("prepare", 6), ("prepare", 7), ("run_all", 6)])
def test_first_preparation_leaves_no_line_of_the_corpus(
    executor: Executor, estudo: Estudo, comando: str, minimo: int,
) -> None:
    """Sem preparação antes, a fala também não fica no registro da tarefa."""
    nova = rodadas.criar(estudo, "Nova")
    tarefa = _terminar(executor, executor.enfileirar(
        estudo, nova, comando, {"min_freq": minimo}))
    registro = (nova.registros / f"{tarefa['id']}.log").read_text(encoding="utf-8")
    assert "dói quando" not in registro and sigilo.LINHA_RETIRADA in registro
    assert "dói quando" not in json.dumps(tarefa, ensure_ascii=False)
