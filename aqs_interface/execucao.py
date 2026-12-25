"""Fila de tarefas: uma por vez, com registro, passos e cancelamento."""

from __future__ import annotations

import secrets
import subprocess
import threading
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from labiialex_pipeline.manifesto import agora_iso

from . import (
    catalogo,
    guarda,
    listas_da_rodada,
    nomes_do_relatorio,
    nuvem,
    planos,
    preparo,
    processos,
    registros,
    rodadas,
    sigilo,
    teste_classes,
)
from .ambiente import Ambiente
from .arquivos import gravar_json
from .conferencia import montar_conflito
from .erros import (
    MSG_DISCO_CHEIO,
    Conflito,
    ErroInterface,
    NaoEncontrado,
    conferir_disco_cheio,
)
from .estudos import RAIZ, Estudo
from .planos import Plano
from .rodadas import Rodada

INICIO_DO_PASSO = "=== "
FIM_DO_PASSO = " ==="
PASSO_CERTO = "[ok] log:"
PASSO_ERRADO = "[FALHOU] ver"
PREFIXO_DO_ERRO = "ERRO: "
MARCAS_DE_AVISO = ("AVISO", "Aviso:")
#: O total do diagnóstico, e o aviso de pasta usada, que na rodada é o normal.
FORA_DOS_AVISOS = ("Diagnóstico:", "A pasta já tem ")
PREFIXO_DO_AVISO = "[AVISO] "
MAX_AVISOS = 30
MAX_LINHAS_POR_PEDIDO = 2000
SUFIXO_ALEATORIO = 2
CAMPOS_DO_RESUMO = (
    "id", "estudo", "rodada", "comando", "titulo", "situacao", "passo_atual",
    "total_de_passos", "passo_titulo", "criada_em", "inicio", "fim",
)
MSG_CANCELADA = "Tarefa cancelada. O que estava pela metade não vale."
MSG_SEM_RELATORIO = (
    "O relatório anterior era de antes da preparação nova e foi apagado. Gere outro "
    "quando as análises terminarem."
)
#: Como o Python do pipeline escreve a falta de espaço.
SINAL_DE_DISCO_CHEIO = "No space left on device"
MSG_CANCELADA_NO_FIM = "A interface foi encerrada durante a tarefa. Rode de novo."
MSG_FALHOU = "A análise parou com erro. Veja o registro da tarefa."
MSG_ETAPAS = "Etapas com falha: {etapas}. Veja o registro da tarefa."
MSG_ORFA = (
    "A tarefa {titulo}, de antes de a interface fechar, ainda está rodando nesta "
    "rodada. Encerre essa tarefa, ou espere o fim, antes de continuar."
)
MSG_REPETIDA = "Esta mesma tarefa já está na fila."
MSG_OCUPADA = (
    "Há uma tarefa em curso nesta rodada. Espere o fim ou cancele antes de mudar."
)


