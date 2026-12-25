"""O que uma tarefa vai rodar e o que a impede de rodar.

Aqui nada roda e nada muda no disco. A execução fica em ``execucao``.
"""

from __future__ import annotations

import shlex
import sys
from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import run_all
from labiialex_pipeline.kwic import kwic_figure_name, kwic_file_name, kwic_variant
from labiialex_pipeline.manifesto import nome_manifesto
from labiialex_pipeline.situacao_etapas import data_da_preparacao

from . import catalogo, listas_da_rodada, nomes_do_relatorio, preparo, teste_classes
from .ambiente import Ambiente
from .analises import (
    DESATUALIZADA,
    PRONTA,
    calcular_situacoes,
    conferir_corpus,
)
from .conferencia import MSG_DOCUMENTO_MUDOU, conferir_danos, conferir_lugar
from .corpus import MSG_CORPUS_SUMIU, listar_documentos
from .estudos import RAIZ, Estudo
from .registros import PASSO_PENDENTE
from .rodadas import MSG_TERMINAL, Rodada, ler_motivo_congelada

PYTHON_DOS_EMBEDDINGS = RAIZ / ".venv-embeddings" / "bin" / "python"
EMBEDDINGS = "embeddings"
SIMILITUDE = "simi"
OPCAO_DA_JANELA = "janela"
OPCAO_DA_CLASSE = "classe"
#: Opção da nuvem do corpus, que lê as classes quando pinta por elas.
OPCAO_DAS_CORES = "cores"
CORES_DAS_CLASSES = "classes"
#: O texto da tela sai da tabela gravada, e o registro fica sem fala.
SEM_TRECHOS = "--sem-trechos"
SCRIPT_DOS_EXTRAS = "extras"
LINGUA_DO_DICIONARIO = "pt"
#: Etapas do manifesto cujo id no catálogo tem outro nome.
VARIANTES_DOS_EXTRAS = {"ngrams_n2": "ngrams", "ngrams_n3": "ngrams",
                        "yake_n3": "yake"}
TITULO_DA_CHECAGEM = "Checagem do ambiente"
#: Análises que leem as falas como estão e não dependem das listas aplicadas.
SEM_CONFERIR_LISTAS = frozenset({catalogo.KWIC, "expressoes"})

MSG_SEM_PREPARO = "Prepare o corpus antes de rodar esta análise."
MSG_PREPARO_FALHOU = "A última preparação não terminou. Prepare o corpus de novo."
MSG_LISTAS_MUDARAM = (
    "As listas mudaram depois da última preparação. Prepare o corpus de novo antes "
    "de rodar esta análise."
)
MSG_RELOGIO = (
    "A preparação tem data no futuro, o que acontece quando o relógio do computador "
    "é atrasado. Prepare o corpus de novo antes de rodar esta análise."
)
#: Diferença de relógio que não conta como data no futuro.
FOLGA_DO_RELOGIO = timedelta(minutes=1)
MSG_FALTA_BASE = "Rode antes: {base}."
MSG_BASE_PELA_METADE = "{base} não terminou na última vez. Rode de novo antes."
MSG_BASE_VELHA = "{base} é de antes da última preparação. Rode de novo antes."
MSG_SEM_DICIONARIO = (
    "Não achei o dicionário do IRaMuTeQ ({arquivo}) em {pasta}. Abra a tela "
    "Ambiente e escolha a pasta."
)
MSG_SEM_DOCUMENTOS = (
    "O corpus não tem nenhum documento. Copie os arquivos para {pasta}."
)
MSG_OUTRA_PREPARACAO = (
    "Esta rodada já tem análise, e {motivo}. Crie uma rodada nova a partir dela."
)
MSG_NAO_ACEITA = (
    "A preparação atual usa {opcoes}, que a análise completa não aceita. Rode as "
    "análises uma a uma, ou prepare de novo sem essa opção."
)
MSG_SEM_EXPLORADOR = "Rode antes as classes, a rede de palavras ou os tópicos."


