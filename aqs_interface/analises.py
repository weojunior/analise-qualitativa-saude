"""Situação de cada análise de uma rodada, pelos manifestos e registros."""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from labiialex_pipeline import manifesto as manifestos

from . import catalogo, registros
from .arquivos import ler_json
from .preparo import PREPARADO, ler_data, ler_data_do_arquivo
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
MSG_BASE_VELHA = "{base} está desatualizada. Rode de novo as duas, nessa ordem."
MSG_FALHOU = "A última execução falhou."
MSG_ETAPAS = "Etapas com falha: {etapas}."


@dataclass
class Situacao:
    """Situação de uma análise.

    Attributes:
        analise: id do comando.
        titulo: nome mostrado.
        situacao: ``nao_rodada``, ``pronta``, ``desatualizada`` ou ``falhou``.
        motivo: frase que explica as duas últimas.
        rodada_em: data do último resultado.
        ultima_falha: ``em``, ``mensagem`` e ``tarefa`` quando a última
            tentativa não terminou bem.
        manifestos: manifestos lidos, do mais novo ao mais antigo.
    """

    analise: str
    titulo: str
    situacao: str = NAO_RODADA
    motivo: str | None = None
    rodada_em: str | None = None
    ultima_falha: dict[str, Any] | None = None
    manifestos: list[dict[str, Any]] = field(default_factory=list)

    def para_json(self) -> dict[str, Any]:
        """Monta a parte pública da situação."""
        return {
            "analise": self.analise, "titulo": self.titulo,
            "situacao": self.situacao, "motivo": self.motivo,
            "rodada_em": self.rodada_em, "ultima_falha": self.ultima_falha,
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
    feitas = [] if rodada.do_terminal else [
        r for r in registros.listar(rodada.registros, vivas)
        if r["situacao"] not in registros.VIVAS]
    situacoes: dict[str, Situacao] = {}
    for comando in catalogo.listar_comandos():
        if not comando["interno"]:
            situacoes[comando["id"]] = _ler_resultado(rodada.saida, comando)
    preparo_em = ler_data(rodada.saida)
    for comando in catalogo.listar_comandos():
        if comando["interno"]:
            continue
        atual = situacoes[comando["id"]]
        if atual.situacao == PRONTA:
            _conferir_datas(atual, comando, preparo_em, situacoes)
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
            if isinstance(dados, dict) and dados.get("data"):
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
        True só quando as duas existem e a primeira vem antes.
    """
    if not data or not referencia:
        return False
    return _ler_iso(data) < _ler_iso(referencia)


def conferir_corpus_mudou(rodada: Rodada) -> bool:
    """Diz se o corpus mudou desde a preparação.

    Args:
        rodada: rodada.

    Returns:
        True se algum documento ou o ``metadata.csv`` mudou, entrou ou saiu.
    """
    info = ler_json(rodada.saida / PREPARADO)
    if not isinstance(info, dict) or not Path(info.get("corpus_dir", "")).is_dir():
        return False
    return bool(manifestos.avisos_corpus(info))


def _ler_iso(data: str) -> datetime:
    """Converte a data e completa o fuso local quando ele falta."""
    return datetime.fromisoformat(data).astimezone()


def _ler_resultado(saida: Path, comando: catalogo.Comando) -> Situacao:
    """Diz se a análise tem resultado e de quando ele é."""
    situacao = Situacao(comando["id"], comando["titulo"])
    situacao.manifestos = ler_manifestos(saida, comando)
    if situacao.manifestos:
        situacao.rodada_em = situacao.manifestos[0]["data"]
    elif comando["id"] == catalogo.PREPARACAO:
        situacao.rodada_em = ler_data(saida)
    elif comando["id"] != catalogo.ANALISE_COMPLETA:
        # sem manifesto (relatório e rodada de versão antiga), vale o arquivo
        datas = [ler_data_do_arquivo(p) for s in comando["saidas"] if s["principal"]
                 for p in saida.glob(s["arquivo"])]
        situacao.rodada_em = max(datas, default=None)
    if situacao.rodada_em:
        situacao.situacao = PRONTA
    return situacao


def _conferir_datas(
    atual: Situacao, comando: catalogo.Comando, preparo_em: str | None,
    situacoes: dict[str, Situacao],
) -> None:
    """Marca como desatualizada a análise anterior ao que ela usa."""
    if comando["id"] == catalogo.PREPARACAO:
        return
    if conferir_anterior(atual.rodada_em, preparo_em):
        atual.situacao, atual.motivo = DESATUALIZADA, MSG_PREPARO_NOVO
        return
    for base in _listar_bases(comando):
        outra = situacoes[base]
        if conferir_anterior(atual.rodada_em, outra.rodada_em):
            atual.situacao = DESATUALIZADA
            atual.motivo = MSG_BASE_NOVA.format(base=outra.titulo)
            return
        if base in comando["depende_de"] and outra.situacao == DESATUALIZADA:
            atual.situacao = DESATUALIZADA
            atual.motivo = MSG_BASE_VELHA.format(base=outra.titulo)
            return


def _listar_bases(comando: catalogo.Comando) -> list[str]:
    """Análises cujo resultado novo deixa este velho."""
    if comando["id"] == catalogo.RELATORIO:
        return [c["id"] for c in catalogo.listar_comandos()
                if c["na_analise_completa"] and c["congela"]]
    if comando["id"] == catalogo.EXPLORADOR:
        return list(catalogo.BASES_DO_EXPLORADOR)
    return [d for d in comando["depende_de"] if d != catalogo.PREPARACAO]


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
                "mensagem": mensagem or registro.get("mensagem") or MSG_FALHOU}
    return None


def _aplicar_falha(atual: Situacao, comando: catalogo.Comando) -> None:
    """Passa a situação a ``falhou`` quando a falha é mais nova que o resultado."""
    falhas = [e.get("etapa") for m in atual.manifestos[:1]
              for e in m.get("etapas", []) if not e.get(PASSO_OK)]
    if falhas:
        atual.situacao = FALHOU
        atual.motivo = MSG_ETAPAS.format(etapas=", ".join(map(str, falhas)))
    falha = atual.ultima_falha
    if falha is None:
        return
    if comando["varias"] and atual.rodada_em:
        return
    if not conferir_anterior(falha["em"], atual.rodada_em):
        atual.situacao, atual.motivo = FALHOU, falha["mensagem"]
