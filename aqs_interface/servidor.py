"""Servidor HTTP local: sessão, origem, limites e arquivos.

Escuta só em ``127.0.0.1``. As rotas e as regras do estudo ficam em ``rotas``.
"""

from __future__ import annotations

import hmac
import json
import secrets
import shutil
import socketserver
import sys
import threading
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .arquivos import resolver_arquivo
from .erros import (
    MSG_DISCO_CHEIO,
    AcessoNegado,
    ErroInterface,
    NaoEncontrado,
    RequisicaoInvalida,
    conferir_disco_cheio,
)
from .rotas import MAX_DIGITOS, Aplicacao, Arquivo

ENDERECO = "127.0.0.1"
NOMES_DO_COMPUTADOR = (ENDERECO, "localhost")
PORTA_PREFERIDA = 8765
PASTA_ESTATICA = Path(__file__).resolve().parent / "estatico"
PAGINA_INICIAL = "index.html"
MAX_CORPO = 5 * 1024 * 1024
TEMPO_DA_CONEXAO = 60
BYTES_DO_SEGREDO = 32
TIPO_JSON = "application/json"
METODO_RECUSADO = HTTPStatus.METHOD_NOT_ALLOWED
ACEITOS = "GET, POST, PUT"
#: De onde um pedido à API pode vir, quando o navegador informa.
ORIGENS_DO_NAVEGADOR = frozenset({"same-origin", "none"})

