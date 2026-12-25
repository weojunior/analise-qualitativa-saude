"""Ambiente do computador: diagnóstico, pastas do IRaMuTeQ e variáveis."""

from __future__ import annotations

import os
import sys
import threading
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from labiialex_pipeline import cores, doctor
from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.manifesto import agora_iso, commit_git

from .configuracao import Configuracao
from .cores import CoresDaInterface
from .corpus import montar_problema
from .erros import DadosInvalidos
from .estudos import RAIZ

ARQUIVO_DO_DICIONARIO = "lexique_pt.txt"
ARQUIVO_DOS_RSCRIPTS = "CHD.R"
ARQUIVO_DA_VERSAO = RAIZ / "CITATION.cff"
CAMPO_DA_VERSAO = "version:"
ORIGEM_CONFIGURACAO = "configuração"
ORIGEM_PADRAO = "padrão"
#: Pastas de programas que o Terminal conhece e o Finder não.
PASTAS_DE_PROGRAMAS = ("/usr/local/bin", "/opt/homebrew/bin")
LINGUA_PADRAO = "pt_BR.UTF-8"
#: O ambiente dos embeddings não tem o matplotlib e desenha com este Python.
VARIAVEL_DO_PYTHON = "LABIIALEX_PYTHON"
VARIAVEIS_DE_LINGUA = ("LC_ALL", "LC_CTYPE", "LANG")

PASTAS_DA_BUSCA = ("Documents", "Downloads")
NIVEIS_DA_BUSCA = 6
TEMPO_DA_BUSCA = 20.0
#: ``tests`` tem cópias do dicionário com poucas palavras, que mudam a análise.
FORA_DA_BUSCA = frozenset({"node_modules", "site-packages", "__pycache__", "tests"})
SUFIXO_DE_PROGRAMA = ".app"

VERIFICANDO = "verificando"
SITUACAO_DO_NIVEL = ((doctor.Level.FAIL, "falha"), (doctor.Level.WARN, "aviso"),
                     (doctor.Level.NOT_VERIFIED, "aviso"))
SITUACAO_OK = "ok"


