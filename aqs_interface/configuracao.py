"""Configuração da interface em ``~/.config/aqs/interface.json``.

Guarda as pastas do dicionário e dos Rscripts, os estudos recentes e o Python
que o ``AQS.command`` usa no duplo clique. Nada do corpus entra neste arquivo.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from .arquivos import copiar_para_seguranca, gravar_json, ler_json

ENV_CONFIG = "AQS_CONFIG"
CAMINHO_PADRAO = Path(".config") / "aqs" / "interface.json"
PASTA_DE_COPIAS = "copias"
CHAVE_DICIONARIOS = "dicionarios"
CHAVE_RSCRIPTS = "rscripts"
CHAVE_RECENTES = "recentes"
CHAVE_PYTHON = "python"
#: Ambiente dentro da pasta do programa, que o ``AQS.command`` procura primeiro.
BIN_DO_PROGRAMA = Path(".venv") / "bin"
MAX_RECENTES = 12


def caminho_padrao() -> Path:
    """Diz onde fica o arquivo de configuração.

    Returns:
        O caminho do ``AQS_CONFIG``, ou o padrão na pasta do usuário.
    """
    trocado = os.environ.get(ENV_CONFIG)
    return Path(trocado).expanduser() if trocado else Path.home() / CAMINHO_PADRAO


class Configuracao:
    """Configuração da interface, gravada a cada mudança."""

    def __init__(self, caminho: Path) -> None:
        """Lê o arquivo. Arquivo ilegível vira cópia e a configuração começa vazia.

        Args:
            caminho: arquivo de configuração, que pode não existir ainda.
        """
        self.caminho = caminho
        self._trava = threading.RLock()
        dados = ler_json(caminho)
        if not isinstance(dados, dict):
            copiar_para_seguranca(caminho, caminho.parent / PASTA_DE_COPIAS)
            dados = {}
        self._dados: dict[str, Any] = dados

    @property
    def dicionarios(self) -> str | None:
        """Pasta do dicionário escolhida na interface, ou None."""
        return self._dados.get(CHAVE_DICIONARIOS) or None

    @property
    def rscripts(self) -> str | None:
        """Pasta dos Rscripts escolhida na interface, ou None."""
        return self._dados.get(CHAVE_RSCRIPTS) or None

    @property
    def recentes(self) -> list[str]:
        """Caminhos dos estudos abertos, do mais recente ao mais antigo."""
        lista = self._dados.get(CHAVE_RECENTES)
        if not isinstance(lista, list):
            return []
        return [item for item in lista if isinstance(item, str)]

    def gravar_pastas(self, dicionarios: str | None, rscripts: str | None) -> None:
        """Grava as pastas dos recursos do IRaMuTeQ.

        Args:
            dicionarios: pasta do dicionário, ou None para o padrão.
            rscripts: pasta dos Rscripts, ou None para o padrão.
        """
        self._mudar({CHAVE_DICIONARIOS: dicionarios, CHAVE_RSCRIPTS: rscripts})

    def registrar_recente(self, estudo: Path) -> None:
        """Põe o estudo no começo dos recentes.

        Args:
            estudo: pasta do estudo.
        """
        with self._trava:
            caminho = str(estudo)
            lista = [caminho, *(r for r in self.recentes if r != caminho)]
            self._mudar({CHAVE_RECENTES: lista[:MAX_RECENTES]})

    def tirar_recente(self, caminho: str) -> None:
        """Tira um estudo da lista de recentes. A pasta não muda.

        Args:
            caminho: caminho como está na lista.
        """
        with self._trava:
            self._mudar({CHAVE_RECENTES: [r for r in self.recentes if r != caminho]})

    def guardar_python(self, executavel: str, programa: Path) -> bool:
        """Guarda o Python em uso, para o duplo clique achar os pacotes.

        O link não é resolvido, porque o Python do venv é um link para o do
        sistema, que não tem os pacotes. Uma chave que ainda vale não é trocada.

        Args:
            executavel: caminho do Python em uso.
            programa: pasta do programa.

        Returns:
            True se a chave foi gravada.
        """
        if not executavel or Path(executavel).parent == programa / BIN_DO_PROGRAMA:
            return False
        with self._trava:
            atual = self._dados.get(CHAVE_PYTHON)
            if isinstance(atual, str) and Path(atual).is_file():
                return False
            self._mudar({CHAVE_PYTHON: executavel})
            return True

    def _mudar(self, mudancas: dict[str, Any]) -> None:
        """Aplica as mudanças e grava o arquivo."""
        with self._trava:
            self._dados = {**self._dados, **mudancas}
            gravar_json(self.caminho, self._dados)
