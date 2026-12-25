"""Guarda o resultado anterior de uma análise e devolve se a nova não termina.

Cada tarefa que vai escrever por cima de um resultado tem uma pasta em
``.guardado/<id da tarefa>/``, com a cópia dos arquivos e a lista deles. A
cópia sai quando a tarefa termina bem. Senão, ela volta para o lugar, com as
datas, e o que ficou pela metade vai para ``registros/<id>-parcial/``.

A pasta pode sobrar se o computador desliga no meio. ``recuperar`` a acha na
abertura seguinte.
"""

from __future__ import annotations

import shutil
import threading
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from pathlib import Path

from . import catalogo, registros
from .arquivos import gravar_json, ler_json
from .rodadas import Rodada

PASTA_GUARDADA = ".guardado"
INVENTARIO = "inventario.json"
PASTA_DOS_ARQUIVOS = "arquivos"
SUFIXO_PARCIAL = "-parcial"
#: Cópia que não terminou de ser feita, ou que já não vale. Nenhuma volta.
SUFIXO_PELA_METADE = ".metade"
RAIZ_DA_SAIDA = "."
TRAVA = threading.Lock()


@dataclass(frozen=True)
class Guarda:
    """Cópia do que uma tarefa pode estragar.

    Attributes:
        pasta: pasta da cópia, com o id da tarefa no nome.
        rodada: rodada da tarefa.
    """

    pasta: Path
    rodada: Rodada

    @property
    def parcial(self) -> Path:
        """Para onde vai o que ficou pela metade."""
        return self.rodada.registros / f"{self.pasta.name}{SUFIXO_PARCIAL}"

    def descartar(self) -> None:
        """Apaga a cópia, porque o resultado novo vale."""
        if self.pasta.is_dir():
            fora = self.pasta.with_name(self.pasta.name + SUFIXO_PELA_METADE)
            # o nome muda antes, para uma cópia apagada pela metade não voltar
            self.pasta.rename(fora)
            shutil.rmtree(fora)

    def devolver(self) -> None:
        """Tira o que a tarefa escreveu e põe de volta o que havia.

        Pode ser repetido se for interrompido, porque a lista dos arquivos diz
        o que já voltou.
        """
        lido = ler_json(self.pasta / INVENTARIO)
        if not isinstance(lido, dict):
            return
        alvo = self.rodada.saida / lido["pasta"]
        havia = lido["arquivos"]
        for relativo, caminho in _listar(alvo, lido["pasta"]):
            if havia.get(relativo) != _marcar(caminho):
                self._afastar(caminho, Path(lido["pasta"], relativo).as_posix())
        copias = self.pasta / PASTA_DOS_ARQUIVOS
        for relativo in havia:
            if (copias / relativo).is_file():
                (alvo / relativo).parent.mkdir(parents=True, exist_ok=True)
                (copias / relativo).replace(alvo / relativo)
        if not havia and alvo != self.rodada.saida and alvo.is_dir() and not any(
                alvo.iterdir()):
            alvo.rmdir()
        self.descartar()

    def _afastar(self, caminho: Path, relativo: str) -> None:
        """Leva um arquivo pela metade para os registros, ou apaga o de texto."""
        if not _conferir_sem_texto(relativo):
            caminho.unlink()
            return
        destino = self.parcial / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        caminho.replace(destino)


def guardar(rodada: Rodada, tarefa: str, comando: catalogo.Comando) -> Guarda | None:
    """Copia os arquivos que a tarefa vai trocar.

    Args:
        rodada: rodada da interface.
        tarefa: id da tarefa.
        comando: comando do catálogo.

    Returns:
        A guarda, ou None se o comando não troca resultado da rodada.
    """
    pasta = _achar_alvo(comando)
    if pasta is None:
        return None
    guarda = Guarda(rodada.pasta / PASTA_GUARDADA / tarefa, rodada)
    metade = guarda.pasta.with_name(tarefa + SUFIXO_PELA_METADE)
    (metade / PASTA_DOS_ARQUIVOS).mkdir(parents=True)
    arquivos = {}
    for relativo, caminho in _listar(rodada.saida / pasta, pasta):
        copia = metade / PASTA_DOS_ARQUIVOS / relativo
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(caminho, copia)
        arquivos[relativo] = _marcar(copia)
    gravar_json(metade / INVENTARIO, {"pasta": pasta, "arquivos": arquivos})
    metade.rename(guarda.pasta)
    return guarda


def recuperar(rodada: Rodada, listar_vivas: Callable[[], Collection[str]]) -> None:
    """Devolve o resultado de antes das tarefas que morreram sem terminar.

    Args:
        rodada: rodada.
        listar_vivas: função que dá os ids das tarefas desta sessão. É chamada
            depois de a pasta ser lida, para a tarefa que começa agora não
            parecer abandonada.
    """
    base = rodada.pasta / PASTA_GUARDADA
    if rodada.do_terminal or not base.is_dir():
        return
    with TRAVA:
        sobras = [p for p in base.iterdir() if p.is_dir()]
        vivas = listar_vivas() if sobras else ()
        for pasta in sobras:
            nome = pasta.name.removesuffix(SUFIXO_PELA_METADE)
            if nome in vivas or not pasta.is_dir():
                continue
            if registros.achar_orfa(rodada.registros, vivas):
                # o processo de outra sessão ainda escreve nestes arquivos
                return
            if nome != pasta.name:
                shutil.rmtree(pasta)
                continue
            registros.marcar_devolvida(rodada.registros, nome)
            Guarda(pasta, rodada).devolver()


def _achar_alvo(comando: catalogo.Comando) -> str | None:
    """Pasta que o comando troca, relativa à saída, ou None."""
    if comando["id"] in (*catalogo.QUE_PREPARAM, catalogo.RELATORIO):
        # na análise completa, só vale enquanto ela prepara
        return RAIZ_DA_SAIDA
    if comando["interno"] or not comando["manifestos"]:
        return None
    return Path(comando["manifestos"][0]).parent.as_posix()


def _listar(alvo: Path, pasta: str) -> Iterator[tuple[str, Path]]:
    """Arquivos da pasta, com o caminho relativo. Na raiz, só o primeiro nível."""
    if not alvo.is_dir():
        return
    achados = alvo.iterdir() if pasta == RAIZ_DA_SAIDA else alvo.rglob("*")
    for caminho in sorted(achados):
        if caminho.is_file() and not caminho.is_symlink():
            yield caminho.relative_to(alvo).as_posix(), caminho


def _marcar(caminho: Path) -> list[int]:
    """Data e tamanho, que dizem se o arquivo é o mesmo."""
    estado = caminho.stat()
    return [estado.st_mtime_ns, estado.st_size]


def _conferir_sem_texto(relativo: str) -> bool:
    """Diz se o catálogo declara o arquivo e se ele não tem texto do corpus."""
    declaradas = [s["tem_texto_do_corpus"] for c in catalogo.listar_comandos()
                  for s in c["saidas"] if fnmatchcase(relativo, s["arquivo"])]
    return bool(declaradas) and not any(declaradas)
