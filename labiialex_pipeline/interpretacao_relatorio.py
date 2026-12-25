"""Interpretação breve no ``report.html`` e no caderno, e nome dado às classes.

O texto vem de ``labiialex_pipeline/interpretacao``. Aqui ele vira HTML ou texto
de console, só para a etapa que é da preparação atual, porque aquele pacote lê a
pasta e não confere datas.
"""

from __future__ import annotations

import html
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from .errors import ConfigError, PipelineError
from .interpretacao import AVISO_DA_INTERPRETACAO, Interpretacao, interpretar
from .manifesto import ETAPA_PREPARACAO, sha256_arquivo
from .situacao_etapas import ATUAL, SituacaoEtapa, procurar, situar_etapas

#: Estilo do bloco e da legenda, junto do CSS do relatório.
CSS_DA_INTERPRETACAO = """
.interpretacao{border-left:3px solid #2c7fb8;background:#f7fafc;
padding:6px 14px;margin:10px 0}
.interpretacao p{margin:6px 0}
.interpretacao ul{margin:4px 0;padding-left:20px}
.interpretacao .warn{font-size:14px;padding:5px 10px}
.legenda{color:#333;font-size:14px;margin:0 0 16px}
"""
TITULO_DO_BLOCO = "Interpretação"
#: Começo da cautela no caderno, que não tem o amarelo do relatório.
MARCA_DA_CAUTELA = "Cuidado:"

#: Partição a que os nomes pertencem, com as letras do hash que a identificam.
CLASSES_DA_CHD = "chd/chd_classes.csv"
LETRAS_DA_DIVISAO = 12
AVISO_OUTRA_DIVISAO = (
    "os nomes das classes são de outra divisão do corpus, e o relatório saiu sem "
    "eles. Dê os nomes de novo para a divisão atual.")
ERRO_NOMES_ILEGIVEIS = (
    "o arquivo do --nomes-classes não existe ou não é um JSON legível: {caminho}")
ERRO_NOMES_FORA_DO_FORMATO = (
    "o arquivo do --nomes-classes precisa ter 'divisao', em texto, e 'nomes', com "
    "o número da classe e o nome dela em texto: {caminho}")


def identificar_divisao(out_dir: Path) -> str | None:
    """Identifica a divisão em classes pelo conteúdo do ``chd_classes.csv``.

    Args:
        out_dir: pasta de saída do estudo.

    Returns:
        As ``LETRAS_DA_DIVISAO`` primeiras letras do SHA-256, ou None sem a CHD.
    """
    try:
        return sha256_arquivo(Path(out_dir) / CLASSES_DA_CHD)[:LETRAS_DA_DIVISAO]
    except (PipelineError, OSError):
        return None


def ler_nomes_das_classes(
    caminho: Path, out_dir: Path,
) -> tuple[dict[str, str], str | None]:
    """Lê os nomes que a pessoa deu às classes, para a divisão que está na pasta.

    Args:
        caminho: JSON com ``divisao`` e ``nomes``.
        out_dir: pasta de saída do estudo.

    Returns:
        O nome por número de classe e None, ou vazio e o aviso quando os nomes
        são de outra divisão.

    Raises:
        ConfigError: se o arquivo não existe, não é JSON ou tem outro formato.
    """
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise ConfigError(ERRO_NOMES_ILEGIVEIS.format(caminho=caminho)) from erro
    if not isinstance(dados, dict) or "divisao" not in dados:
        raise ConfigError(ERRO_NOMES_FORA_DO_FORMATO.format(caminho=caminho))
    divisao, nomes = dados["divisao"], dados.get("nomes")
    if (not isinstance(divisao, str | None) or not isinstance(nomes, dict)
            or not all(isinstance(nome, str) for nome in nomes.values())):
        raise ConfigError(ERRO_NOMES_FORA_DO_FORMATO.format(caminho=caminho))
    # "divisao" nula é a de quem gravou o arquivo sem CHD, e não casa com nenhuma
    if divisao is None or divisao != identificar_divisao(out_dir):
        return {}, AVISO_OUTRA_DIVISAO
    limpos = {classe.strip(): " ".join(nome.split()) for classe, nome in nomes.items()}
    return {classe: nome for classe, nome in limpos.items() if nome}, None


def _paragrafos(frases: Sequence[str]) -> str:
    """Um parágrafo para uma frase e uma lista para várias."""
    textos = [html.escape(frase, quote=False) for frase in frases]
    if len(textos) == 1:
        return f"<p>{textos[0]}</p>"
    return "<ul>" + "".join(f"<li>{texto}</li>" for texto in textos) + "</ul>"