@dataclass
class Tarefa:
    """Uma tarefa da fila.

    Attributes:
        id: data, comando e um sufixo aleatório.
        estudo: estudo aberto.
        rodada: rodada em que roda.
        plano: o que roda.
        comando_terminal: comando equivalente.
        ordem: número da tarefa na rodada, que não depende do relógio.
        situacao: situação da tarefa.
        criada_em: data do pedido.
        inicio: data do começo.
        fim: data do fim.
        codigo: código de saída do último processo.
        mensagem: o que deu errado.
        avisos: linhas de aviso da saída.
        preparando: se ela ainda mexe na preparação da rodada.
        sem_relatorio: se ela apagou o relatório anterior e não fez outro.
        cancelada: pedido de cancelamento, com a mensagem.
        decidida: se os processos acabaram, e o cancelamento não vale mais.
        devolvida: se a pasta tem o resultado de antes da tarefa, inteiro.
        guarda: cópia do resultado de antes, enquanto a tarefa roda.
        processo: processo em curso.
        ficha: o que identifica o processo em outra sessão.
    """

    id: str
    estudo: Estudo
    rodada: Rodada
    plano: Plano
    comando_terminal: str
    ordem: int
    situacao: str = registros.NA_FILA
    criada_em: str = field(default_factory=agora_iso)
    inicio: str | None = None
    fim: str | None = None
    codigo: int | None = None
    mensagem: str | None = None
    avisos: list[str] = field(default_factory=list)
    preparando: bool = False
    sem_relatorio: bool = False
    cancelada: str | None = None
    decidida: bool = False
    devolvida: bool = True
    guarda: guarda.Guarda | None = None
    processo: subprocess.Popen[str] | None = None
    ficha: dict[str, Any] | None = None

    @property
    def viva(self) -> bool:
        """Se está na fila ou rodando."""
        return self.situacao in registros.VIVAS

    def para_json(self) -> dict[str, Any]:
        """Monta o registro completo da tarefa."""
        passos = self.plano.passos
        andados = [i for i, p in enumerate(passos, start=1)
                   if p["situacao"] not in (registros.PASSO_PENDENTE,
                                            registros.PASSO_NAO_RODOU)]
        atual = max(andados, default=0)
        return {
            "id": self.id, "estudo": self.estudo.id, "rodada": self.rodada.id,
            "comando": self.plano.comando["id"],
            "titulo": self.plano.comando["titulo"], "situacao": self.situacao,
            "passo_atual": atual, "total_de_passos": len(passos),
            "passo_titulo": passos[atual - 1]["titulo"] if atual else None,
            "criada_em": self.criada_em, "inicio": self.inicio, "fim": self.fim,
            "comando_terminal": self.comando_terminal,
            "arquivos": self.plano.arquivos, "codigo": self.codigo,
            "mensagem": self.mensagem, "avisos": list(self.avisos),
            "passos": [dict(p) for p in passos], "opcoes": self.plano.opcoes,
            "ordem": self.ordem, "processo": self.ficha,
            "devolvida": self.devolvida and self.situacao in (
                registros.FALHOU, registros.CANCELADA),
        }