class Ambiente:
    """Diagnóstico guardado em memória e caminhos em uso."""

    def __init__(self, configuracao: Configuracao) -> None:
        """Prepara o ambiente, sem rodar o diagnóstico.

        Args:
            configuracao: configuração com as pastas escolhidas.
        """
        self.configuracao = configuracao
        self.cores = CoresDaInterface(configuracao)
        self._trava = threading.Lock()
        self._ultimo: dict[str, Any] | None = None

    def montar_variaveis(self) -> dict[str, str]:
        """Monta as variáveis de ambiente das tarefas.

        A língua e a ordem das pastas de programas seguem as da sessão, para a
        saída ser a mesma do terminal.

        Returns:
            As variáveis do processo, com as pastas configuradas.
        """
        variaveis = {**os.environ, **self.listar_trocadas(),
                     "PYTHONUNBUFFERED": "1", VARIAVEL_DO_PYTHON: sys.executable}
        pastas = variaveis.get("PATH", os.defpath).split(os.pathsep)
        pastas += [p for p in PASTAS_DE_PROGRAMAS if p not in pastas]
        variaveis["PATH"] = os.pathsep.join(pastas)
        if not any("UTF-8" in variaveis.get(v, "").upper().replace("UTF8", "UTF-8")
                   for v in VARIAVEIS_DE_LINGUA):
            variaveis["LANG"] = LINGUA_PADRAO
        return variaveis

    def listar_trocadas(self) -> dict[str, str]:
        """Lista as variáveis do pipeline em uso, para o comando equivalente.

        Returns:
            ``LABIIALEX_DICT``, ``LABIIALEX_RSCRIPTS`` e ``LABIIALEX_CORES``, as
            que existem.
        """
        return {
            nome: valor
            for nome, valor in (
                (doctor.ENV_DICT, self.configuracao.dicionarios
                 or os.environ.get(doctor.ENV_DICT)),
                (doctor.ENV_RSCRIPTS, self.configuracao.rscripts
                 or os.environ.get(doctor.ENV_RSCRIPTS)),
                (cores.ENV, self.cores.achar_arquivo()),
            ) if valor
        }

    def achar_dicionario(self) -> Path:
        """Pasta dos dicionários em uso, exista ou não."""
        return Path(self._descrever_caminhos()["dicionarios"]["caminho"])

    def resumir(self) -> dict[str, Any]:
        """Resume o último diagnóstico, sem rodar outro.

        Returns:
            ``situacao`` e ``totais``. Antes do primeiro, ``verificando``.
        """
        ultimo = self._ultimo
        if ultimo is None:
            return {"situacao": VERIFICANDO, "totais": None}
        return {"situacao": ultimo["situacao"], "totais": ultimo["totais"]}

    def verificar(self) -> dict[str, Any]:
        """Roda o diagnóstico do pipeline e guarda o resultado.

        Returns:
            A resposta da rota de ambiente.
        """
        with self._trava:
            verificacoes = doctor.run_checks(environ=self.montar_variaveis())
            self._ultimo = {
                "situacao": _resumir_nivel(verificacoes),
                "totais": doctor.record_summary(verificacoes)["totais"],
                "itens": [
                    {"nivel": v.level.value, "grupo": v.group,
                     "mensagem": v.message, "evidencia": v.evidence,
                     "etapas": list(v.steps)} for v in verificacoes],
                "caminhos": self._descrever_caminhos(),
                "configurados": {"dicionarios": self.configuracao.dicionarios,
                                 "rscripts": self.configuracao.rscripts},
                "python": sys.executable,
                "conferido_em": agora_iso(),
            }
            return self._ultimo

    def verificar_em_segundo_plano(self) -> None:
        """Roda o diagnóstico numa linha de execução à parte."""
        threading.Thread(target=self.verificar, daemon=True).start()

    def gravar_pastas(self, dicionarios: str | None, rscripts: str | None) -> None:
        """Confere e grava as pastas do dicionário e dos Rscripts.

        Args:
            dicionarios: pasta com o ``lexique_pt.txt``, ou None para tirar.
            rscripts: pasta com o ``CHD.R``, ou None para tirar.

        Raises:
            DadosInvalidos: se uma pasta não tem o arquivo esperado.
        """
        limpos = []
        problemas = []
        for valor, arquivo in ((dicionarios, ARQUIVO_DO_DICIONARIO),
                               (rscripts, ARQUIVO_DOS_RSCRIPTS)):
            pasta = Path(valor).expanduser() if valor else None
            if pasta and not (pasta.is_absolute() and (pasta / arquivo).is_file()):
                problemas.append(montar_problema(
                    f"A pasta {valor} não tem o arquivo {arquivo}. Escolha a "
                    "pasta onde ele está."))
            limpos.append(str(pasta) if pasta else None)
        if problemas:
            raise DadosInvalidos("As pastas não foram gravadas.", problemas)
        self.configuracao.gravar_pastas(*limpos)

    def _descrever_caminhos(self) -> dict[str, dict[str, Any]]:
        """Pasta em uso de cada recurso, a origem e se o arquivo está lá."""
        recursos = (
            ("dicionarios", self.configuracao.dicionarios, doctor.ENV_DICT,
             doctor.FALLBACK_DICT_DIR, ARQUIVO_DO_DICIONARIO),
            ("rscripts", self.configuracao.rscripts, doctor.ENV_RSCRIPTS,
             doctor.FALLBACK_RSCRIPTS_DIR, ARQUIVO_DOS_RSCRIPTS),
        )
        caminhos = {}
        for nome, configurado, variavel, padrao, arquivo in recursos:
            if configurado:
                caminho, origem = configurado, ORIGEM_CONFIGURACAO
            elif os.environ.get(variavel):
                caminho, origem = os.environ[variavel], variavel
            else:
                caminho, origem = str(padrao), ORIGEM_PADRAO
            caminhos[nome] = {"caminho": caminho, "origem": origem,
                              "ok": (Path(caminho) / arquivo).is_file()}
        return caminhos


