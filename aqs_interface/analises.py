"""Situação de cada análise de uma rodada.

Quem diz se uma etapa é da preparação atual é ``situacao_etapas``, a mesma
função que o relatório usa. Aqui entra só o que a interface sabe a mais: tarefa
em curso, tarefa que falhou, relatório e análise completa.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from labiialex_pipeline import manifesto as manifestos
from labiialex_pipeline import situacao_etapas as etapas
from labiialex_pipeline.errors import PipelineError

from . import catalogo, nuvem, registros
from .arquivos import ler_json
from .avisos import traduzir
from .conferencia import conferir_danos, conferir_lugar
from .preparo import ler_data, ler_data_do_arquivo, ler_iso, ler_preparado
from .rodadas import Rodada

NAO_RODADA = "nao_rodada"
PRONTA = "pronta"
DESATUALIZADA = "desatualizada"
FALHOU = "falhou"

PREFIXO_DO_MANIFESTO = "manifesto_"
PASSO_OK = "ok"
PASSOS_FEITOS = (registros.PASSO_CONCLUIDO, registros.PASSO_FALHOU,
                 registros.PASSO_CANCELADO)
MSG_PREPARO_NOVO = "A preparação foi refeita depois desta análise. Rode de novo."
MSG_BASE_NOVA = "{base} mudou depois desta análise. Rode de novo."
MSG_BASE_VELHA = (
    "{base} não é da preparação atual. Rode de novo as duas, nessa ordem."
)
MSG_SEM_MANIFESTO = (
    "Há arquivos desta análise na pasta, mas falta o registro de que ela terminou. "
    "Rode de novo."
)
MSG_ILEGIVEL = "O registro desta análise não tem data legível. Rode de novo."
MSG_SEM_CONFERENCIA = (
    "Esta rodada não traz a data da preparação. Não dá para conferir se o resultado "
    "é da preparação atual."
)
MSG_EM_CURSO = "Esta análise está em curso ou na fila."
MSG_ALGUMAS_FORA = "{n} de {total} resultados guardados não são da preparação atual."
FRASE_DO_MOTIVO = {
    etapas.MOTIVO_ANTES_DA_PREPARACAO: MSG_PREPARO_NOVO,
    etapas.MOTIVO_ANTES_DA_DEPENDENCIA: MSG_BASE_NOVA,
    etapas.MOTIVO_DEPENDENCIA_FORA: MSG_BASE_VELHA,
    etapas.MOTIVO_SEM_MANIFESTO: MSG_SEM_MANIFESTO,
    etapas.MOTIVO_MANIFESTO_ILEGIVEL: MSG_ILEGIVEL,
    etapas.MOTIVO_SEM_MANIFESTO_DA_PREPARACAO: MSG_SEM_CONFERENCIA,
}
#: Situação da etapa no pipeline e a do contrato da interface.
SITUACAO_NA_TELA = {
    etapas.ATUAL: PRONTA, etapas.SEM_CONFERENCIA: PRONTA,
    etapas.DESATUALIZADA: DESATUALIZADA, etapas.INCOMPLETA: DESATUALIZADA,
}
MSG_FALHOU = "A última execução falhou."
MSG_NAO_TERMINOU = "Esta análise não terminou."
MSG_ETAPAS = "Etapas com falha: {etapas}."


@dataclass(frozen=True)
class Variante:
    """Situação de um resultado guardado, com a frase pronta para a tela.

    Attributes:
        nome: variante do pipeline, ou None na etapa de resultado único.
        situacao: ``pronta`` ou ``desatualizada``.
        motivo: frase, ou None quando é da preparação atual.
        rodada_em: data do resultado, ou None.
        atual: se dá para afirmar que é da preparação atual.
        incompleta: se há arquivos, mas a análise não terminou.
    """

    nome: str | None
    situacao: str
    motivo: str | None
    rodada_em: str | None
    atual: bool = False
    incompleta: bool = False


@dataclass
class Situacao:
    """Situação de uma análise.

    Attributes:
        analise: id do comando.
        titulo: nome mostrado.
        situacao: ``nao_rodada``, ``pronta``, ``desatualizada`` ou ``falhou``.
        motivo: frase que explica as duas últimas, ou um aviso na ``pronta``.
        rodada_em: data do último resultado.
        ultima_falha: quando a última tentativa não terminou bem, ``em``,
            ``mensagem``, ``tarefa``, ``cancelada`` e ``devolvida`` (se a pasta
            continua com o resultado de antes dela).
        manifestos: manifestos lidos, do mais novo ao mais antigo.
        variantes: situação de cada etapa ou variante com arquivo na pasta.
        incompleta: se os arquivos da pasta são de uma tentativa que não
            terminou. Eles não valem como resultado.
        em_curso: se uma tarefa pode estar gravando os arquivos dela agora.
    """

    analise: str
    titulo: str
    situacao: str = NAO_RODADA
    motivo: str | None = None
    rodada_em: str | None = None
    ultima_falha: dict[str, Any] | None = None
    manifestos: list[dict[str, Any]] = field(default_factory=list)
    variantes: list[Variante] = field(default_factory=list)
    incompleta: bool = False
    em_curso: bool = False

    def para_json(self) -> dict[str, Any]:
        """Monta a parte pública da situação."""
        return {
            "analise": self.analise, "titulo": self.titulo,
            "situacao": self.situacao, "motivo": self.motivo,
            "rodada_em": self.rodada_em, "ultima_falha": self.ultima_falha,
            "incompleta": self.incompleta and not self.em_curso,
        }


def calcular_situacoes(
    rodada: Rodada, vivas: Collection[str] = (),
) -> dict[str, Situacao]:
    """Calcula a situação de todas as análises da rodada.

    Args:
        rodada: rodada.
        vivas: ids das tarefas em curso, que não contam como falha.

    Returns:
        A situação de cada comando do catálogo, menos os internos, na ordem do
        catálogo.
    """
    historico = ([] if rodada.do_terminal
                 else registros.listar(rodada.registros, vivas))
    feitas = [r for r in historico if r["situacao"] not in registros.VIVAS]
    em_curso = {analise for r in historico if r["situacao"] in registros.VIVAS
                for analise in (r["comando"],
                                *(p.get("analise") for p in r.get("passos", [])))}
    situadas = etapas.situar_etapas(rodada.saida)
    situacoes: dict[str, Situacao] = {}
    comandos = [c for c in catalogo.listar_comandos() if not c["interno"]]
    for comando in comandos:
        situacoes[comando["id"]] = _ler_resultado(rodada.saida, comando, situadas)
    preparacao = situacoes[catalogo.PREPARACAO]
    for comando in comandos:
        situacoes[comando["id"]].em_curso = comando["id"] in em_curso
    # arquivo pela metade durante a preparação é o normal
    danos = None if preparacao.em_curso else conferir_danos(rodada.saida)
    motivo = danos or conferir_lugar(rodada)
    if preparacao.situacao != NAO_RODADA and motivo:
        preparacao.situacao, preparacao.motivo = DESATUALIZADA, motivo
    for comando in comandos:
        atual = situacoes[comando["id"]]
        if comando["id"] in (catalogo.RELATORIO, catalogo.ANALISE_COMPLETA):
            _conferir_datas(atual, ler_data(rodada.saida), situacoes)
        if comando["id"] in em_curso and not atual.manifestos and atual.variantes:
            # o manifesto sai no fim, então os arquivos ainda não são resultado
            atual.situacao, atual.motivo = NAO_RODADA, MSG_EM_CURSO
        atual.ultima_falha = _achar_falha(comando["id"], feitas)
        _aplicar_falha(atual, comando)
    return situacoes


def ler_manifestos(saida: Path, comando: catalogo.Comando) -> list[dict[str, Any]]:
    """Lê os manifestos de um comando.

    Args:
        saida: pasta de saída.
        comando: comando do catálogo.

    Returns:
        O conteúdo de cada um, com ``variante`` tirada do nome do arquivo, do
        mais novo ao mais antigo.
    """
    lidos = []
    for padrao in comando["manifestos"]:
        for caminho in saida.glob(padrao):
            dados = ler_json(caminho)
            if isinstance(dados, dict) and ler_iso(dados.get("data")):
                variante = (caminho.stem.removeprefix(PREFIXO_DO_MANIFESTO)
                            .removeprefix("extras_").removeprefix("kwic_"))
                lidos.append({**dados, "variante": variante})
    return sorted(lidos, key=lambda m: (m["data"], m["variante"]), reverse=True)


def conferir_anterior(data: str | None, referencia: str | None) -> bool:
    """Diz se uma data é anterior à outra.

    Args:
        data: data em ISO, ou None.
        referencia: data em ISO, ou None.

    Returns:
        True só quando as duas são legíveis e a primeira vem antes.
    """
    antes, depois = ler_iso(data), ler_iso(referencia)
    return antes is not None and depois is not None and antes < depois


def conferir_corpus(rodada: Rodada) -> tuple[bool, str | None]:
    """Diz se o corpus mudou desde a preparação, ou por que não dá para saber.

    Arquivo que está só na nuvem não é aberto, porque a leitura pode demorar
    minutos e a tela espera por ela.

    Args:
        rodada: rodada.

    Returns:
        Se algum documento ou o ``metadata.csv`` mudou, entrou ou saiu, e a frase
        que explica quando não foi possível conferir.
    """
    info = ler_preparado(rodada.saida)
    if info is None or not info.get("corpus_dir"):
        return False, None
    if not rodada.do_terminal:
        # o caminho gravado é o antigo se a pasta do estudo mudou de lugar
        info = {**info, "corpus_dir": str(rodada.corpus)}
    pasta = Path(info["corpus_dir"])
    if not pasta.is_dir():
        return False, None
    if aviso := nuvem.descrever(pasta):
        return False, aviso
    try:
        return bool(manifestos.avisos_corpus(info)), None
    except (PipelineError, OSError):
        return False, nuvem.MSG_LEITURA


def _ler_resultado(
    saida: Path, comando: catalogo.Comando, situadas: list[etapas.SituacaoEtapa],
) -> Situacao:
    """Diz se a análise tem resultado, de quando ele é e se é atual."""
    situacao = Situacao(comando["id"], comando["titulo"])
    situacao.manifestos = ler_manifestos(saida, comando)
    situacao.variantes = [_traduzir(e) for e in situadas
                          if _conferir_dono(comando, e)]
    if situacao.manifestos:
        situacao.rodada_em = situacao.manifestos[0]["data"]
    elif comando["id"] == catalogo.PREPARACAO:
        situacao.rodada_em = ler_data(saida)
    elif comando["id"] != catalogo.ANALISE_COMPLETA:
        # sem manifesto (relatório e rodada de versão antiga), vale o arquivo
        datas = [ler_data_do_arquivo(p) for s in comando["saidas"] if s["principal"]
                 for p in saida.glob(s["arquivo"])]
        situacao.rodada_em = max(datas, default=None)
    if situacao.variantes:
        situacao.situacao, situacao.motivo = _juntar(situacao.variantes)
        situacao.incompleta = all(v.incompleta for v in situacao.variantes)
    elif situacao.rodada_em:
        situacao.situacao = PRONTA
    return situacao


def _conferir_dono(comando: catalogo.Comando, etapa: etapas.SituacaoEtapa) -> bool:
    """Diz se a etapa da pasta é do comando, pelo nome do manifesto dela."""
    nome = f"{manifestos.PASTA_DA_ETAPA[etapa.etapa]}/manifesto_{etapa.etapa}"
    if etapa.variante is not None:
        nome += f"_{etapa.variante}"
    # o YAKE sem manifesto vem sem o n, e o padrão dele pede o que segue o "_"
    return any(fnmatchcase(f"{nome}{fim}.json", padrao)
               for padrao in comando["manifestos"] for fim in ("", "_"))


def _traduzir(etapa: etapas.SituacaoEtapa) -> Variante:
    """Passa a situação do pipeline para a do contrato, com a frase."""
    base = (catalogo.obter_comando(etapa.depende_de)["titulo"]
            if etapa.depende_de else "")
    motivo = (FRASE_DO_MOTIVO[etapa.motivo].format(base=base)
              if etapa.motivo else None)
    return Variante(etapa.variante, SITUACAO_NA_TELA[etapa.situacao], motivo,
                    etapa.data, etapa.situacao == etapas.ATUAL,
                    etapa.situacao == etapas.INCOMPLETA)


def _juntar(variantes: list[Variante]) -> tuple[str, str | None]:
    """Situação da análise com um ou vários resultados guardados.

    Basta um resultado atual para a análise estar pronta. Os outros viram aviso.
    """
    prontas = [v for v in variantes if v.situacao == PRONTA]
    if not prontas:
        return DESATUALIZADA, variantes[0].motivo
    if len(prontas) < len(variantes):
        return PRONTA, MSG_ALGUMAS_FORA.format(
            n=len(variantes) - len(prontas), total=len(variantes))
    return PRONTA, prontas[0].motivo


def _conferir_datas(
    atual: Situacao, preparo_em: str | None, situacoes: dict[str, Situacao],
) -> None:
    """Confere o relatório e a análise completa, que não são etapas da pasta."""
    if atual.situacao != PRONTA:
        return
    if conferir_anterior(atual.rodada_em, preparo_em):
        atual.situacao, atual.motivo = DESATUALIZADA, MSG_PREPARO_NOVO
        return
    if atual.analise != catalogo.RELATORIO:
        return
    for comando in catalogo.listar_comandos():
        if comando["na_analise_completa"] and comando["congela"]:
            outra = situacoes[comando["id"]]
            if conferir_anterior(atual.rodada_em, outra.rodada_em):
                atual.situacao = DESATUALIZADA
                atual.motivo = MSG_BASE_NOVA.format(base=outra.titulo)
                return


def _achar_falha(
    analise: str, feitas: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Falha da última tentativa da análise, sozinha ou na completa."""
    for registro in feitas:
        if registro["comando"] == analise:
            ruim, mensagem = registro["situacao"] != registros.CONCLUIDA, None
        else:
            passos = [p for p in registro.get("passos", [])
                      if p.get("analise") == analise
                      and p["situacao"] in PASSOS_FEITOS]
            if not passos:
                continue
            parados = [p for p in passos
                       if p["situacao"] != registros.PASSO_CONCLUIDO]
            ruim = bool(parados)
            mensagem = parados[0].get("mensagem") if ruim else None
        if not ruim:
            return None
        return {"em": registro.get("fim"), "tarefa": registro["id"],
                "cancelada": registro["situacao"] == registros.CANCELADA,
                "devolvida": registro.get("devolvida") is True,
                "mensagem": traduzir(
                    str(mensagem or registro.get("mensagem") or MSG_FALHOU))}
    return None


def _aplicar_falha(atual: Situacao, comando: catalogo.Comando) -> None:
    """Passa a situação a ``falhou`` quando a falha é mais nova que o resultado."""
    falhas = [e.get("etapa") for m in atual.manifestos[:1]
              for e in m.get("etapas", []) if not e.get(PASSO_OK)]
    if falhas:
        atual.situacao = FALHOU
        atual.motivo = MSG_ETAPAS.format(etapas=", ".join(map(str, falhas)))
    falha = atual.ultima_falha
    if falha is None or falha["devolvida"]:
        return
    if comando["varias"] and atual.manifestos:
        return
    if atual.incompleta or not conferir_anterior(falha["em"], atual.rodada_em):
        atual.situacao, atual.motivo = FALHOU, falha["mensagem"]
        # o passo parado no meio da análise completa deixa a pasta misturada
        atual.incompleta = bool(atual.variantes)
        if atual.incompleta:
            atual.motivo = f"{MSG_NAO_TERMINOU} {falha['mensagem']}"