@dataclass
class Plano:
    """O que uma tarefa roda.

    Attributes:
        comando: comando do catálogo.
        opcoes: opções validadas.
        processos: linha de comando de cada processo, em ordem.
        passos: passos mostrados na tela.
        arquivos: CSV principal, quando dá para saber antes de rodar.
        copias: cópia das listas que a preparação vai ler.
        proprios: os únicos arquivos da pasta da análise que são desta tarefa,
            ou None quando a pasta é toda dela.
    """

    comando: catalogo.Comando
    opcoes: dict[str, Any]
    processos: list[list[str]]
    passos: list[dict[str, Any]]
    arquivos: list[str] = field(default_factory=list)
    copias: dict[str, listas_da_rodada.Copia] = field(default_factory=dict)
    proprios: list[str] | None = None


def montar(
    estudo: Estudo, rodada: Rodada, identificador: str, opcoes: Any,
) -> Plano:
    """Valida o pedido e monta as linhas de comando.

    Args:
        estudo: estudo aberto.
        rodada: rodada.
        identificador: id do comando no catálogo.
        opcoes: opções pedidas, pelo nome do catálogo.

    Returns:
        O plano da tarefa.

    Raises:
        NaoEncontrado: se o comando não existe.
        RequisicaoInvalida: se há opção desconhecida.
        DadosInvalidos: se há opção com valor inválido.
    """
    comando = catalogo.obter_comando(identificador)
    validas = catalogo.validar_opcoes(comando, opcoes)
    python = sys.executable
    if identificador == EMBEDDINGS and PYTHON_DOS_EMBEDDINGS.is_file():
        python = str(PYTHON_DOS_EMBEDDINGS)
    base = [python, str(RAIZ / comando["script"])]
    if identificador == catalogo.TESTE_DE_CLASSES:
        valores = teste_classes.listar_valores(validas)
        return Plano(
            comando, validas,
            [base + teste_classes.montar_argumentos(rodada, k) for k in valores],
            [_montar_passo(f"k{k}", f"{k} classes", None) for k in valores])
    argumentos = catalogo.montar_argumentos(comando, validas)
    copias = {}
    if identificador in catalogo.QUE_PREPARAM:
        if not rodada.do_terminal:
            copias = listas_da_rodada.montar_copias(rodada)
        argumentos = [
            "--corpus", str(estudo.corpus), "--out", str(rodada.saida),
            *listas_da_rodada.montar_argumentos(copias), *argumentos]
    else:
        argumentos = ["--prepared", str(rodada.saida), *argumentos]
    if identificador == catalogo.RELATORIO:
        argumentos += nomes_do_relatorio.montar_argumentos(
            rodada, RAIZ / comando["script"])
    if identificador == catalogo.ANALISE_COMPLETA:
        passos = _listar_passos(argumentos, str(rodada.saida))
    else:
        passos = [_montar_passo(identificador, comando["titulo"], identificador)]
    arquivos, proprios = [], None
    if identificador == catalogo.KWIC:
        argumentos.append(SEM_TRECHOS)
        # a busca grava outros termos na mesma pasta, fora da fila
        proprios = listar_do_termo(validas["query"], validas.get("mode", "lemma"))
        arquivos = [f"kwic/{proprios[0]}"]
    return Plano(comando, validas, [base + argumentos], passos, arquivos, copias,
                 proprios)


def listar_do_termo(consulta: str, modo: str) -> list[str]:
    """Arquivos que o KWIC de um termo grava na pasta ``kwic/``.

    Args:
        consulta: termo buscado.
        modo: modo de casamento.

    Returns:
        O CSV, a figura e o manifesto.
    """
    return [kwic_file_name(consulta, modo), kwic_figure_name(consulta, modo),
            nome_manifesto(catalogo.KWIC, kwic_variant(consulta, modo))]


def escrever_terminal(plano: Plano, ambiente: Ambiente) -> str:
    """Escreve o comando equivalente, pronto para colar no terminal.

    Args:
        plano: plano da tarefa.
        ambiente: ambiente, com as pastas do IRaMuTeQ em uso.

    Returns:
        Uma linha só, com um ``cd`` para o clone.
    """
    variaveis = " ".join(f"{nome}={shlex.quote(valor)}" for nome, valor
                         in ambiente.listar_trocadas().items())
    partes = [f"cd {shlex.quote(str(RAIZ))}"]
    for python, script, *argumentos in plano.processos:
        linha = shlex.join([python, Path(script).name, *argumentos])
        partes.append(f"{variaveis} {linha}".strip())
    return " && ".join(partes)


