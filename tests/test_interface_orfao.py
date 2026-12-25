# Requisitos: RF-03
"""Testes da janela fechada durante uma tarefa e do processo que sobra."""

from __future__ import annotations

import http.client
import json
import os
import signal
import subprocess
import sys
import textwrap
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pytest

from aqs_interface import processos, registros, rodadas
from aqs_interface.estudos import Estudo
from aqs_interface.execucao import MSG_CANCELADA_NO_FIM
from test_interface_apoio import gravar, montar_estudo, preparar

RAIZ = Path(__file__).resolve().parent.parent
ESPERA = 20.0
#: A interface de verdade, com um script de mentira no lugar do pipeline.
PROGRAMA = """
import sys
from pathlib import Path
sys.path.insert(0, {raiz!r})
from aqs_interface import execucao, planos
planos.RAIZ = execucao.RAIZ = Path({clone!r})
import run_interface
raise SystemExit(run_interface.main(
    ["--porta", "0", "--sem-navegador", "--config", {config!r}]))
"""
#: Um filho faz o papel do R.
SCRIPT = """
import subprocess, time
import sys
pasta = sys.argv[sys.argv.index("--prepared") + 1]
filho = subprocess.Popen(["/bin/sh", "-c", "sleep 60; exit 0", "r", pasta])
print("filho", filho.pid, flush=True)
time.sleep(60)
"""


class Programa:
    """A interface em outro processo, com a sessão aberta."""

    def __init__(self, base: Path) -> None:
        gravar(base / "clone" / "run_chd.py", SCRIPT)
        texto = PROGRAMA.format(raiz=str(RAIZ), clone=str(base / "clone"),
                                config=str(base / "c.json"))
        self.processo = subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(texto)], text=True,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT)
        assert self.processo.stdout is not None
        self.url = urlsplit(self.processo.stdout.readline().split()[-1])
        self.cookie = ""
        _, cabecalhos, _ = self._pedir("GET", f"/?{self.url.query}")
        self.cookie = cabecalhos["Set-Cookie"].split(";")[0]

    def _pedir(self, metodo: str, caminho: str, corpo: Any = None) -> tuple[int, Any,
                                                                            bytes]:
        conexao = http.client.HTTPConnection(self.url.netloc, timeout=20)
        try:
            conexao.request(metodo, caminho, None if metodo == "GET"
                            else json.dumps(corpo or {}), {
                "Cookie": self.cookie, "Content-Type": "application/json"})
            resposta = conexao.getresponse()
            return resposta.status, resposta.headers, resposta.read()
        finally:
            conexao.close()

    def api(self, metodo: str, caminho: str, corpo: Any = None) -> tuple[int, Any]:
        """Faz um pedido à API."""
        status, _, dados = self._pedir(metodo, f"/api/{caminho}", corpo)
        return status, json.loads(dados)

    def abrir(self, estudo: Estudo) -> str:
        """Abre o estudo e devolve a rota da rodada dele."""
        status, aberto = self.api("POST", "estudos/abrir",
                                  {"caminho": str(estudo.pasta)})
        assert status == 200, aberto
        cartao = aberto["estudo"]["rodadas"][0]
        return f"estudos/{aberto['estudo']['id']}/rodadas/{cartao['id']}"


@pytest.fixture
def abrir(tmp_path: Path) -> Iterator[Callable[[], Programa]]:
    """Abre a interface quantas vezes o teste pedir, e fecha as que sobram."""
    abertos: list[Programa] = []

    def novo() -> Programa:
        abertos.append(Programa(tmp_path))
        return abertos[-1]

    yield novo
    for programa in abertos:
        if programa.processo.poll() is None:
            programa.processo.terminate()
            programa.processo.wait(timeout=ESPERA)
        assert programa.processo.stdout is not None
        programa.processo.stdout.close()


@pytest.fixture
def estudo(tmp_path: Path) -> Estudo:
    """Estudo com uma rodada preparada."""
    novo = montar_estudo(tmp_path)
    preparar(rodadas.criar(novo, "Um"), novo)
    return novo


def _esperar(condicao: Callable[[], Any]) -> Any:
    limite = time.monotonic() + ESPERA
    while time.monotonic() < limite:
        if valor := condicao():
            return valor
        time.sleep(0.05)
    raise AssertionError("a espera passou do limite")


