"""Leitura e escrita de arquivos do estudo, sem escrita pela metade."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .erros import NaoEncontrado

CODIFICACAO = "utf-8"
INDENTACAO_JSON = 2
#: O ponto no começo deixa o temporário fora da leitura do corpus.
PREFIXO_TEMPORARIO = ".aqs_"
FORMATO_DA_COPIA = "%Y%m%d-%H%M%S-%f"
PERMISSAO_PADRAO = 0o644


def gravar_atomico(destino: Path, conteudo: str | bytes) -> Path:
    """Grava o conteúdo num temporário da mesma pasta e troca pelo destino.

    Args:
        destino: arquivo a gravar. A pasta é criada se faltar.
        conteudo: texto ou bytes, completo.

    Returns:
        O destino.

    Raises:
        OSError: se a gravação ou a troca falha. O arquivo antigo fica inteiro.
    """
    destino.parent.mkdir(parents=True, exist_ok=True)
    dados = conteudo.encode(CODIFICACAO) if isinstance(conteudo, str) else conteudo
    descritor, nome = tempfile.mkstemp(prefix=PREFIXO_TEMPORARIO, dir=destino.parent)
    temporario = Path(nome)
    try:
        with os.fdopen(descritor, "wb") as saida:
            saida.write(dados)
            saida.flush()
            os.fsync(saida.fileno())
        modo = destino.stat().st_mode & 0o777 if destino.exists() else PERMISSAO_PADRAO
        temporario.chmod(modo)
        os.replace(temporario, destino)
    except OSError:
        temporario.unlink(missing_ok=True)
        raise
    return destino


def gravar_json(destino: Path, dados: Any) -> Path:
    """Grava os dados em JSON legível, com troca atômica.

    Args:
        destino: arquivo a gravar.
        dados: objeto que o ``json`` sabe escrever.

    Returns:
        O destino.
    """
    texto = json.dumps(dados, ensure_ascii=False, indent=INDENTACAO_JSON) + "\n"
    return gravar_atomico(destino, texto)


def ler_json(caminho: Path) -> Any:
    """Lê um JSON, ou devolve None se ele falta ou está ilegível.

    Args:
        caminho: arquivo a ler.

    Returns:
        O conteúdo, ou None. ``NaN`` e infinito, que o navegador recusa, também
        viram None.
    """
    try:
        return json.loads(caminho.read_text(encoding=CODIFICACAO),
                          parse_constant=lambda _: None)
    except (OSError, ValueError, RecursionError):
        return None


def copiar_para_seguranca(origem: Path, pasta: Path) -> Path | None:
    """Copia o arquivo para a pasta de cópias, com data e hora no nome.

    Args:
        origem: arquivo que vai mudar.
        pasta: pasta das cópias, criada se faltar.

    Returns:
        O caminho da cópia, ou None se a origem não existe.
    """
    if not origem.is_file():
        return None
    pasta.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime(FORMATO_DA_COPIA)
    copia = pasta / f"{origem.stem}-{marca}{origem.suffix}"
    shutil.copy2(origem, copia)
    return copia


def conferir_dentro(caminho: Path, base: Path) -> bool:
    """Diz se o lugar real de um caminho fica dentro da pasta.

    Args:
        caminho: caminho que pode ainda não existir.
        base: pasta permitida.

    Returns:
        True só se, seguidos os atalhos, ele não sai da pasta.
    """
    try:
        return caminho.resolve().is_relative_to(base.resolve())
    except (OSError, RuntimeError, ValueError):
        return False


def resolver_arquivo(base: Path, relativo: str) -> Path:
    """Acha um arquivo dentro da pasta e recusa caminho que sai dela.

    Args:
        base: pasta permitida.
        relativo: caminho pedido, relativo à pasta.

    Returns:
        O caminho real do arquivo.

    Raises:
        NaoEncontrado: se o arquivo não existe, não é arquivo ou fica fora da
            pasta, inclusive por atalho simbólico.
    """
    erro = NaoEncontrado(
        "Este arquivo não existe na pasta da rodada. Atualize a página e tente "
        "de novo."
    )
    partes = Path(relativo).parts
    if "\0" in relativo or not partes or ".." in partes or Path(relativo).is_absolute():
        raise erro
    try:
        caminho = (base / relativo).resolve()
        dentro = caminho.is_relative_to(base.resolve()) and caminho.is_file()
    except (OSError, RuntimeError) as exc:
        raise erro from exc
    if not dentro:
        raise erro
    return caminho
