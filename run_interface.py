#!/usr/bin/env python3
"""Abre a interface local do AQS no navegador."""

from __future__ import annotations

import argparse
import fcntl
import os
import signal
import sys
import threading
import time
import webbrowser
from pathlib import Path
from typing import TYPE_CHECKING, TextIO

if TYPE_CHECKING:
    from aqs_interface.rotas import Aplicacao
    from aqs_interface.servidor import Servidor

MSG_FALTA_PACOTE = (
    "ERRO: falta o pacote {pacote} neste Python ({python}). Instale os pacotes com:\n"
    "  {python} -m pip install -r requirements.txt"
)
MSG_JA_ABERTA = (
    "ERRO: o AQS já está aberto em outra janela do Terminal. Use essa janela, ou "
    "feche ela antes de abrir de novo."
)
MSG_REABERTA = (
    "O AQS já estava aberto. A página foi aberta de novo no navegador."
)
MSG_REABERTA_SEM_NAVEGADOR = (
    "O AQS já estava aberto. O endereço novo está na outra janela do Terminal."
)
AVISO = (
    "Mantenha esta janela aberta. Para encerrar, feche a janela ou aperte Control+C."
)
AVISO_DO_ENTER = "Para abrir a página de novo, aperte Enter."
MAX_PORTA = 65535
SINAIS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
#: Pedidos da segunda instância: abrir a página, ou só escrever o endereço.
SINAL_ABRIR = signal.SIGUSR1
SINAL_ESCREVER = signal.SIGUSR2
#: A primeira instância só grava o PID quando já trata os sinais.
ESPERA_DO_PID = 10.0
INTERVALO_DO_PID = 0.1
#: Segundos entre as conferências do pedido de encerrar.
INTERVALO_DO_FIM = 0.2


def criar_parser() -> argparse.ArgumentParser:
    """Cria o leitor das opções da linha de comando.

    Returns:
        O leitor.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--porta", type=int, default=None,
                        help="porta local (padrão: 8765, ou outra livre)")
    parser.add_argument("--sem-navegador", action="store_true",
                        help="só mostra o endereço, sem abrir o navegador")
    parser.add_argument("--config", type=Path, default=None,
                        help="arquivo de configuração "
                             "(padrão: ~/.config/aqs/interface.json)")
    return parser


def main(argumentos: list[str] | None = None) -> int:
    """Abre o servidor e espera o pedido de encerrar.

    Args:
        argumentos: opções da linha de comando. Padrão: as do processo.

    Returns:
        Código de saída.
    """
    parser = criar_parser()
    args = parser.parse_args(argumentos)
    if args.porta is not None and not 0 <= args.porta <= MAX_PORTA:
        parser.error(f"--porta precisa ficar entre 0 e {MAX_PORTA}")
    try:
        from aqs_interface.configuracao import Configuracao, caminho_padrao
        from aqs_interface.erros import ErroInterface
        from aqs_interface.rotas import Aplicacao
        from aqs_interface.servidor import Servidor
    except ModuleNotFoundError as erro:
        print(MSG_FALTA_PACOTE.format(pacote=erro.name, python=sys.executable),
              file=sys.stderr)
        return 1
    caminho = (args.config or caminho_padrao()).expanduser()
    arquivo_da_trava = caminho.with_suffix(".trava")
    trava = _travar(arquivo_da_trava)
    if trava is None:
        return _chamar_a_aberta(arquivo_da_trava, not args.sem_navegador)
    with trava:
        configuracao = Configuracao(caminho)
        configuracao.guardar_python(sys.executable, Path(__file__).resolve().parent)
        aplicacao = Aplicacao(configuracao)
        try:
            servidor = Servidor(aplicacao, args.porta)
        except ErroInterface as erro:
            aplicacao.encerrar()
            print(f"ERRO: {erro}", file=sys.stderr)
            return 1
        _servir(servidor, aplicacao, trava, abrir=not args.sem_navegador)
    return 0


def _travar(caminho: Path) -> TextIO | None:
    """Garante uma interface só por configuração.

    Returns:
        O arquivo travado e vazio, que solta a trava ao fechar, ou None se já há
        outra.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    # "a+" não apaga o PID de quem já tem a trava
    arquivo = caminho.open("a+", encoding="utf-8")
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        return None
    # o PID que sobrou de uma instância encerrada pode ser hoje de outro programa
    arquivo.truncate(0)
    return arquivo


def _chamar_a_aberta(caminho: Path, abrir: bool) -> int:
    """Pede à instância aberta que mostre a página.

    Args:
        caminho: arquivo de trava, com o PID dela.
        abrir: se ela abre o navegador, ou só escreve o endereço.

    Returns:
        Código de saída: 0 se o pedido foi entregue.
    """
    limite = time.monotonic() + ESPERA_DO_PID
    while not (texto := caminho.read_text(encoding="utf-8").strip()):
        if time.monotonic() > limite:
            break
        time.sleep(INTERVALO_DO_PID)
    try:
        # 0 e negativo mandariam o sinal a um grupo inteiro
        if not (texto.isascii() and texto.isdigit() and int(texto) > 1):
            raise ValueError("PID ilegível")
        os.kill(int(texto), SINAL_ABRIR if abrir else SINAL_ESCREVER)
    except (ValueError, OSError, OverflowError):
        print(MSG_JA_ABERTA, file=sys.stderr)
        return 1
    print(MSG_REABERTA if abrir else MSG_REABERTA_SEM_NAVEGADOR)
    return 0


def _servir(
    servidor: Servidor, aplicacao: Aplicacao, trava: TextIO, abrir: bool,
) -> None:
    """Atende até um sinal de encerrar, e então para tarefas e servidor."""
    # Quem trata o sinal é a linha principal, no meio do que ela faz. Um Event
    # trava aqui: o set() pede a tranca que o wait() dela mesma segura.
    pedidos: list[int] = []
    for sinal in SINAIS:
        signal.signal(sinal, lambda numero, _: pedidos.append(numero))
    for sinal, no_navegador in ((SINAL_ABRIR, True), (SINAL_ESCREVER, False)):
        signal.signal(sinal, lambda *_, n=no_navegador: threading.Thread(
            target=_mostrar, args=(servidor, n), daemon=True).start())
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    trava.write(str(os.getpid()))
    trava.flush()
    aplicacao.ambiente.verificar_em_segundo_plano()
    url = servidor.criar_url()
    print(f"AQS aberto em {url}\n{AVISO}", flush=True)
    if abrir:
        webbrowser.open(url)
    if sys.stdin is not None and sys.stdin.isatty():
        print(AVISO_DO_ENTER, flush=True)
        threading.Thread(target=_reabrir, args=(servidor,), daemon=True).start()
    try:
        while not pedidos:
            time.sleep(INTERVALO_DO_FIM)
    finally:
        trava.truncate(0)
        aplicacao.encerrar()
        servidor.shutdown()
        servidor.server_close()


def _mostrar(servidor: Servidor, no_navegador: bool) -> None:
    """Atende a segunda instância com um endereço novo."""
    url = servidor.criar_url()
    if not no_navegador or not webbrowser.open(url):
        print(f"AQS aberto em {url}", flush=True)


def _reabrir(servidor: Servidor) -> None:
    """Abre a página de novo a cada Enter na janela do terminal."""
    for _ in sys.stdin:
        webbrowser.open(servidor.criar_url())


if __name__ == "__main__":
    raise SystemExit(main())