def _vivo(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _comecar(programa: Programa, rota: str) -> tuple[str, list[int]]:
    """Começa a CHD de mentira e espera o filho. Devolve o id e os PIDs."""
    status, tarefa = programa.api("POST", f"{rota}/tarefas", {"comando": "chd"})
    assert status == 200, tarefa
    vista = _esperar(lambda: (
        t if (t := programa.api("GET", f"tarefas/{tarefa['id']}")[1])["linhas"]
        else None))
    return tarefa["id"], [vista["processo"]["pid"],
                          int(vista["linhas"][0].split()[1])]


def test_window_closed_during_a_task_leaves_nothing_running(
    abrir: Callable[[], Programa], estudo: Estudo,
) -> None:
    """Fechar a janela encerra a tarefa e o filho dela, e a rodada reabre."""
    primeira = abrir()
    identificador, pids = _comecar(primeira, primeira.abrir(estudo))

    primeira.processo.send_signal(signal.SIGHUP)

    assert primeira.processo.wait(timeout=ESPERA) == 0
    _esperar(lambda: not any(map(_vivo, pids)))
    outra = abrir()
    vista = outra.api("GET", outra.abrir(estudo))[1]
    assert vista["tarefa_orfa"] is None
    assert vista["tarefas"][0]["situacao"] == "cancelada"
    achada = outra.api("GET", f"tarefas/{identificador}")[1]
    assert achada["mensagem"] == MSG_CANCELADA_NO_FIM
    assert achada["processo"] is None


def test_leftover_process_blocks_the_round_until_it_is_closed(
    abrir: Callable[[], Programa], estudo: Estudo,
) -> None:
    """Depois de um fim forçado, a rodada espera o que ainda roda."""
    # Arrange
    primeira = abrir()
    identificador, pids = _comecar(primeira, primeira.abrir(estudo))
    primeira.processo.kill()
    primeira.processo.wait(timeout=ESPERA)
    assert all(map(_vivo, pids))

    # Act
    outra = abrir()
    rota = outra.abrir(estudo)

    # Assert
    orfa = outra.api("GET", rota)[1]["tarefa_orfa"]
    assert orfa["id"] == identificador and "encerre" in orfa["mensagem"].lower()
    for pedido in ((f"{rota}/tarefas", {"comando": "chd"}),
                   (f"{rota}/tarefas", {"comando": "prepare"})):
        status, resposta = outra.api("POST", *pedido)
        assert status == 409 and "ainda está rodando" in resposta["erro"]
    status, resposta = outra.api("PUT", f"{rota}/listas/stopwords", {"itens": []})
    assert status == 409 and "ainda está rodando" in resposta["erro"]
    visto = outra.api("POST", f"{rota}/comando", {"comando": "chd"})[1]
    assert "ainda está rodando" in visto["impedimento"]

    status, fechada = outra.api("POST", f"tarefas/{identificador}/cancelar")
    assert (status, fechada["situacao"]) == (200, "cancelada")
    _esperar(lambda: not any(map(_vivo, pids)))
    vista = outra.api("GET", rota)[1]
    assert vista["tarefa_orfa"] is None
    assert vista["tarefas"][0]["situacao"] == "cancelada"
    assert outra.api("POST", f"{rota}/comando",
                     {"comando": "chd"})[1]["impedimento"] is None


def test_leftover_child_without_the_leader_is_still_ours(
    abrir: Callable[[], Programa], estudo: Estudo,
) -> None:
    """Morto o Python, o R que ele abriu ainda segura a rodada e é encerrado."""
    primeira = abrir()
    identificador, (lider, filho) = _comecar(primeira, primeira.abrir(estudo))
    primeira.processo.kill()
    primeira.processo.wait(timeout=ESPERA)
    os.kill(lider, signal.SIGKILL)
    _esperar(lambda: not _vivo(lider))
    assert _vivo(filho)

    outra = abrir()
    rota = outra.abrir(estudo)
    assert outra.api("GET", rota)[1]["tarefa_orfa"]["id"] == identificador
    assert outra.api("POST", f"tarefas/{identificador}/cancelar")[0] == 200
    _esperar(lambda: not _vivo(filho))
    assert outra.api("GET", rota)[1]["tarefa_orfa"] is None


def test_group_of_another_program_is_not_ours(tmp_path: Path) -> None:
    """Grupo sem líder e sem nenhum caminho da ficha não é encerrado."""
    lider = processos.abrir(["/bin/sh", "-c", "sleep 30 & echo $!; exit 0"],
                            tmp_path, dict(os.environ))
    assert lider.stdout is not None
    filho = int(lider.stdout.readline())
    lider.wait(timeout=ESPERA)
    ficha = {"pid": lider.pid, "inicio": "x",
             "comando": ["python", "/a/run_chd.py", "--prepared", "/b/saida"]}
    try:
        assert not processos.conferir_vivo(ficha)
        processos.encerrar_orfao(ficha)
        assert _vivo(filho)
    finally:
        os.kill(filho, signal.SIGKILL)
        lider.stdout.close()


@pytest.mark.parametrize("mudanca", [
    {"inicio": "Thu Jan  1 00:00:00 1970"}, {"comando": ["python", "outro.py"]},
    {"pid": 1}, {"pid": 0}, {"pid": -5}, {"pid": "x"}, {"comando": None}])
def test_same_pid_of_another_program_is_not_ours(
    tmp_path: Path, mudanca: dict[str, Any],
) -> None:
    """O PID se repete, então a hora e o comando também precisam bater."""
    argumentos = [sys.executable, "-c", "import time; time.sleep(30)"]
    processo = processos.abrir(argumentos, tmp_path, dict(os.environ))
    try:
        ficha = processos.identificar(processo.pid, argumentos)
        assert processos.conferir_vivo(ficha)
        assert not processos.conferir_vivo({**ficha, **mudanca})
        processos.encerrar_orfao({**ficha, **mudanca})
        assert processo.poll() is None
    finally:
        processos.encerrar_grupo(processo)
    assert not processos.conferir_vivo(ficha)
    assert not processos.conferir_vivo(None)


def test_accent_in_the_path_does_not_hide_the_process(tmp_path: Path) -> None:
    """O acento volta inteiro do ``ps``, no macOS e no Linux."""
    argumentos = [sys.executable, "-c", "import time; time.sleep(30)",
                  "/estudos/Dor crônica/saída"]
    processo = processos.abrir(argumentos, tmp_path, dict(os.environ))
    try:
        assert processos.conferir_vivo(
            processos.identificar(processo.pid, argumentos))
    finally:
        processos.encerrar_grupo(processo)


def test_open_record_without_process_is_just_interrupted(estudo: Estudo) -> None:
    """Registro de versão antiga, sem o processo, conta como interrompido."""
    rodada = rodadas.listar(estudo)[0]
    registros.gravar(rodada.registros, {
        "id": "t1", "comando": "chd", "situacao": "rodando", "passos": []})
    assert registros.achar_orfa(rodada.registros, []) is None
    assert registros.listar(rodada.registros)[0]["situacao"] == "falhou"
