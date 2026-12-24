"""Arquivo que está só na nuvem (iCloud Drive, Google Drive).

Ler um arquivo assim faz o macOS baixar na hora, o que demora ou falha. Aqui só
se olha a marca do arquivo, sem abrir.
"""

from __future__ import annotations

from pathlib import Path

#: Marca do macOS para arquivo sem conteúdo no disco (``SF_DATALESS``).
MARCA_SEM_CONTEUDO = 0x40000000
#: Nome que o iCloud de versões antigas do macOS dá: ``.nome.txt.icloud``.
PADRAO_ANTIGO = ".*.icloud"
MAX_NOMES = 5
MSG_ARQUIVOS = (
    "{n} arquivo(s) do corpus estão só na nuvem ({nomes}). Ler pode demorar ou "
    "falhar. No Finder, clique na pasta com o botão direito, escolha a opção de "
    "baixar ou manter no computador, espere e tente de novo."
)
MSG_LEITURA = (
    "Não consegui ler o corpus para conferir se ele mudou. Se a pasta fica no "
    "iCloud ou no Google Drive, baixe os arquivos para o computador."
)


def listar_na_nuvem(pasta: Path) -> list[str]:
    """Lista os arquivos do primeiro nível que não estão no computador.

    Args:
        pasta: pasta do corpus.

    Returns:
        Os nomes, em ordem.
    """
    antigos = {p.name[1:].removesuffix(".icloud") for p in pasta.glob(PADRAO_ANTIGO)}
    return sorted(antigos | {p.name for p in pasta.iterdir() if _sem_conteudo(p)})


def descrever(pasta: Path) -> str | None:
    """Escreve o aviso sobre os arquivos que estão só na nuvem.

    Args:
        pasta: pasta do corpus.

    Returns:
        A frase, ou None quando todos estão no computador ou a pasta sumiu.
    """
    if not pasta.is_dir():
        return None
    nomes = listar_na_nuvem(pasta)
    if not nomes:
        return None
    mostrados = ", ".join(nomes[:MAX_NOMES])
    if len(nomes) > MAX_NOMES:
        mostrados += " e outros"
    return MSG_ARQUIVOS.format(n=len(nomes), nomes=mostrados)


def _sem_conteudo(caminho: Path) -> bool:
    """Se o arquivo tem a marca. Fora do macOS, a marca não existe."""
    marcas = getattr(caminho.lstat(), "st_flags", 0)
    return bool(marcas & MARCA_SEM_CONTEUDO)
