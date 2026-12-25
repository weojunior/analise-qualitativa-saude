"""Cores das figuras escolhidas na interface, em ``cores.json``.

O arquivo fica ao lado do ``interface.json``. As etapas o recebem pela variável
``LABIIALEX_CORES``, e o formato é conferido pelo pipeline.
"""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

from labiialex_pipeline import cores
from labiialex_pipeline.errors import CoresError

from .arquivos import gravar_json
from .configuracao import Configuracao
from .erros import RequisicaoInvalida

ARQUIVO = "cores.json"
MSG_ILEGIVEL = ("O arquivo das cores escolhidas está estragado, e valem as cores "
                "originais. Escolha de novo para corrigir.")
SOLTAS = ("principal", "acima", "abaixo")


class CoresDaInterface:
    """A escolha de cores em uso, lida do disco a cada pedido."""

    def __init__(self, configuracao: Configuracao) -> None:
        """Guarda onde a escolha é gravada.

        Args:
            configuracao: configuração do programa.
        """
        self.arquivo = configuracao.caminho.parent / ARQUIVO
        self._trava = threading.Lock()

    def achar_arquivo(self) -> str | None:
        """Arquivo que as etapas leem.

        Returns:
            O gravado na interface, ou o de quem abriu o programa com a variável,
            ou None, e aí valem as cores originais.
        """
        if self.arquivo.is_file():
            return str(self.arquivo)
        return os.environ.get(cores.ENV) or None

    def ler(self) -> tuple[cores.Escolha, str | None]:
        """Lê a escolha em uso.

        Returns:
            A escolha e o aviso de arquivo estragado, ou None.
        """
        caminho = self.achar_arquivo()
        if not caminho:
            return cores.ORIGINAL, None
        try:
            return cores.ler_arquivo(Path(caminho).expanduser()), None
        except CoresError:
            return cores.ORIGINAL, MSG_ILEGIVEL

    def gravar(self, dados: Any) -> None:
        """Grava a escolha. A original apaga o arquivo, e tudo volta ao que era.

        Args:
            dados: corpo do pedido.

        Raises:
            RequisicaoInvalida: se o formato ou uma cor não serve.
        """
        escolha = _conferir(dados)
        with self._trava:
            if escolha == cores.ORIGINAL and not os.environ.get(cores.ENV):
                self.arquivo.unlink(missing_ok=True)
            else:
                gravar_json(self.arquivo, escolha.para_json())

    def descrever(self) -> dict[str, Any]:
        """A escolha em uso, as paletas prontas e o que a prévia desenha."""
        escolha, aviso = self.ler()
        return {
            "escolha": escolha.para_json(), "original": escolha == cores.ORIGINAL,
            "aviso": aviso, "previa": _derivar(escolha),
            "paletas": [{"id": p.id, "nome": p.nome, "descricao": p.descricao,
                         "escolha": p.escolha.para_json()} for p in cores.PALETAS],
        }

    def resumir(self) -> dict[str, Any]:
        """O que toda tela usa: a escolha e os tons das classes.

        Returns:
            ``escolha``, ``original`` e ``tons``, que é None quando as classes têm
            as cores originais, porque a folha de estilo já as traz.
        """
        escolha, _ = self.ler()
        iguais = escolha.classes == cores.ORIGINAL.classes
        return {"escolha": escolha.para_json(), "original": escolha == cores.ORIGINAL,
                "tons": None if iguais else cores.fazer_tons(escolha)}


def montar_previa(dados: Any) -> dict[str, Any]:
    """Conta, sem gravar, o que muda na figura com estas cores.

    Args:
        dados: corpo do pedido.

    Returns:
        As cores do mapa de calor, os contornos, as tintas e os avisos.

    Raises:
        RequisicaoInvalida: se o formato ou uma cor não serve.
    """
    return _derivar(_conferir(dados))


def _conferir(dados: Any) -> cores.Escolha:
    try:
        return cores.conferir(dados)
    except CoresError as erro:
        raise RequisicaoInvalida(str(erro)) from erro


def _derivar(escolha: cores.Escolha) -> dict[str, Any]:
    """O que o pipeline calcula a partir da escolha, para a página não repetir."""
    def aplicar(regra: Any) -> dict[str, Any]:
        return {"classes": [regra(cor) for cor in escolha.classes],
                **{nome: regra(getattr(escolha, nome)) for nome in SOLTAS}}

    return {"intensidade": list(cores.fazer_intensidade(escolha.principal)),
            "contorno": aplicar(cores.pedir_contorno),
            "tinta": aplicar(cores.escolher_tinta),
            "avisos": cores.listar_avisos(escolha)}
