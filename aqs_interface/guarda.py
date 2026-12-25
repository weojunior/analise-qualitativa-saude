"""Guarda o resultado anterior de uma análise e devolve se a nova não termina.

Cada tarefa que vai escrever por cima de um resultado tem uma pasta em
``.guardado/<id da tarefa>/``, com a cópia dos arquivos e a lista deles. A
cópia sai quando a tarefa termina bem. Senão, ela volta para o lugar, com as
datas, e o que ficou pela metade vai para ``registros/<id>-parcial/``.

A pasta pode sobrar se o computador desliga no meio. ``recuperar`` a acha na
abertura seguinte. O inventário é lido do disco e pode ter vindo de outro
computador. Por isso, só vale se a pasta é de um comando do catálogo e se todo
caminho fica dentro da saída da rodada. Senão, nada muda e a guarda fica de lado.
"""

from __future__ import annotations

import shutil
import threading
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from fnmatch import fnmatchcase
from itertools import count
from pathlib import Path
from typing import Any
from unicodedata import normalize

from . import catalogo, registros
from .arquivos import conferir_dentro, gravar_json, ler_json
from .erros import MSG_ATALHO, Conflito
from .rodadas import PASTA_DA_SAIDA, PASTA_DOS_REGISTROS, Rodada

PASTA_GUARDADA = ".guardado"
INVENTARIO = "inventario.json"
PASTA_DOS_ARQUIVOS = "arquivos"
SUFIXO_PARCIAL = "-parcial"
#: Cópia que não terminou de ser feita, ou que já não vale. Nenhuma volta.
SUFIXO_PELA_METADE = ".metade"
#: Guarda recusada. Fica no disco e não é mais lida.
SUFIXO_DANIFICADA = ".danificada"
RAIZ_DA_SAIDA = "."
MSG_DANIFICADA = (
    "A cópia de segurança de uma análise interrompida está danificada e não foi "
    "usada. Nada foi apagado. O resultado dessa análise pode estar pela metade, "
    "então rode de novo. A cópia ficou em {pasta}."
)
TRAVA = threading.Lock()


@dataclass(frozen=True)
class Inventario:
    """O que a guarda tem, já conferido.

    Attributes:
        pasta: pasta que a tarefa troca, relativa à saída.
        arquivos: data e tamanho de cada arquivo que havia.
        so: os únicos arquivos da pasta que são da tarefa, ou None se são todos.
    """

    pasta: str
    arquivos: dict[str, list[int]]
    so: list[str] | None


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

    def devolver(self) -> bool:
        """Tira o que a tarefa escreveu e põe de volta o que havia.

        Pode ser repetido se for interrompido, porque a lista dos arquivos diz
        o que já voltou.

        Returns:
            False se o inventário não vale. Aí nada muda na saída, e a guarda
            fica de lado.
        """
        lido = self.ler_inventario()
        if lido is None:
            _por_de_lado(self.pasta)
            return False
        alvo, havia = self.rodada.saida / lido.pasta, lido.arquivos
        for relativo, caminho in _listar(alvo, lido.pasta, lido.so):
            if havia.get(relativo) != _marcar(caminho):
                self._afastar(caminho, Path(lido.pasta, relativo).as_posix())
        copias = self.pasta / PASTA_DOS_ARQUIVOS
        for relativo in havia:
            if (copias / relativo).is_file():
                (alvo / relativo).parent.mkdir(parents=True, exist_ok=True)
                (copias / relativo).replace(alvo / relativo)
        if not havia and alvo != self.rodada.saida and alvo.is_dir() and not any(
                alvo.iterdir()):
            alvo.rmdir()
        self.descartar()
        return True

    def ler_inventario(self) -> Inventario | None:
        """Lê o inventário e confere cada caminho dele.

        Returns:
            O inventário, ou None se ele está torto ou aponta para fora.
        """
        if not _conferir_pastas(self.rodada) or self.pasta.is_symlink():
            return None
        lido = _montar_inventario(ler_json(self.pasta / INVENTARIO))
        if lido is None:
            return None
        saida, copias = self.rodada.saida, self.pasta / PASTA_DOS_ARQUIVOS
        nomes = [*lido.arquivos, *(lido.so or [])]
        dentro = (
            conferir_dentro(saida / lido.pasta, saida)
            and conferir_dentro(copias, self.pasta)
            and conferir_dentro(self.parcial, self.rodada.registros)
            and all(conferir_dentro(saida / lido.pasta / n, saida)
                    and conferir_dentro(copias / n, copias) for n in nomes))
        # cópia que o inventário não cita é sinal de que ele mudou
        citadas = {normalize("NFC", n) for n in lido.arquivos}
        soltas = (p for p in copias.rglob("*")
                  if p.is_file() and not p.name.startswith(".")
                  and normalize("NFC", p.relative_to(copias).as_posix())
                  not in citadas)
        return lido if dentro and not any(soltas) else None

    def _afastar(self, caminho: Path, relativo: str) -> None:
        """Leva um arquivo pela metade para os registros, ou apaga o de texto."""
        if not _conferir_sem_texto(relativo):
            caminho.unlink()
            return
        destino = self.parcial / relativo
        destino.parent.mkdir(parents=True, exist_ok=True)
        caminho.replace(destino)