class Executor:
    """Roda as tarefas de todos os estudos, uma por vez."""

    def __init__(self, ambiente: Ambiente) -> None:
        """Abre a fila e a linha de execução que a esvazia.

        Args:
            ambiente: ambiente com as pastas em uso.
        """
        self.ambiente = ambiente
        self._tarefas: dict[str, Tarefa] = {}
        self._fila: deque[Tarefa] = deque()
        self._atual: Tarefa | None = None
        self._preparos: Counter[Path] = Counter()
        self._encerrado = False
        self._condicao = threading.Condition(threading.RLock())
        self._linha = threading.Thread(target=self._trabalhar, daemon=True)
        self._linha.start()

    def enfileirar(
        self, estudo: Estudo, rodada: Rodada, comando: str, opcoes: Any,
    ) -> dict[str, Any]:
        """Valida o pedido e põe a tarefa na fila.

        Args:
            estudo: estudo aberto.
            rodada: rodada da interface.
            comando: id do comando.
            opcoes: opções pedidas.

        Returns:
            O registro da tarefa criada.

        Raises:
            Conflito: se o estado da rodada não permite, ou se a mesma tarefa
                já está na fila.
            DadosInvalidos: se há opção inválida.
        """
        plano = planos.montar(estudo, rodada, comando, opcoes)
        with self._condicao:
            vivas = self._listar_vivas(rodada)
            motivo = self._descrever_orfa(rodada) or planos.achar_impedimento(
                estudo, rodada, plano, self.ambiente,
                [t.plano.comando["id"] for t in vivas], [t.id for t in vivas])
            if motivo:
                raise montar_conflito(motivo)
            if any(t.plano.comando["id"] == comando
                   and t.plano.opcoes == plano.opcoes for t in vivas):
                raise Conflito(MSG_REPETIDA)
            tarefa = Tarefa(_criar_id(comando), estudo, rodada, plano,
                            planos.escrever_terminal(plano, self.ambiente),
                            registros.numerar(rodada.registros))
            listas_da_rodada.guardar_copias(plano.copias)
            _guardar_opcoes(rodada, plano)
            registros.gravar(rodada.registros, tarefa.para_json())
            self._tarefas[tarefa.id] = tarefa
            self._fila.append(tarefa)
            self._condicao.notify_all()
            return tarefa.para_json()

    def descrever_comando(
        self, estudo: Estudo, rodada: Rodada, comando: str, opcoes: Any,
    ) -> dict[str, Any]:
        """Mostra o comando equivalente sem rodar nada.

        Args:
            estudo: estudo aberto.
            rodada: rodada.
            comando: id do comando.
            opcoes: opções pedidas.

        Returns:
            ``comando``, ``comando_terminal`` e ``impedimento``.
        """
        plano = planos.montar(estudo, rodada, comando, opcoes)
        with self._condicao:
            vivas = self._listar_vivas(rodada)
        impedimento = self._descrever_orfa(rodada) or planos.achar_impedimento(
            estudo, rodada, plano, self.ambiente,
            [t.plano.comando["id"] for t in vivas], [t.id for t in vivas])
        if impedimento is None:
            # quem cola o comando no terminal precisa da cópia no lugar
            listas_da_rodada.guardar_copias(plano.copias)
            nomes_do_relatorio.gravar(rodada, plano.processos[0])
        return {
            "comando": comando,
            "comando_terminal": planos.escrever_terminal(plano, self.ambiente),
            "impedimento": impedimento,
        }

    def descrever_fila(self) -> dict[str, Any]:
        """Resume a tarefa em curso e as que esperam.

        Returns:
            ``tarefa`` (ou None) e ``fila``.
        """
        with self._condicao:
            atual = self._atual
            return {"tarefa": resumir(atual.para_json()) if atual else None,
                    "fila": [resumir(t.para_json()) for t in self._fila]}

    def descrever_tarefa(self, identificador: str, desde: int = 0) -> dict[str, Any]:
        """Descreve uma tarefa desta sessão, com as linhas novas do registro.

        Args:
            identificador: id da tarefa.
            desde: quantas linhas a página já tem.

        Returns:
            O registro, com ``linhas`` e ``proxima``.

        Raises:
            NaoEncontrado: se a tarefa não é desta sessão.
        """
        with self._condicao:
            tarefa = self._tarefas.get(identificador)
            if tarefa is None:
                raise NaoEncontrado("Esta tarefa não existe mais.")
            registro = tarefa.para_json()
        return {**registro, **ler_linhas(tarefa.rodada.registros, identificador, desde)}

    def cancelar(self, identificador: str, mensagem: str = MSG_CANCELADA) -> None:
        """Tira a tarefa da fila ou encerra o que ela está rodando.

        Tarefa que já terminou fica como está.

        Args:
            identificador: id da tarefa.
            mensagem: frase gravada no registro.

        Raises:
            NaoEncontrado: se a tarefa não é desta sessão.
        """
        with self._condicao:
            tarefa = self._tarefas.get(identificador)
            if tarefa is None:
                raise NaoEncontrado("Esta tarefa não existe mais.")
            if not tarefa.viva:
                return
            if not tarefa.decidida:
                tarefa.cancelada = mensagem
            if tarefa in self._fila:
                self._fila.remove(tarefa)
                self._fechar(tarefa)
                return
            processo = tarefa.processo
        if processo is not None:
            processos.encerrar_grupo(processo)
        with self._condicao:
            self._condicao.wait_for(
                lambda: not tarefa.viva, timeout=2 * processos.ESPERA_DO_TERMINO)

    def listar_vivas(self, rodada: Rodada | None = None) -> list[str]:
        """Ids das tarefas na fila ou em curso.

        Args:
            rodada: só as desta rodada. Sem ela, todas.

        Returns:
            Os ids, na ordem do pedido.
        """
        with self._condicao:
            return [t.id for t in self._listar_vivas(rodada)]

    def contar_preparos(self, rodada: Rodada) -> int | None:
        """Conta as preparações da rodada que começaram nesta sessão.

        Args:
            rodada: rodada.

        Returns:
            Quantas foram, ou None enquanto uma roda, desta sessão ou de outra.
        """
        with self._condicao:
            if any(t.preparando for t in self._listar_vivas(rodada)):
                return None
            vezes = self._preparos[rodada.pasta]
        orfa = None if rodada.do_terminal else registros.achar_orfa(
            rodada.registros, self.listar_vivas(rodada))
        if orfa and orfa.get("comando") in catalogo.QUE_PREPARAM:
            return None
        return vezes

    def exigir_livre(self, estudo: Estudo, rodada: Rodada | None = None) -> None:
        """Recusa mudança enquanto uma tarefa usa os mesmos arquivos.

        Args:
            estudo: estudo aberto.
            rodada: rodada que vai mudar. Sem ela, vale o estudo inteiro.

        Raises:
            Conflito: se há tarefa na fila, em curso, ou que sobrou de outra
                sessão.
        """
        with self._condicao:
            if any(t.estudo.id == estudo.id for t in self._listar_vivas(rodada)):
                raise Conflito(MSG_OCUPADA)
        for uma in [rodada] if rodada else rodadas.listar(estudo):
            if motivo := self._descrever_orfa(uma):
                raise Conflito(motivo)

    def achar_orfa(self, rodada: Rodada) -> dict[str, Any] | None:
        """Tarefa de outra sessão que ainda roda nesta rodada.

        Args:
            rodada: rodada.

        Returns:
            ``id``, ``titulo``, ``inicio`` e ``mensagem``, ou None.
        """
        if rodada.do_terminal:
            return None
        achada = registros.achar_orfa(rodada.registros, self.listar_vivas(rodada))
        if achada is None:
            return None
        titulo = achada.get("titulo") or achada["id"]
        return {"id": achada["id"], "titulo": titulo, "inicio": achada.get("inicio"),
                "mensagem": MSG_ORFA.format(titulo=titulo)}

    def encerrar(self) -> None:
        """Cancela tudo e para a fila. Chamado no fim do programa."""
        with self._condicao:
            self._encerrado = True
            vivas = [t.id for t in self._listar_vivas(None)]
            self._condicao.notify_all()
        for identificador in reversed(vivas):
            self.cancelar(identificador, MSG_CANCELADA_NO_FIM)

    def _descrever_orfa(self, rodada: Rodada) -> str | None:
        """Frase que impede outra tarefa enquanto a de antes roda."""
        orfa = self.achar_orfa(rodada)
        return orfa["mensagem"] if orfa else None

    def _listar_vivas(self, rodada: Rodada | None) -> list[Tarefa]:
        """Tarefas vivas, da que roda à última da fila."""
        todas = [*([self._atual] if self._atual else []), *self._fila]
        return [t for t in todas if rodada is None or t.rodada.pasta == rodada.pasta]

    def _trabalhar(self) -> None:
        """Tira uma tarefa por vez da fila e roda."""
        while True:
            with self._condicao:
                self._condicao.wait_for(lambda: self._fila or self._encerrado)
                if self._encerrado:
                    return
                tarefa = self._atual = self._fila.popleft()
                tarefa.situacao, tarefa.inicio = registros.RODANDO, agora_iso()
                if tarefa.plano.comando["id"] in catalogo.QUE_PREPARAM:
                    tarefa.preparando = True
                    self._preparos[tarefa.rodada.pasta] += 1
            try:
                self._rodar(tarefa)
            except ErroInterface as erro:
                tarefa.mensagem, tarefa.codigo = str(erro), tarefa.codigo or 1
            except Exception as erro:  # noqa: BLE001 - ponto de entrada da linha
                # a fila não pode parar, e o texto do erro pode ter fala
                tarefa.mensagem = (
                    MSG_DISCO_CHEIO if conferir_disco_cheio(erro)
                    else f"{MSG_FALHOU} ({type(erro).__name__})")
                tarefa.codigo = tarefa.codigo or 1
            finally:
                with self._condicao:
                    self._fechar(tarefa)
                    self._atual = None

    def _rodar(self, tarefa: Tarefa) -> None:
        """Confere de novo o impedimento e roda os processos do plano."""
        rodada, plano = tarefa.rodada, tarefa.plano
        registros.gravar(rodada.registros, tarefa.para_json())
        tarefa.estudo.conferir()
        motivo = planos.achar_impedimento(
            tarefa.estudo, rodada, plano, self.ambiente, vivas=[tarefa.id])
        if motivo:
            tarefa.mensagem, tarefa.codigo = motivo, 1
            return
        listas_da_rodada.guardar_copias(plano.copias)
        prepara = plano.comando["id"] in catalogo.QUE_PREPARAM
        antes = _fotografar_preparo(rodada) if prepara else None
        nomes = nomes_do_relatorio.gravar(rodada, plano.processos[0])
        relatorio = nomes_do_relatorio.ler_marca(rodada)
        tarefa.guarda = guarda.guardar(
            rodada, tarefa.id, plano.comando, plano.proprios)
        tarefa.devolvida = False
        try:
            with (rodada.registros / f"{tarefa.id}.log").open(
                    "w+", encoding="utf-8") as registro:
                self._rodar_processos(tarefa, registro)
        finally:
            self._decidir(tarefa)
            if antes is not None:
                _guardar_preparo(rodada, antes)
            tarefa.sem_relatorio = (
                relatorio is not None
                and nomes_do_relatorio.ler_marca(rodada) is None)
            if nomes_do_relatorio.ler_marca(rodada) not in (None, relatorio):
                nomes_do_relatorio.registrar(rodada, nomes)

    def _decidir(self, tarefa: Tarefa) -> None:
        """Fica com o resultado novo, ou devolve o de antes da tarefa."""
        with self._condicao:
            tarefa.decidida = True
            valeu = tarefa.codigo == 0 and not tarefa.cancelada
        if tarefa.guarda is None:
            return
        if valeu:
            tarefa.guarda.descartar()
        else:
            tarefa.devolvida = tarefa.guarda.devolver()
        tarefa.guarda = None

    def _rodar_processos(self, tarefa: Tarefa, registro: TextIO) -> None:
        """Roda cada processo e para no primeiro que falha."""
        plano = tarefa.plano
        por_passo = plano.comando["id"] != catalogo.ANALISE_COMPLETA
        variaveis = self.ambiente.montar_variaveis()
        for argumentos, passo in zip(plano.processos, plano.passos):
            if plano.comando["id"] == catalogo.TESTE_DE_CLASSES:
                teste_classes.preparar_pasta(
                    tarefa.rodada, int(passo["nome"].removeprefix("k")))
            with self._condicao:
                if tarefa.cancelada:
                    return
                if por_passo:
                    _comecar_passo(passo)
                tarefa.processo = processos.abrir(argumentos, RAIZ, variaveis)
            _guardar_ficha(tarefa, argumentos)
            erro = self._acompanhar(tarefa, registro)
            tarefa.codigo = tarefa.processo.wait()
            # morto o Python, o R que ele abriu seguiria gravando
            processos.encerrar_grupo(tarefa.processo)
            tarefa.processo = tarefa.ficha = None
            if por_passo and not tarefa.cancelada:
                certo = tarefa.codigo == 0
                passo["situacao"] = (registros.PASSO_CONCLUIDO if certo
                                     else registros.PASSO_FALHOU)
            if tarefa.codigo != 0:
                tarefa.mensagem = (erro or nuvem.descrever(tarefa.estudo.corpus)
                                   or MSG_FALHOU)
                return

    def _acompanhar(self, tarefa: Tarefa, registro: TextIO) -> str | None:
        """Copia a saída para o registro, sem as falas, e segue os passos.

        O filtro sai dos trechos da preparação. Quando a tarefa prepara, ele é
        montado de novo no fim da preparação, e o que já estava no registro
        passa por ele.

        Returns:
            A última mensagem de erro do pipeline, sem o prefixo.
        """
        erro = None
        assert tarefa.processo is not None and tarefa.processo.stdout is not None
        completa = tarefa.plano.comando["id"] == catalogo.ANALISE_COMPLETA
        filtrar = sigilo.montar_filtro(tarefa.rodada.saida)
        with tarefa.processo.stdout as saida:
            for crua in saida:
                linha = filtrar(crua)
                registro.write(linha)
                registro.flush()
                limpa = linha.strip()
                if SINAL_DE_DISCO_CHEIO in limpa:
                    erro = MSG_DISCO_CHEIO
                elif limpa.startswith(PREFIXO_DO_ERRO) and erro != MSG_DISCO_CHEIO:
                    erro = limpa.removeprefix(PREFIXO_DO_ERRO)
                aviso = limpa.removeprefix(PREFIXO_DO_AVISO)
                if (any(m in limpa for m in MARCAS_DE_AVISO)
                        and not aviso.startswith(FORA_DOS_AVISOS)
                        and len(tarefa.avisos) < MAX_AVISOS):
                    tarefa.avisos.append(aviso)
                if completa:
                    _seguir_passo(tarefa.plano.passos, limpa)
                    if tarefa.preparando and _conferir_preparada(tarefa):
                        _soltar_guarda(tarefa)
                        filtrar = _filtrar_de_novo(tarefa, registro)
                        with self._condicao:
                            tarefa.preparando = False
        if tarefa.preparando:
            filtrar = _filtrar_de_novo(tarefa, registro)
        return erro and filtrar(erro).strip()

    def _fechar(self, tarefa: Tarefa) -> None:
        """Decide a situação final, grava o registro e avisa quem espera."""
        passos = tarefa.plano.passos
        if tarefa.cancelada:
            tarefa.situacao, tarefa.mensagem = registros.CANCELADA, tarefa.cancelada
        elif tarefa.codigo == 0:
            tarefa.situacao = registros.CONCLUIDA
        else:
            tarefa.situacao = registros.FALHOU
        for passo in passos:
            if passo["situacao"] == registros.PASSO_PENDENTE:
                passo["situacao"] = registros.PASSO_NAO_RODOU
            elif passo["situacao"] == registros.PASSO_RODANDO:
                passo["situacao"] = {
                    registros.CANCELADA: registros.PASSO_CANCELADO,
                    registros.CONCLUIDA: registros.PASSO_CONCLUIDO,
                }.get(tarefa.situacao, registros.PASSO_FALHOU)
        if tarefa.plano.comando["id"] == catalogo.ANALISE_COMPLETA:
            _explicar_falhas(tarefa)
        if tarefa.sem_relatorio and tarefa.situacao != registros.CONCLUIDA:
            tarefa.mensagem = f"{tarefa.mensagem or MSG_FALHOU} {MSG_SEM_RELATORIO}"
        tarefa.processo = tarefa.ficha = None
        tarefa.preparando = False
        tarefa.fim = agora_iso()
        registros.fechar(tarefa.rodada.registros, tarefa.para_json())
        self._condicao.notify_all()


