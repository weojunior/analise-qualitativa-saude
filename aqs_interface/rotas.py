"""Rotas da API: liga cada pedido às funções que leem e mudam o estudo.

Aqui não há HTTP. Cada rota recebe os dados do pedido já lidos e devolve o que
vai em JSON, ou o caminho de um arquivo.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from labiialex_pipeline.cores import escolher_tinta

from . import (
    analises,
    catalogo,
    comparacao,
    corpus,
    estudos,
    guarda,
    leitura,
    listas,
    listas_da_rodada,
    nomes_do_relatorio,
    registros,
    resultados,
    rodadas,
    sistema,
    teste_classes,
)
from .ambiente import Ambiente, ler_versao
from .ambiente import procurar_pastas as procurar_no_computador
from .arquivos import ler_json, resolver_arquivo
from .avisos import traduzir_registro
from .busca import JANELA_PADRAO, MODO_PADRAO, Buscador
from .conferencia import conferir_danos
from .configuracao import Configuracao
from .cores import montar_previa
from .erros import (
    Conflito,
    ErroInterface,
    MetodoRecusado,
    NaoEncontrado,
    RequisicaoInvalida,
)
from .estudos import Estudo
from .execucao import Executor, ler_linhas, resumir
from .rodadas import Rodada

MAX_TAREFAS_NA_RODADA = 20
MAX_DIGITOS = 15
OBRIGATORIO = object()
TIPOS_ESCRITOS = {str: "texto", int: "número inteiro", list: "lista",
                  dict: "objeto"}


@dataclass
class Pedido:
    """Um pedido já lido.

    Attributes:
        partes: valores dos trechos variáveis da rota.
        consulta: parâmetros depois do ``?``, com todos os valores.
        corpo: objeto JSON do corpo, vazio no GET.
    """

    partes: dict[str, str]
    consulta: dict[str, list[str]] = field(default_factory=dict)
    corpo: dict[str, Any] = field(default_factory=dict)

    def ler(self, campo: str, tipo: type, padrao: Any = OBRIGATORIO) -> Any:
        """Lê um campo do corpo e confere o tipo.

        Args:
            campo: nome do campo.
            tipo: tipo esperado.
            padrao: valor quando o campo falta ou é nulo. Sem ele, o campo é
                obrigatório.

        Returns:
            O valor.

        Raises:
            RequisicaoInvalida: se o campo falta ou tem outro tipo.
        """
        valor = self.corpo.get(campo)
        if valor is None and padrao is not OBRIGATORIO:
            return padrao
        if not isinstance(valor, tipo) or isinstance(valor, bool):
            raise RequisicaoInvalida(
                f"O campo {campo!r} precisa ser {TIPOS_ESCRITOS[tipo]}.")
        if isinstance(valor, str) and "\0" in valor:
            raise RequisicaoInvalida(
                f"O campo {campo!r} tem um caractere que não existe em nomes.")
        return valor

    def ler_numero(self, campo: str, padrao: int) -> int:
        """Lê um número inteiro da consulta.

        Args:
            campo: nome do parâmetro.
            padrao: valor quando ele falta.

        Returns:
            O número.

        Raises:
            RequisicaoInvalida: se não é um inteiro a partir de zero.
        """
        texto = self.consulta.get(campo, [str(padrao)])[-1]
        if not (texto.isascii() and texto.isdigit()) or len(texto) > MAX_DIGITOS:
            raise RequisicaoInvalida(f"{campo!r} precisa ser um número inteiro.")
        return int(texto)


@dataclass(frozen=True)
class Arquivo:
    """Resposta que é um arquivo, e não JSON.

    Attributes:
        caminho: caminho real, já conferido.
        baixar: se o navegador deve salvar em vez de mostrar.
    """

    caminho: Path
    baixar: bool = False


class Aplicacao:
    """Estado do programa e as rotas."""

    def __init__(
        self, configuracao: Configuracao, exemplo: Path = estudos.PASTA_DO_EXEMPLO,
    ) -> None:
        """Monta o ambiente, a fila e a busca.

        Args:
            configuracao: configuração do programa.
            exemplo: pasta do estudo de exemplo.
        """
        self.configuracao = configuracao
        self.exemplo = exemplo
        self.ambiente = Ambiente(configuracao)
        self.executor = Executor(self.ambiente)
        self.buscador = Buscador(self.ambiente, self.executor.contar_preparos)
        self._versao = ler_versao()
        self._abertos: dict[str, Estudo] = {}
        self._trava = threading.Lock()

    def encerrar(self) -> None:
        """Encerra a busca, a tarefa em curso e a fila."""
        self.buscador.encerrar()
        self.executor.encerrar()

    def responder(self, metodo: str, segmentos: list[str], **dados: Any) -> Any:
        """Acha a rota e responde.

        Args:
            metodo: ``GET``, ``POST`` ou ``PUT``.
            segmentos: caminho depois de ``/api``, já decodificado.
            **dados: ``consulta`` e ``corpo`` do pedido.

        Returns:
            O que vai em JSON, ou um ``Arquivo``.

        Raises:
            NaoEncontrado: se a rota não existe.
            MetodoRecusado: se ela existe com outro método.
        """
        existe = False
        for metodo_da_rota, modelo, funcao in ROTAS:
            partes = _casar(modelo, segmentos)
            if partes is not None and metodo_da_rota == metodo:
                return funcao(self, Pedido(partes, **dados))
            existe = existe or partes is not None
        if existe:
            raise MetodoRecusado(f"Este endereço não aceita o pedido {metodo}.")
        raise NaoEncontrado("Este endereço não existe na interface.")

    # ----------------------------------------------------- programa e ambiente

    def ver_estado(self, _: Pedido) -> dict[str, Any]:
        """Versão, ambiente, estudos recentes e tarefa em curso."""
        return {
            **self._versao, "ambiente": self.ambiente.resumir(),
            "cores": self.ambiente.cores.resumir(),
            "recentes": [self._descrever_recente(Path(caminho))
                         for caminho in self.configuracao.recentes],
            "exemplo": {"id": estudos.identificar(self.exemplo.resolve()),
                        "existe": self.exemplo.is_dir()},
            **self.executor.descrever_fila(),
        }

    def tirar_recente(self, pedido: Pedido) -> dict[str, Any]:
        """Tira um estudo dos recentes, sem mexer na pasta dele."""
        identificador = pedido.ler("id", str)
        achados = [c for c in self.configuracao.recentes
                   if estudos.identificar(Path(c)) == identificador]
        if not achados:
            raise NaoEncontrado("Este estudo não está nos recentes.")
        for caminho in achados:
            self.configuracao.tirar_recente(caminho)
        return self.ver_estado(pedido)

    def ver_catalogo(self, _: Pedido) -> dict[str, Any]:
        """O catálogo de comandos."""
        return catalogo.carregar()

    def ver_ambiente(self, _: Pedido) -> dict[str, Any]:
        """Roda o diagnóstico."""
        return self.ambiente.verificar()

    def mudar_ambiente(self, pedido: Pedido) -> dict[str, Any]:
        """Grava as pastas do IRaMuTeQ e roda o diagnóstico."""
        atual = self.configuracao
        novas = [
            pedido.ler(campo, str, None) if campo in pedido.corpo else guardado
            for campo, guardado in (("dicionarios", atual.dicionarios),
                                    ("rscripts", atual.rscripts))]
        self.ambiente.gravar_pastas(*novas)
        return self.ambiente.verificar()

    def ver_cores(self, _: Pedido) -> dict[str, Any]:
        """Cores das figuras em uso e as paletas prontas."""
        return self.ambiente.cores.descrever()

    def gravar_cores(self, pedido: Pedido) -> dict[str, Any]:
        """Grava as cores das figuras."""
        self.ambiente.cores.gravar(pedido.corpo)
        return self.ambiente.cores.descrever()

    def ver_previa_das_cores(self, pedido: Pedido) -> dict[str, Any]:
        """Contas da prévia e avisos de uma escolha ainda não gravada."""
        return montar_previa(pedido.corpo)

    def procurar_pastas(self, _: Pedido) -> dict[str, Any]:
        """Procura as pastas do IRaMuTeQ no computador."""
        return procurar_no_computador(dicionario=self.ambiente.achar_dicionario())

    def escolher_pasta(self, pedido: Pedido) -> dict[str, Any]:
        """Abre o diálogo do Finder."""
        return {"caminho": sistema.escolher(
            pedido.ler("titulo", str, None), pedido.ler("tipo", str, "pasta"))}

    # ------------------------------------------------------------------ estudos

    def abrir_estudo(self, pedido: Pedido) -> dict[str, Any]:
        """Abre a pasta como estudo, ou diz que subpastas podem ser o corpus."""
        caminho = pedido.ler("caminho", str).strip()
        if not caminho:
            raise RequisicaoInvalida("Escolha a pasta do estudo.")
        escolhido = pedido.ler("corpus", str, None)
        pasta = estudos.conferir_pasta(Path(caminho), self.exemplo)
        if escolhido is None:
            try:
                return self._entregar(estudos.abrir(pasta, exemplo=self.exemplo))
            except RequisicaoInvalida:
                # sem aqs_estudo.json, ou com o corpus dele fora do lugar
                return self._oferecer_corpus(pasta)
        return self._entregar(estudos.abrir(pasta, escolhido, self.exemplo))

    def criar_estudo(self, pedido: Pedido) -> dict[str, Any]:
        """Cria a pasta do estudo e a primeira rodada."""
        return self._entregar(estudos.criar(
            pedido.ler("nome", str), Path(pedido.ler("pasta", str)), self.exemplo))

    def abrir_exemplo(self, _: Pedido) -> dict[str, Any]:
        """Cria ou abre o estudo de exemplo."""
        return self._entregar(estudos.abrir_exemplo(self.exemplo))

    def ver_estudo(self, pedido: Pedido) -> dict[str, Any]:
        """O estudo e as rodadas."""
        return self._descrever_estudo(self._achar_estudo(pedido))

    def revelar_estudo(self, pedido: Pedido) -> dict[str, Any]:
        """Mostra a pasta do estudo ou do corpus no Finder."""
        estudo = self._achar_estudo(pedido)
        alvos = {"estudo": estudo.pasta, "corpus": estudo.corpus}
        alvo = pedido.ler("alvo", str, "estudo")
        if alvo not in alvos:
            raise RequisicaoInvalida("O alvo precisa ser 'estudo' ou 'corpus'.")
        sistema.revelar(alvos[alvo])
        return {"revelado": True}

    def ver_corpus(self, pedido: Pedido) -> dict[str, Any]:
        """Documentos, variáveis e problemas do corpus."""
        return corpus.descrever(self._achar_estudo(pedido).corpus)

    def gravar_metadata(self, pedido: Pedido) -> dict[str, Any]:
        """Grava o ``metadata.csv``."""
        estudo = self._achar_estudo(pedido)
        colunas, linhas = pedido.ler("colunas", list), pedido.ler("linhas", list)
        if not all(isinstance(linha, list) for linha in linhas):
            raise RequisicaoInvalida("Cada linha precisa ser uma lista de células.")
        self.executor.exigir_livre(estudo)
        corpus.gravar_metadata(estudo, colunas, linhas)
        return corpus.descrever(estudo.corpus)

    # ------------------------------------------------------------------ rodadas

    def criar_rodada(self, pedido: Pedido) -> dict[str, Any]:
        """Cria uma rodada, do zero ou a partir de outra."""
        estudo = self._achar_estudo(pedido)
        de = pedido.ler("de", str, None)
        if de:
            self.executor.exigir_livre(estudo, rodadas.obter(estudo, de))
        return self._descrever_rodada(
            rodadas.criar(estudo, pedido.ler("nome", str), de))

    def ver_rodada(self, pedido: Pedido) -> dict[str, Any]:
        """A rodada com opções, preparação e situação das análises."""
        return self._descrever_rodada(self._achar_rodada(pedido)[1])

    def mudar_rodada(self, pedido: Pedido) -> dict[str, Any]:
        """Grava nome, notas, opções ou nomes das classes."""
        _, rodada = self._achar_rodada(pedido)
        rodadas.atualizar(rodada, pedido.corpo)
        return self._descrever_rodada(rodada)

    def ver_lista(self, pedido: Pedido) -> dict[str, Any]:
        """Uma lista de calibração."""
        _, rodada = self._achar_rodada(pedido)
        return listas_da_rodada.descrever(rodada, pedido.partes["lista"])

    def gravar_lista(self, pedido: Pedido) -> dict[str, Any]:
        """Grava a lista inteira."""
        estudo, rodada = self._achar_rodada(pedido)
        itens = pedido.ler("itens", list)
        comentarios = pedido.ler("comentarios", list, None)
        self.executor.exigir_livre(estudo, rodada)
        lista = pedido.partes["lista"]
        listas_da_rodada.gravar(rodada, lista, itens, comentarios)
        return listas_da_rodada.descrever(rodada, lista)

    def recuperar_lista(self, pedido: Pedido) -> dict[str, Any]:
        """Troca a lista ilegível pela que a última preparação usou."""
        estudo, rodada = self._achar_rodada(pedido)
        lista = pedido.partes["lista"]
        self.executor.exigir_livre(estudo, rodada)
        listas_da_rodada.recuperar(rodada, lista)
        return listas_da_rodada.descrever(rodada, lista)

    def revelar_lista(self, pedido: Pedido) -> dict[str, Any]:
        """Mostra o arquivo de uma lista no Finder."""
        _, rodada = self._achar_rodada(pedido)
        caminho = rodadas.achar_lista(rodada, pedido.partes["lista"])
        sistema.revelar(caminho if caminho and caminho.is_file() else rodada.pasta)
        return {"revelado": True}

    def ver_formas(self, pedido: Pedido) -> dict[str, Any]:
        """As formas ativas da preparação."""
        return resultados.descrever_formas(self._achar_rodada(pedido)[1])

    def ver_resultados(self, pedido: Pedido) -> dict[str, Any]:
        """A ficha de resultado de uma análise."""
        _, rodada = self._achar_rodada(pedido)
        return resultados.montar(
            rodada, pedido.partes["analise"], self.executor.listar_vivas(rodada))

    def ver_tabela(self, pedido: Pedido) -> dict[str, Any]:
        """Parte de um CSV da saída."""
        _, rodada = self._achar_rodada(pedido)
        return resultados.ler_tabela(
            rodada, pedido.consulta.get("arquivo", [""])[-1],
            pedido.ler_numero("inicio", 0),
            pedido.ler_numero("limite", resultados.LIMITE_PADRAO))

    def ver_arquivo(self, pedido: Pedido) -> Arquivo:
        """Um arquivo da saída."""
        _, rodada = self._achar_rodada(pedido)
        return Arquivo(resolver_arquivo(rodada.saida, pedido.partes["caminho*"]),
                       pedido.consulta.get("baixar", ["0"])[-1] == "1")

    def revelar_arquivo(self, pedido: Pedido) -> dict[str, Any]:
        """Mostra um arquivo da saída, ou a pasta da rodada, no Finder."""
        _, rodada = self._achar_rodada(pedido)
        arquivo = pedido.ler("arquivo", str, None)
        sistema.revelar(resolver_arquivo(rodada.saida, arquivo) if arquivo
                        else rodada.pasta)
        return {"revelado": True}

    def buscar(self, pedido: Pedido) -> dict[str, Any]:
        """Busca uma palavra nas falas, fora da fila."""
        _, rodada = self._achar_rodada(pedido)
        # com tarefa em curso, arquivo pela metade é o normal
        danos = (None if self.executor.listar_vivas(rodada)
                 else conferir_danos(rodada.saida))
        if danos:
            raise Conflito(danos)
        return self.buscador.buscar(
            rodada, pedido.ler("consulta", str), pedido.ler("modo", str, MODO_PADRAO),
            pedido.ler("janela", int, JANELA_PADRAO))

    def ver_teste_de_classes(self, pedido: Pedido) -> dict[str, Any]:
        """Os números de classes já testados."""
        teste = teste_classes.descrever(self._achar_rodada(pedido)[1])
        return {**teste, "interpretacao": leitura.ler_teste(teste["valores"])}

    def ver_figura_do_teste(self, pedido: Pedido) -> Arquivo:
        """A figura que compara os números de classes já testados."""
        escolha, _ = self.ambiente.cores.ler()
        figura = teste_classes.desenhar(
            self._achar_rodada(pedido)[1], escolher_tinta(escolha.principal))
        return Arquivo(figura, pedido.consulta.get("baixar", ["0"])[-1] == "1")

    def comparar(self, pedido: Pedido) -> dict[str, Any]:
        """Duas a quatro rodadas lado a lado."""
        estudo = self._achar_estudo(pedido)
        pedidas = pedido.consulta.get("rodadas", [])
        if len(pedidas) == 1:
            pedidas = pedidas[0].split(",")
        return comparacao.comparar([rodadas.obter(estudo, r) for r in pedidas if r],
                                   self.executor.listar_vivas())

    # ------------------------------------------------------------------ tarefas

    def criar_tarefa(self, pedido: Pedido) -> dict[str, Any]:
        """Põe um comando na fila."""
        estudo, rodada = self._achar_rodada(pedido)
        return self.executor.enfileirar(
            estudo, rodada, pedido.ler("comando", str), pedido.ler("opcoes", dict, {}))

    def ver_comando(self, pedido: Pedido) -> dict[str, Any]:
        """Mostra o comando equivalente do terminal."""
        estudo, rodada = self._achar_rodada(pedido)
        return self.executor.descrever_comando(
            estudo, rodada, pedido.ler("comando", str), pedido.ler("opcoes", dict, {}))

    def ver_tarefa(self, pedido: Pedido) -> dict[str, Any]:
        """Uma tarefa, desta sessão ou de outra, com as linhas novas."""
        identificador = pedido.partes["t"]
        desde = pedido.ler_numero("desde", 0)
        try:
            achada = self.executor.descrever_tarefa(identificador, desde)
        except NaoEncontrado:
            achada = self._achar_registro(identificador, desde)
            if achada is None:
                raise
        return traduzir_registro(achada)

    def cancelar_tarefa(self, pedido: Pedido) -> dict[str, Any]:
        """Cancela uma tarefa, desta sessão ou de outra, e devolve como ficou."""
        identificador = pedido.partes["t"]
        try:
            self.executor.cancelar(identificador)
        except NaoEncontrado:
            if not self._encerrar_orfa(identificador):
                raise
        return self.ver_tarefa(pedido)

    # ------------------------------------------------------------------- apoio

    def _entregar(self, estudo: Estudo) -> dict[str, Any]:
        """Guarda o estudo aberto e garante a primeira rodada."""
        rodadas.garantir_primeira(estudo)
        with self._trava:
            self._abertos[estudo.id] = estudo
        self.configuracao.registrar_recente(estudo.pasta)
        return {"aberto": True, "estudo": self._descrever_estudo(estudo)}

    def _oferecer_corpus(self, pasta: Path) -> dict[str, Any]:
        """Subpastas que podem ser o corpus, ou a pasta de cima."""
        candidatas = estudos.listar_candidatas(pasta)
        propria = None
        documentos = estudos.contar_documentos(pasta)
        if documentos and not candidatas:
            propria = {"abrir": str(pasta.parent), "corpus": pasta.name,
                       "documentos": documentos}
        return {"aberto": False, "caminho": str(pasta), "candidatas": candidatas,
                "propria_pasta": propria}

    def _achar_estudo(self, pedido: Pedido) -> Estudo:
        """Estudo aberto, ou reaberto dos recentes depois de um reinício."""
        identificador = pedido.partes["e"]
        with self._trava:
            estudo = self._abertos.get(identificador)
        if estudo is None:
            for caminho in self.configuracao.recentes:
                if estudos.identificar(Path(caminho)) == identificador:
                    estudo = estudos.abrir(Path(caminho), exemplo=self.exemplo)
                    self._entregar(estudo)
                    return estudo
            raise NaoEncontrado("Este estudo não está aberto. Abra a pasta dele.")
        estudo.conferir()
        return estudo

    def _achar_rodada(self, pedido: Pedido) -> tuple[Estudo, Rodada]:
        """Estudo e rodada do pedido."""
        estudo = self._achar_estudo(pedido)
        rodada = rodadas.obter(estudo, pedido.partes["r"])
        guarda.recuperar(rodada, lambda: self.executor.listar_vivas(rodada))
        return estudo, rodada

    def _descrever_recente(self, pasta: Path) -> dict[str, Any]:
        """Um estudo recente, sem abrir."""
        ficha = ler_json(pasta / estudos.ARQUIVO_DO_ESTUDO)
        nome = ficha.get("nome") if isinstance(ficha, dict) else None
        return {"id": estudos.identificar(pasta), "nome": nome or pasta.name,
                "caminho": str(pasta), "existe": pasta.is_dir(),
                "exemplo": pasta == self.exemplo.resolve(),
                "ultima_rodada": _achar_ultima(Estudo(pasta, pasta.name, pasta))}

    def _descrever_estudo(self, estudo: Estudo) -> dict[str, Any]:
        """O estudo com o cartão de cada rodada."""
        return {
            "id": estudo.id, "nome": estudo.nome, "caminho": str(estudo.pasta),
            "corpus": str(estudo.corpus),
            "exemplo": estudo.pasta == self.exemplo.resolve(),
            "rodadas": [rodadas.descrever(r) for r in rodadas.listar(estudo)],
        }

    def _descrever_rodada(self, rodada: Rodada) -> dict[str, Any]:
        """Tudo que a tela da rodada mostra."""
        ficha = rodada.ficha()
        motivo = rodadas.ler_motivo_congelada(rodada)
        mudou, corpus_aviso = analises.conferir_corpus(rodada)
        vivas = self.executor.listar_vivas(rodada)
        historico = ([] if rodada.do_terminal
                     else registros.listar(rodada.registros, vivas))
        return {
            **rodadas.descrever(rodada),
            "notas": ficha.get("notas", ""), "opcoes": ficha.get("opcoes") or {},
            **rodadas.ler_nomes(rodada),
            "relatorio_sem_os_nomes": nomes_do_relatorio.conferir_faltando(rodada),
            "aviso_da_ficha": rodadas.descrever_ficha(rodada),
            "aviso_da_guarda": guarda.descrever_dano(rodada),
            "editavel": not rodada.do_terminal, "congelada": motivo is not None,
            "motivo_congelada": motivo,
            "listas": {lista: len(rodadas.ler_lista(rodada, lista).itens)
                       for lista in listas.ARQUIVOS},
            **rodadas.descrever_perdidas(rodada),
            "listas_mudaram": listas_da_rodada.conferir_mudanca(rodada),
            "corpus_mudou": mudou, "corpus_aviso": corpus_aviso,
            "preparacao": rodadas.ler_preparacao(rodada),
            "analises": [s.para_json() for s in
                         analises.calcular_situacoes(rodada, vivas).values()],
            "tarefa_orfa": self.executor.achar_orfa(rodada),
            "tarefas": [resumir(r) for r in historico[:MAX_TAREFAS_NA_RODADA]],
        }

    def _achar_registro(self, identificador: str, desde: int) -> dict[str, Any] | None:
        """Tarefa de uma sessão anterior, nos estudos abertos."""
        for rodada in self._listar_rodadas():
            for registro in registros.listar(rodada.registros):
                if registro["id"] == identificador:
                    return {**registro, **ler_linhas(
                        rodada.registros, identificador, desde)}
        return None

    def _encerrar_orfa(self, identificador: str) -> bool:
        """Encerra a tarefa que sobrou de outra sessão. Diz se a achou."""
        for rodada in self._listar_rodadas():
            orfa = registros.achar_orfa(
                rodada.registros, self.executor.listar_vivas(rodada))
            if orfa and orfa["id"] == identificador:
                registros.encerrar_orfa(rodada.registros, orfa)
                return True
        return False

    def _listar_rodadas(self) -> list[Rodada]:
        """Rodadas da interface de todos os estudos abertos."""
        with self._trava:
            abertos = list(self._abertos.values())
        return [r for e in abertos if e.pasta.is_dir()
                for r in rodadas.listar(e) if not r.do_terminal]


Rota = tuple[str, tuple[str, ...], Callable[[Aplicacao, Pedido], Any]]
_ESTUDO = ("estudos", "{e}")
_RODADA = (*_ESTUDO, "rodadas", "{r}")
#: Trecho entre chaves é variável. ``{caminho*}`` pega todo o resto.
ROTAS: tuple[Rota, ...] = (
    ("GET", ("estado",), Aplicacao.ver_estado),
    ("POST", ("recentes", "tirar"), Aplicacao.tirar_recente),
    ("GET", ("catalogo",), Aplicacao.ver_catalogo),
    ("GET", ("ambiente",), Aplicacao.ver_ambiente),
    ("PUT", ("ambiente",), Aplicacao.mudar_ambiente),
    ("GET", ("cores",), Aplicacao.ver_cores),
    ("PUT", ("cores",), Aplicacao.gravar_cores),
    ("POST", ("cores", "previa"), Aplicacao.ver_previa_das_cores),
    ("POST", ("ambiente", "procurar"), Aplicacao.procurar_pastas),
    ("POST", ("escolher-pasta",), Aplicacao.escolher_pasta),
    ("POST", ("estudos", "abrir"), Aplicacao.abrir_estudo),
    ("POST", ("estudos", "criar"), Aplicacao.criar_estudo),
    ("POST", ("estudos", "exemplo"), Aplicacao.abrir_exemplo),
    ("GET", _ESTUDO, Aplicacao.ver_estudo),
    ("POST", (*_ESTUDO, "revelar"), Aplicacao.revelar_estudo),
    ("GET", (*_ESTUDO, "corpus"), Aplicacao.ver_corpus),
    ("PUT", (*_ESTUDO, "metadata"), Aplicacao.gravar_metadata),
    ("GET", (*_ESTUDO, "comparar"), Aplicacao.comparar),
    ("POST", (*_ESTUDO, "rodadas"), Aplicacao.criar_rodada),
    ("GET", _RODADA, Aplicacao.ver_rodada),
    ("PUT", _RODADA, Aplicacao.mudar_rodada),
    ("GET", (*_RODADA, "listas", "{lista}"), Aplicacao.ver_lista),
    ("PUT", (*_RODADA, "listas", "{lista}"), Aplicacao.gravar_lista),
    ("POST", (*_RODADA, "listas", "{lista}", "recuperar"), Aplicacao.recuperar_lista),
    ("POST", (*_RODADA, "listas", "{lista}", "revelar"), Aplicacao.revelar_lista),
    ("GET", (*_RODADA, "formas"), Aplicacao.ver_formas),
    ("GET", (*_RODADA, "resultados", "{analise}"), Aplicacao.ver_resultados),
    ("GET", (*_RODADA, "tabela"), Aplicacao.ver_tabela),
    ("GET", (*_RODADA, "arquivo", "{caminho*}"), Aplicacao.ver_arquivo),
    ("POST", (*_RODADA, "revelar"), Aplicacao.revelar_arquivo),
    ("POST", (*_RODADA, "buscar"), Aplicacao.buscar),
    ("GET", (*_RODADA, "teste-classes"), Aplicacao.ver_teste_de_classes),
    ("GET", (*_RODADA, "teste-classes", "figura"), Aplicacao.ver_figura_do_teste),
    ("POST", (*_RODADA, "tarefas"), Aplicacao.criar_tarefa),
    ("POST", (*_RODADA, "comando"), Aplicacao.ver_comando),
    ("GET", ("tarefas", "{t}"), Aplicacao.ver_tarefa),
    ("POST", ("tarefas", "{t}", "cancelar"), Aplicacao.cancelar_tarefa),
)


def _achar_ultima(estudo: Estudo) -> dict[str, Any] | None:
    """Rodada mexida por último num estudo recente, que pode não abrir mais."""
    try:
        cartoes = [rodadas.descrever(r) for r in rodadas.listar(estudo)]
    except (ErroInterface, OSError):
        # pasta movida ou sem permissão: o recente aparece sem a rodada
        return None
    datas = [(c["preparada_em"] or c["criada_em"] or "", c["nome"]) for c in cartoes]
    if not datas:
        return None
    em, nome = max(datas)
    return {"nome": nome, "em": em or None}


def _casar(modelo: tuple[str, ...], segmentos: list[str]) -> dict[str, str] | None:
    """Compara o caminho com o modelo da rota.

    Args:
        modelo: trechos da rota.
        segmentos: trechos do pedido.

    Returns:
        Os valores dos trechos variáveis, ou None se a rota é outra.
    """
    partes = {}
    for posicao, trecho in enumerate(modelo):
        nome = trecho.strip("{}")
        if nome.endswith("*"):
            resto = segmentos[posicao:]
            return {**partes, nome: "/".join(resto)} if resto else None
        if posicao >= len(segmentos):
            return None
        if trecho.startswith("{"):
            partes[nome] = segmentos[posicao]
        elif trecho != segmentos[posicao]:
            return None
    return partes if len(segmentos) == len(modelo) else None
