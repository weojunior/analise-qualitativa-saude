"""Confere se o que a preparação leu ainda está onde ela diz.

O ``prepared.json`` guarda o caminho inteiro do corpus e das listas, e várias
análises leem os dois de novo. Num estudo copiado ou renomeado, esses caminhos
levam à pasta de origem ou a lugar nenhum.
"""

from __future__ import annotations

from pathlib import Path

from labiialex_pipeline.manifesto import sha256_arquivo

from . import listas
from .arquivos import ler_json
from .erros import ArquivoDanificado, Conflito, EstudoMudou, NaoEncontrado
from .preparo import (
    MANIFESTO_DO_PREPARO,
    PREPARADO,
    REFAZER,
    ler_caminho,
    ler_formas,
    ler_iso,
    ler_preparado,
)
from .rodadas import CHAVE_DA_LISTA, Rodada, achar_citada

MSG_MUDOU_DE_LUGAR = "A pasta do estudo mudou de lugar. Prepare de novo."
MSG_DOCUMENTO_MUDOU = "Um documento mudou depois da preparação. Prepare de novo."
MSG_COPIA_PERDIDA = (
    "A cópia de {arquivo} que a preparação usou sumiu ou foi mexida. Prepare de novo."
)


def conferir_danos(saida: Path) -> str | None:
    """Diz qual arquivo da preparação está danificado.

    Args:
        saida: pasta de saída.

    Returns:
        A frase para o usuário, ou None se os arquivos presentes são legíveis.
    """
    if (saida / PREPARADO).is_file() and ler_preparado(saida) is None:
        return str(ArquivoDanificado(PREPARADO, REFAZER))
    manifesto = saida / MANIFESTO_DO_PREPARO
    if manifesto.is_file() and not ler_iso(ler_caminho(ler_json(manifesto), "data")):
        return str(ArquivoDanificado(MANIFESTO_DO_PREPARO, REFAZER))
    try:
        ler_formas(saida)
    except NaoEncontrado:
        return None
    except ArquivoDanificado as erro:
        return str(erro)
    return None


def conferir_lugar(rodada: Rodada) -> str | None:
    """Diz por que a preparação não serve a quem relê o corpus ou as listas.

    Args:
        rodada: rodada.

    Returns:
        A frase para o usuário, ou None se está tudo no lugar. Rodada do
        terminal não é conferida, porque pode ler o corpus de onde quiser.
    """
    if rodada.do_terminal or not rodada.preparada:
        return None
    lido = ler_caminho(ler_preparado(rodada.saida), "corpus_dir")
    if lido and not _conferir_mesmo(Path(lido), rodada.corpus):
        return MSG_MUDOU_DE_LUGAR
    citadas = [(lista, citada) for lista in listas.ARQUIVOS
               if (citada := achar_citada(rodada, lista)) is not None]
    if not all(_conferir_dentro(citada, rodada.pasta) for _, citada in citadas):
        return MSG_MUDOU_DE_LUGAR
    manifesto = ler_json(rodada.saida / MANIFESTO_DO_PREPARO)
    for lista, citada in citadas:
        usado = ler_caminho(
            manifesto, f"configuracao.{CHAVE_DA_LISTA[lista]}.sha256")
        if not citada.is_file() or (usado and sha256_arquivo(citada) != usado):
            return MSG_COPIA_PERDIDA.format(arquivo=citada.name)
    return None


def montar_conflito(frase: str) -> Conflito:
    """Monta o erro de um pedido impedido, com o código da causa conhecida.

    Args:
        frase: por que o pedido não pode ser atendido.

    Returns:
        ``EstudoMudou`` quando a pasta mudou de lugar, senão ``Conflito``.
    """
    return EstudoMudou(frase) if frase == MSG_MUDOU_DE_LUGAR else Conflito(frase)


def _conferir_mesmo(um: Path, outro: Path) -> bool:
    """Se os dois caminhos são a mesma pasta, escritos de qualquer jeito."""
    try:
        return um.samefile(outro)
    except OSError:
        return um == outro


def _conferir_dentro(caminho: Path, pasta: Path) -> bool:
    """Se o caminho fica dentro da pasta, mesmo que o arquivo não exista."""
    return any(_conferir_mesmo(acima, pasta) for acima in caminho.parents)