def resumir(registro: dict[str, Any]) -> dict[str, Any]:
    """Reduz o registro de uma tarefa ao que as listas mostram.

    Args:
        registro: registro completo.

    Returns:
        Só os campos do resumo.
    """
    return {campo: registro.get(campo) for campo in CAMPOS_DO_RESUMO}


def ler_linhas(pasta: Path, identificador: str, desde: int) -> dict[str, Any]:
    """Lê as linhas novas do registro de uma tarefa.

    Args:
        pasta: pasta ``registros/`` da rodada.
        identificador: id da tarefa.
        desde: quantas linhas a página já tem.

    Returns:
        ``linhas`` e ``proxima``, o valor do próximo ``desde``.
    """
    caminho = pasta / f"{identificador}.log"
    texto = (caminho.read_text(encoding="utf-8", errors="replace")
             if caminho.is_file() else "")
    # a última linha pode estar pela metade
    inteiras = texto.split("\n")[:-1]
    novas = inteiras[desde:desde + MAX_LINHAS_POR_PEDIDO]
    return {"linhas": novas, "proxima": desde + len(novas)}


def _criar_id(comando: str) -> str:
    """Id legível e único da tarefa, que ordena pela data."""
    return (f"{datetime.now():%Y%m%d-%H%M%S-%f}-{comando}-"
            f"{secrets.token_hex(SUFIXO_ALEATORIO)}")


