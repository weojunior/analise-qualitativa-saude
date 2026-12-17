"""Pseudônimos dos arquivos do corpus: código no lugar do nome de arquivo (RN-45).

Com ``--pseudonimizar``, cada documento que o importador lê recebe um código
(``E01``, ``E02``...) pela ordem natural do nome, e os demais arquivos do topo
da pasta (``metadata*`` e sufixo não lido) recebem ``O01``, ``O02``... Membro de
.zip vira ``<código do zip>_<NN>`` e linha de planilha vira
``<código>_lin<NNNN>``. A tabela é função pura dos nomes: a preparação e as
etapas que releem o corpus chegam aos mesmos códigos sem ler a chave.

A opção troca só os nomes. O texto do corpus não muda.

O módulo usa só a biblioteca padrão. O ``readers.py`` importa o pandas só
dentro das funções de planilha, então importar as constantes dele não carrega
o pandas.
"""

from __future__ import annotations

import csv
import io
import os
import re
from collections.abc import Iterable
from pathlib import Path

from .errors import PseudonimizacaoError
from .readers import (
    ARCHIVE_SUFFIXES,
    SINGLE_DOC_SUFFIXES,
    SPREADSHEET_SUFFIXES,
    is_metadata_file,
    is_system_file,
)

#: Chave do ``prepared.json`` (e do manifesto) que diz que a rodada usou códigos.
CHAVE_PSEUDONIMIZAR = "pseudonimizar"
#: Prefixo do código de documento lido e do código dos demais arquivos do topo.
PREFIXO_DOCUMENTO = "E"
PREFIXO_OUTRO = "O"
#: Dígitos mínimos do número do código (``E01``, não ``E1``).
LARGURA_MINIMA = 2
#: Separador entre o código do .zip e o número do membro.
SEPARADOR_DO_MEMBRO = "_"
#: Código da linha de planilha, como o id automático do ``read_spreadsheet``.
MODELO_DA_LINHA = "{codigo}_lin{linha:04d}"
#: Sufixos dos arquivos do topo que o importador lê.
SUFIXOS_LIDOS: tuple[str, ...] = (
    SINGLE_DOC_SUFFIXES + SPREADSHEET_SUFFIXES + ARCHIVE_SUFFIXES
)
#: Partes numéricas do nome, comparadas como inteiro na ordem natural.
_NUMEROS = re.compile(r"(\d+)")

#: Primeira linha do arquivo da chave.
LINHA_DE_AVISO_DA_CHAVE = (
    "# >>> AVISO: dado sensível. Tabela de reidentificação dos arquivos do "
    "corpus. Guardar fora do Git e longe da pasta de saída."
)
CABECALHO_DA_CHAVE: tuple[str, str, str] = ("codigo", "arquivo", "id_original")
SEPARADOR_DA_CHAVE = ";"
FIM_DE_LINHA = "\n"
CODIFICACAO = "utf-8"
#: Pasta ou arquivo que marca a raiz de um repositório Git (arquivo no worktree).
MARCA_DO_GIT = ".git"
#: Linha do console depois de gravar a chave. Sem o caminho, porque o console
#: da preparação vai para ``logs/`` dentro da saída no ``run_all.py``.
MSG_CHAVE_GRAVADA = (
    ">>> AVISO: dado sensível. A chave que liga cada código ao nome real do "
    "arquivo foi gravada no caminho dado em --chave. Guarde-a fora do Git e "
    "longe da pasta de saída."
)

MSG_SEM_CHAVE = (
    "--pseudonimizar exige --chave CAMINHO, o arquivo onde fica a tabela que "
    "liga cada código ao nome real do arquivo."
)
MSG_CHAVE_SEM_OPCAO = (
    "--chave só vale com --pseudonimizar. Sem a opção, nenhum nome é trocado e "
    "nenhuma chave é gravada."
)
MSG_CHAVE_PASTA = (
    "--chave aponta para uma pasta ({caminho}). Dê o caminho de um arquivo."
)
MSG_CHAVE_NA_SAIDA = (
    "--chave não pode ficar dentro da pasta de saída ({pasta}), que guarda os "
    "resultados compartilháveis. Grave a chave em outra pasta."
)
MSG_CHAVE_NO_CORPUS = (
    "--chave não pode ficar dentro da pasta do corpus ({pasta}). Grave a chave "
    "em outra pasta."
)
MSG_CHAVE_NO_GIT = (
    "--chave não pode ficar dentro de um repositório Git ({pasta}), porque a "
    "tabela identifica os participantes. Grave a chave fora do repositório."
)
MSG_CHAVE_NAO_GRAVADA = (
    "Não foi possível gravar a chave no caminho dado em --chave: {motivo}. "
    "Confira a permissão de escrita e o espaço da pasta."
)
MSG_CHAVE_DIFERENTE = (
    "Já existe no caminho dado em --chave uma chave com outro conteúdo, talvez "
    "de outro estudo ou de outro corpus. Ela não foi sobrescrita. Escolha outro "
    "caminho para --chave ou mova o arquivo antigo."
)