def guardar(
    rodada: Rodada, tarefa: str, comando: catalogo.Comando,
    so: Collection[str] | None = None,
) -> Guarda | None:
    """Copia os arquivos que a tarefa vai trocar.

    Args:
        rodada: rodada da interface.
        tarefa: id da tarefa.
        comando: comando do catálogo.
        so: arquivos da pasta que são da tarefa, quando ela divide a pasta com
            outras. Os demais não são copiados nem trocados.

    Returns:
        A guarda, ou None se o comando não troca resultado da rodada.

    Raises:
        Conflito: se a pasta que a tarefa troca é um atalho para outro lugar.
    """
    pasta = _achar_alvo(comando)
    if pasta is None:
        return None
    if not _conferir_pastas(rodada) or not conferir_dentro(
            rodada.saida / pasta, rodada.saida):
        raise Conflito(MSG_ATALHO.format(
            pasta=Path(PASTA_DA_SAIDA, pasta).as_posix()))
    guarda = Guarda(rodada.pasta / PASTA_GUARDADA / tarefa, rodada)
    metade = guarda.pasta.with_name(tarefa + SUFIXO_PELA_METADE)
    (metade / PASTA_DOS_ARQUIVOS).mkdir(parents=True)
    arquivos = {}
    for relativo, caminho in _listar(rodada.saida / pasta, pasta, so):
        copia = metade / PASTA_DOS_ARQUIVOS / relativo
        copia.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(caminho, copia)
        arquivos[relativo] = _marcar(copia)
    gravar_json(metade / INVENTARIO, {
        "pasta": pasta, "arquivos": arquivos, "so": None if so is None else sorted(so)})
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
        if base.is_symlink():
            _por_de_lado(base)
            return
        sobras = [p for p in base.iterdir()
                  if p.is_dir() and SUFIXO_DANIFICADA not in p.name]
        vivas = listar_vivas() if sobras else ()
        for pasta in sobras:
            nome = pasta.name.removesuffix(SUFIXO_PELA_METADE)
            if nome in vivas or not pasta.is_dir():
                continue
            if registros.achar_orfa(rodada.registros, vivas):
                # o processo de outra sessão ainda escreve nestes arquivos
                return
            guarda = Guarda(pasta, rodada)
            if pasta.is_symlink():
                _por_de_lado(pasta)
            elif nome != pasta.name:
                shutil.rmtree(pasta)
            elif guarda.ler_inventario() is None:
                _por_de_lado(pasta)
            else:
                registros.marcar_devolvida(rodada.registros, nome)
                guarda.devolver()


def descrever_dano(rodada: Rodada) -> str | None:
    """Diz que há guarda recusada nesta rodada.

    Args:
        rodada: rodada.

    Returns:
        A frase, com o lugar da guarda, ou None.
    """
    if rodada.do_terminal:
        return None
    base = rodada.pasta / PASTA_GUARDADA
    achadas = [*rodada.pasta.glob(f"{PASTA_GUARDADA}{SUFIXO_DANIFICADA}*"),
               *base.glob(f"*{SUFIXO_DANIFICADA}*")]
    return MSG_DANIFICADA.format(pasta=max(achadas)) if achadas else None