def _guardar_ficha(tarefa: Tarefa, argumentos: list[str]) -> None:
    """Grava o processo no registro, para outra sessão saber se ele sobrou."""
    assert tarefa.processo is not None
    tarefa.ficha = processos.identificar(tarefa.processo.pid, argumentos)
    try:
        registros.gravar(tarefa.rodada.registros, tarefa.para_json())
    except OSError:
        processos.encerrar_grupo(tarefa.processo)
        raise


def _guardar_opcoes(rodada: Rodada, plano: Plano) -> None:
    """Guarda as opções na rodada e iguala as que a preparação repete."""
    identificador = plano.comando["id"]
    novas = {identificador: plano.opcoes}
    if identificador in catalogo.QUE_PREPARAM:
        with rodadas.TRAVA:
            guardadas = rodada.ficha().get("opcoes") or {}
        outro = (catalogo.ANALISE_COMPLETA if identificador == catalogo.PREPARACAO
                 else catalogo.PREPARACAO)
        nomes = {o["nome"] for o in
                 catalogo.obter_comando(catalogo.PREPARACAO)["opcoes"]}
        comuns = rodadas.separar_comuns(
            {n: v for n, v in plano.opcoes.items() if n in nomes})
        proprias = {
            n: v for n, v in (guardadas.get(outro) or {}).items()
            if outro == catalogo.ANALISE_COMPLETA and n not in nomes}
        novas[outro] = {**proprias, **comuns}
    # na análise completa, cada análise roda com as opções dela
    fora = ([c["id"] for c in catalogo.listar_comandos() if c["na_analise_completa"]]
            if identificador == catalogo.ANALISE_COMPLETA else ())
    rodadas.trocar_opcoes(rodada, novas, fora)