def achar_impedimento(
    estudo: Estudo, rodada: Rodada, plano: Plano, ambiente: Ambiente,
    na_frente: Collection[str] = (), vivas: Collection[str] = (),
) -> str | None:
    """Diz por que a tarefa não pode rodar agora.

    Args:
        estudo: estudo aberto.
        rodada: rodada.
        plano: plano da tarefa.
        ambiente: ambiente em uso.
        na_frente: ids dos comandos da mesma rodada que rodam antes, e que por
            isso contam como prontos.
        vivas: ids das tarefas em curso.

    Returns:
        A frase para o usuário, ou None se pode rodar.
    """
    if rodada.do_terminal:
        return MSG_TERMINAL
    if plano.comando["id"] in catalogo.QUE_PREPARAM:
        return _impedir_preparacao(estudo, rodada, plano, ambiente)
    return _impedir_analise(rodada, plano, set(na_frente), vivas)


def _montar_passo(nome: str, titulo: str, analise: str | None) -> dict[str, Any]:
    """Um passo ainda não rodado."""
    return {"nome": nome, "titulo": titulo, "analise": analise,
            "situacao": PASSO_PENDENTE, "inicio": None, "mensagem": None}


def _listar_passos(argumentos: list[str], saida: str) -> list[dict[str, Any]]:
    """Passos da análise completa, tirados do próprio ``run_all``."""
    args = run_all.criar_parser().parse_args(argumentos)
    passos = [_montar_passo(run_all.CHECK_TITLE, TITULO_DA_CHECAGEM, None)]
    for nome, _, _ in run_all.passos_do_estudo(args, saida):
        analise = _achar_analise(nome)
        titulo = catalogo.obter_comando(analise)["titulo"]
        if nome.startswith(run_all.PREFIXO_KWIC):
            titulo = f"{titulo}: {nome.removeprefix(run_all.PREFIXO_KWIC)}"
        passos.append(_montar_passo(nome, titulo, analise))
    return passos


def _achar_analise(passo: str) -> str:
    """Id do catálogo de um passo da análise completa."""
    manifesto = run_all.manifesto_da_etapa(passo)
    if manifesto is None:
        return catalogo.RELATORIO
    etapa, variante = manifesto
    if etapa == SCRIPT_DOS_EXTRAS and variante:
        return VARIANTES_DOS_EXTRAS.get(variante, variante)
    return etapa


def _impedir_preparacao(
    estudo: Estudo, rodada: Rodada, plano: Plano, ambiente: Ambiente,
) -> str | None:
    """Impedimentos de quem prepara o corpus."""
    if not estudo.corpus.is_dir() or not listar_documentos(estudo.corpus):
        return MSG_SEM_DOCUMENTOS.format(pasta=estudo.corpus)
    if ilegiveis := listas_da_rodada.descrever_ilegiveis(rodada):
        return ilegiveis
    lingua = plano.opcoes.get("lang", LINGUA_DO_DICIONARIO)
    pasta = ambiente.achar_dicionario()
    arquivo = f"lexique_{lingua}.txt"
    if not (pasta / arquivo).is_file():
        return MSG_SEM_DICIONARIO.format(arquivo=arquivo, pasta=pasta)
    atuais = preparo.ler_opcoes(rodada.saida)
    completa = plano.comando["id"] == catalogo.ANALISE_COMPLETA
    if completa:
        aceitas = {o["nome"] for o in plano.comando["opcoes"]}
        fora = set(atuais) - aceitas
        if fora:
            return MSG_NAO_ACEITA.format(opcoes=_escrever_rotulos(fora))
    if ler_motivo_congelada(rodada) is None or conferir_danos(rodada.saida):
        return None
    return _impedir_outra_preparacao(rodada, plano, atuais)


def _impedir_outra_preparacao(
    rodada: Rodada, plano: Plano, atuais: dict[str, Any],
) -> str | None:
    """Em rodada com análise, só deixa repetir a mesma preparação."""
    pedidas = preparo.tirar_padroes(catalogo.PREPARACAO, {
        o["nome"]: plano.opcoes.get(o["nome"])
        for o in catalogo.obter_comando(catalogo.PREPARACAO)["opcoes"]})
    # o caminho da chave dos códigos não fica registrado na preparação
    pedidas.pop("chave", None)
    diferentes = {n for n in {*atuais, *pedidas}
                  if _simplificar(atuais.get(n)) != _simplificar(pedidas.get(n))}
    if diferentes:
        motivo = f"o pedido muda a preparação ({_escrever_rotulos(diferentes)})"
    elif listas_da_rodada.conferir_mudanca(rodada):
        motivo = "as listas mudaram"
    else:
        mudou, aviso = conferir_corpus(rodada)
        if not mudou:
            return aviso
        motivo = "o corpus mudou depois dela"
    return MSG_OUTRA_PREPARACAO.format(motivo=motivo)