def procurar_pastas(
    bases: Iterable[Path] | None = None, tempo: float = TEMPO_DA_BUSCA,
    dicionario: Path | None = None,
) -> dict[str, Any]:
    """Procura as pastas do dicionário e dos Rscripts do IRaMuTeQ.

    Args:
        bases: pastas onde procurar. Padrão: Documentos e Transferências.
        tempo: segundos até desistir.
        dicionario: pasta do dicionário em uso.

    Returns:
        ``dicionarios`` e ``rscripts`` com os caminhos achados, ``completa``,
        falso quando o tempo acabou antes, e ``rscripts_ao_lado``, a pasta da
        mesma instalação do dicionário em uso, que vem primeiro, ou None.
    """
    if bases is None:
        bases = [Path.home() / nome for nome in PASTAS_DA_BUSCA]
    vizinha = _achar_vizinha(dicionario)
    achados, completa = _varrer(bases, tempo)
    if vizinha:
        achados["rscripts"] = [
            vizinha, *(p for p in achados["rscripts"] if p != vizinha)]
    return {**achados, "completa": completa, "rscripts_ao_lado": vizinha}


def _achar_vizinha(dicionario: Path | None) -> str | None:
    """Pasta com o ``CHD.R`` na mesma instalação do dicionário."""
    if dicionario is None or not (dicionario / ARQUIVO_DO_DICIONARIO).is_file():
        return None
    try:
        return next((str(p.parent) for p in sorted(
            dicionario.parent.glob(f"*/{ARQUIVO_DOS_RSCRIPTS}"))), None)
    except OSError:
        return None


def _varrer(bases: Iterable[Path], tempo: float) -> tuple[dict[str, list[str]], bool]:
    """Percorre as pastas até o tempo acabar e diz se terminou."""
    limite = time.monotonic() + tempo
    achados: dict[str, list[str]] = {"dicionarios": [], "rscripts": []}
    for base in bases:
        for pasta, subpastas, arquivos in os.walk(base):
            if time.monotonic() > limite:
                return achados, False
            nivel = len(Path(pasta).relative_to(base).parts)
            subpastas[:] = [] if nivel >= NIVEIS_DA_BUSCA else sorted(
                s for s in subpastas if not s.startswith(".")
                and s not in FORA_DA_BUSCA and not s.endswith(SUFIXO_DE_PROGRAMA))
            if ARQUIVO_DO_DICIONARIO in arquivos:
                achados["dicionarios"].append(pasta)
            if ARQUIVO_DOS_RSCRIPTS in arquivos:
                achados["rscripts"].append(pasta)
    return achados, True


def ler_versao() -> dict[str, str | None]:
    """Lê a versão do ``CITATION.cff`` e o commit do clone.

    Returns:
        ``versao`` e ``commit`` curto. O que não dá para ler vem como None.
    """
    versao = None
    if ARQUIVO_DA_VERSAO.is_file():
        for linha in ARQUIVO_DA_VERSAO.read_text(encoding="utf-8").splitlines():
            if linha.startswith(CAMPO_DA_VERSAO):
                versao = linha.removeprefix(CAMPO_DA_VERSAO).strip(" \"'")
    try:
        commit, _ = commit_git(RAIZ)
    except (PipelineError, OSError):
        commit = None
    return {"versao": versao, "commit": commit[:7] if commit else None}


def _resumir_nivel(verificacoes: Iterable[doctor.Check]) -> str:
    """Situação geral pelo nível mais grave."""
    niveis = {v.level for v in verificacoes}
    return next((s for nivel, s in SITUACAO_DO_NIVEL if nivel in niveis), SITUACAO_OK)