class InterpretacaoDoRelatorio:
    """Blocos e legendas da interpretação de uma pasta de saída.

    Attributes:
        usou: True depois do primeiro bloco ou da primeira legenda.
    """

    def __init__(
        self, out_dir: Path, situacoes: Sequence[SituacaoEtapa],
        nomes: Mapping[str, str] | None = None,
    ) -> None:
        """Guarda a pasta e o que é atual nela.

        Args:
            out_dir: pasta de saída do estudo.
            situacoes: lista de ``situacao_etapas.situar_etapas``.
            nomes: nome dado a cada classe da divisão que está na pasta.
        """
        self._out_dir = out_dir
        self._situacoes = situacoes
        self._nomes = dict(nomes or {})
        self._figuras: dict[str, tuple[str, ...]] = {}
        self.usou = False

    def bloco(self, etapa: str, variante: str | None = None) -> str:
        """Bloco "Interpretação" de uma etapa, para logo abaixo do título.

        Guarda também as frases das figuras dela, que o ``legenda`` devolve.

        Args:
            etapa: nome da etapa.
            variante: variante do KWIC ou dos extras.

        Returns:
            O HTML, ou texto vazio quando a etapa não é atual ou não há o que
            dizer.
        """
        if not self._e_atual(etapa, variante):
            return ""
        lida = interpretar(self._out_dir, etapa, variante, self._nomes)
        self._figuras.update(lida.figuras)
        if not lida.frases and not lida.cautela:
            return ""
        self.usou = True
        return self._escrever(lida)

    def legenda(self, figura: Path) -> str:
        """Frase embaixo de uma figura, ou texto vazio.

        Args:
            figura: caminho da figura, dentro da pasta de saída.
        """
        try:
            relativo = figura.relative_to(self._out_dir).as_posix()
        except ValueError:
            return ""
        frases = self._figuras.get(relativo, ())
        if not frases or not figura.exists():
            return ""
        self.usou = True
        return f"<p class='legenda'>{html.escape(' '.join(frases), quote=False)}</p>"

    def aviso(self) -> str:
        """Aviso único, para o começo do relatório que tem interpretação."""
        if not self.usou:
            return ""
        texto = html.escape(AVISO_DA_INTERPRETACAO, quote=False)
        return f"<p class='muted'>{texto}</p>"

    def _e_atual(self, etapa: str, variante: str | None) -> bool:
        if etapa == ETAPA_PREPARACAO:
            return True
        situacao = procurar(self._situacoes, etapa, variante)
        return situacao is not None and situacao.situacao == ATUAL

    @staticmethod
    def _escrever(lida: Interpretacao) -> str:
        cautela = "" if not lida.cautela else (
            f"<p class='warn'>{html.escape(lida.cautela, quote=False)}</p>")
        frases = _paragrafos(lida.frases) if lida.frases else ""
        return (f"<div class='interpretacao'><p><strong>{TITULO_DO_BLOCO}</strong></p>"
                f"{frases}{cautela}</div>")


def escrever_no_caderno(
    out_dir: Path, etapa: str, vistas: set[tuple[str, str | None, str | None]],
) -> str:
    """Interpretação de uma etapa em texto simples, para a célula do caderno.

    Args:
        out_dir: pasta de saída do estudo.
        etapa: nome da etapa. No KWIC e nos extras entram todas as variantes.
        vistas: etapa, variante e data do que já saiu, que não se repete. A
            função acrescenta o que escreveu.

    Returns:
        O texto, ou vazio quando a etapa não é atual ou não há o que dizer.
    """
    out_dir = Path(out_dir)
    if etapa == ETAPA_PREPARACAO:
        return "\n".join(_linhas_do_caderno(out_dir, etapa, None))
    linhas: list[str] = []
    for situacao in situar_etapas(out_dir):
        chave = (situacao.etapa, situacao.variante, situacao.data)
        if situacao.etapa != etapa or situacao.situacao != ATUAL or chave in vistas:
            continue
        vistas.add(chave)
        linhas += _linhas_do_caderno(out_dir, etapa, situacao.variante)
    return "\n".join(linhas)


def _linhas_do_caderno(
    out_dir: Path, etapa: str, variante: str | None,
) -> list[str]:
    """Título, frases, frase de cada figura e cautela, uma por linha."""
    lida = interpretar(out_dir, etapa, variante)
    linhas = [f"- {frase}" for frase in lida.frases]
    linhas += [f"- Figura {figura}: {' '.join(textos)}"
               for figura, textos in lida.figuras.items()
               if (out_dir / figura).exists()]
    if lida.cautela:
        linhas.append(f"- {MARCA_DA_CAUTELA} {lida.cautela}")
    if not linhas:
        return []
    return [f"{TITULO_DO_BLOCO} ({variante})" if variante else TITULO_DO_BLOCO, *linhas]