def _fotografar_preparo(rodada: Rodada) -> dict[str, Any]:
    """Guarda em memória o que a preparação vai substituir."""
    return {"marca": preparo.ler_marca(rodada.saida),
            "resumo": preparo.resumir(rodada.saida)}


def _guardar_preparo(rodada: Rodada, antes: dict[str, Any]) -> None:
    """Se a preparação foi trocada, guarda os números da anterior."""
    if preparo.ler_marca(rodada.saida) in ((), antes["marca"]):
        return
    if antes["resumo"] and not antes["resumo"]["danificado"]:
        gravar_json(rodada.pasta / rodadas.ARQUIVO_ANTERIOR, antes["resumo"])


def _comecar_passo(passo: dict[str, Any]) -> None:
    """Marca o passo como em curso, com a hora."""
    passo["situacao"], passo["inicio"] = registros.PASSO_RODANDO, agora_iso()


def _seguir_passo(passos: list[dict[str, Any]], linha: str) -> None:
    """Atualiza os passos da análise completa por uma linha da saída."""
    rodando = next((p for p in passos
                    if p["situacao"] == registros.PASSO_RODANDO), None)
    if linha.startswith(INICIO_DO_PASSO) and linha.endswith(FIM_DO_PASSO):
        nome = linha.removeprefix(INICIO_DO_PASSO).removesuffix(FIM_DO_PASSO)
        # a checagem pulada vem como "nome: pulada (...)"
        seguinte = next((p for p in passos
                         if p["situacao"] == registros.PASSO_PENDENTE
                         and nome.split(": pulada")[0] == p["nome"]), None)
        if seguinte is not None:
            if rodando is not None:
                rodando["situacao"] = registros.PASSO_CONCLUIDO
            _comecar_passo(seguinte)
    elif rodando is not None and linha.startswith(PASSO_CERTO):
        rodando["situacao"] = registros.PASSO_CONCLUIDO
    elif rodando is not None and linha.startswith(PASSO_ERRADO):
        rodando["situacao"] = registros.PASSO_FALHOU


