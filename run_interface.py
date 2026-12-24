#!/usr/bin/env python3
"""Abre a interface local do AQS no navegador."""

from __future__ import annotations

import argparse
import fcntl
import signal
import sys
import threading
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
AVISO = (
    "Mantenha esta janela aberta. Para encerrar, feche a janela ou aperte Control+C."
)
AVISO_DO_ENTER = "Para abrir a página de novo, aperte Enter."
MAX_PORTA = 65535
SINAIS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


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
    trava = _travar(caminho.with_suffix(".trava"))
    if trava is None:
        print(MSG_JA_ABERTA, file=sys.stderr)
        return 1
    with trava:
        aplicacao = Aplicacao(Configuracao(caminho))
        try:
            servidor = Servidor(aplicacao, args.porta)
        except ErroInterface as erro:
            aplicacao.encerrar()
            print(f"ERRO: {erro}", file=sys.stderr)
            return 1
        _servir(servidor, aplicacao, abrir=not args.sem_navegador)
    return 0


def _travar(caminho: Path) -> TextIO | None:
    """Garante uma interface só por configuração.

    Returns:
        O arquivo travado, que solta a trava ao fechar, ou None se já há outra.
    """
    caminho.parent.mkdir(parents=True, exist_ok=True)
    arquivo = caminho.open("w", encoding="utf-8")
    try:
        fcntl.flock(arquivo, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        arquivo.close()
        return None
    return arquivo


def _servir(servidor: Servidor, aplicacao: Aplicacao, abrir: bool) -> None:
    """Atende até um sinal de encerrar, e então para tarefas e servidor."""
    fim = threading.Event()
    for sinal in SINAIS:
        signal.signal(sinal, lambda *_: fim.set())
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    aplicacao.ambiente.verificar_em_segundo_plano()
    url = servidor.criar_url()
    print(f"AQS aberto em {url}\n{AVISO}", flush=True)
    if abrir:
        webbrowser.open(url)
    if sys.stdin is not None and sys.stdin.isatty():
        print(AVISO_DO_ENTER, flush=True)
        threading.Thread(target=_reabrir, args=(servidor,), daemon=True).start()
    try:
        fim.wait()
    finally:
        aplicacao.encerrar()
        servidor.shutdown()
        servidor.server_close()


def _reabrir(servidor: Servidor) -> None:
    """Abre a página de novo a cada Enter na janela do terminal."""
    for _ in sys.stdin:
        webbrowser.open(servidor.criar_url())


if __name__ == "__main__":
    raise SystemExit(main())