def chave_natural(nome: str) -> tuple[tuple[str | int, ...], str]:
    """Monta a chave de ordenação natural de um nome.

    As partes numéricas valem como inteiro (``entrevista2`` antes de
    ``entrevista10``) e as de texto pelo ``casefold``. O nome cru desempata.

    Args:
        nome: nome de arquivo ou caminho de membro de .zip.

    Returns:
        A chave para ``sorted``.
    """
    partes = _NUMEROS.split(nome)
    # split com grupo alterna texto (posição par) e número (posição ímpar)
    convertidas = tuple(
        int(parte) if posicao % 2 else parte.casefold()
        for posicao, parte in enumerate(partes)
    )
    return convertidas, nome


def largura_do_codigo(total: int) -> int:
    """Diz quantos dígitos o número do código tem.

    Args:
        total: quantidade de códigos do grupo.

    Returns:
        ``max(2, dígitos do total)``.
    """
    return max(LARGURA_MINIMA, len(str(total)))


def eh_documento_lido(nome: str) -> bool:
    """Indica se o importador lê o arquivo do topo da pasta do corpus.

    Args:
        nome: nome do arquivo, sem a pasta.

    Returns:
        True para documento, planilha ou .zip que não é ``metadata*`` nem do
        sistema.
    """
    return (
        not is_metadata_file(nome)
        and not is_system_file(nome)
        and Path(nome).suffix.lower() in SUFIXOS_LIDOS
    )


def _numerar(nomes: Iterable[str], prefixo: str) -> dict[str, str]:
    """Dá a cada nome o prefixo e o número pela ordem natural."""
    ordenados = sorted(set(nomes), key=chave_natural)
    largura = largura_do_codigo(len(ordenados))
    return {
        nome: f"{prefixo}{posicao:0{largura}d}"
        for posicao, nome in enumerate(ordenados, start=1)
    }


def mapear_arquivos(nomes: Iterable[str]) -> dict[str, str]:
    """Monta o código de cada arquivo do topo da pasta do corpus.

    Documentos lidos (ver ``eh_documento_lido``) recebem ``E01``, ``E02``... e
    os demais ``O01``, ``O02``..., cada grupo pela ordem natural do nome. Os
    arquivos do sistema ficam fora, como no importador e no manifesto.

    Args:
        nomes: nomes dos arquivos do topo da pasta, sem a pasta.

    Returns:
        Nome para código.
    """
    visiveis = [nome for nome in nomes if not is_system_file(nome)]
    lidos = [nome for nome in visiveis if eh_documento_lido(nome)]
    outros = [nome for nome in visiveis if not eh_documento_lido(nome)]
    return {
        **_numerar(lidos, PREFIXO_DOCUMENTO),
        **_numerar(outros, PREFIXO_OUTRO),
    }


def mapear_membros(codigo_do_zip: str, membros: Iterable[str]) -> dict[str, str]:
    """Monta o código de cada membro lido de um .zip.

    Args:
        codigo_do_zip: código do .zip no topo da pasta.
        membros: caminho de cada membro dentro do .zip, com ``/``.

    Returns:
        Caminho do membro para ``<código do zip>_<NN>``, pela ordem natural do
        caminho.
    """
    return _numerar(membros, f"{codigo_do_zip}{SEPARADOR_DO_MEMBRO}")


def codigo_da_linha(codigo: str, linha: int) -> str:
    """Monta o código de uma linha de planilha.

    Args:
        codigo: código da planilha (do topo ou de membro de .zip).
        linha: número da linha de dados, a partir de 1.

    Returns:
        ``<código>_lin<NNNN>``.
    """
    return MODELO_DA_LINHA.format(codigo=codigo, linha=linha)


def _repositorio_git(caminho: Path) -> Path | None:
    """Sobe as pastas de ``caminho`` procurando a marca do Git, sem subprocesso."""
    for pasta in caminho.parents:
        if (pasta / MARCA_DO_GIT).exists():
            return pasta
    return None


def _pai_existente(pasta: Path) -> tuple[Path, tuple[str, ...]]:
    """Separa a pasta no ancestral mais próximo que existe e no resto."""
    base = pasta
    while not base.exists() and base != base.parent:
        base = base.parent
    return base, pasta.relative_to(base).parts


