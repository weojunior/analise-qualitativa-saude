"""Busca no texto fora da fila: roda o KWIC e devolve as linhas."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import threading
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from labiialex_pipeline.errors import PipelineError
from labiialex_pipeline.kwic import (
    MSG_REGEX_CASA_VAZIO,
    kwic_file_name,
    validar_consulta,
)

from . import catalogo, listas, preparo, processos
from .ambiente import Ambiente
from .analises import conferir_corpus
from .conferencia import MSG_DOCUMENTO_MUDOU, conferir_lugar, montar_conflito
from .corpus import conferir_pasta, montar_problema
from .erros import Conflito, DadosInvalidos, ErroInterface
from .estudos import RAIZ
from .planos import listar_do_termo
from .resultados import separar_variaveis
from .rodadas import MSG_LISTA_PERDIDA, Rodada, achar_citada, conferir_perdida
from .tabelas import ler_csv

MAX_LINHAS = 2000
TEMPO_MAXIMO = 120
MODO_PADRAO = "lemma"
JANELA_PADRAO = 6
PREFIXO_DO_ERRO = "ERRO: "
COLUNAS_DO_CONTEXTO = ("uci_id", "esquerda", "palavra", "direita")
ARQUIVOS_DO_PREPARO = (preparo.PREPARADO, preparo.MANIFESTO_DO_PREPARO)
REFAZER = "Repita a busca."
#: Como o módulo ``re`` descreve parêntese ou colchete sem par.
SINAIS_DE_FALTA = ("parenthesis", "unterminated", "missing )")
MSG_SEM_PAR = (
    "A expressão tem um parêntese ou colchete sem par. Confira e busque de novo."
)
MSG_EXPRESSAO = (
    "A expressão tem um sinal fora do lugar. Confira os asteriscos, os sinais de "
    "mais e as barras e busque de novo."
)
MSG_CASA_VAZIO = (
    "A expressão aceita qualquer palavra. Escreva pelo menos uma letra obrigatória."
)
MSG_FALHOU = "A busca não terminou. Prepare o corpus de novo e repita a busca."
MSG_SEM_A_LISTA = (
    "Uma lista usada na preparação não está mais no lugar, e a busca precisa dela. "
    "Ponha o arquivo de volta e busque de novo."
)
#: Como o Python escreve um erro do sistema, em inglês e com o caminho.
SINAL_DO_SISTEMA = "[Errno "
MSG_DEMOROU = "A busca passou de {tempo} segundos e foi encerrada."
MSG_TEXTO_DE_AGORA = (
    "Um documento mudou depois da preparação. A busca mostra o texto de agora."
)
MSG_PREPARANDO = "O corpus está sendo preparado. Busque quando terminar."
#: Uma busca, e mais uma se a preparação trocou no meio.
TENTATIVAS = 2
MSG_ENCERRADA = "A interface está sendo encerrada."


class Buscador:
    """Roda uma busca por vez, sem esperar a fila de tarefas."""

    def __init__(
        self, ambiente: Ambiente,
        contar_preparos: Callable[[Rodada], int | None] = lambda _: 0,
    ) -> None:
        """Prepara a pista de busca.

        Args:
            ambiente: ambiente com as pastas em uso.
            contar_preparos: função que dá quantas preparações da rodada já
                começaram, ou None enquanto uma roda.
        """
        self.ambiente = ambiente
        self._contar_preparos = contar_preparos
        self._pista = threading.Lock()
        self._estado = threading.Lock()
        self._processo: subprocess.Popen[str] | None = None
        self._encerrado = False

    def buscar(
        self, rodada: Rodada, consulta: Any, modo: Any = MODO_PADRAO,
        janela: Any = JANELA_PADRAO,
    ) -> dict[str, Any]:
        """Busca uma palavra nas falas de uma rodada preparada.

        Em rodada do terminal, a busca grava numa pasta temporária, apagada no
        fim, para não escrever na pasta dela.

        Args:
            rodada: rodada.
            consulta: palavra, expressão ou padrão.
            modo: ``lemma``, ``exact`` ou ``regex``.
            janela: palavras de cada lado.

        Returns:
            ``total``, ``documentos``, ``grupos``, ``linhas`` (até 2000),
            ``arquivo`` e ``avisos``. ``grupos`` conta todas as ocorrências por
            valor de cada variável.

        Raises:
            Conflito: se a rodada não foi preparada, se está sendo, ou se é da
                interface e o corpus mudou depois.
            CorpusAusente: se a pasta do corpus não está no lugar.
            DadosInvalidos: se a consulta é inválida.
            ErroInterface: se a busca não terminou.
        """
        comando = catalogo.obter_comando(catalogo.KWIC)
        opcoes = catalogo.validar_opcoes(
            comando, {"query": consulta, "mode": modo, "window": janela})
        modo = opcoes.get("mode", MODO_PADRAO)
        try:
            validar_consulta(opcoes["query"], modo)
        except PipelineError as erro:
            frase = _explicar_expressao(erro)
            raise DadosInvalidos(frase, [montar_problema(frase)]) from erro
        arquivo = f"kwic/{kwic_file_name(opcoes['query'], modo)}"
        with self._pista:
            linhas, avisos = self._repetir(rodada, comando, opcoes, arquivo)
        return {
            "consulta": opcoes["query"], "modo": modo,
            "janela": opcoes.get("window", JANELA_PADRAO),
            "total": len(linhas),
            "documentos": len({linha["uci_id"] for linha in linhas}),
            "grupos": _contar_grupos(linhas),
            "linhas": [_montar_linha(linha) for linha in linhas[:MAX_LINHAS]],
            "arquivo": None if rodada.do_terminal else arquivo,
            "avisos": avisos,
        }

    def encerrar(self) -> None:
        """Encerra a busca em curso e recusa as seguintes."""
        with self._estado:
            self._encerrado = True
            processo = self._processo
        if processo is not None:
            processos.encerrar_grupo(processo)

    def _repetir(
        self, rodada: Rodada, comando: catalogo.Comando, opcoes: dict[str, Any],
        arquivo: str,
    ) -> tuple[list[dict[str, str]], list[str]]:
        """Busca e, se a preparação trocou no meio, busca mais uma vez.

        O KWIC grava a data do fim. Sem esta conferência, o número da
        preparação antiga ficaria no disco com data de depois da nova.
        """
        for _ in range(TENTATIVAS):
            antes = self._marcar_preparo(rodada)
            if antes is None:
                break
            if not rodada.preparada:
                raise Conflito(preparo.MSG_SEM_PREPARO)
            avisos = _conferir_preparacao(rodada)
            erro = None
            try:
                linhas = self._buscar_uma_vez(rodada, comando, opcoes, arquivo)
            except ErroInterface as falha:
                erro = falha
            if self._marcar_preparo(rodada) == antes:
                if erro is not None:
                    raise erro
                return linhas, avisos
            if not rodada.do_terminal:
                _apagar_termo(rodada, opcoes)
        raise Conflito(MSG_PREPARANDO)

    def _marcar_preparo(self, rodada: Rodada) -> tuple[int, ...] | None:
        """O que muda quando a rodada é preparada, ou None durante o preparo."""
        vezes = self._contar_preparos(rodada)
        return None if vezes is None else (vezes, *preparo.ler_marca(rodada.saida))

    def _buscar_uma_vez(
        self, rodada: Rodada, comando: catalogo.Comando, opcoes: dict[str, Any],
        arquivo: str,
    ) -> list[dict[str, str]]:
        """Roda na saída da rodada, ou numa cópia se ela é do terminal."""
        if not rodada.do_terminal:
            return self._rodar(rodada, comando, opcoes, rodada.saida, arquivo)
        with tempfile.TemporaryDirectory(prefix="aqs_busca_") as pasta:
            for nome in ARQUIVOS_DO_PREPARO:
                if (rodada.saida / nome).is_file():
                    shutil.copyfile(rodada.saida / nome, Path(pasta) / nome)
            return self._rodar(rodada, comando, opcoes, Path(pasta), arquivo)

    def _rodar(
        self, rodada: Rodada, comando: catalogo.Comando, opcoes: dict[str, Any],
        saida: Path, arquivo: str,
    ) -> list[dict[str, str]]:
        """Roda o script e lê o CSV gravado."""
        argumentos = [
            sys.executable, str(RAIZ / comando["script"]), "--prepared", str(saida),
            *catalogo.montar_argumentos(comando, opcoes), "--max", "0"]
        with self._estado:
            if self._encerrado:
                raise ErroInterface(MSG_ENCERRADA)
            processo = self._processo = processos.abrir(
                argumentos, RAIZ, self.ambiente.montar_variaveis())
        try:
            texto, _ = processo.communicate(timeout=TEMPO_MAXIMO)
        except subprocess.TimeoutExpired as erro:
            processos.encerrar_grupo(processo)
            processo.communicate()
            raise ErroInterface(MSG_DEMOROU.format(tempo=TEMPO_MAXIMO)) from erro
        finally:
            with self._estado:
                self._processo = None
        if processo.returncode != 0:
            do_pipeline = [linha.removeprefix(PREFIXO_DO_ERRO)
                           for linha in texto.splitlines()
                           if linha.startswith(PREFIXO_DO_ERRO)]
            raise ErroInterface(_explicar_falha(do_pipeline, rodada, saida))
        return ler_csv(saida, arquivo, COLUNAS_DO_CONTEXTO, REFAZER)


def _apagar_termo(rodada: Rodada, opcoes: dict[str, Any]) -> None:
    """Tira o que a busca gravou com a preparação que já não vale."""
    for nome in listar_do_termo(opcoes["query"], opcoes.get("mode", MODO_PADRAO)):
        (rodada.saida / catalogo.KWIC / nome).unlink(missing_ok=True)


def _explicar_falha(frases: list[str], rodada: Rodada, saida: Path) -> str:
    """Escolhe a frase do erro, sem código do sistema e sem caminho inteiro."""
    if not frases or SINAL_DO_SISTEMA in frases[-1]:
        perdida = any(conferir_perdida(rodada, lista) for lista in listas.ARQUIVOS)
        return MSG_SEM_A_LISTA if frases and perdida else MSG_FALHOU
    citadas = [achar_citada(rodada, lista) for lista in listas.ARQUIVOS]
    frase = frases[-1]
    for pasta in (saida, rodada.saida, rodada.corpus, *(
            c.parent for c in citadas if c), RAIZ, Path.home()):
        frase = frase.replace(f"{pasta}/", "")
    return frase


def _explicar_expressao(erro: PipelineError) -> str:
    """Diz em português o que há com a expressão, sem citar opção do terminal."""
    if str(erro) == MSG_REGEX_CASA_VAZIO:
        return MSG_CASA_VAZIO
    detalhe = str(erro.__cause__ or "")
    return MSG_SEM_PAR if any(s in detalhe for s in SINAIS_DE_FALTA) else MSG_EXPRESSAO


def _conferir_preparacao(rodada: Rodada) -> list[str]:
    """Recusa a busca que leria outro corpus, ou avisa na rodada do terminal.

    A rodada do terminal é só de leitura, e pedir que se prepare de novo não
    adiantaria nada.
    """
    lido = preparo.ler_caminho(preparo.ler_preparado(rodada.saida), "corpus_dir")
    conferir_pasta(Path(lido) if rodada.do_terminal and lido else rodada.corpus)
    if motivo := conferir_lugar(rodada):
        raise montar_conflito(motivo)
    mudou, aviso = conferir_corpus(rodada)
    if mudou and not rodada.do_terminal:
        raise Conflito(MSG_DOCUMENTO_MUDOU)
    avisos = [MSG_TEXTO_DE_AGORA] if mudou else [aviso] if aviso else []
    if any(conferir_perdida(rodada, lista) for lista in listas.ARQUIVOS):
        avisos.append(MSG_LISTA_PERDIDA)
    return avisos


def _ler_variaveis(linha: dict[str, str]) -> dict[str, str]:
    """Variáveis do documento, sem as colunas do contexto."""
    return {c: v for c, v in separar_variaveis(linha).items()
            if c not in COLUNAS_DO_CONTEXTO}


def _contar_grupos(linhas: list[dict[str, str]]) -> dict[str, dict[str, Any]]:
    """Conta ocorrências e documentos por valor de variável, sem os vazios."""
    vezes: dict[str, Counter[str]] = defaultdict(Counter)
    documentos: dict[tuple[str, str], set[str]] = defaultdict(set)
    for linha in linhas:
        for variavel, valor in _ler_variaveis(linha).items():
            if valor:
                vezes[variavel][valor] += 1
                documentos[variavel, valor].add(linha["uci_id"])
    return {variavel: {valor: {"vezes": n,
                               "documentos": len(documentos[variavel, valor])}
                       for valor, n in sorted(contagem.items())}
            for variavel, contagem in vezes.items()}


def _montar_linha(linha: dict[str, str]) -> dict[str, Any]:
    """Separa o contexto das variáveis do documento."""
    return {"uci_id": linha["uci_id"], "variaveis": _ler_variaveis(linha),
            **{c: linha[c] for c in COLUNAS_DO_CONTEXTO[1:]}}
