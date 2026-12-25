# Requisitos: RF-01, RNF-09, RN-50
"""Testes do servidor: sessão, origem, rotas, arquivos e entrada do programa."""

from __future__ import annotations

import errno
import http.client
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

import run_interface
from aqs_interface import rotas, sistema
from aqs_interface.configuracao import Configuracao
from aqs_interface.erros import ErroInterface
from aqs_interface.rotas import Aplicacao
from aqs_interface.servidor import MAX_CORPO, Servidor
from test_interface_apoio import gravar, gravar_chd, gravar_preparo

RAIZ = Path(__file__).resolve().parent.parent
FALA = "fala secreta do participante"


class Cliente:
    """Navegador mínimo: uma conexão por pedido e o cookie da sessão."""

    def __init__(self, servidor: Servidor) -> None:
        self.servidor = servidor
        self.cookie = ""

    def pedir(
        self, metodo: str, caminho: str, corpo: Any = None, **cabecalhos: str,
    ) -> tuple[int, http.client.HTTPMessage, bytes]:
        """Faz um pedido e devolve status, cabeçalhos e corpo."""
        conexao = http.client.HTTPConnection(
            "127.0.0.1", self.servidor.server_port, timeout=20)
        todos = {n.replace("_", "-"): v for n, v in cabecalhos.items()}
        if self.cookie:
            todos.setdefault("Cookie", self.cookie)
        dados = None
        if metodo != "GET":
            todos.setdefault("Content-Type", "application/json")
            dados = corpo if isinstance(corpo, bytes) else json.dumps(corpo or {})
        try:
            conexao.request(metodo, caminho, dados, todos)
            resposta = conexao.getresponse()
            return resposta.status, resposta.headers, resposta.read()
        finally:
            conexao.close()

    def api(self, metodo: str, caminho: str, corpo: Any = None) -> tuple[int, Any]:
        """Faz um pedido à API e lê o JSON."""
        status, _, dados = self.pedir(metodo, f"/api/{caminho}", corpo)
        return status, json.loads(dados)

    def entrar(self) -> None:
        """Troca o bilhete da URL pelo cookie."""
        caminho = self.servidor.criar_url().split(str(self.servidor.server_port))[1]
        status, cabecalhos, _ = self.pedir("GET", caminho)
        assert (status, cabecalhos["Location"]) == (303, "/")
        self.cookie = cabecalhos["Set-Cookie"].split(";")[0]


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[Servidor]:
    """Servidor numa porta livre, com configuração e exemplo temporários."""
    aplicacao = Aplicacao(Configuracao(tmp_path / "config.json"), tmp_path / "exemplo")
    novo = Servidor(aplicacao, 0)
    threading.Thread(target=novo.serve_forever, daemon=True).start()
    yield novo
    aplicacao.encerrar()
    novo.shutdown()
    novo.server_close()


@pytest.fixture
def cliente(servidor: Servidor) -> Cliente:
    """Navegador já com sessão."""
    novo = Cliente(servidor)
    novo.entrar()
    return novo


@pytest.fixture
def estudo(cliente: Cliente, tmp_path: Path) -> dict[str, Any]:
    """Estudo criado pela API, com espaço, acento e um documento."""
    status, resposta = cliente.api("POST", "estudos/criar", {
        "nome": "Dor crônica nº 1", "pasta": str(tmp_path)})
    assert status == 200, resposta
    gravar(Path(resposta["estudo"]["corpus"]) / "A1.txt", FALA + "\n")
    return resposta["estudo"]


def _rota(estudo: dict[str, Any], rodada: str | None = None) -> str:
    rodada = rodada or estudo["rodadas"][0]["id"]
    return f"estudos/{estudo['id']}/rodadas/{quote(rodada, safe='')}"


def _achar_lista(estudo: dict[str, Any]) -> Path:
    return (Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"]
            / "listas" / "stopwords.txt")


# -------------------------------------------------------------------- segurança


def test_token_works_once(servidor: Servidor) -> None:
    """RNF-09 O bilhete da URL vale uma vez, e o cookie sai protegido."""
    novo = Cliente(servidor)
    caminho = "/" + servidor.criar_url().split("/")[-1]
    _, cabecalhos, _ = novo.pedir("GET", caminho)
    assert "HttpOnly" in cabecalhos["Set-Cookie"]
    assert "SameSite=Strict" in cabecalhos["Set-Cookie"]
    assert "Set-Cookie" not in novo.pedir("GET", caminho)[1]
    assert "Set-Cookie" not in novo.pedir("GET", "/?token=chute")[1]


@pytest.mark.parametrize("cookie", ["", "aqs_sessao_1=x", "aqs_sessao_{porta}=ç",
                                    "aqs_sessao_{porta}=errado"])