def _dentro_de(caminho: Path, pasta: Path) -> bool:
    """Diz se ``caminho`` fica dentro de ``pasta`` pelo sistema de arquivos.

    A comparação de texto não basta no macOS, onde ``Corpus`` e ``corpus`` são
    a mesma pasta. O ancestral da pasta que existe é comparado com os da chave
    por ``os.path.samefile``, e o trecho que ainda não existe é comparado pelo
    ``casefold``, o que recusa a mais num sistema que diferencia caixa.

    Args:
        caminho: caminho absoluto da chave.
        pasta: caminho absoluto da pasta de saída ou do corpus.

    Returns:
        True se a chave fica na pasta ou abaixo dela.
    """
    if caminho.is_relative_to(pasta):
        return True
    base, resto = _pai_existente(pasta)
    for ancestral in (caminho, *caminho.parents):
        if ancestral.exists() and os.path.samefile(ancestral, base):
            sobra = caminho.relative_to(ancestral).parts
            return len(sobra) >= len(resto) and [
                parte.casefold() for parte in sobra[: len(resto)]
            ] == [parte.casefold() for parte in resto]
    return False


def conferir_caminho_da_chave(
    chave: str | Path | None,
    *,
    pseudonimizar: bool,
    saida: str | Path,
    corpus: str | Path,
) -> Path | None:
    """Confere a opção ``--chave`` antes de qualquer gravação.

    Args:
        chave: caminho dado em ``--chave``, ou None.
        pseudonimizar: se ``--pseudonimizar`` está ligada.
        saida: pasta de saída da rodada.
        corpus: pasta do corpus.

    Returns:
        O caminho absoluto da chave, ou None sem a opção.

    Raises:
        PseudonimizacaoError: chave ausente com a opção, chave sem a opção, ou
            chave que é pasta, que fica na saída, no corpus ou num repositório
            Git.
    """
    if not pseudonimizar:
        if chave:
            raise PseudonimizacaoError(MSG_CHAVE_SEM_OPCAO)
        return None
    if not chave:
        raise PseudonimizacaoError(MSG_SEM_CHAVE)
    caminho = Path(chave).expanduser().resolve()
    if caminho.is_dir():
        raise PseudonimizacaoError(MSG_CHAVE_PASTA.format(caminho=caminho))
    pasta_saida = Path(saida).expanduser().resolve()
    if _dentro_de(caminho, pasta_saida):
        raise PseudonimizacaoError(MSG_CHAVE_NA_SAIDA.format(pasta=pasta_saida))
    pasta_corpus = Path(corpus).expanduser().resolve()
    if _dentro_de(caminho, pasta_corpus):
        raise PseudonimizacaoError(MSG_CHAVE_NO_CORPUS.format(pasta=pasta_corpus))
    repositorio = _repositorio_git(caminho)
    if repositorio is not None:
        raise PseudonimizacaoError(MSG_CHAVE_NO_GIT.format(pasta=repositorio))
    return caminho


def montar_texto_da_chave(linhas: Iterable[tuple[str, str, str]]) -> str:
    """Escreve o conteúdo do arquivo da chave.

    Args:
        linhas: ``(código, arquivo, id original)`` de cada arquivo do topo,
            membro de .zip e linha de planilha.

    Returns:
        A linha de aviso, o cabeçalho e uma linha por item, separados por
        ``;``, com ``\\n`` no fim de cada linha.
    """
    buffer = io.StringIO()
    buffer.write(LINHA_DE_AVISO_DA_CHAVE + FIM_DE_LINHA)
    escritor = csv.writer(
        buffer, delimiter=SEPARADOR_DA_CHAVE, lineterminator=FIM_DE_LINHA,
    )
    escritor.writerow(CABECALHO_DA_CHAVE)
    escritor.writerows(linhas)
    return buffer.getvalue()


def gravar_chave(caminho: str | Path, linhas: Iterable[tuple[str, str, str]]) -> Path:
    """Grava a chave, sem sobrescrever a de outro estudo.

    Args:
        caminho: arquivo da chave, já conferido por
            ``conferir_caminho_da_chave``.
        linhas: ver ``montar_texto_da_chave``.

    Returns:
        O caminho gravado. Chave já existente com o mesmo conteúdo fica como
        está.

    Raises:
        PseudonimizacaoError: se já existe chave com outro conteúdo, ou se a
            chave não pode ser lida ou gravada. A mensagem não traz o caminho,
            porque o console da preparação vai para ``logs/`` no ``run_all``.
    """
    destino = Path(caminho)
    dados = montar_texto_da_chave(linhas).encode(CODIFICACAO)
    try:
        if destino.exists():
            if destino.read_bytes() != dados:
                raise PseudonimizacaoError(MSG_CHAVE_DIFERENTE)
            return destino
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(dados)
    except OSError as erro:
        # strerror, e não str(erro), e sem encadear: a causa traz o caminho
        motivo = erro.strerror or type(erro).__name__
        raise PseudonimizacaoError(
            MSG_CHAVE_NAO_GRAVADA.format(motivo=motivo)
        ) from None
    return destino