TIPOS = {
    ".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8", ".json": "application/json",
    ".csv": "text/csv; charset=utf-8", ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8", ".log": "text/plain; charset=utf-8",
    ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml",
    ".ico": "image/x-icon", ".woff2": "font/woff2", ".pdf": "application/pdf",
}
TIPO_DESCONHECIDO = "application/octet-stream"
CSP_DA_PAGINA = (
    "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)
#: O que o pipeline gera roda isolado, sem sessão, sem API e sem rede. Baixar
#: serve aos botões do explorador.
CSP_DO_ARQUIVO = (
    "sandbox allow-scripts allow-downloads; default-src 'none'; img-src data: blob:; "
    "style-src 'unsafe-inline'; script-src 'unsafe-inline'; font-src data:"
)
CABECALHOS = (
    ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"), ("Cross-Origin-Resource-Policy", "same-origin"),
)
PAGINA_SEM_SESSAO = (
    "<!doctype html><html lang=\"pt-BR\"><meta charset=\"utf-8\">"
    "<title>AQS</title><h1>Abra o AQS pela janela do Terminal</h1>"
    "<p>Este endereço só funciona a partir do programa. Na janela do Terminal que "
    "abriu com o AQS, aperte Enter para abrir a página de novo.</p></html>"
)
MSG_SEM_SESSAO = (
    "A sessão terminou. Na janela do Terminal do AQS, aperte Enter para abrir a "
    "página de novo."
)
MSG_PEDIDO_ILEGIVEL = "A interface não entendeu este pedido."
MSG_ORIGEM = "Este pedido veio de fora da interface e foi recusado."
MSG_ERRO_DE_ARQUIVO = (
    "Não consegui ler ou gravar na pasta do estudo ({tipo}). Confira se ela existe, "
    "se há espaço em disco e se o programa tem permissão. Se ela fica no iCloud ou "
    "no Google Drive, o arquivo pode estar só na nuvem: baixe para o computador e "
    "tente de novo."
)
MSG_ERRO_INTERNO = (
    "A interface encontrou um erro inesperado ({local}). Tente de novo. Se "
    "continuar, guarde esta frase para a correção."
)


class Servidor(ThreadingHTTPServer):
    """Servidor local com uma sessão."""

    daemon_threads = True

    def __init__(self, aplicacao: Aplicacao, porta: int | None = None) -> None:
        """Abre a porta e cria a sessão.

        Args:
            aplicacao: estado e rotas.
            porta: porta exigida. Sem ela, a preferida ou outra livre.

        Raises:
            ErroInterface: se a porta exigida está ocupada.
        """
        self.aplicacao = aplicacao
        self._segredo = secrets.token_urlsafe(BYTES_DO_SEGREDO)
        self._bilhetes: set[str] = set()
        self._trava = threading.Lock()
        try:
            super().__init__(
                (ENDERECO, PORTA_PREFERIDA if porta is None else porta), Tratador)
        except OSError as erro:
            if porta is not None:
                raise ErroInterface(
                    f"A porta {porta} está ocupada. Escolha outra em --porta."
                ) from erro
            super().__init__((ENDERECO, 0), Tratador)

    def server_bind(self) -> None:
        """Abre a porta sem consultar o nome do computador na rede."""
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = ENDERECO, self.server_address[1]

    @property
    def nome_do_cookie(self) -> str:
        """Nome do cookie, por porta, porque o navegador não separa portas."""
        return f"aqs_sessao_{self.server_port}"

    def criar_url(self) -> str:
        """Cria um endereço de abertura, que vale uma vez.

        Returns:
            A URL com o bilhete.
        """
        bilhete = secrets.token_urlsafe(BYTES_DO_SEGREDO)
        with self._trava:
            self._bilhetes.add(bilhete)
        return f"http://{ENDERECO}:{self.server_port}/?token={bilhete}"

    def trocar_bilhete(self, bilhete: str) -> str | None:
        """Troca o bilhete da URL pelo segredo da sessão.

        Args:
            bilhete: valor recebido na URL.

        Returns:
            O segredo, ou None se o bilhete não existe ou já foi usado.
        """
        with self._trava:
            if bilhete not in self._bilhetes:
                return None
            self._bilhetes.remove(bilhete)
        return self._segredo

    def conferir_segredo(self, valor: str) -> bool:
        """Diz se o valor do cookie é o da sessão."""
        return hmac.compare_digest(valor.encode(), self._segredo.encode())

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Cala a conexão interrompida e não mostra dados do pedido."""
        erro = sys.exception() if hasattr(sys, "exception") else sys.exc_info()[1]
        if erro is not None and not isinstance(erro, (ConnectionError, TimeoutError)):
            print(f"Erro na conexão: {_localizar(erro)}", file=sys.stderr)


class Tratador(BaseHTTPRequestHandler):
    """Lê um pedido, confere a sessão e escreve a resposta."""

    protocol_version = "HTTP/1.1"
    server_version = "AQS"
    sys_version = ""
    timeout = TEMPO_DA_CONEXAO
    server: Servidor

    def do_GET(self) -> None:  # noqa: N802 - nome exigido pela biblioteca
        """Responde a leitura."""
        self._atender()

    def do_POST(self) -> None:  # noqa: N802
        """Responde a ação."""
        self._atender()

    def do_PUT(self) -> None:  # noqa: N802
        """Responde a gravação."""
        self._atender()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Não escreve pedidos no terminal, que podem ter nome de documento."""

    def _atender(self) -> None:
        """Ponto de entrada: todo erro vira resposta com frase em português."""
        try:
            self._encaminhar()
        except ErroInterface as erro:
            self._recusar(erro.status, erro.para_json())
        except ConnectionError:
            self.close_connection = True
        except OSError as erro:
            self._recusar(HTTPStatus.INTERNAL_SERVER_ERROR, {
                "erro": MSG_DISCO_CHEIO if conferir_disco_cheio(erro)
                else MSG_ERRO_DE_ARQUIVO.format(tipo=type(erro).__name__)})
        except Exception as erro:  # noqa: BLE001 - a conexão precisa de resposta
            # só o tipo e o lugar: o texto do erro pode ter fala do corpus
            local = _localizar(erro)
            print(f"Erro interno: {local}", file=sys.stderr)
            self._recusar(HTTPStatus.INTERNAL_SERVER_ERROR,
                          {"erro": MSG_ERRO_INTERNO.format(local=local)})

    def _encaminhar(self) -> None:
        """Confere o endereço e separa a abertura, a página e a API."""
        nomes = self.headers.get_all("Host") or []
        aceitos = {f"{n}:{self.server.server_port}" for n in NOMES_DO_COMPUTADOR}
        if len(nomes) != 1 or nomes[0].lower() not in aceitos:
            raise AcessoNegado(MSG_ORIGEM)
        # o caminho é separado antes de decodificar: "%2F" não vira divisão
        endereco = urlsplit(self.path)
        segmentos = [unquote(s) for s in endereco.path.split("/")[1:]]
        consulta = parse_qs(endereco.query, keep_blank_values=True)
        if self.command == "GET" and segmentos == [""] and "token" in consulta:
            self._abrir_sessao(consulta["token"][-1])
            return
        if not self._tem_sessao():
            if segmentos[0] == "api" or self.command != "GET":
                raise AcessoNegado(MSG_SEM_SESSAO)
            self._enviar(HTTPStatus.FORBIDDEN, PAGINA_SEM_SESSAO.encode(),
                         TIPOS[".html"], CSP_DA_PAGINA)
            return
        if segmentos[0] == "api":
            self._responder_api(segmentos[1:], consulta)
        elif self.command == "GET":
            self._servir_pagina(segmentos)
        else:
            raise NaoEncontrado("Este endereço não existe na interface.")

    def _abrir_sessao(self, bilhete: str) -> None:
        """Troca o bilhete pelo cookie e tira o bilhete do endereço."""
        segredo = self.server.trocar_bilhete(bilhete)
        extras = [("Location", "/")]
        if segredo is not None:
            extras.append(("Set-Cookie", (
                f"{self.server.nome_do_cookie}={segredo}; Path=/; HttpOnly; "
                "SameSite=Strict")))
        self._enviar(HTTPStatus.SEE_OTHER, b"", TIPOS[".txt"], CSP_DA_PAGINA, extras)

    def _tem_sessao(self) -> bool:
        """Se o cookie da sessão veio no pedido."""
        for parte in ";".join(self.headers.get_all("Cookie") or []).split(";"):
            nome, _, valor = parte.strip().partition("=")
            if (nome == self.server.nome_do_cookie
                    and self.server.conferir_segredo(valor)):
                return True
        return False

    def _responder_api(self, segmentos: list[str], consulta: dict[str, Any]) -> None:
        """Confere a origem, lê o corpo e chama a rota."""
        origem = self.headers.get("Origin")
        veio_de = self.headers.get("Sec-Fetch-Site")
        if origem is not None and origem != f"http://{self.headers['Host'].lower()}":
            raise AcessoNegado(MSG_ORIGEM)
        if veio_de is not None and veio_de not in ORIGENS_DO_NAVEGADOR:
            raise AcessoNegado(MSG_ORIGEM)
        corpo = {} if self.command == "GET" else self._ler_corpo()
        resposta = self.server.aplicacao.responder(
            self.command, segmentos, consulta=consulta, corpo=corpo)
        if isinstance(resposta, Arquivo):
            self._enviar_arquivo(resposta.caminho, CSP_DO_ARQUIVO, resposta.baixar)
        else:
            self._enviar(HTTPStatus.OK, _escrever_json(resposta), TIPO_JSON,
                         CSP_DA_PAGINA)

    def _ler_corpo(self) -> dict[str, Any]:
        """Lê o objeto JSON do pedido, com limite de tamanho."""
        tipo = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if tipo != TIPO_JSON:
            raise RequisicaoInvalida(f"O pedido precisa ser {TIPO_JSON}.")
        tamanho = self.headers.get("Content-Length") or ""
        if not (tamanho.isascii() and tamanho.isdigit()):
            raise RequisicaoInvalida("O pedido veio sem o tamanho.")
        if len(tamanho) > MAX_DIGITOS or int(tamanho) > MAX_CORPO:
            raise RequisicaoInvalida("O pedido é grande demais.")
        try:
            corpo = json.loads(self.rfile.read(int(tamanho)) or b"{}")
            # metade de par UTF-16 passa no JSON e não vira nome de arquivo
            json.dumps(corpo, ensure_ascii=False).encode()
        except (ValueError, RecursionError) as erro:
            raise RequisicaoInvalida("O pedido não é um JSON válido.") from erro
        if not isinstance(corpo, dict):
            raise RequisicaoInvalida("O pedido precisa ser um objeto JSON.")
        return corpo

    def _servir_pagina(self, segmentos: list[str]) -> None:
        """Entrega a página e os arquivos dela."""
        if segmentos == [""]:
            relativo = PAGINA_INICIAL
        elif segmentos[0] == PASTA_ESTATICA.name:
            relativo = "/".join(segmentos[1:])
        else:
            raise NaoEncontrado("Este endereço não existe na interface.")
        self._enviar_arquivo(resolver_arquivo(PASTA_ESTATICA, relativo),
                             CSP_DA_PAGINA)

    def _enviar_arquivo(self, caminho: Path, csp: str, baixar: bool = False) -> None:
        """Envia um arquivo em partes."""
        with caminho.open("rb") as arquivo:
            tamanho = caminho.stat().st_size
            tipo = TIPOS.get(caminho.suffix.lower(), TIPO_DESCONHECIDO)
            extras = [("Content-Disposition", (
                f"attachment; filename*=UTF-8''{quote(caminho.name)}"))]
            self._escrever_cabecalhos(HTTPStatus.OK, tamanho, tipo, csp,
                                      extras if baixar else [])
            shutil.copyfileobj(arquivo, self.wfile)

    def _enviar(
        self, status: int, dados: bytes, tipo: str, csp: str,
        extras: list[tuple[str, str]] | None = None,
    ) -> None:
        """Envia uma resposta inteira."""
        self._escrever_cabecalhos(status, len(dados), tipo, csp, extras or [])
        if self.command != "HEAD":
            self.wfile.write(dados)

    def _escrever_cabecalhos(
        self, status: int, tamanho: int, tipo: str, csp: str,
        extras: list[tuple[str, str]],
    ) -> None:
        """Escreve a primeira linha e os cabeçalhos."""
        self._respondido = True
        self.send_response(status)
        for nome, valor in (("Content-Type", tipo), ("Content-Length", str(tamanho)),
                            ("Content-Security-Policy", csp), *CABECALHOS, *extras):
            self.send_header(nome, valor)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def _recusar(self, status: int, resposta: dict[str, Any]) -> None:
        """Responde com erro e fecha a conexão, que pode ter corpo por ler."""
        self.close_connection = True
        if getattr(self, "_respondido", False):
            # os cabeçalhos já saíram, então a conexão fecha pela metade
            return
        extras = [("Allow", ACEITOS)] if status == METODO_RECUSADO else []
        self._enviar(status, _escrever_json(resposta), TIPO_JSON, CSP_DA_PAGINA,
                     extras)

    def send_error(
        self, code: int, message: str | None = None, explain: str | None = None,
    ) -> None:
        """Troca a página de erro em inglês da biblioteca."""
        if code == HTTPStatus.NOT_IMPLEMENTED:
            self._recusar(METODO_RECUSADO, {
                "erro": f"A interface não aceita o pedido {self.command}."})
        else:
            self._recusar(code, {"erro": MSG_PEDIDO_ILEGIVEL})

    def parse_request(self) -> bool:
        """Zera a marca de resposta a cada pedido da mesma conexão."""
        self._respondido = False
        return super().parse_request()


def _escrever_json(dados: Any) -> bytes:
    """Escreve JSON válido para o navegador."""
    return json.dumps(dados, ensure_ascii=False, allow_nan=False).encode()


def _localizar(erro: BaseException) -> str:
    """Tipo do erro e a última linha do código, sem o texto dele."""
    pilha = traceback.extract_tb(erro.__traceback__)
    if not pilha:
        return type(erro).__name__
    return (f"{type(erro).__name__} em {Path(pilha[-1].filename).name}, "
            f"linha {pilha[-1].lineno}")