def test_no_session_no_access(servidor: Servidor, cookie: str) -> None:
    """Sem cookie, ou com cookie errado, nada é entregue."""
    novo = Cliente(servidor)
    novo.cookie = cookie.format(porta=servidor.server_port).encode().decode("latin-1")
    for caminho in ("/api/estado", "/", "/estatico/index.html"):
        assert novo.pedir("GET", caminho)[0] == 403
    status, _, dados = novo.pedir("POST", "/api/estudos/exemplo")
    assert status == 403 and "Enter" in json.loads(dados)["erro"]


def test_wrong_host_is_refused(servidor: Servidor, cliente: Cliente) -> None:
    """Nome de fora que aponta para este computador é recusado."""
    porta = servidor.server_port
    for host in ("exemplo.com", f"exemplo.com:{porta}", "127.0.0.1",
                 f"0.0.0.0:{porta}"):
        assert cliente.pedir("GET", "/api/estado", Host=host)[0] == 403
        assert cliente.pedir("GET", "/", Host=host)[0] == 403
    assert cliente.pedir("GET", "/api/estado", Host=f"localhost:{porta}")[0] == 200


def test_foreign_origin_is_refused(servidor: Servidor, cliente: Cliente) -> None:
    """Pedido de outra página é recusado, na leitura e na escrita."""
    porta = servidor.server_port
    ruins = [{"Origin": "http://exemplo.com"}, {"Origin": "null"},
             {"Origin": f"http://127.0.0.1:{porta + 1}"},
             {"Sec_Fetch_Site": "cross-site"}, {"Sec_Fetch_Site": "same-site"}]
    for cabecalhos in ruins:
        for metodo, rota in (("GET", "estado"), ("POST", "estudos/exemplo")):
            assert cliente.pedir(metodo, f"/api/{rota}", **cabecalhos)[0] == 403
    assert cliente.pedir("GET", "/api/estado", Sec_Fetch_Site="same-origin",
                         Origin=f"http://127.0.0.1:{porta}")[0] == 200


def test_writing_needs_json(cliente: Cliente) -> None:
    """Formulário, texto solto, lista e corpo enorme são recusados."""
    rota = "/api/estudos/abrir"
    assert cliente.pedir("POST", rota, b"a=1",
                         Content_Type="application/x-www-form-urlencoded")[0] == 400
    assert cliente.pedir("POST", rota, b"{}", Content_Type="text/plain")[0] == 400
    for corpo in (b"{", b"[1]", b"\xff"):
        assert cliente.pedir("POST", rota, corpo)[0] == 400
    assert cliente.pedir("POST", rota, b"",
                         Content_Length=str(MAX_CORPO + 1))[0] == 400


def test_absurd_values_are_bad_requests(
    cliente: Cliente, estudo: dict[str, Any],
) -> None:
    """Byte nulo e número de cinco mil dígitos dão 400, e não erro interno."""
    enorme = "9" * 5000
    for caminho, corpo in (
            ("estudos/abrir", {"caminho": "/tmp/a\0b"}),
            ("estudos/criar", {"nome": "x", "pasta": "/tmp\0"}),
            (f"{_rota(estudo)}/revelar", {"arquivo": "a\0"})):
        status, resposta = cliente.api("POST", caminho, corpo)
        assert status == 400 and "caractere" in resposta["erro"]
    assert cliente.api("PUT", "ambiente", {"dicionarios": "/a\0"})[0] == 400
    for caminho in ("estudos/abrir", "estudos/criar"):
        status, resposta = cliente.api("POST", caminho, {
            "caminho": "/tmp/a\ud800", "nome": "x", "pasta": "/tmp/a\ud800"})
        assert status == 400 and "JSON" in resposta["erro"]
    assert cliente.api("GET", f"tarefas/x?desde={enorme}")[0] == 400
    assert cliente.api("GET", (
        f"{_rota(estudo)}/tabela?arquivo=forms.csv&inicio={enorme}"))[0] == 400
    status, _, dados = cliente.pedir(
        "POST", "/api/estudos/exemplo", b"{}", Content_Length=enorme)
    assert status == 400 and "grande" in json.loads(dados)["erro"]
    tabela = {"colunas": ["file", "sexo"], "linhas": [["A1.txt", "F\0"]]}
    assert cliente.api("PUT", f"estudos/{estudo['id']}/metadata", tabela)[0] == 422


@pytest.mark.parametrize("metodo", ["DELETE", "HEAD", "OPTIONS", "PATCH", "TRACE",
                                    "XYZ", "PUT"])
