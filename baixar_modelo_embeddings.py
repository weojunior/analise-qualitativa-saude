#!/usr/bin/env python3
"""Baixa o modelo dos tópicos por embeddings e confere cada arquivo (B6-1).

Uso:
    python baixar_modelo_embeddings.py [--destino PASTA]

Baixa só os arquivos de ``modelo_embeddings.ARQUIVOS_DO_MODELO`` (pesos em
safetensors, configuração e tokenizador, cerca de 480 MB), na revisão fixada,
de ``https://huggingface.co/<id>/resolve/<revisão>/<arquivo>``, com
``urllib`` e os certificados do sistema (``truststore``), o que funciona na
rede que intercepta TLS. Cada arquivo é gravado primeiro como ``.parcial`` e só
ganha o nome final se o tamanho e o SHA-256 batem. Arquivo baixado com hash ou
tamanho diferente é apagado e o script para com ``ERRO:`` e código 2. Arquivo
que já está na pasta com o hash certo não é baixado de novo; com hash errado,
é apagado e baixado de novo.

Destino padrão: ``~/.cache/aqs/modelos/<id>/<revisão>/``, a pasta que o
``run_embeddings.py`` usa sem ``--modelo``. Este é o único passo do pipeline que
usa a rede.
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from labiialex_pipeline import modelo_embeddings  # noqa: E402
from labiialex_pipeline.errors import (  # noqa: E402
    EXIT_PIPELINE_ERROR,
    EmbeddingError,
    PipelineError,
)
from labiialex_pipeline.modelo_embeddings import (  # noqa: E402
    MODELO_ID,
    MODELO_REVISAO,
    PEDACO_DE_LEITURA,
    ArquivoDoModelo,
    pasta_padrao_do_modelo,
    sha256_do_arquivo,
)

#: Servidor do modelo.
URL_BASE = "https://huggingface.co"
#: Tempo máximo sem resposta de cada conexão, em segundos.
TEMPO_LIMITE = 60.0
#: Sufixo do arquivo em download.
SUFIXO_PARCIAL = ".parcial"
#: Função que abre a URL (trocada nos testes).
ABRIR_URL: Callable[..., Any] = urllib.request.urlopen
#: Mensagem sem o truststore.
MSG_SEM_TRUSTSTORE = (
    "o truststore não está instalado; instale requirements_embeddings.txt "
    "num ambiente separado (ver o README)"
)


def url_do_arquivo(caminho: str) -> str:
    """Monta a URL de um arquivo do modelo na revisão fixada.

    Args:
        caminho: caminho relativo do arquivo no repositório do modelo.

    Returns:
        A URL ``resolve`` do Hugging Face.
    """
    return f"{URL_BASE}/{MODELO_ID}/resolve/{MODELO_REVISAO}/{caminho}"


def baixar_arquivo(
    arquivo: ArquivoDoModelo, destino: Path, abrir: Callable[..., Any],
) -> bool:
    """Baixa um arquivo do modelo e confere tamanho e SHA-256.

    Args:
        arquivo: o arquivo e o que se espera dele.
        destino: pasta do modelo.
        abrir: função no formato de ``urllib.request.urlopen``.

    Returns:
        True quando baixou, False quando o arquivo já estava na pasta com o
        SHA-256 certo.

    Raises:
        EmbeddingError: erro de rede ou de disco, ou o arquivo baixado tem
            tamanho ou SHA-256 diferente do esperado. A leitura para assim
            que passa do tamanho esperado. O arquivo parcial é
            apagado, e a mensagem diz isso.
    """
    final = destino / arquivo.caminho
    if final.is_file():
        if sha256_do_arquivo(final) == arquivo.sha256:
            return False
        final.unlink()
    parcial = final.with_name(final.name + SUFIXO_PARCIAL)
    resumo = hashlib.sha256()
    tamanho = 0
    try:
        final.parent.mkdir(parents=True, exist_ok=True)
        with abrir(url_do_arquivo(arquivo.caminho), timeout=TEMPO_LIMITE) as resposta, \
                parcial.open("wb") as saida:
            for pedaco in iter(lambda: resposta.read(PEDACO_DE_LEITURA), b""):
                resumo.update(pedaco)
                tamanho += len(pedaco)
                if tamanho > arquivo.tamanho:
                    break
                saida.write(pedaco)
    except (urllib.error.URLError, http.client.HTTPException, OSError) as erro:
        _apagar(parcial, final.parent, destino)
        raise EmbeddingError(f"falha ao baixar {arquivo.caminho}: {erro}; "
                             "nada foi gravado com o nome final") from erro
    if tamanho != arquivo.tamanho or resumo.hexdigest() != arquivo.sha256:
        _apagar(parcial, final.parent, destino)
        raise EmbeddingError(
            f"{arquivo.caminho} veio com tamanho ou SHA-256 diferente do esperado "
            f"({tamanho} bytes); o arquivo foi apagado")
    try:
        os.replace(parcial, final)
    except OSError as erro:
        _apagar(parcial, final.parent, destino)
        raise EmbeddingError(f"falha ao gravar {arquivo.caminho}: {erro}; "
                             "nada foi gravado com o nome final") from erro
    return True


def _apagar(parcial: Path, pasta: Path, destino: Path) -> None:
    """Apaga o arquivo parcial e a subpasta dele, se ficou vazia.

    Args:
        parcial: arquivo em download.
        pasta: pasta do arquivo.
        destino: pasta do modelo, que fica mesmo vazia.
    """
    parcial.unlink(missing_ok=True)
    if pasta != destino and pasta.is_dir() and not any(pasta.iterdir()):
        pasta.rmdir()


def baixar_modelo(destino: Path, abrir: Callable[..., Any]) -> list[tuple[str, bool]]:
    """Baixa e confere todos os arquivos do modelo, na ordem da lista.

    Args:
        destino: pasta do modelo.
        abrir: função no formato de ``urllib.request.urlopen``.

    Returns:
        Para cada arquivo, o caminho e se foi baixado (False: já conferido).

    Raises:
        EmbeddingError: ver ``baixar_arquivo``.
    """
    return [(arquivo.caminho, baixar_arquivo(arquivo, destino, abrir))
            for arquivo in modelo_embeddings.ARQUIVOS_DO_MODELO]


def main() -> int:
    """Ponto de entrada: baixa o modelo para ``--destino``."""
    parser = argparse.ArgumentParser(
        description="Baixa e confere o modelo dos tópicos por embeddings")
    parser.add_argument("--destino", default=None,
                        help="pasta do modelo (padrão: ~/.cache/aqs/modelos/"
                             "<id>/<revisão>)")
    args = parser.parse_args()
    destino = (Path(args.destino).expanduser() if args.destino
               else pasta_padrao_do_modelo())
    try:
        _usar_certificados_do_sistema()
        estados = baixar_modelo(destino, ABRIR_URL)
    except PipelineError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return EXIT_PIPELINE_ERROR
    for caminho, baixou in estados:
        print(f"{caminho}: {'baixado e conferido' if baixou else 'já conferido'}")
    print(f"Modelo {MODELO_ID} (revisão {MODELO_REVISAO}) em {destino}")
    return 0


def _usar_certificados_do_sistema() -> None:
    """Faz o ``ssl`` do Python usar os certificados do sistema (truststore).

    Raises:
        EmbeddingError: o truststore não está instalado.
    """
    try:
        import truststore
    except ImportError as erro:
        raise EmbeddingError(MSG_SEM_TRUSTSTORE) from erro
    truststore.inject_into_ssl()


if __name__ == "__main__":
    raise SystemExit(main())