def _conferir_preparada(tarefa: Tarefa) -> bool:
    """Se a análise completa já passou da preparação."""
    return any(p["analise"] == catalogo.PREPARACAO
               and p["situacao"] == registros.PASSO_CONCLUIDO
               for p in tarefa.plano.passos)


def _soltar_guarda(tarefa: Tarefa) -> None:
    """Na análise completa, a preparação que terminou não volta mais."""
    if tarefa.guarda is not None:
        tarefa.guarda.descartar()
        tarefa.guarda = None


def _filtrar_de_novo(tarefa: Tarefa, registro: TextIO) -> Callable[[str], str]:
    """Passa o registro e os avisos pelo filtro da preparação nova.

    Returns:
        O filtro, para as linhas seguintes.
    """
    filtrar = sigilo.montar_filtro(tarefa.rodada.saida)
    registro.seek(0)
    limpas = [filtrar(linha) for linha in registro.readlines()]
    registro.seek(0)
    registro.writelines(limpas)
    registro.truncate()
    registro.flush()
    tarefa.avisos[:] = [filtrar(aviso).strip() for aviso in tarefa.avisos]
    return filtrar


def _explicar_falhas(tarefa: Tarefa) -> None:
    """Põe em cada etapa que falhou a mensagem do registro dela."""
    ruins = [p for p in tarefa.plano.passos
             if p["situacao"] == registros.PASSO_FALHOU]
    if not ruins:
        return
    filtrar = sigilo.montar_filtro(tarefa.rodada.saida)
    for passo in ruins:
        nome = passo["nome"].replace(" ", "_").lower()
        caminho = tarefa.rodada.saida / "logs" / f"{nome}.log"
        linhas = (caminho.read_text(encoding="utf-8", errors="replace").splitlines()
                  if caminho.is_file() else [])
        if any(SINAL_DE_DISCO_CHEIO in linha for linha in linhas):
            passo["mensagem"] = MSG_DISCO_CHEIO
            continue
        passo["mensagem"] = next(
            (filtrar(linha.strip().removeprefix(PREFIXO_DO_ERRO)).strip()
             for linha in reversed(linhas)
             if linha.strip().startswith(PREFIXO_DO_ERRO)), MSG_FALHOU)
    if tarefa.situacao == registros.FALHOU:
        tarefa.mensagem = MSG_ETAPAS.format(
            etapas=", ".join(p["titulo"] for p in ruins))