def test_method_not_accepted(cliente: Cliente, metodo: str) -> None:
    """Método estranho, ou de outra rota, dá 405 em português."""
    status, cabecalhos, dados = cliente.pedir(metodo, "/api/estado")
    assert status == 405 and "GET" in cabecalhos["Allow"]
    if metodo != "HEAD":
        assert "não aceita" in json.loads(dados)["erro"]


def test_listens_only_on_this_computer(servidor: Servidor) -> None:
    """RNF-09 O endereço é o local."""
    assert servidor.server_address[0] == "127.0.0.1"


def test_page_and_static_headers(cliente: Cliente) -> None:
    """A página sai sem cache e com CSP, e nada fora de ``estatico`` sai."""
    for caminho in ("/", "/estatico/index.html"):
        status, cabecalhos, _ = cliente.pedir("GET", caminho)
        assert status == 200 and cabecalhos["Cache-Control"] == "no-store"
        assert cabecalhos["Content-Type"] == "text/html; charset=utf-8"
        assert "default-src 'self'" in cabecalhos["Content-Security-Policy"]
        assert "unsafe-inline" not in cabecalhos["Content-Security-Policy"]
    for caminho in ("/estatico/../rotas.py", "/estatico/..%2Frotas.py",
                    "/estatico/", "/estatico", "/outra", "/api", "/api/nada"):
        assert cliente.pedir("GET", caminho)[0] == 404