def _por_de_lado(pasta: Path) -> None:
    """Muda o nome da guarda recusada, para ela não ser lida de novo."""
    for numero in count(1):
        final = SUFIXO_DANIFICADA + (f"-{numero}" if numero > 1 else "")
        lado = pasta.with_name(pasta.name + final)
        if not lado.exists() and not lado.is_symlink():
            pasta.rename(lado)
            return


def _montar_inventario(lido: Any) -> Inventario | None:
    """Confere a forma do que veio do disco e a pasta contra o catálogo."""
    if not isinstance(lido, dict):
        return None
    pasta, arquivos, so = (lido.get(c) for c in ("pasta", "arquivos", "so"))
    alvos = {_achar_alvo(c) for c in catalogo.listar_comandos()} - {None}
    if not isinstance(pasta, str) or pasta not in alvos:
        return None
    if not isinstance(arquivos, dict) or not all(
            isinstance(m, list) and [type(n) for n in m] == [int, int]
            for m in arquivos.values()):
        return None
    if so is not None and not (
            isinstance(so, list) and all(isinstance(n, str) for n in so)):
        return None
    nomes = [*arquivos, *(so or [])]
    if not all(_conferir_nome(n, pasta == RAIZ_DA_SAIDA) for n in nomes):
        return None
    if so is not None and not set(arquivos) <= set(so):
        return None
    return Inventario(pasta, arquivos, so)


def _conferir_nome(relativo: str, no_primeiro_nivel: bool) -> bool:
    """Se o caminho é relativo, sem ``..``, e no nível em que a tarefa grava."""
    caminho = Path(relativo)
    return (bool(caminho.parts) and "\0" not in relativo
            and not caminho.is_absolute() and ".." not in caminho.parts
            and caminho.as_posix() == relativo
            and (not no_primeiro_nivel or len(caminho.parts) == 1))


def _conferir_pastas(rodada: Rodada) -> bool:
    """Se a saída e os registros são pastas da própria rodada, e não atalhos."""
    return all(not (rodada.pasta / nome).is_symlink()
               for nome in (PASTA_DA_SAIDA, PASTA_DOS_REGISTROS))


def _achar_alvo(comando: catalogo.Comando) -> str | None:
    """Pasta que o comando troca, relativa à saída, ou None."""
    if comando["id"] in (*catalogo.QUE_PREPARAM, catalogo.RELATORIO):
        # na análise completa, só vale enquanto ela prepara
        return RAIZ_DA_SAIDA
    if comando["interno"] or not comando["manifestos"]:
        return None
    return Path(comando["manifestos"][0]).parent.as_posix()


def _listar(
    alvo: Path, pasta: str, so: Collection[str] | None,
) -> Iterator[tuple[str, Path]]:
    """Arquivos da tarefa, com o caminho relativo. Na raiz, só o primeiro nível."""
    if not alvo.is_dir():
        return
    achados = alvo.iterdir() if pasta == RAIZ_DA_SAIDA else alvo.rglob("*")
    for caminho in sorted(achados):
        relativo = caminho.relative_to(alvo).as_posix()
        if (caminho.is_file() and not caminho.is_symlink()
                and (so is None or relativo in so)):
            yield relativo, caminho


def _marcar(caminho: Path) -> list[int]:
    """Data e tamanho, que dizem se o arquivo é o mesmo."""
    estado = caminho.stat()
    return [estado.st_mtime_ns, estado.st_size]


def _conferir_sem_texto(relativo: str) -> bool:
    """Diz se o catálogo declara o arquivo e se ele não tem texto do corpus."""
    declaradas = [s["tem_texto_do_corpus"] for c in catalogo.listar_comandos()
                  for s in c["saidas"] if fnmatchcase(relativo, s["arquivo"])]
    return bool(declaradas) and not any(declaradas)