def _impedir_analise(
    rodada: Rodada, plano: Plano, na_frente: set[str], vivas: Collection[str],
) -> str | None:
    """Impedimentos de quem lê a preparação."""
    comando = plano.comando
    if catalogo.ANALISE_COMPLETA in na_frente:
        na_frente |= {c["id"] for c in catalogo.listar_comandos()
                      if c["na_analise_completa"]}
    situacoes = calcular_situacoes(rodada, vivas)
    vai_preparar = catalogo.PREPARACAO in na_frente
    if not vai_preparar:
        if not rodada.preparada:
            return MSG_SEM_PREPARO
        if danos := conferir_danos(rodada.saida):
            return danos
        fora = conferir_lugar(rodada)
        if fora and _conferir_releitura(plano, catalogo.QUE_RELEEM_AS_LISTAS):
            return fora
        preparacao = situacoes[catalogo.PREPARACAO]
        if preparacao.situacao != PRONTA and (
                fora is None or preparacao.motivo != fora):
            return MSG_PREPARO_FALHOU
        # com a data no futuro, toda análise nova pareceria velha
        preparada_em = data_da_preparacao(rodada.saida)
        if preparada_em and preparada_em > datetime.now().astimezone() + (
                FOLGA_DO_RELOGIO):
            return MSG_RELOGIO
        if (comando["id"] not in SEM_CONFERIR_LISTAS
                and listas_da_rodada.conferir_mudanca(rodada)):
            return MSG_LISTAS_MUDARAM
        if _conferir_releitura(plano, catalogo.QUE_RELEEM_O_CORPUS):
            if not rodada.corpus.is_dir():
                return MSG_CORPUS_SUMIU.format(pasta=rodada.corpus)
            if conferir_corpus(rodada)[0]:
                return MSG_DOCUMENTO_MUDOU
    classes = situacoes[catalogo.CHD]
    if (_conferir_uso_das_classes(plano) and classes.incompleta
            and catalogo.CHD not in na_frente):
        return MSG_BASE_PELA_METADE.format(base=classes.titulo)
    for base in comando["depende_de"]:
        if base in na_frente or base == catalogo.PREPARACAO:
            continue
        situacao = situacoes[base]
        if situacao.situacao == DESATUALIZADA:
            return MSG_BASE_VELHA.format(base=situacao.titulo)
        if situacao.situacao != PRONTA or vai_preparar:
            return MSG_FALTA_BASE.format(base=situacao.titulo)
    if comando["id"] == catalogo.EXPLORADOR and not any(
            base in na_frente or situacoes[base].situacao == PRONTA
            for base in catalogo.BASES_DO_EXPLORADOR):
        return MSG_SEM_EXPLORADOR
    return None


def _conferir_uso_das_classes(plano: Plano) -> bool:
    """Diz se o plano lê as classes, sozinhas ou numa opção."""
    comando = plano.comando
    return (comando["id"] == catalogo.RELATORIO
            or catalogo.CHD in comando["depende_de"]
            or OPCAO_DA_CLASSE in plano.opcoes
            or plano.opcoes.get(OPCAO_DAS_CORES) == CORES_DAS_CLASSES)


def _conferir_releitura(plano: Plano, comandos: Collection[str]) -> bool:
    """Diz se o plano relê a entrada. A similitude só relê com a janela."""
    identificador = plano.comando["id"]
    if identificador == SIMILITUDE and OPCAO_DA_JANELA not in plano.opcoes:
        return False
    return identificador in comandos


def _escrever_rotulos(nomes: Collection[str]) -> str:
    """Rótulos das opções da preparação, separados por vírgula."""
    return ", ".join(o["rotulo"] for o in
                     catalogo.obter_comando(catalogo.PREPARACAO)["opcoes"]
                     if o["nome"] in nomes)


def _simplificar(valor: Any) -> Any:
    """Iguala listas digitadas com espaços diferentes depois da vírgula."""
    if isinstance(valor, str):
        return [parte.strip() for parte in valor.split(",") if parte.strip()]
    return valor