def test_output_file_is_sandboxed(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """O HTML do pipeline sai isolado, e o download pede para salvar."""
    rodada = _rota(estudo)
    saida = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"] / "saida"
    gravar(saida / "report.html", "<p>oi</p>")
    gravar(saida / "chd" / "nuvem ção.csv", "a;b\n")
    rota = f"/api/{rodada}/arquivo"
    status, cabecalhos, dados = cliente.pedir("GET", f"{rota}/report.html")
    assert (status, dados) == (200, b"<p>oi</p>")
    politica = cabecalhos["Content-Security-Policy"]
    assert politica.startswith("sandbox allow-scripts allow-downloads;")
    nome = quote("nuvem ção.csv")
    _, cabecalhos, _ = cliente.pedir("GET", f"{rota}/chd/{nome}?baixar=1")
    assert cabecalhos["Content-Disposition"] == f"attachment; filename*=UTF-8''{nome}"


@pytest.mark.parametrize("nome", ["report.html", "figura.svg", "dados.json"])
def test_output_file_never_gets_the_app_origin(
    cliente: Cliente, estudo: dict[str, Any], nome: str,
) -> None:
    """Nenhum arquivo do estudo roda com a origem que fala com a API."""
    saida = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"] / "saida"
    gravar(saida / nome, "<svg/>")
    _, cabecalhos, _ = cliente.pedir("GET", f"/api/{_rota(estudo)}/arquivo/{nome}")
    politicas = cabecalhos.get_all("Content-Security-Policy")
    assert len(politicas) == 1 and "sandbox" in politicas[0]
    assert "allow-same-origin" not in politicas[0]


def test_file_outside_the_output_is_refused(
    cliente: Cliente, estudo: dict[str, Any], tmp_path: Path,
) -> None:
    """Caminho que sobe e atalho que sai da pasta não são entregues."""
    rodada = _rota(estudo)
    saida = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"] / "saida"
    saida.mkdir(exist_ok=True)
    gravar(tmp_path / "segredo.txt", FALA)
    (saida / "atalho.txt").symlink_to(tmp_path / "segredo.txt")
    for caminho in ("../rodada.json", "..%2Frodada.json", "atalho.txt",
                    "%2Fetc%2Fpasswd", "a%00b", "."):
        status, _, dados = cliente.pedir("GET", f"/api/{rodada}/arquivo/{caminho}")
        assert status in (400, 403, 404), caminho
        assert FALA.encode() not in dados
    assert cliente.api("GET", f"{rodada}/tabela?arquivo=../rodada.json")[0] in (
        400, 403, 404)


def test_internal_error_hides_the_text(
    cliente: Cliente, monkeypatch: pytest.MonkeyPatch,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Erro inesperado não leva o texto dele à página nem ao terminal."""
    def quebrar(*_: Any) -> None:
        raise KeyError(FALA)

    monkeypatch.setattr(rotas.catalogo, "carregar", quebrar)
    status, resposta = cliente.api("GET", "catalogo")
    saida = capfd.readouterr()
    assert status == 500 and "KeyError" in resposta["erro"]
    assert FALA not in resposta["erro"] + saida.out + saida.err


# ------------------------------------------------------------------------ rotas


def test_state_and_catalog(cliente: Cliente) -> None:
    """O estado inicial e o catálogo."""
    status, estado = cliente.api("GET", "estado")
    assert status == 200
    assert (estado["recentes"], estado["tarefa"], estado["fila"]) == ([], None, [])
    assert not estado["exemplo"]["existe"]
    assert cliente.api("GET", "catalogo")[1]["comandos"]


def test_example_opens_and_is_recent(cliente: Cliente) -> None:
    """O exemplo abre com o corpus sintético e uma rodada."""
    status, resposta = cliente.api("POST", "estudos/exemplo")
    assert status == 200 and resposta["estudo"]["exemplo"]
    assert len(resposta["estudo"]["rodadas"]) == 1
    recente = cliente.api("GET", "estado")[1]["recentes"][0]
    assert recente["exemplo"] and recente["id"] == resposta["estudo"]["id"]
    rodada = resposta["estudo"]["rodadas"][0]
    assert recente["ultima_rodada"] == {
        "nome": rodada["nome"], "em": rodada["criada_em"]}
    corpus = cliente.api("GET", f"estudos/{recente['id']}/corpus")[1]
    assert corpus["documentos"]


def test_open_offers_the_corpus_folder(cliente: Cliente, tmp_path: Path) -> None:
    """Pasta sem ficha oferece as subpastas, e a escolha abre o estudo."""
    pasta = tmp_path / "Meu estudo"
    gravar(pasta / "entrevistas" / "A1.txt", "oi\n")
    status, resposta = cliente.api("POST", "estudos/abrir", {"caminho": str(pasta)})
    assert status == 200 and not resposta["aberto"]
    assert resposta["candidatas"]
    status, resposta = cliente.api("POST", "estudos/abrir", {
        "caminho": str(pasta), "corpus": "entrevistas"})
    assert resposta["aberto"], resposta
    proprio = cliente.api("POST", "estudos/abrir", {
        "caminho": str(tmp_path / "Meu estudo" / "entrevistas")})[1]
    assert proprio["propria_pasta"]["corpus"] == "entrevistas"


def test_study_inside_git_is_refused(cliente: Cliente, tmp_path: Path) -> None:
    """Dado de pesquisa não fica dentro de repositório."""
    (tmp_path / "repo" / ".git").mkdir(parents=True)
    gravar(tmp_path / "repo" / "estudo" / "corpus" / "A1.txt", "oi\n")
    caminho = str(tmp_path / "repo" / "estudo")
    assert cliente.api("POST", "estudos/abrir", {"caminho": caminho})[0] == 409
    assert cliente.api("POST", "estudos/criar", {
        "nome": "Novo", "pasta": str(tmp_path / "repo")})[0] == 409


def test_wrong_fields(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """Campo ausente ou de outro tipo vira 400."""
    rodada = _rota(estudo)
    for metodo, rota, corpo in (
        ("POST", "estudos/abrir", {}), ("POST", "estudos/abrir", {"caminho": 3}),
        ("PUT", f"{rodada}/listas/stopwords", {"itens": "dor"}),
        ("POST", f"{rodada}/tarefas", {"comando": "chd", "opcoes": []}),
        ("POST", f"{rodada}/buscar", {"consulta": "dor", "janela": "6"}),
        ("GET", "tarefas/x?desde=-1", None),
    ):
        assert cliente.api(metodo, rota, corpo)[0] == 400, rota
    assert cliente.api("GET", "tarefas/x")[0] == 404
    assert cliente.api("GET", "estudos/nada")[0] == 404


def test_round_cycle(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """Lista, notas, rodada nova e comparação pela API."""
    rodada = _rota(estudo)
    status, lista = cliente.api("PUT", f"{rodada}/listas/stopwords", {
        "itens": [{"palavra": "né"}]})
    assert status == 200 and [i["palavra"] for i in lista["itens"]] == ["né"]
    status, erro = cliente.api("PUT", f"{rodada}/listas/sinonimos", {"itens": [
        {"variante": "a", "canonico": "b"}, {"variante": "b", "canonico": "a"}]})
    assert status == 422 and erro["problemas"]
    vista = cliente.api("PUT", rodada, {"notas": "primeira"})[1]
    assert vista["notas"] == "primeira" and vista["listas"]["stopwords"] == 1
    nova = cliente.api("POST", f"estudos/{estudo['id']}/rodadas", {
        "nome": "Sem né", "de": estudo["rodadas"][0]["id"]})[1]
    assert nova["listas"]["stopwords"] == 1
    status, lado = cliente.api("GET", (
        f"estudos/{estudo['id']}/comparar?rodadas="
        f"{estudo['rodadas'][0]['id']},{nova['id']}"))
    assert status == 200 and len(lado["rodadas"]) == 2


def test_terminal_round_is_read_only(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """Rodada do terminal, com barra no id, aparece e não aceita mudança."""
    pasta = Path(estudo["caminho"])
    gravar_preparo(pasta / "analises" / "run_1", Path(estudo["corpus"]))
    rodada = _rota(estudo, "ext:analises/run_1")
    status, vista = cliente.api("GET", rodada)
    assert status == 200 and not vista["editavel"]
    assert cliente.api("PUT", rodada, {"notas": "x"})[0] == 409
    assert cliente.api("PUT", f"{rodada}/listas/stopwords", {"itens": []})[0] == 409
    assert cliente.api("POST", f"{rodada}/tarefas", {"comando": "chd"})[0] == 409


def test_metadata_is_written(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """A tabela de variáveis é gravada e volta com os avisos."""
    rota = f"estudos/{estudo['id']}/metadata"
    status, corpus = cliente.api("PUT", rota, {
        "colunas": ["file", "sexo"], "linhas": [["A1.txt", "F"]]})
    assert status == 200, corpus
    assert corpus["metadata"]["linhas"][0] == ["A1.txt", "F"]
    assert cliente.api("PUT", rota, {"colunas": [], "linhas": ["x"]})[0] == 400


def test_corpus_only_in_the_cloud(
    cliente: Cliente, estudo: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Arquivo só na nuvem vira aviso, sem abrir o arquivo e sem 500."""
    pasta = Path(estudo["caminho"])
    gravar_preparo(pasta / "run_1", Path(estudo["corpus"]))
    rodada = _rota(estudo, "ext:run_1")
    assert cliente.api("GET", rodada)[1]["corpus_aviso"] is None
    gravar(Path(estudo["corpus"]) / ".A2.txt.icloud", "x")
    vista = cliente.api("GET", rodada)[1]
    assert not vista["corpus_mudou"] and "A2.txt" in vista["corpus_aviso"]
    corpus = cliente.api("GET", f"estudos/{estudo['id']}/corpus")[1]
    assert any("nuvem" in p["mensagem"] for p in corpus["problemas"])


def test_file_system_error_is_explained(
    cliente: Cliente, estudo: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Leitura que expira na pasta sincronizada diz o que fazer."""
    def expirar(*_: Any) -> None:
        raise TimeoutError(60, "Operation timed out", FALA)

    monkeypatch.setattr(rotas.corpus, "descrever", expirar)
    status, erro = cliente.api("GET", f"estudos/{estudo['id']}/corpus")
    assert status == 500 and "iCloud" in erro["erro"] and FALA not in erro["erro"]

    def encher(*_: Any) -> None:
        raise OSError(errno.ENOSPC, "No space left on device", FALA)

    monkeypatch.setattr(rotas.corpus, "descrever", encher)
    status, erro = cliente.api("GET", f"estudos/{estudo['id']}/corpus")
    assert status == 500 and "disco está cheio" in erro["erro"]


def test_search_with_damaged_preparation_asks_to_prepare(
    cliente: Cliente, estudo: dict[str, Any],
) -> None:
    """A busca responde como Calibrar, e não com o erro do script."""
    saida = _achar_lista(estudo).parents[1] / "saida"
    gravar(saida / "prepared.json", '{"n_uci": 2')
    status, erro = cliente.api("POST", f"{_rota(estudo)}/buscar", {"consulta": "dor"})
    assert status == 409 and erro["erro"].endswith("está danificado. Prepare de novo.")


def test_study_deleted_while_open(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """Pasta movida com a interface aberta vira 404, e o recente avisa."""
    pasta = Path(estudo["caminho"])
    pasta.rename(pasta.with_name("Mudou"))
    for rota in (f"estudos/{estudo['id']}", _rota(estudo)):
        assert cliente.api("GET", rota)[0] == 404
    recente = cliente.api("GET", "estado")[1]["recentes"][0]
    assert not recente["existe"] and recente["ultima_rodada"] is None
    status, estado = cliente.api("POST", "recentes/tirar", {"id": recente["id"]})
    assert (status, estado["recentes"]) == (200, [])
    assert pasta.with_name("Mudou").is_dir()
    assert cliente.api("POST", "recentes/tirar", {"id": recente["id"]})[0] == 404


def test_study_reopens_after_restart(
    cliente: Cliente, estudo: dict[str, Any], servidor: Servidor,
) -> None:
    """Depois de reiniciar, a página aberta continua no mesmo estudo."""
    servidor.aplicacao._abertos.clear()
    assert cliente.api("GET", _rota(estudo))[0] == 200


def test_task_fails_with_the_reason(
    cliente: Cliente, estudo: dict[str, Any], tmp_path: Path, servidor: Servidor,
) -> None:
    """O script real falha com dicionário de mentira, e a tarefa explica."""
    gravar(tmp_path / "dic" / "lexique_pt.txt", "x")
    servidor.aplicacao.configuracao.gravar_pastas(str(tmp_path / "dic"), None)
    status, tarefa = cliente.api("POST", f"{_rota(estudo)}/tarefas", {
        "comando": "prepare", "opcoes": {}})
    assert status == 200, tarefa
    limite = time.monotonic() + 60
    while tarefa["fim"] is None and time.monotonic() < limite:
        time.sleep(0.1)
        tarefa = cliente.api("GET", f"tarefas/{tarefa['id']}")[1]
    assert tarefa["situacao"] == "falhou" and tarefa["mensagem"]
    # em outra sessão, a tarefa é lida do registro
    servidor.aplicacao.executor._tarefas.clear()
    antiga = cliente.api("GET", f"tarefas/{tarefa['id']}")[1]
    assert (antiga["situacao"], antiga["linhas"]) == ("falhou", tarefa["linhas"])
    assert cliente.api("POST", f"tarefas/{tarefa['id']}/cancelar")[0] == 404


def test_finder_routes(
    cliente: Cliente, estudo: dict[str, Any], monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Escolher e revelar passam o caminho conferido."""
    vistos: list[Path] = []
    monkeypatch.setattr(sistema, "escolher", lambda titulo, tipo: None)
    monkeypatch.setattr(sistema, "revelar", vistos.append)
    assert cliente.api("POST", "escolher-pasta") == (200, {"caminho": None})
    rota = f"estudos/{estudo['id']}/revelar"
    assert cliente.api("POST", rota, {"alvo": "corpus"})[1] == {"revelado": True}
    assert cliente.api("POST", rota, {"alvo": "/etc"})[0] == 400
    assert cliente.api("POST", f"{_rota(estudo)}/revelar", {
        "arquivo": "../rodada.json"})[0] in (400, 403, 404)
    assert cliente.api("POST", f"{_rota(estudo)}/listas/stopwords/revelar")[0] == 200
    assert cliente.api("POST", f"{_rota(estudo)}/listas/outra/revelar")[0] == 404
    assert vistos[0] == Path(estudo["corpus"])
    assert vistos[1:] == [_achar_lista(estudo)]


def test_unreadable_list_is_recovered(
    cliente: Cliente, estudo: dict[str, Any],
) -> None:
    """A rota de recuperar diz que não há cópia, sem mexer no arquivo."""
    lista = _achar_lista(estudo)
    lista.write_bytes(bytes(range(256)))
    rota = f"{_rota(estudo)}/listas/stopwords"
    lida = cliente.api("GET", rota)[1]
    assert lida["ilegivel"] and not lida["tem_copia"]
    status, erro = cliente.api("POST", f"{rota}/recuperar")
    assert status == 409 and "Não há cópia" in erro["erro"]
    assert lista.read_bytes() == bytes(range(256))


# ------------------------------------------------------------ entrada e atalho


def test_busy_port_is_explained(servidor: Servidor) -> None:
    """Porta exigida e ocupada vira frase."""
    with pytest.raises(ErroInterface, match="ocupada"):
        Servidor(servidor.aplicacao, servidor.server_port)


def _abrir_programa(config: Path, *extras: str, **variaveis: str,
                    ) -> subprocess.Popen[str]:
    return subprocess.Popen(
        [sys.executable, str(RAIZ / "run_interface.py"), "--porta", "0",
         "--config", str(config), *(extras or ["--sem-navegador"])],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, env={**os.environ, **variaveis})


def _esperar_arquivo(caminho: Path, linhas: int) -> list[str]:
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        lidas = caminho.read_text().splitlines() if caminho.is_file() else []
        if len(lidas) >= linhas:
            return lidas
        time.sleep(0.05)
    raise AssertionError(f"{caminho.name} não chegou a {linhas} linha(s)")


def test_second_double_click_opens_the_page(tmp_path: Path) -> None:
    """A segunda instância faz a primeira abrir a página, e sai com 0."""
    config, abertas = tmp_path / "c.json", tmp_path / "abertas.txt"
    navegador = tmp_path / "navegador"
    navegador.write_text(f'#!/bin/sh\necho "$1" >> "{abertas}"\n')
    navegador.chmod(0o755)
    variaveis = {"BROWSER": str(navegador)}
    # sem --sem-navegador: a opção de porta só ocupa o lugar dos extras
    extras = ("--porta", "0")
    primeira = _abrir_programa(config, *extras, **variaveis)
    try:
        assert len(_esperar_arquivo(abertas, 1)) == 1
        segunda = _abrir_programa(config, *extras, **variaveis)
        assert "aberta de novo no navegador" in segunda.communicate(timeout=30)[0]
        assert segunda.returncode == 0
        urls = _esperar_arquivo(abertas, 2)
        assert urls[0] != urls[1] and "?token=" in urls[1]
        calada = _abrir_programa(config, "--sem-navegador")
        assert "outra janela" in calada.communicate(timeout=30)[0]
        assert primeira.stdout is not None
        escritas = [primeira.stdout.readline() for _ in range(3)]
        assert "?token=" in escritas[2] and escritas[2] != escritas[0]
        assert len(abertas.read_text().splitlines()) == 2
    finally:
        primeira.terminate()
        primeira.communicate(timeout=30)
    assert primeira.returncode == 0
    assert config.with_suffix(".trava").read_text() == ""


@pytest.mark.parametrize("texto", ["", "abc", "0", "-1", "1", "99999999999999999999"])
def test_unreadable_pid_is_explained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str], texto: str,
) -> None:
    """Sem PID de confiança, nenhum sinal sai e a mensagem diz o que fazer."""
    trava = tmp_path / "c.trava"
    trava.write_text(texto)
    monkeypatch.setattr(run_interface, "ESPERA_DO_PID", 0.0)
    enviados: list[int] = []

    def matar(pid: int, _: int) -> None:
        enviados.append(pid)
        raise OverflowError

    monkeypatch.setattr(os, "kill", matar)
    assert run_interface._chamar_a_aberta(trava, True) == 1
    assert "já está aberto" in capsys.readouterr().err
    assert enviados in ([], [99999999999999999999])


def test_leftover_pid_is_erased_with_the_lock(tmp_path: Path) -> None:
    """PID de instância morta some antes que alguém mande sinal a ele."""
    caminho = tmp_path / "c.trava"
    caminho.write_text("4242")
    trava = run_interface._travar(caminho)
    assert trava is not None and caminho.read_text() == ""
    trava.write("77")
    trava.flush()
    assert run_interface._travar(caminho) is None
    assert caminho.read_text() == "77"
    trava.close()


@pytest.mark.parametrize("sinal", [signal.SIGINT, signal.SIGHUP])
def test_run_interface_opens_once_and_stops(tmp_path: Path, sinal: int) -> None:
    """RF-01 Mostra só a URL e o aviso, e encerra limpo."""
    programa = _abrir_programa(tmp_path / "c.json")
    try:
        assert programa.stdout is not None
        primeira = programa.stdout.readline()
        assert re.fullmatch(
            r"AQS aberto em http://127\.0\.0\.1:\d+/\?token=\S+\n", primeira)
        assert "Control+C" in programa.stdout.readline()
        programa.send_signal(sinal)
        resto, _ = programa.communicate(timeout=30)
        assert (programa.returncode, resto) == (0, "")
        # o que o programa gravou é o que o atalho vai ler
        em_uso = Path(sys.executable)
        if em_uso.parent != RAIZ / ".venv" / "bin":
            gravado = json.loads((tmp_path / "c.json").read_text())["python"]
            assert gravado == str(em_uso)
    finally:
        if programa.poll() is None:
            programa.kill()


#: Abre o programa e manda o sinal num instante ruim. Com "tranca", ele chega
#: enquanto a espera do programa segura a própria tranca. Sem isso, ou se o
#: programa não usa tranca, vai a outra linha de execução e não acorda a principal.
SINAL_EM_HORA_RUIM = """
import os, signal, sys, threading, time
import run_interface
esperar = threading.Condition.wait
def esperar_com_sinal(self, timeout=None):
    if sys._getframe(2).f_globals["__name__"] == "run_interface":
        os.kill(os.getpid(), signal.SIGHUP)
    return esperar(self, timeout)
def mandar():
    time.sleep(2)
    signal.pthread_kill(threading.get_ident(), signal.SIGHUP)
if sys.argv[2] == "tranca":
    threading.Condition.wait = esperar_com_sinal
threading.Thread(target=mandar, daemon=True).start()
sys.exit(run_interface.main(["--porta", "0", "--sem-navegador", "--config",
                             sys.argv[1]]))
"""


@pytest.mark.parametrize("instante", ["tranca", "outra linha"])
def test_signal_at_a_bad_moment_still_stops(tmp_path: Path, instante: str) -> None:
    """RF-01 O sinal de encerrar vale em qualquer instante da espera."""
    feito = subprocess.run(
        [sys.executable, "-c", SINAL_EM_HORA_RUIM, str(tmp_path / "c.json"),
         instante], cwd=RAIZ, stdin=subprocess.DEVNULL, capture_output=True,
        text=True, timeout=20)
    assert (feito.returncode, feito.stderr) == (0, "")


@pytest.mark.parametrize("antes", [None, "/nao/existe/python", 3])
def test_python_is_saved_when_missing_or_gone(tmp_path: Path, antes: Any) -> None:
    """Chave ausente, morta ou estranha recebe o Python, sem resolver o link."""
    config = tmp_path / "c.json"
    if antes is not None:
        gravar(config, {"python": antes, "recentes": ["/a"]})
    link = tmp_path / "venv" / "bin" / "python"
    link.parent.mkdir(parents=True)
    link.symlink_to(sys.executable)
    assert Configuracao(config).guardar_python(str(link), tmp_path / "clone")
    lido = json.loads(config.read_text())
    assert lido["python"] == str(link)
    assert lido.get("recentes") == (["/a"] if antes is not None else None)


def test_valid_python_is_kept(tmp_path: Path) -> None:
    """Uma chave que aponta para arquivo existente não é trocada."""
    config = tmp_path / "c.json"
    outro = tmp_path / "outro_python"
    gravar(outro, "x")
    gravar(config, {"python": str(outro)})
    assert not Configuracao(config).guardar_python(sys.executable, tmp_path / "clone")
    assert json.loads(config.read_text())["python"] == str(outro)


def test_python_of_the_program_folder_is_not_saved(tmp_path: Path) -> None:
    """O .venv da pasta do programa já é o primeiro que o atalho procura."""
    config = tmp_path / "c.json"
    proprio = tmp_path / "clone" / ".venv" / "bin" / "python3"
    assert not Configuracao(config).guardar_python(str(proprio), tmp_path / "clone")
    assert not config.exists()


@pytest.mark.skipif(shutil.which("zsh") is None or sys.platform != "darwin",
                    reason="o atalho é do macOS")
def test_atalho_finds_python(tmp_path: Path) -> None:
    """O atalho usa o .venv, depois a configuração, e senão explica."""
    clone = tmp_path / "meu clone"
    clone.mkdir()
    shutil.copy(RAIZ / "AQS.command", clone)
    config = tmp_path / "c.json"
    variaveis = {**os.environ, "AQS_CONFIG": str(config)}

    def rodar() -> subprocess.CompletedProcess[str]:
        return subprocess.run([str(clone / "AQS.command")], env=variaveis,
                              stdin=subprocess.DEVNULL, capture_output=True,
                              text=True, timeout=30, check=False)

    falta = rodar()
    assert falta.returncode == 1 and "não achou o Python" in falta.stdout
    assert falta.stdout.index("run_interface.py") < falta.stdout.index("-m venv")
    falso = tmp_path / "python falso"
    falso.write_text('#!/bin/sh\necho "rodou $1"\n')
    falso.chmod(0o755)
    config.write_text(json.dumps({"python": str(falso)}))
    achado = rodar()
    assert achado.returncode == 0
    assert f"rodou {clone.resolve()}/run_interface.py" in achado.stdout
    assert os.access(RAIZ / "AQS.command", os.X_OK)


def test_figure_of_the_class_test(cliente: Cliente, estudo: dict[str, Any]) -> None:
    """RF-06 A figura sai dos testes já feitos, e sem teste a rota dá 404."""
    pasta = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"]
    rota = f"/api/{_rota(estudo)}/teste-classes/figura"
    assert cliente.pedir("GET", rota)[0] == 404
    for k in (2, 3):
        gravar_chd(pasta / "teste_classes" / f"k{k}", classes=k)

    status, cabecalhos, primeira = cliente.pedir("GET", rota)

    assert (status, cabecalhos["Content-Type"]) == (200, "image/png")
    assert primeira.startswith(b"\x89PNG")
    _, cabecalhos, segunda = cliente.pedir("GET", f"{rota}?baixar=1")
    assert "numero_de_classes.png" in cabecalhos["Content-Disposition"]
    assert segunda == primeira
    assert {p.name for p in (pasta / "teste_classes").iterdir()} == {
        "k2", "k3", "numero_de_classes.png"}


def test_figure_of_the_class_test_does_not_leave_the_round(
    cliente: Cliente, estudo: dict[str, Any], tmp_path: Path,
) -> None:
    """Pasta dos testes trocada por um atalho não recebe a figura."""
    pasta = Path(estudo["caminho"]) / "rodadas" / estudo["rodadas"][0]["id"]
    gravar_chd(tmp_path / "fora" / "k2")
    (pasta / "teste_classes").symlink_to(tmp_path / "fora")
    status, _, _ = cliente.pedir("GET", f"/api/{_rota(estudo)}/teste-classes/figura")
    assert status == 409
    assert [p.name for p in (tmp_path / "fora").iterdir()] == ["k2"]
